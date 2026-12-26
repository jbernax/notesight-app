package com.notesight.reader.core;

import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/** How long reading one score takes, above all with the screen off. Shown under the result. */
public final class Measurements {
    private static final class Total {
        double seconds;
        int count;

        String average() {
            return String.format(Locale.ROOT, "%.1f s each (%d)", seconds / count, count);
        }
    }

    private final long begun = System.nanoTime();
    private final Total screenOn = new Total();
    private final Total screenOff = new Total();
    private final Map<String, String> phone = new LinkedHashMap<>();
    private long reading;
    private long staff;
    private boolean off;
    private boolean switched;
    private long offSince;
    private double offSeconds;
    private double modelSeconds;
    private long lowestFree = Long.MAX_VALUE;

    /** Facts about the phone, to be listed with the results. */
    public synchronized void describe(String fact, String value) {
        phone.put(fact, value);
    }

    public synchronized void screen(boolean isOff) {
        if (isOff == off) return;
        if (off) offSeconds += since(offSince);
        off = isOff;
        offSince = System.nanoTime();
        switched = true;
    }

    public synchronized void freeMemory(long bytes) {
        lowestFree = Math.min(lowestFree, bytes);
    }

    public synchronized void models(double seconds) {
        modelSeconds += seconds;
    }

    synchronized void progress(String stage) {
        if (reading == 0) reading = System.nanoTime();
        // A staff during which the screen went on or off tells nothing about either
        if (staff != 0 && !switched) {
            Total total = off ? screenOff : screenOn;
            total.seconds += since(staff);
            total.count++;
        }
        staff = stage.equals("reading") ? System.nanoTime() : 0;
        switched = false;
    }

    synchronized Map<String, String> finish(int musicPages) {
        if (off) offSeconds += since(offSince);
        offSince = System.nanoTime();
        Map<String, String> rows = new LinkedHashMap<>();
        rows.put("Time to start the reader", seconds((reading - begun) / 1e9));
        rows.put("Time to read the score", seconds(since(reading)) + " for " + musicPages + (musicPages == 1 ? " page" : " pages"));
        rows.put("Running the models", seconds(modelSeconds));
        rows.put("Time with the screen off", seconds(offSeconds));
        if (screenOn.count > 0) rows.put("Staves read with the screen on", screenOn.average());
        if (screenOff.count > 0) rows.put("Staves read with the screen off", screenOff.average());
        if (lowestFree != Long.MAX_VALUE) rows.put("Least free memory in the phone", lowestFree / 1_000_000 + " MB");
        rows.putAll(phone);
        return rows;
    }

    private static double since(long time) {
        return (System.nanoTime() - time) / 1e9;
    }

    private static String seconds(double value) {
        return String.format(Locale.ROOT, "%.1f s", value);
    }
}
