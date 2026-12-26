package com.notesight.reader.core;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardOpenOption;
import java.util.Map;

/** A file on its way out of the app: to be saved, shared or printed. It comes from the page in parts. */
public final class Outgoing {
    /** What Android does with the finished file. */
    public interface Actions {
        void save(File file);

        void share(File file, String type);

        void print(File file);
    }

    private final File folder;
    private File file;

    public Outgoing(File folder) {
        this.folder = folder;
        clear();
    }

    public Map<String, LocalSite.Call> calls(Actions actions) {
        return Map.of(
                "start-file", (options, data) -> {
                    start(options.getString("name"));
                    return Reply.done();
                },
                "add-to-file", (options, data) -> {
                    Files.write(file.toPath(), data, StandardOpenOption.APPEND);
                    return Reply.done();
                },
                "save-file", (options, data) -> {
                    actions.save(file);
                    return Reply.done();
                },
                "share-file", (options, data) -> {
                    actions.share(file, options.getString("type"));
                    return Reply.done();
                },
                "print-file", (options, data) -> {
                    actions.print(file);
                    return Reply.done();
                });
    }

    private void start(String name) throws IOException {
        clear();
        Files.createDirectories(folder.toPath());
        // Titles can have characters that names of files can't
        String safe = name.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
        file = new File(folder, safe.isEmpty() || safe.startsWith(".") ? "score" + safe : safe);
        Files.write(file.toPath(), new byte[0]);
    }

    private void clear() {
        File[] old = folder.listFiles();
        if (old != null) for (File one : old) one.delete();
    }
}
