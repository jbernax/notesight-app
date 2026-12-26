# NoteSight

Reads sheet music from a photo or PDF and turns it into a score you can hear, practise, edit and
export. Everything happens on your own device: there is no server, no account and nothing to pay.

There are two versions:

- **The Android app** (`android/`) reads scores, also with the screen off, plays them, makes practice
  tracks for each voice, edits them, and saves MusicXML, PDF, MIDI and audio. It has no permission to
  use the internet.
- **The browser version** (`browser/`) is a web page that turns a score into MusicXML, on your
  computer. It works offline after the first visit.

Both make mistakes, above all with handwritten music, poor photos and dense pages. Compare the
result with the original before you rely on it.

## What is where

| Folder | What it is | Made with |
| --- | --- | --- |
| `reader/` | Finds and reads the music: page clean-up, notes, lyrics, joining of pages | Python |
| `browser/` | Runs the reader inside a web page, and is the browser version | TypeScript, Pyodide, ONNX Runtime |
| `app/` | The screens of the app: library, player, editor, exports | TypeScript, Vue |
| `android/` | The app around them: storage, queue, background reading | Java |

The README in `browser/` and `android/` says how to build each. The music recognition itself is
[homr](https://github.com/liebharc/homr), and text is read with
[RapidOCR](https://github.com/RapidAI/RapidOCR).

## Privacy

Nothing is collected. [PRIVACY.md](PRIVACY.md) says exactly what is kept and where, and what a web
host can see.

## Licence

NoteSight is free software: you can use, change and share it under the
[GNU Affero General Public License](LICENSE), version 3 or later. If you share a changed version, or
let others use it on a web page, you have to offer them its source code too.

The other software in it is listed in [browser/public/licenses.txt](browser/public/licenses.txt); the
app adds its own part when it is built, under Settings, "Open source licences". The sample scores are
pieces in the public domain.

Copyright © 2026 the NoteSight contributors.
