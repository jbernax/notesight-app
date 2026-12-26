package com.notesight.reader;

import android.app.ActivityManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.webkit.WebView;
import com.notesight.reader.core.Library;
import com.notesight.reader.core.LocalSite;
import com.notesight.reader.core.Measurements;
import com.notesight.reader.core.ModelHost;
import com.notesight.reader.core.Reading;
import com.notesight.reader.core.Texts;
import java.util.HashMap;
import java.util.Map;

/**
 * Reads the waiting scores in the background, one after the other, with a notification. The Python part runs in a web view that
 * is never put on screen: Android treats those as visible, so it doesn't slow them down. The
 * models run in this process.
 */
public final class ReaderService extends Service {
    private static final String CANCEL = "cancel";
    private static final String READING = "reading";
    private static final String READY = "ready";
    private static final int PROGRESS_ID = 1;
    private static final int RESULT_ID = 2;
    private static final long MEASURE_EVERY = 2_000;
    /** Without news for this long, something is stuck and the phone may go to sleep. */
    private static final long STAY_AWAKE = 15 * 60_000;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final BroadcastReceiver screen = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (reading != null) reading.measurements().screen(Intent.ACTION_SCREEN_OFF.equals(intent.getAction()));
        }
    };
    private NotificationManager notifications;
    private PowerManager.WakeLock awake;
    private Reading reading;
    private ModelHost models;
    private WebView reader;
    private int lastStart;
    /** Whether the models of the score before are still being closed. */
    private boolean closing;

    static void start(Context context) {
        context.startForegroundService(new Intent(context, ReaderService.class));
    }

    static void hideResult(Context context) {
        context.getSystemService(NotificationManager.class).cancel(RESULT_ID);
    }

    private ReaderApp app() {
        return (ReaderApp) getApplication();
    }

    private Library library() {
        return app().library;
    }

    private Texts texts() {
        return app().texts;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        notifications = getSystemService(NotificationManager.class);
        PowerManager power = getSystemService(PowerManager.class);
        awake = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "notesight:reading");
        awake.setReferenceCounted(false);
        IntentFilter changes = new IntentFilter(Intent.ACTION_SCREEN_OFF);
        changes.addAction(Intent.ACTION_SCREEN_ON);
        registerReceiver(screen, changes);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        lastStart = startId;
        if (intent != null && CANCEL.equals(intent.getAction())) {
            library().cancel();
            if (reading == null) stopSelf();
            return START_NOT_STICKY;
        }
        nameChannels();
        if (Build.VERSION.SDK_INT >= 29) startForeground(PROGRESS_ID, progress(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(PROGRESS_ID, progress());
        library().setListener(() -> main.post(this::update));
        next();
        return START_NOT_STICKY;
    }

    /** Again at each start, because the language can change. */
    private void nameChannels() {
        NotificationChannel progress = new NotificationChannel(READING, texts().get("channelReading"), NotificationManager.IMPORTANCE_LOW);
        progress.setShowBadge(false);
        notifications.createNotificationChannel(progress);
        notifications.createNotificationChannel(new NotificationChannel(READY, texts().get("channelReady"), NotificationManager.IMPORTANCE_DEFAULT));
    }

    private void next() {
        if (reading != null || closing) return;
        if (!library().waiting()) {
            // Has no effect if another start is on its way
            stopSelfResult(lastStart);
            return;
        }
        if (models != null) {
            // There is no memory for the models of two scores
            closing = true;
            close(() -> main.post(() -> {
                closing = false;
                next();
            }));
            return;
        }
        reading = library().next();
        notifications.cancel(RESULT_ID);
        awake.acquire(STAY_AWAKE);
        describePhone();

        Reading mine = reading;
        models = new ModelHost(app().models());
        Map<String, LocalSite.Call> calls = new HashMap<>(library().callsForReader(mine));
        calls.putAll(models.calls());
        reader = new WebView(this);
        LocalClient.open(reader, "reader.html", new LocalSite(app().files(), calls), () -> library().fail(mine, "outOfMemory"));
        main.removeCallbacks(measure);
        main.post(measure);
        notifications.notify(PROGRESS_ID, progress());
    }

    private void describePhone() {
        Measurements measurements = reading.measurements();
        measurements.screen(!getSystemService(PowerManager.class).isInteractive());
        measurements.describe("Memory of the phone", memory().totalMem / 1_000_000 + " MB");
        String chip = Build.VERSION.SDK_INT >= 31 ? Build.SOC_MODEL + ", " : "";
        measurements.describe("Processor", chip + Runtime.getRuntime().availableProcessors() + " cores");
        measurements.describe("Android", Build.VERSION.RELEASE);
    }

    private ActivityManager.MemoryInfo memory() {
        ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
        getSystemService(ActivityManager.class).getMemoryInfo(memory);
        return memory;
    }

    private final Runnable measure = new Runnable() {
        @Override
        public void run() {
            if (models == null || reading == null) return;
            reading.measurements().models(models.takeBusySeconds());
            reading.measurements().freeMemory(memory().availMem);
            main.postDelayed(this, MEASURE_EVERY);
        }
    };

    /** Shows how far it is, or goes on with the next score when this one has ended. */
    private void update() {
        if (reading == null) return;
        if (reading == library().current()) {
            awake.acquire(STAY_AWAKE);
            notifications.notify(PROGRESS_ID, progress());
            return;
        }
        if (!app().visible && library().isNews(reading)) notifications.notify(RESULT_ID, result(library().worked(reading)));
        reading = null;
        next();
    }

    private Notification progress() {
        Notification.Builder builder = builder(READING, "reading")
                .setContentText(reading == null ? texts().get("gettingReady") : reading.summary(texts()))
                .setProgress(1000, reading == null ? 0 : (int) (1000 * reading.fraction()), false)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setWhen(reading == null ? System.currentTimeMillis() : reading.started())
                .setUsesChronometer(true)
                .addAction(new Notification.Action.Builder(null, texts().get("cancel"), PendingIntent.getService(
                        this, 0, new Intent(this, ReaderService.class).setAction(CANCEL), PendingIntent.FLAG_IMMUTABLE)).build());
        if (Build.VERSION.SDK_INT >= 31) builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        return builder.build();
    }

    private Notification result(boolean worked) {
        return builder(READY, worked ? "ready" : "failed")
                .setContentText(texts().get(worked ? "tapToSee" : "tapToKnowWhy"))
                .setAutoCancel(true)
                .build();
    }

    /** The texts never name the score, so they may show on a locked phone. */
    private Notification.Builder builder(String channel, String title) {
        return new Notification.Builder(this, channel)
                .setSmallIcon(R.drawable.notification)
                .setColor(getColor(R.color.primary))
                .setContentTitle(texts().get(title))
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setContentIntent(PendingIntent.getActivity(
                        this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
    }

    /** Android 15 and later allow 6 hours a day. Scores that still wait go on when the app is opened again. */
    @Override
    public void onTimeout(int startId, int type) {
        library().setListener(null);
        if (reading != null) library().fail(reading, "timeLimit");
        notifications.notify(RESULT_ID, result(false));
        stopSelf();
    }

    private void close(Runnable then) {
        if (reader != null) reader.destroy();
        reader = null;
        ModelHost used = models;
        models = null;
        if (used == null) return;
        // Waits for the model that is running, which can take a few seconds
        new Thread(() -> {
            used.close();
            then.run();
        }).start();
    }

    @Override
    public void onDestroy() {
        library().setListener(null);
        main.removeCallbacksAndMessages(null);
        close(() -> {});
        unregisterReceiver(screen);
        awake.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
