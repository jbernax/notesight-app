package com.notesight.reader.core;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** The answer to one request of a page. */
public final class Reply {
    public final int status;
    public final String type;
    public final InputStream body;

    public Reply(int status, String type, InputStream body) {
        this.status = status;
        this.type = type;
        this.body = body;
    }

    static Reply bytes(byte[] bytes) {
        return new Reply(200, "application/octet-stream", new ByteArrayInputStream(bytes));
    }

    static Reply json(JSONObject value) {
        return new Reply(200, "application/json", new ByteArrayInputStream(value.toString().getBytes(StandardCharsets.UTF_8)));
    }

    public static Reply done() {
        return json(new JSONObject());
    }

    static Reply problem(int status, String message) {
        return new Reply(status, "text/plain", new ByteArrayInputStream(message.getBytes(StandardCharsets.UTF_8)));
    }
}
