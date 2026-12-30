package io.github.sonic445byte.jarvis;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * New versions of JARVIS, from this project's own page on GitHub and from nowhere else. A file is taken
 * when it is the one that the page describes (SHA-256), is this app, is newer and carries the same
 * signature; the last two Android checks again by itself. Nothing about the person or the phone is sent.
 */
final class Update {
    /** Why there is no update, in a short word that the page has words for. */
    static final class Not extends Exception { Not(String why) { super(why); } }

    static final class Found { long build, size; String version, url, sha; }

    private static final int JOB = 7, NOTE = 7;
    private static final long LARGEST = 80L << 20;
    private static final Pattern NAME = Pattern.compile("phone-([0-9]{1,3}(?:\\.[0-9]{1,3}){1,2})-([0-9]{1,9})");
    private static final AtomicBoolean busy = new AtomicBoolean();

    /** Only GitHub. `updates_try` is empty in every app that people get; the test on the emulated phone has its own server. */
    private static boolean mayGo(Context c, URL u) {
        String test = c.getString(R.string.updates_try);
        if (!test.isEmpty() && u.toString().startsWith(test)) return true;
        String h = u.getHost();
        return "https".equals(u.getProtocol()) && (h.equals("api.github.com") || h.equals("github.com") || h.endsWith(".githubusercontent.com"));
    }

    private static HttpURLConnection open(Context c, String from) throws IOException, Not {
        URL u = new URL(from);
        for (int k = 0; k < 6; k++) {
            if (!mayGo(c, u)) throw new Not("updStrange");
            HttpURLConnection h = (HttpURLConnection) u.openConnection();
            h.setInstanceFollowRedirects(false);  // each next address is looked at first
            h.setConnectTimeout(15000); h.setReadTimeout(30000);
            h.setRequestProperty("User-Agent", "JARVIS-phone");
            int s = h.getResponseCode();
            if (s == 200) return h;
            String next = h.getHeaderField("Location");
            h.disconnect();
            if (s < 300 || s > 399 || next == null) throw new IOException("status " + s);
            u = new URL(u, next);
        }
        throw new IOException("too many addresses");
    }

    static long build(PackageInfo p) { return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode; }

    static long mine(Context c) throws PackageManager.NameNotFoundException { return build(c.getPackageManager().getPackageInfo(c.getPackageName(), 0)); }

    /** The newest version on the page that is newer than this one, or null. */
    static Found look(Context c) throws IOException, JSONException, Not, PackageManager.NameNotFoundException {
        HttpURLConnection h = open(c, c.getString(R.string.updates));
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        try (InputStream in = h.getInputStream()) { byte[] b = new byte[8192]; for (int n; (n = in.read(b)) > 0; ) { all.write(b, 0, n); if (all.size() > 4 << 20) throw new IOException("too long"); } }
        finally { h.disconnect(); }
        JSONArray list = new JSONArray(all.toString("UTF-8"));
        Found best = null;
        long newest = mine(c);
        for (int i = 0; i < list.length(); i++) {
            JSONObject r = list.getJSONObject(i);
            Matcher m = NAME.matcher(r.optString("tag_name"));
            if (r.optBoolean("draft") || !m.matches() || Long.parseLong(m.group(2)) <= newest) continue;
            JSONArray files = r.optJSONArray("assets");
            for (int k = 0; files != null && k < files.length(); k++) {
                JSONObject f = files.getJSONObject(k);
                String sha = f.optString("digest"), url = f.optString("browser_download_url");
                if (!"JARVIS-phone.apk".equals(f.optString("name")) || !sha.matches("sha256:[0-9a-f]{64}") || !url.startsWith(c.getString(R.string.updates_files))) continue;
                Found x = new Found();
                x.build = newest = Long.parseLong(m.group(2)); x.version = m.group(1); x.url = url; x.sha = sha.substring(7); x.size = f.optLong("size");
                best = x;
            }
        }
        return best;
    }

    private static File fetch(Context c, Found x) throws IOException, Not, NoSuchAlgorithmException {
        File f = new File(c.getCacheDir(), "new-version.apk");
        MessageDigest d = MessageDigest.getInstance("SHA-256");
        HttpURLConnection h = open(c, x.url);
        long got = 0; int said = 0;
        try (InputStream in = h.getInputStream(); OutputStream out = new FileOutputStream(f)) {
            byte[] b = new byte[32768];
            for (int n; (n = in.read(b)) > 0; ) {
                got += n;
                if (got > LARGEST) throw new Not("updStrange");
                d.update(b, 0, n); out.write(b, 0, n);
                int part = x.size > 0 ? (int) Math.min(100, 100 * got / x.size) : 0;
                if (part >= said + 5) { said = part; MainActivity.tell("update", "{\"part\":" + part + "}"); }
            }
        } finally { h.disconnect(); }
        StringBuilder s = new StringBuilder();
        for (byte v : d.digest()) s.append(String.format("%02x", v));
        if (!s.toString().equals(x.sha)) { f.delete(); throw new Not("updStrange"); }
        return f;
    }

    @SuppressWarnings("deprecation")
    private static Set<Signature> signers(PackageInfo p) {
        Signature[] s = Build.VERSION.SDK_INT >= 28 ? (p.signingInfo == null ? null : p.signingInfo.getApkContentsSigners()) : p.signatures;
        return s == null ? null : new HashSet<>(Arrays.asList(s));
    }

    @SuppressWarnings("deprecation")
    private static void check(Context c, File f, Found x) throws Not, PackageManager.NameNotFoundException {
        int how = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageManager m = c.getPackageManager();
        PackageInfo p = m.getPackageArchiveInfo(f.getPath(), how);
        if (p == null || !c.getPackageName().equals(p.packageName) || build(p) != x.build) throw new Not("updStrange");
        Set<Signature> its = signers(p), own = signers(m.getPackageInfo(c.getPackageName(), how));
        if (its != null && own != null && !its.equals(own)) throw new Not("updOtherKey");
    }

    /** Android puts it in place. It asks the person when it wants to, and ends this app when it is done. */
    private static void install(Context c, File f) throws IOException {
        PackageInstaller p = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams s = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        s.setAppPackageName(c.getPackageName()); s.setSize(f.length());
        if (Build.VERSION.SDK_INT >= 31) s.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = p.createSession(s);
        try (PackageInstaller.Session x = p.openSession(id)) {
            try (InputStream in = new FileInputStream(f); OutputStream out = x.openWrite("JARVIS", 0, f.length())) { byte[] b = new byte[65536]; for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n); x.fsync(out); }
            x.commit(PendingIntent.getBroadcast(c, id, new Intent(c, Told.class), PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0)).getIntentSender());
        } finally { f.delete(); }
    }

    static boolean allowed(Context c) { return c.getPackageManager().canRequestPackageInstalls(); }

    /** The whole way for the newest version. True when there was one. */
    static boolean go(Context c, boolean quiet) throws Exception {
        if (!busy.compareAndSet(false, true)) return true;
        try {
            Found x = look(c);
            if (x == null) return false;
            if (!allowed(c)) throw new Not("updAllow");
            File f = fetch(c, x);
            check(c, f, x);
            if (quiet && MainActivity.inFront) { f.delete(); note(c, x.version, null); return true; }  // the person came meanwhile
            Keep.page(c).edit().putBoolean("updating", MainActivity.inFront).commit();  // this app ends in the next moment
            install(c, f);
            return true;
        } finally { busy.set(false); }
    }

    // ---------------------------------------------------------------- by itself
    static boolean byItself(Context c) { return Keep.page(c).getBoolean("byItself", true); }

    /** Twice a day, on Wi-Fi and with enough battery. */
    static void plan(Context c) {
        JobScheduler s = c.getSystemService(JobScheduler.class);
        if (!byItself(c)) { s.cancel(JOB); return; }
        if (s.getPendingJob(JOB) == null) s.schedule(new JobInfo.Builder(JOB, new ComponentName(c, Watch.class)).setPeriodic(12 * 3600_000L).setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED).setRequiresBatteryNotLow(true).setPersisted(true).build());
    }

    public static final class Watch extends JobService {
        @Override public boolean onStartJob(JobParameters p) {
            new Thread(() -> {
                try {
                    Found x = byItself(this) ? look(this) : null;
                    if (x == null) Keep.page(this).edit().remove("found").commit(); else {
                        Keep.page(this).edit().putString("found", new JSONObject().put("build", x.build).put("version", x.version).toString()).commit();  // the page shows it, however long ago it looked itself
                        // not under the person's hands, and before Android 12 it always wants a tap
                        boolean ask = MainActivity.inFront || !allowed(this) || Build.VERSION.SDK_INT < 31;
                        android.util.Log.i("JARVIS", "update: number " + x.build + (ask ? ", asks first" : ", by itself"));
                        if (ask) note(this, x.version, null); else go(this, true);
                    }
                } catch (Not e) { android.util.Log.w("JARVIS", "update: " + e.getMessage()); }
                catch (Exception e) { android.util.Log.w("JARVIS", "update: " + e.getClass().getSimpleName()); }
                jobFinished(p, false);
            }).start();
            return true;
        }

        @Override public boolean onStopJob(JobParameters p) { return true; }
    }

    private static void note(Context c, String version, Intent ask) {
        Notification.Builder n = Reminders.paper(c, "updates", Keep.said(c, "New versions"), NotificationManager.IMPORTANCE_LOW).setContentTitle(Keep.said(c, version == null ? "A new version is ready. Tap to install it." : "JARVIS " + version + " is ready. Tap to install it.")).setAutoCancel(true);
        if (ask != null) n.setContentIntent(PendingIntent.getActivity(c, NOTE, ask, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        c.getSystemService(NotificationManager.class).notify("update", NOTE, n.build());
    }

    /** The new version runs for the first time. Android closed JARVIS for it; whoever had it open gets a way back. */
    static void done(Context c) {
        c.getSystemService(NotificationManager.class).cancel("update", NOTE);
        if (!Keep.page(c).getBoolean("updating", false)) return;
        Keep.page(c).edit().remove("updating").apply();
        c.getSystemService(NotificationManager.class).notify("update", NOTE, Reminders.paper(c, "updates", Keep.said(c, "New versions"), NotificationManager.IMPORTANCE_LOW).setContentTitle(Keep.said(c, "JARVIS is up to date. Tap to open it.")).setAutoCancel(true).build());
    }

    /** What Android says about the installing. */
    public static final class Told extends BroadcastReceiver {
        @SuppressWarnings("deprecation")
        @Override public void onReceive(Context c, Intent i) {
            int s = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            android.util.Log.i("JARVIS", "update: Android says " + s);
            if (s == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent ask = i.getParcelableExtra(Intent.EXTRA_INTENT);
                if (ask == null) return;
                ask.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                if (MainActivity.inFront) c.startActivity(ask); else note(c, null, ask);
            } else if (s == PackageInstaller.STATUS_SUCCESS) c.getSystemService(NotificationManager.class).cancel("update", NOTE);
            else MainActivity.tell("update", "{\"failed\":\"" + (s == PackageInstaller.STATUS_FAILURE_CONFLICT || s == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE ? "updOtherKey" : s == PackageInstaller.STATUS_FAILURE_ABORTED ? "updLater" : "updFail") + "\"}");
        }
    }
}
