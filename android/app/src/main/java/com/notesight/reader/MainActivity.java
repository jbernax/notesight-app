package com.notesight.reader;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.widget.FrameLayout;
import android.widget.Toast;
import com.notesight.reader.core.LocalSite;
import com.notesight.reader.core.Outgoing;
import com.notesight.reader.core.Reply;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.Map;

/** The screen: shows the page, and opens Android's own screens for files, photos, sharing and printing. */
public final class MainActivity extends Activity implements Outgoing.Actions {
    private static final int CHOOSE = 1;
    private static final int PHOTO = 2;
    private static final int SAVE = 3;

    private FrameLayout frame;
    private WebView page;
    private ValueCallback<Uri[]> chosen;
    private Uri photo;
    private File toSave;

    private ReaderApp app() {
        return (ReaderApp) getApplication();
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        frame = new FrameLayout(this);
        frame.setBackgroundColor(getColor(R.color.canvas));
        frame.setOnApplyWindowInsetsListener((view, insets) -> {
            keepClearOfBars(view, insets);
            return Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : insets.consumeSystemWindowInsets();
        });
        page = new WebView(this);
        page.setBackgroundColor(getColor(R.color.canvas));
        page.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams wanted) {
                return choose(callback, wanted);
            }
        });
        frame.addView(page);
        setContentView(frame);

        Map<String, LocalSite.Call> calls = app().library.callsForPage(() -> runOnUiThread(this::startReading));
        calls.putAll(app().outgoing.calls(this));
        calls.put("texts", (options, data) -> {
            app().texts.call().answer(options, data);
            runOnUiThread(this::readWaiting);
            return Reply.done();
        });
        calls.put("keep-screen-on", (options, data) -> {
            boolean on = options.getBoolean("on");
            runOnUiThread(() -> page.setKeepScreenOn(on));
            return Reply.done();
        });
        calls.put("full-screen", (options, data) -> {
            boolean on = options.getBoolean("on");
            runOnUiThread(() -> fillScreen(on));
            return Reply.done();
        });
        calls.put("bars", (options, data) -> {
            int color = Color.parseColor(options.getString("color"));
            boolean dark = options.getBoolean("dark");
            runOnUiThread(() -> colorBars(color, dark));
            return Reply.done();
        });
        LocalClient.open(page, "", new LocalSite(app().files(), calls), this::recreate);
    }

    @SuppressWarnings("deprecation")
    private static void keepClearOfBars(View view, WindowInsets insets) {
        if (Build.VERSION.SDK_INT >= 30) {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
        } else {
            view.setPadding(
                    insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(), insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
        }
    }

    /** In the colour of the theme. Since Android 15 the bars are transparent and show the frame. */
    @SuppressWarnings("deprecation")
    private void colorBars(int color, boolean dark) {
        frame.setBackgroundColor(color);
        if (Build.VERSION.SDK_INT < 35) {
            getWindow().setStatusBarColor(color);
            getWindow().setNavigationBarColor(color);
        }
        if (Build.VERSION.SDK_INT >= 30) {
            int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(dark ? 0 : light, light);
        } else {
            int light = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            frame.setSystemUiVisibility(dark ? 0 : light);
        }
    }

    /** Full screen, for playing from the phone on a music stand. */
    @SuppressWarnings("deprecation")
    private void fillScreen(boolean fill) {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController bars = getWindow().getInsetsController();
            bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            if (!fill) bars.show(WindowInsets.Type.systemBars());
            else bars.hide(WindowInsets.Type.systemBars());
        } else {
            int hidden = View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY;
            int now = frame.getSystemUiVisibility();
            frame.setSystemUiVisibility(fill ? now | hidden : now & ~hidden);
        }
        frame.requestApplyInsets();
    }

    @Override
    protected void onStart() {
        super.onStart();
        app().visible = true;
        ReaderService.hideResult(this);
        readWaiting();
    }

    @Override
    protected void onStop() {
        app().visible = false;
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        page.destroy();
        super.onDestroy();
    }

    /** The page closes what is on top (app/src/device/back.ts). Needs enableOnBackInvokedCallback="false" on Android 16. */
    @Override
    @SuppressLint("GestureBackNavigation")
    public void onBackPressed() {
        page.evaluateJavascript("!!window.notesightBack && notesightBack()", closed -> {
            if ("true".equals(closed)) return;
            if (page.canGoBack()) page.goBack();
            else leave();
        });
    }

    @SuppressWarnings("deprecation")
    private void leave() {
        super.onBackPressed();
    }

    private void startReading() {
        ReaderService.start(this);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 0);
        }
    }

    /** Goes on with scores that Android didn't let the app finish. */
    private void readWaiting() {
        if (app().visible && app().texts.known() && app().library.waiting()) ReaderService.start(this);
    }

    // Calls from the page, which arrive on another thread

    @Override
    public void save(File file) {
        // A general type, or Android may add another extension to the name
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType("application/octet-stream")
                .putExtra(Intent.EXTRA_TITLE, file.getName());
        runOnUiThread(() -> {
            toSave = file;
            open(intent, SAVE);
        });
    }

    @Override
    public void share(File file, String type) {
        Uri address = FilesProvider.address(this, FilesProvider.OUTGOING, file);
        Intent intent = new Intent(Intent.ACTION_SEND)
                .setType(type)
                .putExtra(Intent.EXTRA_STREAM, address)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        intent.setClipData(ClipData.newRawUri(null, address));
        runOnUiThread(() -> startActivity(Intent.createChooser(intent, null)));
    }

    @Override
    public void print(File file) {
        runOnUiThread(() -> PdfPrinter.print(this, file));
    }

    private boolean choose(ValueCallback<Uri[]> callback, WebChromeClient.FileChooserParams wanted) {
        if (chosen != null) chosen.onReceiveValue(null);
        chosen = callback;
        if (wanted.isCaptureEnabled() ? takePhoto() : chooseFile(wanted)) return true;
        chosen = null;
        return false;
    }

    private boolean chooseFile(WebChromeClient.FileChooserParams wanted) {
        boolean pictures = Arrays.stream(wanted.getAcceptTypes()).allMatch(type -> type.startsWith("image/"));
        // Android doesn't know the type of MusicXML files, so it would not let people choose them
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(pictures ? "image/*" : "*/*")
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, wanted.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE);
        return open(intent, CHOOSE);
    }

    private boolean takePhoto() {
        File folder = FilesProvider.folder(this, FilesProvider.CAMERA);
        folder.mkdirs();
        // The page has its own copy of earlier photos
        File[] old = folder.listFiles();
        if (old != null) for (File one : old) one.delete();
        photo = FilesProvider.address(this, FilesProvider.CAMERA, new File(folder, "page-" + System.currentTimeMillis() + ".jpg"));
        Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                .putExtra(MediaStore.EXTRA_OUTPUT, photo)
                .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        intent.setClipData(ClipData.newRawUri(null, photo));
        return open(intent, PHOTO);
    }

    @SuppressWarnings("deprecation")
    private boolean open(Intent intent, int request) {
        try {
            startActivityForResult(intent, request);
            return true;
        } catch (ActivityNotFoundException error) {
            say("noAppForFiles");
            return false;
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        boolean worked = result == RESULT_OK;
        if (request == SAVE && worked && data != null && data.getData() != null) {
            Uri place = data.getData();
            new Thread(() -> write(toSave, place)).start();
        }
        if ((request == CHOOSE || request == PHOTO) && chosen != null) {
            chosen.onReceiveValue(!worked ? null : request == PHOTO ? new Uri[] {photo} : files(data));
            chosen = null;
        }
    }

    private static Uri[] files(Intent data) {
        if (data == null) return null;
        ClipData several = data.getClipData();
        if (several == null) return data.getData() == null ? null : new Uri[] {data.getData()};
        Uri[] files = new Uri[several.getItemCount()];
        for (int i = 0; i < files.length; i++) files[i] = several.getItemAt(i).getUri();
        return files;
    }

    private void write(File file, Uri place) {
        String message = "saved";
        try (InputStream in = new FileInputStream(file); OutputStream out = getContentResolver().openOutputStream(place, "wt")) {
            PdfPrinter.copy(in, out);
        } catch (IOException | RuntimeException error) {
            message = "notSaved";
        }
        say(message);
    }

    private void say(String text) {
        runOnUiThread(() -> Toast.makeText(this, app().texts.get(text), Toast.LENGTH_LONG).show());
    }
}
