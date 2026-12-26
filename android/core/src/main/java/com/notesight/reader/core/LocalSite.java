package com.notesight.reader.core;

import java.io.ByteArrayOutputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.util.Base64;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.json.JSONObject;

/**
 * Answers every request of one of the app's pages: the page's own files, and calls to the app under
 * /native/. Nothing reaches a network. The app only sees the address and headers of a request, so
 * the page sends data in headers, in several parts if there is a lot of it (browser/src/app/native.ts).
 */
public final class LocalSite {
    /** Opens one of the files that came with the app. */
    public interface Files {
        InputStream open(String path) throws IOException;
    }

    /** One of the calls a page can make. */
    public interface Call {
        Reply answer(JSONObject options, byte[] data) throws Exception;
    }

    public static final Map<String, String> HEADERS = headers();

    private static final String NATIVE = "native/";
    private static final String START = "app.html";
    private static final Map<String, String> TYPES = Map.ofEntries(
            Map.entry("html", "text/html"),
            Map.entry("css", "text/css"),
            Map.entry("js", "text/javascript"),
            Map.entry("mjs", "text/javascript"),
            Map.entry("json", "application/json"),
            Map.entry("txt", "text/plain"),
            Map.entry("musicxml", "application/xml"),
            Map.entry("ttf", "font/ttf"),
            Map.entry("svg", "image/svg+xml"),
            Map.entry("png", "image/png"),
            Map.entry("wasm", "application/wasm"));

    private final Files files;
    private final Map<String, Call> calls;
    /** Data that came ahead of its call, by the number the page gave to that call. */
    private final Map<String, ByteArrayOutputStream> parts = new ConcurrentHashMap<>();

    public LocalSite(Files files, Map<String, Call> calls) {
        this.files = files;
        this.calls = new HashMap<>(calls);
    }

    /** The path is without the slash at the start. The names of headers may be in any case. */
    public Reply answer(String path, Map<String, String> headers) {
        try {
            if (path.startsWith(NATIVE)) return call(path.substring(NATIVE.length()), headers);
            String file = path.isEmpty() ? START : path;
            String extension = file.substring(file.lastIndexOf('.') + 1);
            return new Reply(200, TYPES.getOrDefault(extension, "application/octet-stream"), files.open(file));
        } catch (FileNotFoundException error) {
            return Reply.problem(404, "Not part of this app: " + path);
        } catch (OutOfMemoryError error) {
            return Reply.problem(500, "Out of memory");
        } catch (Exception | LinkageError error) {
            return Reply.problem(500, String.valueOf(error.getMessage() == null ? error : error.getMessage()));
        }
    }

    private Reply call(String name, Map<String, String> headers) throws Exception {
        String options = "{}";
        String group = "";
        byte[] data = new byte[0];
        for (Map.Entry<String, String> header : headers.entrySet()) {
            String key = header.getKey().toLowerCase(Locale.ROOT);
            if (key.equals("x-call")) options = header.getValue();
            if (key.equals("x-parts")) group = header.getValue();
            if (key.equals("x-data")) data = Base64.getDecoder().decode(header.getValue());
        }
        if (name.equals("part")) {
            parts.computeIfAbsent(group, key -> new ByteArrayOutputStream()).write(data);
            return Reply.done();
        }
        ByteArrayOutputStream before = parts.remove(group);
        if (before != null) {
            before.write(data);
            data = before.toByteArray();
        }
        Call call = calls.get(name);
        if (call == null) throw new FileNotFoundException(name);
        return call.answer(new JSONObject(options), data);
    }

    private static Map<String, String> headers() {
        Map<String, String> headers = new LinkedHashMap<>();
        // The same policy as the website of browser/ (browser/public/sw.js)
        headers.put(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; "
                        + "img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
                        + "base-uri 'none'; form-action 'none'; frame-ancestors 'none'");
        headers.put("Referrer-Policy", "no-referrer");
        headers.put("X-Content-Type-Options", "nosniff");
        headers.put("Cache-Control", "no-store");
        return headers;
    }
}
