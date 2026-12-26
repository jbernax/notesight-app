# NoteSight in the browser

Turns a picture or PDF of sheet music into MusicXML on the visitor's own device. There is no
server: the page is a folder of static files, and scores never leave the browser.

## Try it

You need Node 22+ and Python 3.11+.

```bash
npm ci
npm run engine    # once, and after changes in ../reader: downloads the runtimes and models into public/engine (about 140 MB)
npm run build
npm run preview   # http://localhost:4173
```

On an Android phone connected by USB with debugging turned on, run
`adb reverse tcp:4173 tcp:4173` and open `http://localhost:4173` on the phone. Another computer's
address (`http://192.168…`) won't work: browsers only allow this kind of page on https or localhost.

## How it works

| Part | Runs in | What it does |
|---|---|---|
| `src/main.ts` | the page | Choose a file, show progress, show and download the score |
| `src/engine/python.worker.ts` | worker 1 | Runs the Python pipeline (`../reader`), in Pyodide |
| `src/engine/models.worker.ts` | worker 2 | Runs the recognition models with ONNX Runtime (4 threads) |
| `src/engine/draw.worker.ts` | worker 3, briefly | Draws the pages of a PDF, then stops to give the memory back |
| `public/sw.js` | service worker | Blocks outside requests, enables multi-threading, keeps the engine offline |

`npm run build` makes the website in `dist/`. `npm run build:app` makes the reader of the Android app
(`../android`) in `dist-app/`: the same Python worker, with `reader.html` and `src/app/` around it.

`scripts/build_engine.py` packs the pipeline straight from `../reader`. `python/` holds stand-ins for
the packages that can't run in a browser:

- `onnxruntime` passes the work to worker 2. Python sleeps on shared memory until the answer is
  ready. This works in Chrome, Firefox and Safari's engine (tested with Playwright).
- `pypdfium2` drives the same PDF engine compiled to WebAssembly.
- `requests` always fails: nothing in the page may use the network.
- `app/services/omr.py` runs the engine in-process instead of as a separate program.

The models are stored in a compact form (92 MB instead of 189 MB). On 14 test pages the compact
music models got 2,265 notes right and the originals 2,273.
`python3 scripts/build_engine.py --full-models` ships the originals.

## What it needs

Measured on a laptop with 4 threads: 15 s for a simple page and about a minute for a dense one,
plus 5 s to start. The first visit downloads about 140 MB; after that it also works offline.

The browser needs about 1.4 GB of free memory. With 1,425 MB for the browser and the test tool
together, a dense page and a PDF work; with 1,350 MB they don't. Phones with 4 GB are borderline
and untested. The tab itself peaks at 910 to 950 MB, or 1.0 GB for a page in color, roughly:

| | MB |
| --- | --- |
| The page and the browser around it | 110 |
| Python, NumPy and OpenCV, before opening a score | 280 |
| Page images and results while reading | 100 to 140 |
| ONNX Runtime: its code and threads | 120 |
| The models and their working memory | 200 to 300 |

What keeps it there, all with the same result:

- `scripts/lighter_models.py` makes the text models work on strips of the page and return only the
  best character: 500 MB down to 240 MB for finding text, and up to 90 MB per batch when reading it.
  The model that finds the staves also returns only the best answer for each pixel.
- PDF pages are drawn by a worker of their own that then stops, and are turned to gray and checked
  for print dots in strips. (Drawing them in strips too changed a few notes.)
- `python/app/services/omr.py` finds the staves with one copy of the page and of each mask, as
  bytes, and `python/browser_entry.py` does the same for reading text. The text model takes bytes
  too. Pages without color are saved as gray, which takes a third of the memory to load.
- OpenCV's files are dropped once it is loaded.

WebAssembly memory grows but never shrinks, so only the highest peak counts. Replacing the models
worker between steps was tried and made the peak higher: Chrome takes 2 s to stop the old one.
Reading text on a smaller copy of the page changed some lyrics on four of five test pages.

## Privacy

- The service worker refuses any request that isn't a plain download from the same site, and sends
  a content security policy that covers the page and both workers.
- Photos (JPG, WebP) are redrawn before being read, which drops the location and camera details.
- Scores are kept in memory only, and forgotten when another one is read or the page is closed.
- `npm run build` ends with `../scripts/check_private.py`, which fails if the site contains e-mail
  addresses, keys, internal addresses, or the name, e-mail or home folder of whoever builds it.

`npm test` checks this in a real browser: it tries to send data out in several ways, from the page
and from the workers, and fails if any of them gets through. Run it after `npm run build`, with
`npx playwright install chromium` done once. Add `firefox` or `webkit` to test those.

## Publish it

`dist/` is a plain folder that any web host can serve over https. To use GitHub Pages:

1. Write the address of the repository in the file `SOURCE_ADDRESS`: the licence asks for a link to the
   source code on the page.
2. In the settings of the repository, under Pages, choose GitHub Actions as the source.
3. Start the workflow "Publish" under Actions. Nothing is published by itself.

Good to know:

- An address like `<account>.github.io` shows the account name. A domain of your own doesn't.
- A first visit downloads about 140 MB, and GitHub Pages allows about 100 GB a month.
- `noindex` in `index.html` keeps the page out of search engines. Remove it when it should be found.
