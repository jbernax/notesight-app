package com.notesight.reader.core;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.Executors;

/**
 * Stands in for the Android app on a computer: the same pages and the same Java code, reached over
 * a local address. /reader.html, which the app opens out of sight for each score that waits, has to
 * be opened by hand. The arguments are the folders of the reader and of the app's pages.
 */
final class DevServer {
    public static void main(String[] args) throws IOException {
        LocalSite.Files files = path -> {
            for (String folder : args) {
                Path root = Path.of(folder).toRealPath();
                Path file = root.resolve(path).normalize();
                if (file.startsWith(root) && Files.isRegularFile(file)) return new FileInputStream(file.toFile());
            }
            throw new FileNotFoundException(path);
        };
        ModelHost models = new ModelHost(path -> map(Path.of(args[0], "engine", path)));
        // Kept between runs if there is a place for it, to test what happens when the app was closed
        String home = System.getenv("NOTESIGHT_HOME");
        File data = home == null ? Files.createTempDirectory("notesight").toFile() : new File(home);
        Texts texts = new Texts();
        Library library = new Library(new File(data, "library"), texts);
        Outgoing outgoing = new Outgoing(new File(data, "outgoing"));
        Map<String, LocalSite.Call> forPage = library.callsForPage(() -> {});
        forPage.putAll(outgoing.calls(new Outgoing.Actions() {
            @Override
            public void save(File file) {
                System.out.println("save " + file);
            }

            @Override
            public void share(File file, String type) {
                System.out.println("share " + type + " " + file);
            }

            @Override
            public void print(File file) {
                System.out.println("print " + file);
            }
        }));
        forPage.put("texts", texts.call());
        forPage.put("keep-screen-on", (options, bytes) -> Reply.done());
        forPage.put("bars", (options, bytes) -> Reply.done());
        forPage.put("full-screen", (options, bytes) -> Reply.done());
        LocalSite page = new LocalSite(files, forPage);
        LocalSite[] reader = new LocalSite[1];

        HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        server.setExecutor(Executors.newCachedThreadPool());
        server.createContext("/", exchange -> {
            String path = exchange.getRequestURI().getPath().substring(1);
            // In the app each page has its own LocalSite; here the page that asks tells them apart
            String from = String.valueOf(exchange.getRequestHeaders().getFirst("Referer"));
            if (path.equals("reader.html")) {
                models.close();
                Reading next = library.next();
                Map<String, LocalSite.Call> calls = new HashMap<>(models.calls());
                if (next != null) calls.putAll(library.callsForReader(next));
                reader[0] = new LocalSite(files, calls);
            }
            boolean fromReader = from.contains("reader.html") || from.contains("python.worker");
            send(exchange, (fromReader && reader[0] != null ? reader[0] : page).answer(path, headers(exchange)));
        });
        server.start();
        System.out.println("http://localhost:" + server.getAddress().getPort() + "/");
    }

    private static ByteBuffer map(Path file) throws IOException {
        try (FileChannel channel = FileChannel.open(file)) {
            return channel.map(FileChannel.MapMode.READ_ONLY, 0, channel.size());
        }
    }

    private static Map<String, String> headers(HttpExchange exchange) {
        Map<String, String> headers = new HashMap<>();
        exchange.getRequestHeaders().forEach((name, values) -> headers.put(name, values.get(0)));
        return headers;
    }

    private static void send(HttpExchange exchange, Reply reply) throws IOException {
        LocalSite.HEADERS.forEach((name, value) -> {
            if (!name.equals("Referrer-Policy")) exchange.getResponseHeaders().set(name, value);
        });
        exchange.getResponseHeaders().set("Content-Type", reply.type);
        exchange.sendResponseHeaders(reply.status, 0);
        try (OutputStream out = exchange.getResponseBody()) {
            reply.body.transferTo(out);
        }
    }
}
