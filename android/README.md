# NoteSight for Android

Reads sheet music on the phone itself, also with the screen off or another app open, and plays,
edits and exports it. The app has no permission to use the internet. It needs Android 8 or later and a
64-bit ARM processor.

## Build it

You need Java 21+ with its compiler, the Android SDK (platform 36), Node 22+ and Python 3.11+.

```bash
cd browser
npm ci
npm run engine        # once, and after changes in reader/: downloads the runtimes and models
npm run build:app     # the reader, into browser/dist-app
cd ../app
npm ci
npm run build         # the screens, into app/dist
cd ../android
./gradlew :app:assembleTrial
```

The result is `app/build/outputs/apk/trial/app-trial.apk`, signed with this computer's Android test
key. Use `:app:assembleDebug -Pemulator` for an emulator, which has another kind of processor.

## Publish it

An app that others install needs a key of its own. Android only accepts updates signed with the same
one, so keep a copy somewhere safe, never in this repository. The name in it can be read by everybody
who has the app, so don't use yours:

```bash
keytool -genkeypair -keystore ~/notesight.jks -alias notesight -dname 'CN=NoteSight' -keyalg RSA -keysize 4096 -validity 10000
```

Put its place and password in `~/.gradle/gradle.properties`, which is outside this folder:

```properties
releaseKeystore=<full path of the file>
releasePassword=<password>
```

Write the address of the repository in the file `SOURCE_ADDRESS`, because the licence asks for it, raise
`versionCode` in `app/build.gradle`, build as above, and run `./gradlew :app:assembleRelease`. Then check
what you are about to give away:

```bash
python3 ../scripts/check_private.py app/build/outputs/apk/release
```

## How it works

The screens (`../app`) are web pages. Where they ask for scores, `app/src/device/api.ts` asks the Android
app. The reader is the one of the browser version (`../browser`), with the models run by Android's own
build of ONNX Runtime.

| Part | What it does |
|---|---|
| `../app/src/device/` | The link between the screens and the phone: storage, exports, Back button |
| `../browser/reader.html`, `src/app/` | The Python pipeline, in a web view that is never on screen |
| `app/…/ReaderService.java` | Reads the waiting scores one after the other, with a notification |
| `app/…/MainActivity.java` | The screen, and Android's own screens for files, photos, sharing and printing |
| `app/…/FilesProvider.java` | Lets another app open the file that is shared, or leave a photo |
| `core/…/ModelHost.java` | Runs the models |
| `core/…/Library.java`, `Score.java` | The scores, each in a folder of its own, and the queue |
| `core/…/LocalSite.java` | Answers every request of both pages |

Android's web view has no shared memory between workers, which the browser version uses to make Python
wait for the models. Here Python makes a request that `LocalSite` answers when the model is done. The
app only sees the address and headers of a request, so that is where the data travels. Pictures are
sent as one byte per number (`pack` in `browser/src/app/models.ts`), without losing anything.

A web view that was never on screen counts as visible, so Android doesn't slow it down. The service
is of the "data sync" type, which includes local file processing: Android 15 and later allow 6 hours
a day. If Android closes the app, the score that was being read can be tried again, and those that
were waiting go on when the app is opened.

PDF and MIDI files are made with Verovio. Titles in PDFs can have Latin, Greek and Cyrillic letters.

## Privacy

- No internet permission: Android refuses any connection the app would try to make.
- The pages have a content security policy that only allows the app itself.
- Scores are in the app's private folder and are left out of backups. A file leaves the app only when
  somebody saves, shares or prints it.
- Photos are redrawn before they are stored, without the place and camera details in them.
- The notifications don't name the score, because they may show on a locked phone.

## Test it

`npm test` in `../app` goes through the app on a computer: reading, playing, editing, exporting, the
queue and so on. Chromium takes the place of the web view, and `core/…/DevServer.java` that of the app.
Run `npx playwright install chromium` there once.
