package com.notesight.reader.core;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * The scores in the app's private folder. Scores to be read wait here for their turn, because a
 * phone only has the memory to read one at a time.
 */
public final class Library {
    // Reasons that the page puts into words (explain() in app/src/device/api.ts)
    private static final String INTERRUPTED = "interrupted";
    private static final String CANCELLED = "cancelled";
    private static final String SOURCE_GONE = "sourceGone";

    private final File folder;
    private final Texts texts;
    private final Map<String, Score> scores = new HashMap<>();
    private Reading current;
    private Runnable listener = () -> {};

    public Library(File folder, Texts texts) {
        this.folder = folder;
        this.texts = texts;
        File[] found = folder.listFiles();
        if (found == null) return;
        for (File one : found) {
            try {
                Score score = Score.load(one);
                if (score.state == Score.State.PROCESSING) fail(score, INTERRUPTED);
                scores.put(score.id, score);
            } catch (IOException | JSONException | IllegalArgumentException error) {
                // Android closed the app while this one was being added: it has no music yet
                if (!new File(one, Score.MUSIC).exists()) new Score(one).deleteFiles();
            }
        }
    }

    /** Brings over the score of version 0.1 of the app, which kept only one. */
    public synchronized void bringOver(File old) {
        File facts = new File(old, "state.json");
        if (!facts.exists()) return;
        try {
            JSONObject saved = new JSONObject(new String(Files.readAllBytes(facts.toPath()), StandardCharsets.UTF_8));
            if (saved.getString("state").equals("done")) {
                JSONObject result = saved.getJSONObject("result");
                Score score = create(saved.getString("title") + ".pdf");
                score.state = Score.State.COMPLETED;
                score.pages = result.getInt("musicPages");
                score.details = result.getJSONObject("details");
                for (int i = 1; i <= result.getInt("pages"); i++) {
                    score.write(Score.picture(i), Files.readAllBytes(new File(old, Score.picture(i)).toPath()));
                    score.pictures = i;
                }
                keep(score, Score.MUSIC, Files.readAllBytes(new File(old, Score.MUSIC).toPath()));
            }
            new Score(old).deleteFiles();
        } catch (IOException | JSONException error) {
            // It stays where it is
        }
    }

    /** Called after every change in what is being read, on the thread that made it. */
    public synchronized void setListener(Runnable listener) {
        this.listener = listener == null ? () -> {} : listener;
    }

    /** What is being read now, or null. */
    public synchronized Reading current() {
        return current;
    }

    /** Whether scores wait for their turn. */
    public synchronized boolean waiting() {
        return scores.values().stream().anyMatch(score -> score.state == Score.State.PENDING);
    }

    /** Starts with the score that has waited longest, unless one is being read already. Null if none is waiting. */
    public synchronized Reading next() {
        if (current != null) return current;
        Score next = scores.values().stream()
                .filter(score -> score.state == Score.State.PENDING)
                .min(Comparator.comparing(score -> score.updated))
                .orElse(null);
        if (next == null) return null;
        next.state = Score.State.PROCESSING;
        save(next);
        current = new Reading(next);
        return current;
    }

    /** Whether that reading ended with a score. */
    public synchronized boolean worked(Reading reading) {
        return reading.score.state == Score.State.COMPLETED;
    }

    /** Whether there is something to tell about a reading that ended: not if the score was deleted or cancelled. */
    public synchronized boolean isNews(Reading reading) {
        return scores.containsKey(reading.score.id) && !reading.score.message.equals(CANCELLED);
    }

    public void fail(Reading reading, String why) {
        synchronized (this) {
            if (reading != current) return;
            current = null;
            fail(reading.score, why);
        }
        tell();
    }

    public void cancel() {
        Reading reading = current();
        if (reading != null) fail(reading, CANCELLED);
    }

    private static void fail(Score score, String why) {
        score.state = Score.State.FAILED;
        score.message = why;
        save(score);
    }

    /** The calls of the page people see. */
    public Map<String, LocalSite.Call> callsForPage(Runnable startReading) {
        Map<String, LocalSite.Call> calls = new HashMap<>();
        calls.put("scores", (options, data) -> Reply.json(new JSONObject().put("scores", list())));
        calls.put("score", (options, data) -> Reply.json(describe(find(options))));
        calls.put("read", (options, data) -> {
            JSONObject added = add(options.getString("fileName"), options.getString("sourceName"), data);
            startReading.run();
            return Reply.json(added);
        });
        calls.put("retry", (options, data) -> {
            JSONObject waiting = retry(find(options));
            startReading.run();
            return Reply.json(waiting);
        });
        calls.put("add", (options, data) -> Reply.json(addMusic(options.getString("fileName"), data)));
        calls.put("music", (options, data) -> Reply.bytes(find(options).read(Score.MUSIC)));
        calls.put("set-music", (options, data) -> Reply.json(setMusic(find(options), data)));
        calls.put("rename", (options, data) -> Reply.json(rename(find(options), options.getString("fileName"))));
        calls.put("delete", (options, data) -> {
            delete(find(options));
            return Reply.done();
        });
        calls.put("picture", (options, data) -> Reply.bytes(find(options).read(Score.picture(options.getInt("number")))));
        calls.put("notes", (options, data) -> Reply.json(new JSONObject().put("notes", find(options).notes())));
        calls.put("set-notes", (options, data) -> {
            find(options).write(Score.NOTES, new JSONArray(new String(data, StandardCharsets.UTF_8)).toString().getBytes(StandardCharsets.UTF_8));
            return Reply.done();
        });
        calls.put("last-details", (options, data) -> Reply.json(lastDetails()));
        return calls;
    }

    /** The calls of the page that reads the score. They have no effect once that reading has ended. */
    public Map<String, LocalSite.Call> callsForReader(Reading reading) {
        Score score = reading.score;
        return Map.of(
                "job", (options, data) -> Reply.json(new JSONObject().put("name", score.sourceName)),
                "source", (options, data) -> Reply.bytes(score.read(Score.SOURCE)),
                "progress", (options, data) -> {
                    if (reading != current()) return Reply.done();
                    reading.progress(options.getString("stage"), options.getInt("done"), options.getInt("total"));
                    tell();
                    return Reply.done();
                },
                "put-page", (options, data) -> {
                    synchronized (this) {
                        if (reading == current) score.write(Score.picture(options.getInt("number")), data);
                    }
                    return Reply.done();
                },
                "finish", (options, data) -> {
                    finish(reading, options, data);
                    tell();
                    return Reply.done();
                },
                "failed", (options, data) -> {
                    fail(reading, options.getString("message"));
                    return Reply.done();
                });
    }

    private void tell() {
        Runnable listener;
        synchronized (this) {
            listener = this.listener;
        }
        listener.run();
    }

    private synchronized Score find(JSONObject options) throws JSONException, FileNotFoundException {
        Score score = scores.get(options.getString("id"));
        if (score == null) throw new FileNotFoundException("this score");
        return score;
    }

    private synchronized JSONArray list() throws JSONException {
        List<Score> all = new ArrayList<>(scores.values());
        all.sort(Comparator.comparing((Score score) -> score.created).reversed());
        JSONArray list = new JSONArray();
        for (Score score : all) list.put(describe(score));
        return list;
    }

    private synchronized JSONObject describe(Score score) throws JSONException {
        JSONObject facts = score.describe();
        if (current != null && current.score == score) facts.put("progress", current.describe(texts)).put("updated_at", java.time.Instant.now().toString());
        return facts;
    }

    /** Measurements of the score that was read last. */
    private synchronized JSONObject lastDetails() {
        return scores.values().stream()
                .filter(score -> score.details.length() > 0)
                .max(Comparator.comparing(score -> score.created))
                .map(score -> score.details)
                .orElseGet(JSONObject::new);
    }

    private Score create(String fileName) {
        Score score = new Score(new File(folder, UUID.randomUUID().toString()));
        score.fileName = fileName;
        return score;
    }

    private synchronized JSONObject add(String fileName, String sourceName, byte[] source) throws IOException, JSONException {
        Score score = create(fileName);
        score.sourceName = sourceName;
        return keep(score, Score.SOURCE, source);
    }

    private synchronized JSONObject addMusic(String fileName, byte[] music) throws IOException, JSONException {
        Score score = create(fileName);
        score.state = Score.State.COMPLETED;
        return keep(score, Score.MUSIC, music);
    }

    private JSONObject keep(Score score, String file, byte[] data) throws IOException, JSONException {
        try {
            score.write(file, data);
            score.save();
        } catch (IOException error) {
            score.deleteFiles();
            throw error;
        }
        scores.put(score.id, score);
        return describe(score);
    }

    private synchronized JSONObject retry(Score score) throws IOException, JSONException {
        if (!score.has(Score.SOURCE)) throw new IOException(SOURCE_GONE);
        if (score.state != Score.State.FAILED) return describe(score);
        score.state = Score.State.PENDING;
        score.message = "";
        score.save();
        return describe(score);
    }

    private synchronized JSONObject setMusic(Score score, byte[] music) throws IOException, JSONException {
        if (score.state != Score.State.COMPLETED) throw new IllegalStateException("This score isn't ready yet");
        score.write(Score.MUSIC, music);
        score.save();
        return describe(score);
    }

    private synchronized JSONObject rename(Score score, String fileName) throws IOException, JSONException {
        score.fileName = fileName;
        score.save();
        return describe(score);
    }

    private void delete(Score score) {
        boolean stopped;
        synchronized (this) {
            stopped = current != null && current.score == score;
            if (stopped) current = null;
            scores.remove(score.id);
            score.deleteFiles();
        }
        if (stopped) tell();
    }

    private synchronized void finish(Reading reading, JSONObject found, byte[] music) throws IOException, JSONException {
        if (reading != current) return;
        Score score = reading.score;
        score.write(Score.MUSIC, music);
        score.pictures = found.getInt("pages");
        score.pages = found.getInt("musicPages");
        score.details = new JSONObject(reading.measurements().finish(score.pages));
        JSONObject fromReader = found.getJSONObject("details");
        for (java.util.Iterator<String> keys = fromReader.keys(); keys.hasNext(); ) {
            String key = keys.next();
            score.details.put(key, fromReader.get(key));
        }
        score.details.put("Pages without music", found.getJSONArray("skippedPages").length());
        score.state = Score.State.COMPLETED;
        score.message = "";
        score.save();
        score.remove(Score.SOURCE);
        current = null;
    }

    private static void save(Score score) {
        try {
            score.save();
        } catch (IOException error) {
            // Only matters if Android closes the app: the score then says that it was interrupted
        }
    }
}
