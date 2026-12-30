package io.github.sonic445byte.jarvis;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.function.Consumer;

/**
 * The way to an online AI: only these two addresses, always encrypted, and the key goes on here and
 * nowhere else. What is sent was written and checked by the page (ask.js, gate.js). Plain Java, so
 * that it can be tried on a PC (phone/test/AskTry.java).
 */
final class Ask {
    static String home(String service) throws IOException {
        switch (service) {
            case "google": return "https://generativelanguage.googleapis.com/v1beta/openai";
            case "groq": return "https://api.groq.com/openai/v1";
            default: throw new IOException("no such service");
        }
    }

    static final class Answer { int status; String text = ""; }

    private volatile HttpURLConnection line;
    private volatile boolean stopped;

    void stop() { stopped = true; HttpURLConnection c = line; if (c != null) c.disconnect(); }

    /** `body` null: a plain GET. Each line of a good answer goes to `heard`; without it the whole answer is returned. */
    Answer run(String url, String key, String body, Consumer<String> heard) {
        Answer a = new Answer();
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            line = c;
            if (stopped) return a;
            c.setInstanceFollowRedirects(false);  // the key goes to nobody else
            c.setConnectTimeout(15000); c.setReadTimeout(90000);
            c.setRequestProperty("Authorization", "Bearer " + key);
            c.setRequestProperty("Accept", heard == null ? "application/json" : "text/event-stream");
            if (body != null) {
                byte[] b = body.getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true); c.setRequestMethod("POST");
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                c.setFixedLengthStreamingMode(b.length);
                try (OutputStream o = c.getOutputStream()) { o.write(b); }
            }
            int status = c.getResponseCode();
            InputStream in = status < 400 ? c.getInputStream() : c.getErrorStream();
            if (in != null) try (BufferedReader r = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                if (status == 200 && heard != null) for (String l; (l = r.readLine()) != null && !stopped; ) { if (!l.isEmpty()) heard.accept(l); }
                else { StringBuilder s = new StringBuilder(); char[] part = new char[4096]; for (int n; (n = r.read(part)) > 0 && s.length() < 600000; ) s.append(part, 0, n); a.text = s.toString(); }
            }
            a.status = status;  // 0 when the line broke on the way
        } catch (IOException | RuntimeException e) { a.text = stopped ? "stopped" : e.getClass().getSimpleName(); }
        finally { HttpURLConnection c = line; if (c != null) c.disconnect(); }
        return a;
    }
}
