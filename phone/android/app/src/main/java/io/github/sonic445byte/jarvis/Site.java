package io.github.sonic445byte.jarvis;

import android.annotation.SuppressLint;
import android.graphics.Bitmap;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Handler;
import android.os.Looper;
import android.view.MotionEvent;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ServiceWorkerController;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import java.util.Locale;
import java.util.function.BiConsumer;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

/**
 * JARVIS's own browser: a second web view that lies over an empty frame of the app's page. A website in it has no way to
 * JARVIS: no bridge, no files, no downloads, no other apps, no pop-ups. JARVIS only opens addresses and reads (look.js).
 * The person's touches reach the website only while the person has control. Everything it kept goes when it is closed.
 * All of it runs on the main thread.
 */
final class Site {
    private static final long LONGEST = 25_000, SETTLE = 700;
    private final MainActivity app;
    private final FrameLayout room;
    private final String look;
    private final Handler clock = new Handler(Looper.getMainLooper());
    private WebView view;
    private boolean hands, begun;
    private BiConsumer<Boolean, Object> waiting;
    private final Runnable late = () -> tell(true, null);

    Site(MainActivity app, FrameLayout room, String look) { this.app = app; this.room = room; this.look = look; }

    /** Only real websites, and only safely: nothing in the person's own network, no bare numbers. */
    static boolean may(Uri u) {
        String h = u.getHost();
        if (!"https".equalsIgnoreCase(u.getScheme()) || h == null || u.getUserInfo() != null) return false;
        h = h.toLowerCase(Locale.ROOT);
        if (h.endsWith(".")) h = h.substring(0, h.length() - 1);
        return h.contains(".") && !h.contains(":") && !h.matches("[0-9a-fx.]*\\.?[0-9]+") && !h.matches("(.*\\.)?fritz\\.box") && !h.matches(".*\\.(local|localhost|internal|intranet|lan|home|corp|private|arpa|test|onion)");
    }

    private void tell(boolean ok, Object what) {
        BiConsumer<Boolean, Object> w = waiting;
        waiting = null;
        clock.removeCallbacks(late);
        clock.removeCallbacks(settled);
        if (w != null) w.accept(ok, what);
    }
    private final Runnable settled = () -> tell(true, null);

    private void event(JSONObject o) { MainActivity.tell("site", o.toString()); }
    private void where(WebView v) { try { event(new JSONObject().put("url", String.valueOf(v.getUrl())).put("title", v.getTitle() == null ? "" : v.getTitle())); } catch (JSONException e) { /* then without */ } }

    @SuppressLint({"SetJavaScriptEnabled", "ClickableViewAccessibility"})
    private void make() {
        view = new WebView(app);
        WebSettings s = view.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        view.setFocusable(false);
        view.setFocusableInTouchMode(false);
        view.setOnTouchListener((v, e) -> {
            if (hands) return false;
            if (e.getActionMasked() == MotionEvent.ACTION_DOWN) MainActivity.tell("site", "{\"touch\":true}");
            return true;
        });
        view.setWebChromeClient(new WebChromeClient() {  // what a page asks for (camera, place, files) is refused by itself
            @Override public boolean onJsAlert(WebView v, String u, String m, JsResult r) { r.cancel(); return true; }
            @Override public boolean onJsConfirm(WebView v, String u, String m, JsResult r) { r.cancel(); return true; }
            @Override public boolean onJsPrompt(WebView v, String u, String m, String d, JsPromptResult r) { r.cancel(); return true; }
            @Override public boolean onJsBeforeUnload(WebView v, String u, String m, JsResult r) { r.confirm(); return true; }
            @Override public void onReceivedTitle(WebView v, String title) { where(v); }
        });
        view.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (!r.isForMainFrame()) return false;
                Uri u = r.getUrl();
                if ("http".equalsIgnoreCase(u.getScheme())) { u = u.buildUpon().scheme("https").build(); if (may(u)) v.loadUrl(u.toString()); return true; }
                return !may(u);
            }
            /** Pictures, frames, scripts and sent forms: not to the person's own network either. */
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                String s = String.valueOf(r.getUrl().getScheme()).toLowerCase(Locale.ROOT);
                return !s.startsWith("http") || may(r.getUrl()) ? null : new WebResourceResponse("text/plain", "utf-8", 403, "Forbidden", java.util.Collections.emptyMap(), new java.io.ByteArrayInputStream(new byte[0]));
            }
            @Override public void onPageStarted(WebView v, String url, Bitmap i) { begun = true; clock.removeCallbacks(settled); where(v); }
            @Override public void onPageFinished(WebView v, String url) { where(v); clock.removeCallbacks(settled); if (begun) clock.postDelayed(settled, SETTLE); }  // not the page before; and another one may follow at once
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) { if (r.isForMainFrame()) tell(false, "offline"); }
            @Override public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) { h.cancel(); }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { if (v == view) { drop(); tell(false, "gone"); } return true; }
        });
        ServiceWorkerController.getInstance().getServiceWorkerWebSettings().setBlockNetworkLoads(true);  // nothing of a website goes on working behind its page
        view.clearCache(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(view, false);
        room.addView(view, new FrameLayout.LayoutParams(-1, Math.max(800, room.getHeight() * 6 / 10)));
        away();
    }

    /** Behind the page: nobody sees or touches it there, but it goes on loading and drawing as any open page does. */
    private void away() {
        view.setZ(-1);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
    }

    void open(String url, BiConsumer<Boolean, Object> then) {
        tell(false, "another");
        if (!may(Uri.parse(url))) { then.accept(false, "address"); return; }
        waiting = then;
        begun = false;
        clock.postDelayed(late, LONGEST);
        if (view != null) { view.loadUrl(url); return; }
        make();
        WebView mine = view;
        clean(() -> { if (view == mine && waiting == then) mine.loadUrl(url); });  // Android may have ended the app with the browser still open
    }

    /** What stands there now, as look.js reads it. */
    void look(BiConsumer<Boolean, Object> then) {
        if (view == null) { then.accept(false, "closed"); return; }
        view.evaluateJavascript(look, s -> {
            try {
                Object o = new JSONTokener(String.valueOf(s)).nextValue();
                then.accept(true, new JSONObject((String) o));
            } catch (JSONException | ClassCastException e) { then.accept(false, "unreadable"); }
        });
    }

    void hands(boolean on) {
        hands = on;
        if (view == null) return;
        view.setFocusable(on);
        view.setFocusableInTouchMode(on);
        if (on) view.requestFocus(); else { view.clearFocus(); app.web.requestFocus(); }
    }

    /** x, y, w, h of the frame in the page's own measure, `of` the page's width in it; nothing: out of sight. */
    void place(JSONObject a) {
        if (view == null) return;
        double of = a.optDouble("of", 0);
        if (!(of > 0) || !a.has("w")) { away(); return; }
        double f = app.web.getWidth() / of;
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams((int) Math.round(a.optDouble("w") * f), (int) Math.round(a.optDouble("h") * f));
        p.leftMargin = (int) Math.round(a.optDouble("x") * f);
        p.topMargin = (int) Math.round(a.optDouble("y") * f);
        view.setLayoutParams(p);
        view.setZ(0);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
    }

    private void drop() { WebView v = view; view = null; hands = false; if (v != null) { room.removeView(v); v.destroy(); } }

    /** Away with it, and with everything websites left behind. */
    void close() {
        tell(false, "closed");
        if (view != null) { view.stopLoading(); view.clearCache(true); view.clearFormData(); }
        drop();
        clean(null);
    }

    private static void clean(Runnable then) {
        WebStorage.getInstance().deleteAllData();
        CookieManager.getInstance().removeAllCookies(gone -> { CookieManager.getInstance().flush(); if (then != null) then.run(); });
    }
}
