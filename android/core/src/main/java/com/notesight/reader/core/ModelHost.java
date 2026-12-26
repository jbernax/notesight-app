package com.notesight.reader.core;

import ai.onnxruntime.OnnxJavaType;
import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OnnxTensorLike;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtException;
import ai.onnxruntime.OrtSession;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.IntBuffer;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Runs the recognition models for the reader's Python code. It does the same work as
 * browser/src/engine/models.worker.ts: results stay here until Python reads them, so the large
 * caches of the note-reading model are never copied back and forth.
 */
public final class ModelHost implements AutoCloseable {
    /** Opens a model by its path. The buffer must be direct. */
    public interface Models {
        ByteBuffer open(String path) throws IOException;
    }

    private static final int THREADS = Math.max(1, Math.min(4, Runtime.getRuntime().availableProcessors()));

    private static final int VALUES = 255;

    private static final Map<String, OnnxJavaType> TYPES = Map.of(
            "float32", OnnxJavaType.FLOAT,
            "int64", OnnxJavaType.INT64,
            "int32", OnnxJavaType.INT32,
            "uint8", OnnxJavaType.UINT8,
            "bool", OnnxJavaType.BOOL);

    private static final class Session {
        final OrtSession session;
        /** The results Python has read before. Later ones travel with the answer, which saves a call. */
        final Set<String> wanted = new HashSet<>();

        Session(OrtSession session) {
            this.session = session;
        }
    }

    private static final class Tensor {
        final OnnxTensor value;
        final Session from;
        final String name;

        Tensor(OnnxTensor value, Session from, String name) {
            this.value = value;
            this.from = from;
            this.name = name;
        }
    }

    private final Models models;
    private final OrtEnvironment environment = OrtEnvironment.getEnvironment();
    private final Map<Integer, Session> sessions = new HashMap<>();
    private final Map<Integer, Tensor> tensors = new HashMap<>();
    private int nextId = 1;
    private final AtomicLong busyNanos = new AtomicLong();

    public ModelHost(Models models) {
        this.models = models;
    }

    public Map<String, LocalSite.Call> calls() {
        return Map.of("open", this::open, "run", this::run, "read", this::read, "close", this::close);
    }

    /** Time spent running models since the last call of this method. */
    public double takeBusySeconds() {
        return busyNanos.getAndSet(0) / 1e9;
    }

    private synchronized Reply open(JSONObject call, byte[] data) throws Exception {
        release(call.getJSONArray("released"));
        long started = System.nanoTime();
        OrtSession session;
        try (OrtSession.SessionOptions options = new OrtSession.SessionOptions()) {
            options.setIntraOpNumThreads(THREADS);
            // Give memory back after each step instead of keeping it for the next one
            options.setCPUArenaAllocator(false);
            options.setMemoryPatternOptimization(false);
            session = environment.createSession(models.open(call.getString("file")), options);
        }
        busyNanos.addAndGet(System.nanoTime() - started);
        int id = nextId++;
        sessions.put(id, new Session(session));
        return Reply.json(new JSONObject()
                .put("session", id)
                .put("inputs", new JSONArray(session.getInputNames()))
                .put("outputs", new JSONArray(session.getOutputNames())));
    }

    private synchronized Reply run(JSONObject call, byte[] data) throws Exception {
        Session session = sessions.get(call.getInt("session"));
        if (session == null) throw new IllegalStateException("The model is no longer open");
        JSONArray names = call.getJSONArray("names");
        JSONArray feeds = call.getJSONArray("feeds");
        Map<String, OnnxTensorLike> inputs = new LinkedHashMap<>();
        Set<OnnxTensor> temporary = new HashSet<>();
        Set<String> outputs = new LinkedHashSet<>();
        for (int i = 0; i < call.getJSONArray("outputs").length(); i++) outputs.add(call.getJSONArray("outputs").getString(i));

        JSONArray list = new JSONArray();
        Map<Integer, byte[]> sent = new LinkedHashMap<>();
        try {
            int start = 0;
            for (int i = 0; i < names.length(); i++) {
                JSONObject feed = feeds.optJSONObject(i);
                if (feed == null) {
                    inputs.put(names.getString(i), tensors.get(feeds.getInt(i)).value);
                    continue;
                }
                int size = feed.getInt("bytes");
                OnnxTensor tensor = toTensor(feed, data, start, size);
                start += size;
                temporary.add(tensor);
                inputs.put(names.getString(i), tensor);
            }
            long started = System.nanoTime();
            // Not closed as a whole: each result is released when Python is done with it
            OrtSession.Result results = session.session.run(inputs, outputs);
            busyNanos.addAndGet(System.nanoTime() - started);
            for (String name : outputs) {
                OnnxTensor value = (OnnxTensor) results.get(name).orElseThrow();
                int id = nextId++;
                tensors.put(id, new Tensor(value, session, name));
                byte[] bytes = session.wanted.contains(name) ? toBytes(value) : null;
                if (bytes != null) sent.put(id, bytes);
                list.put(new JSONObject()
                        .put("id", id)
                        .put("dtype", typeName(value.getInfo().type))
                        .put("dims", new JSONArray(value.getInfo().getShape()))
                        .put("bytes", bytes == null ? -1 : bytes.length));
            }
        } finally {
            for (OnnxTensor tensor : temporary) tensor.close();
        }
        release(call.getJSONArray("released"));

        byte[] listed = list.toString().getBytes(StandardCharsets.UTF_8);
        int size = 4 + listed.length;
        for (byte[] bytes : sent.values()) size += bytes.length;
        ByteBuffer answer = ByteBuffer.allocate(size).putInt(listed.length).put(listed);
        for (byte[] bytes : sent.values()) answer.put(bytes);
        return Reply.bytes(answer.array());
    }

    private synchronized Reply read(JSONObject call, byte[] data) throws JSONException {
        Tensor tensor = tensors.get(call.getInt("tensor"));
        tensor.from.wanted.add(tensor.name);
        return Reply.bytes(toBytes(tensor.value));
    }

    private synchronized Reply close(JSONObject call, byte[] data) throws JSONException, OrtException {
        Session session = sessions.remove(call.getInt("session"));
        if (session != null) session.session.close();
        return Reply.done();
    }

    private void release(JSONArray ids) throws JSONException {
        for (int i = 0; i < ids.length(); i++) {
            Tensor tensor = tensors.remove(ids.getInt(i));
            if (tensor != null) tensor.value.close();
        }
    }

    private OnnxTensor toTensor(JSONObject feed, byte[] data, int start, int size) throws JSONException, OrtException {
        OnnxJavaType type = TYPES.get(feed.getString("dtype"));
        if (type == null) throw new IllegalArgumentException("Unsupported number type " + feed.getString("dtype"));
        JSONArray dims = feed.getJSONArray("dims");
        long[] shape = new long[dims.length()];
        int count = 1;
        for (int i = 0; i < shape.length; i++) {
            shape[i] = dims.getLong(i);
            count *= (int) shape[i];
        }
        ByteBuffer buffer = feed.optBoolean("packed") ? unpack(data, start, size, count) : direct(size).put(data, start, size);
        buffer.rewind();
        return OnnxTensor.createTensor(environment, buffer, shape, type);
    }

    /** Numbers in the compact form of pack() in browser/src/app/models.ts. */
    private static ByteBuffer unpack(byte[] data, int start, int size, int count) {
        IntBuffer table = ByteBuffer.wrap(data, start, 4 * VALUES).order(ByteOrder.nativeOrder()).asIntBuffer();
        int[] values = new int[VALUES];
        table.get(values);
        int codes = start + 4 * VALUES;
        int others = codes + count;
        ByteBuffer rest = ByteBuffer.wrap(data, others, start + size - others).order(ByteOrder.nativeOrder());
        int[] numbers = new int[count];
        for (int i = 0; i < count; i++) {
            int code = data[codes + i] & 0xff;
            numbers[i] = code < VALUES ? values[code] : rest.getInt();
        }
        ByteBuffer buffer = direct(4 * count);
        buffer.asIntBuffer().put(numbers);
        return buffer;
    }

    private static ByteBuffer direct(int size) {
        return ByteBuffer.allocateDirect(size).order(ByteOrder.nativeOrder());
    }

    private static byte[] toBytes(OnnxTensor tensor) {
        ByteBuffer buffer = tensor.getByteBuffer();
        byte[] bytes = new byte[buffer.remaining()];
        buffer.get(bytes);
        return bytes;
    }

    private static String typeName(OnnxJavaType type) {
        for (Map.Entry<String, OnnxJavaType> entry : TYPES.entrySet()) if (entry.getValue() == type) return entry.getKey();
        throw new IllegalArgumentException("Unsupported number type " + type);
    }

    /** Frees everything. Waits for a model that is still running. */
    @Override
    public synchronized void close() {
        for (Tensor tensor : tensors.values()) tensor.value.close();
        tensors.clear();
        for (Session session : sessions.values()) {
            try {
                session.session.close();
            } catch (OrtException error) {
                // Nothing left to free
            }
        }
        sessions.clear();
    }
}
