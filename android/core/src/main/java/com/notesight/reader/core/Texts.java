package com.notesight.reader.core;

import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.json.JSONException;
import org.json.JSONObject;

/** What the app says outside its page, such as in notifications. The page hands it over in the chosen language. */
public final class Texts {
    private final Map<String, String> texts = new ConcurrentHashMap<>();

    /** With values for the names in braces: get("page", "page", 2, "pages", 6). */
    public String get(String name, Object... values) {
        String text = texts.getOrDefault(name, "");
        for (int i = 0; i < values.length; i += 2) text = text.replace("{" + values[i] + "}", String.valueOf(values[i + 1]));
        return text;
    }

    public boolean known() {
        return !texts.isEmpty();
    }

    void set(JSONObject all) throws JSONException {
        for (Iterator<String> names = all.keys(); names.hasNext(); ) {
            String name = names.next();
            texts.put(name, all.getString(name));
        }
    }

    public LocalSite.Call call() {
        return (options, data) -> {
            set(options);
            return Reply.done();
        };
    }
}
