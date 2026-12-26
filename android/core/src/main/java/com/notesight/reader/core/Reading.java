package com.notesight.reader.core;

import org.json.JSONException;
import org.json.JSONObject;

/** The score that is being read now, and how far it is. */
public final class Reading {
    final Score score;
    private final long started = System.currentTimeMillis();
    private final Measurements measurements = new Measurements();
    private String stage = "starting";
    private int done;
    private int total;
    private int page;
    private int pages = 1;

    Reading(Score score) {
        this.score = score;
    }

    public long started() {
        return started;
    }

    public Measurements measurements() {
        return measurements;
    }

    synchronized void progress(String stage, int done, int total) {
        this.stage = stage;
        this.done = done;
        this.total = total;
        if (stage.equals("page")) {
            page = Math.min(done, total - 1);
            pages = total;
        }
        measurements.progress(stage);
    }

    /** Such as "Page 2 of 6: staff 3 of 12", in the language of the app. */
    public synchronized String summary(Texts texts) {
        String what = switch (stage) {
            case "starting", "opening" -> "";
            case "reading" -> texts.get("staff", "staff", done + 1, "staves", total);
            case "text" -> texts.get("readingText");
            case "page" -> done == total ? "" : texts.get("findingMusic");
            default -> texts.get("findingStaves");
        };
        if (what.isEmpty()) return texts.get(stage.equals("page") ? "assembling" : "gettingReady");
        if (pages > 1) return texts.get("page", "page", page + 1, "pages", pages) + ": " + what;
        return Character.toUpperCase(what.charAt(0)) + what.substring(1);
    }

    /** How far it is, from 0 to 1. Each page counts the same; staves take most of the time of a page. */
    public synchronized double fraction() {
        double inPage = switch (stage) {
            case "reading" -> 0.15 + 0.75 * done / Math.max(1, total);
            case "text" -> 0.9;
            case "staves" -> 0.05;
            default -> 0;
        };
        return Math.min(1, (page + inPage) / pages);
    }

    synchronized JSONObject describe(Texts texts) throws JSONException {
        return new JSONObject().put("summary", summary(texts)).put("fraction", fraction()).put("started", started);
    }
}
