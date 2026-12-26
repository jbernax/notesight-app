package com.notesight.reader.core;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** One score of the library, in a folder of its own: its music, pictures of its pages, and facts about it. */
final class Score {
    enum State { PENDING, PROCESSING, COMPLETED, FAILED }

    private static final String FACTS = "score.json";
    static final String MUSIC = "score.musicxml";
    static final String SOURCE = "source";
    static final String NOTES = "notes.json";

    final String id;
    private final File folder;
    State state = State.PENDING;
    /** With an extension, as in the file it came from. */
    String fileName = "";
    /** What the reader should take the source file for, such as score.pdf. */
    String sourceName = "";
    String message = "";
    /** Pictures of the original there are. */
    int pictures;
    int pages;
    JSONObject details = new JSONObject();
    Instant created = Instant.now();
    Instant updated = created;

    Score(File folder) {
        this.folder = folder;
        id = folder.getName();
    }

    static Score load(File folder) throws IOException, JSONException {
        Score score = new Score(folder);
        JSONObject facts = new JSONObject(new String(score.read(FACTS), StandardCharsets.UTF_8));
        score.state = State.valueOf(facts.getString("state"));
        score.fileName = facts.getString("fileName");
        score.sourceName = facts.getString("sourceName");
        score.message = facts.getString("message");
        score.pictures = facts.getInt("pictures");
        score.pages = facts.getInt("pages");
        score.details = facts.getJSONObject("details");
        score.created = Instant.ofEpochMilli(facts.getLong("created"));
        score.updated = Instant.ofEpochMilli(facts.getLong("updated"));
        return score;
    }

    void save() throws IOException {
        updated = Instant.now();
        try {
            write(FACTS, new JSONObject()
                    .put("state", state.name())
                    .put("fileName", fileName)
                    .put("sourceName", sourceName)
                    .put("message", message)
                    .put("pictures", pictures)
                    .put("pages", pages)
                    .put("details", details)
                    .put("created", created.toEpochMilli())
                    .put("updated", updated.toEpochMilli())
                    .toString()
                    .getBytes(StandardCharsets.UTF_8));
        } catch (JSONException error) {
            throw new IOException(error);
        }
    }

    /** As the pages expect it (JobResponse in app/src/views/DashboardView.vue). */
    JSONObject describe() throws JSONException {
        return new JSONObject()
                .put("id", id)
                .put("status", state.name().toLowerCase(Locale.ROOT))
                .put("original_filename", fileName)
                .put("file_path", pictures > 0 ? SOURCE : JSONObject.NULL)
                .put("result_file_path", state == State.COMPLETED ? MUSIC : JSONObject.NULL)
                .put("error_message", message.isEmpty() ? JSONObject.NULL : message)
                .put("page_count", pages == 0 ? JSONObject.NULL : pages)
                .put("file_size_bytes", size())
                .put("created_at", created.toString())
                .put("updated_at", updated.toString())
                .put("pictures", pictures);
    }

    byte[] read(String file) throws IOException {
        return Files.readAllBytes(new File(folder, file).toPath());
    }

    /** Never leaves half a file behind, even if Android closes the app right now. */
    void write(String file, byte[] data) throws IOException {
        Files.createDirectories(folder.toPath());
        File unfinished = new File(folder, file + ".new");
        Files.write(unfinished.toPath(), data);
        Files.move(unfinished.toPath(), new File(folder, file).toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    }

    boolean has(String file) {
        return new File(folder, file).exists();
    }

    void remove(String file) {
        new File(folder, file).delete();
    }

    static String picture(int number) {
        return "page-" + number + ".png";
    }

    JSONArray notes() throws IOException, JSONException {
        return has(NOTES) ? new JSONArray(new String(read(NOTES), StandardCharsets.UTF_8)) : new JSONArray();
    }

    void deleteFiles() {
        File[] files = folder.listFiles();
        if (files != null) for (File file : files) file.delete();
        folder.delete();
    }

    private long size() {
        long size = 0;
        File[] files = folder.listFiles();
        if (files != null) for (File file : files) size += file.length();
        return size;
    }
}
