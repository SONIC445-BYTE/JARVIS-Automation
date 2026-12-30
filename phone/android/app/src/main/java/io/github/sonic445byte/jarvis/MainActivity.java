package io.github.sonic445byte.jarvis;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.lang.ref.WeakReference;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import org.json.JSONObject;

/** One window with the page from phone/web. The page can load nothing but its own files. */
public final class MainActivity extends Activity {
    static final String TALK = "io.github.sonic445byte.jarvis.TALK";
    private static final String HOME = "https://jarvis.local/";
    private static WeakReference<MainActivity> now = new WeakReference<>(null);
    /** Is the person looking at JARVIS right now? */
    static volatile boolean inFront;
    WebView web;
    private Phone phone;
    private boolean ready, talkAtOnce;
    Site site;

    /** An event for the page, from any thread. `json` is written by this app or checked to be JSON. */
    static void tell(String name, String json) {
        MainActivity a = now.get();
        if (a != null) a.run("JarvisNative.event(" + JSONObject.quote(name) + "," + safe(json) + ")");
    }

    /** JSON as JavaScript. What comes from the PC is parsed first, so it can only ever be data. */
    static String safe(String json) {
        try {
            Object o = new org.json.JSONTokener(json).nextValue();
            String s = o instanceof String ? JSONObject.quote((String) o) : String.valueOf(o);
            return s.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
        } catch (org.json.JSONException e) { return "null"; }
    }

    void run(String js) { runOnUiThread(() -> { if (web != null) web.evaluateJavascript(js, null); }); }

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})  // only our own files are ever loaded, see serve()
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        now = new WeakReference<>(this);
        phone = new Phone(this);
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.night));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.getSettings().setTextZoom(Math.min(130, Math.round(100 * getResources().getConfiguration().fontScale)));
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setLongClickable(true);
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) { return serve(r.getUrl().toString()); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return true; }
            @Override public boolean onRenderProcessGone(WebView v, android.webkit.RenderProcessGoneDetail d) { recreate(); return true; }
        });
        web.addJavascriptInterface(phone, "Android");
        FrameLayout room = new FrameLayout(this);
        room.setBackgroundColor(getColor(R.color.night));
        room.addView(web, new FrameLayout.LayoutParams(-1, -1));
        room.setOnApplyWindowInsetsListener((v, i) -> {
            if (Build.VERSION.SDK_INT >= 30) { Insets x = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime()); v.setPadding(x.left, x.top, x.right, x.bottom); return WindowInsets.CONSUMED; }
            v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom());
            return i.consumeSystemWindowInsets();
        });
        site = new Site(this, room, text("look.js"));
        setContentView(room);
        talkAtOnce = b == null && wantsTalk(getIntent());
        web.loadUrl(HOME + "index.html");
    }

    private String text(String name) {
        try (java.io.InputStream in = getAssets().open(name); java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream()) {
            byte[] b = new byte[8192];
            for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
            return out.toString("UTF-8");
        } catch (IOException e) { return "null"; }
    }

    private WebResourceResponse serve(String url) {
        String path = url.startsWith(HOME) ? url.substring(HOME.length()) : "..";
        Map<String, String> head = new HashMap<>();
        head.put("Cache-Control", "no-store");
        if (path.matches("(fonts/)?[a-z0-9-]+\\.(html|css|js|woff2)")) try {
            String kind = path.endsWith(".html") ? "text/html" : path.endsWith(".css") ? "text/css" : path.endsWith(".js") ? "text/javascript" : "font/woff2";
            head.put("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src data:");
            return new WebResourceResponse(kind, "utf-8", 200, "OK", head, getAssets().open(path));
        } catch (IOException e) { /* no such file */ }
        return new WebResourceResponse("text/plain", "utf-8", 403, "Forbidden", Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
    }

    private static boolean wantsTalk(Intent i) { String a = i == null ? null : i.getAction(); return TALK.equals(a) || Intent.ACTION_ASSIST.equals(a) || Intent.ACTION_VOICE_COMMAND.equals(a); }

    void pageIsReady() { runOnUiThread(() -> { ready = true; if (talkAtOnce) { talkAtOnce = false; tell("talk", "null"); } }); }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); if (wantsTalk(i)) { if (ready) tell("talk", "null"); else talkAtOnce = true; } }

    @Override protected void onResume() { super.onResume(); inFront = true; PcService.watched(true); Writing.seen(this); if (ready) tell("look", "null"); }

    @Override protected void onPause() { inFront = false; PcService.watched(false); phone.hush(); if (phone.writing()) Writing.hold(this); super.onPause(); }

    /** Does an answer still come in? */
    static boolean writing() { MainActivity a = now.get(); return a != null && a.phone.writing(); }

    @Override protected void onDestroy() { site.close(); phone.close(); if (now.get() == this) now.clear(); WebView w = web; web = null; if (w != null) w.destroy(); super.onDestroy(); }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() { if (ready) tell("back", "null"); else super.onBackPressed(); }

    void secret(boolean on) { runOnUiThread(() -> { if (on) getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE); else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE); }); }

    // ---------------------------------------------------------------- permissions and the screen lock
    private final Map<Integer, java.util.function.Consumer<Boolean>> waiting = new HashMap<>();
    private int number = 10;

    void allowed(String permission, java.util.function.Consumer<Boolean> then) {
        runOnUiThread(() -> {
            if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) { then.accept(true); return; }
            waiting.put(++number, then);
            requestPermissions(new String[]{permission}, number);
        });
    }

    @Override public void onRequestPermissionsResult(int n, String[] p, int[] got) {
        java.util.function.Consumer<Boolean> then = waiting.remove(n);
        if (then != null) then.accept(got.length > 0 && got[0] == PackageManager.PERMISSION_GRANTED);
    }

    @SuppressWarnings("deprecation")  // the replacement is a library
    void unlock(java.util.function.Consumer<Boolean> then) {
        runOnUiThread(() -> {
            Intent i = getSystemService(KeyguardManager.class).createConfirmDeviceCredentialIntent("JARVIS", null);
            if (i == null) { then.accept(null); return; }  // the phone has no screen lock at all
            waiting.put(++number, then);
            startActivityForResult(i, number);
        });
    }

    private final Map<Integer, java.util.function.BiConsumer<Boolean, Intent>> opened = new HashMap<>();

    /** Another app that gives something back: the file chooser, the camera. */
    @SuppressWarnings("deprecation")
    void open(Intent i, java.util.function.BiConsumer<Boolean, Intent> then, Runnable none) {
        runOnUiThread(() -> {
            opened.put(++number, then);
            try { startActivityForResult(i, number); } catch (android.content.ActivityNotFoundException e) { opened.remove(number); none.run(); }
        });
    }

    /** Dark or light bars above and below the page. */
    @SuppressWarnings("deprecation")
    void look(boolean light) {
        runOnUiThread(() -> {
            int c = getColor(light ? R.color.day : R.color.night);
            ((View) web.getParent()).setBackgroundColor(c);
            web.setBackgroundColor(c);
            getWindow().setStatusBarColor(c); getWindow().setNavigationBarColor(c);
            int f = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            View d = getWindow().getDecorView();
            d.setSystemUiVisibility(light ? d.getSystemUiVisibility() | f : d.getSystemUiVisibility() & ~f);
        });
    }

    @Override protected void onActivityResult(int n, int result, Intent data) {
        java.util.function.BiConsumer<Boolean, Intent> back = opened.remove(n);
        if (back != null) { back.accept(result == RESULT_OK, data); return; }
        java.util.function.Consumer<Boolean> then = waiting.remove(n);
        if (then != null) then.accept(result == RESULT_OK);
    }
}
