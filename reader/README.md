# The reader

Turns pictures or PDFs of sheet music into MusicXML.

- `app/services/score_pipeline.py` is the way in. It cleans up each page, has it read, adds lyrics and
  voice names, and joins the pages.
- `engine/` runs [homr](https://github.com/liebharc/homr), which recognises the music, with some
  corrections. It also works on its own from the command line: see its README.
- `tests/` has drawn or invented examples only.

The apps run this code inside a browser engine: `browser/scripts/build_engine.py` packs it, and
`browser/python/` has what is different there, such as `app/services/omr.py`, which calls the engine.

```bash
python3 -m venv .cache/venv && . .cache/venv/bin/activate   # tested with Python 3.12
pip install -r requirements-test.txt
python -m pytest
```
