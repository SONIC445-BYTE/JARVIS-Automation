package io.github.sonic445byte.jarvis;

import android.content.Context;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

/** One file for each chat, in the app's own folder. */
final class Chats {
    private static File file(Context c, String id) throws IOException {
        if (!id.matches("[a-z0-9]{6,24}")) throw new IOException("no such chat");
        File d = new File(c.getFilesDir(), "chats");
        if (!d.isDirectory() && !d.mkdirs()) throw new IOException("no room");
        return new File(d, id + ".json");
    }

    static synchronized void save(Context c, String id, String json) throws IOException {
        File f = file(c, id), n = new File(f.getPath() + ".new");
        Files.write(n.toPath(), json.getBytes(StandardCharsets.UTF_8));
        Files.move(n.toPath(), f.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    }

    static synchronized String load(Context c, String id) throws IOException {
        File f = file(c, id);
        return f.isFile() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : null;
    }

    static synchronized void drop(Context c, String id) throws IOException { Files.deleteIfExists(file(c, id).toPath()); }

    static synchronized void forget(Context c) {
        File[] all = new File(c.getFilesDir(), "chats").listFiles();
        if (all != null) for (File f : all) if (!f.delete()) android.util.Log.w("JARVIS", "a chat could not be deleted");
    }

    private Chats() { }
}
