package io.github.sonic445byte.jarvis;

import android.Manifest;
import android.app.AlarmManager;
import android.app.NotificationManager;
import android.appwidget.AppWidgetManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.ContentValues;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.media.AudioManager;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.AlarmClock;
import android.provider.ContactsContract;
import android.provider.MediaStore;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.telephony.PhoneNumberUtils;
import android.telephony.TelephonyManager;
import android.view.HapticFeedbackConstants;
import android.webkit.JavascriptInterface;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * The jobs the page may ask for (phone/web/native.js). It never calls or sends by itself:
 * calls and messages open ready to go, and the person presses.
 */
final class Phone {
    private interface Job { Object run(JSONObject a) throws Exception; }

    /** A short reason the page has words for. */
    private static final class No extends Exception { No(String why) { super(why); } }

    private final MainActivity app;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService work = Executors.newCachedThreadPool();
    private SpeechRecognizer ear;
    private TextToSpeech voice;
    private boolean voiceReady;
    private int speaking;
    private final Map<String, Ask> asking = new ConcurrentHashMap<>();

    /** The camera puts its photo here for a moment; one that was left behind (Android ended the app meanwhile) goes at the next start. */
    private static final String PHOTO = "jarvis-question.jpg";

    Phone(MainActivity app) {
        this.app = app;
        Update.plan(app);
        if (Build.VERSION.SDK_INT >= 29) work.execute(() -> {
            try { app.getContentResolver().delete(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, MediaStore.Images.Media.DISPLAY_NAME + " LIKE ? AND " + MediaStore.Images.Media.OWNER_PACKAGE_NAME + " = ?", new String[] {"jarvis-question%", app.getPackageName()}); }
            catch (RuntimeException e) { /* then it stays until the next start */ }
        });
    }

    void close() { if (ear != null) ear.destroy(); if (voice != null) voice.shutdown(); work.shutdown(); }

    private void done(int id, boolean ok, Object what) {
        String s = what == null ? "null" : what instanceof String ? JSONObject.quote((String) what) : String.valueOf(what);
        app.run("JarvisNative.done(" + id + "," + ok + "," + s.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029") + ")");
    }

    @JavascriptInterface public void call(int id, String name, String json) {
        try {
            JSONObject a = new JSONObject(json);
            switch (name) {  // these answer later
                case "listen": app.allowed(Manifest.permission.RECORD_AUDIO, ok -> { if (ok) listen(id, a.optString("lang", "en-IN"), 0); else done(id, false, "no_permission"); }); return;
                case "speak": main.post(() -> speak(id, a.optString("text"), a.optString("lang", "en-IN"))); return;
                case "contacts": app.allowed(Manifest.permission.READ_CONTACTS, ok -> { if (ok) work.execute(() -> answer(id, a, x -> contacts())); else done(id, false, "no_permission"); }); return;
                case "ask": if (Build.VERSION.SDK_INT < 33) done(id, true, notices()); else app.allowed(Manifest.permission.POST_NOTIFICATIONS, ok -> done(id, true, ok)); return;
                case "site": app.runOnUiThread(() -> site(id, a)); return;
                case "unlock": app.unlock(ok -> { if (ok == null) done(id, false, "no_lock"); else done(id, true, ok); }); return;
                case "pick": pick(id, a.optString("what")); return;
                case "save": case "chatSave": answer(id, a, x -> quick(name, x)); return;  // in order, one after the other
                default: work.execute(() -> answer(id, a, x -> quick(name, x)));
            }
        } catch (JSONException e) { done(id, false, "bad_order"); }
    }

    private void answer(int id, JSONObject a, Job j) {
        try { done(id, true, j.run(a)); } catch (No | Update.Not | PcLink.Refused e) { done(id, false, e.getMessage()); } catch (ActivityNotFoundException e) { done(id, false, "no_app"); } catch (Exception e) { android.util.Log.w("JARVIS", e.getClass().getSimpleName()); done(id, false, "failed"); }
    }

    private void go(Intent i) { app.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }

    private Object quick(String name, JSONObject a) throws Exception {
        switch (name) {
            case "ready": app.pageIsReady(); return null;
            case "load": return Keep.page(app).getString(a.getString("key"), null);
            case "save": Keep.page(app).edit().putString(a.getString("key"), a.getString("value")).apply(); return null;
            case "info": return info();
            case "stopListening": main.post(() -> { if (ear != null) ear.stopListening(); }); return null;
            case "hush": hush(); return null;
            case "exit": app.runOnUiThread(() -> app.moveTaskToBack(true)); return null;
            case "apps": return apps();
            case "launch": {
                Intent i = app.getPackageManager().getLaunchIntentForPackage(a.getString("id"));
                if (i == null) throw new No("no_app");
                go(i); return null;
            }
            case "web": {
                Uri u = Uri.parse(a.getString("url"));
                if (!"https".equals(u.getScheme())) throw new No("failed");
                go(new Intent(Intent.ACTION_VIEW, u)); return null;
            }
            case "dial": go(new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", a.getString("number"), null))); return null;
            case "message": message(a.getString("number"), a.getString("text"), a.getString("via")); return null;
            case "alarm": go(new Intent(AlarmClock.ACTION_SET_ALARM).putExtra(AlarmClock.EXTRA_HOUR, a.getInt("hour")).putExtra(AlarmClock.EXTRA_MINUTES, a.getInt("minute")).putExtra(AlarmClock.EXTRA_MESSAGE, a.optString("text", "")).putExtra(AlarmClock.EXTRA_SKIP_UI, true)); return null;
            case "timer": go(new Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, a.getInt("seconds")).putExtra(AlarmClock.EXTRA_SKIP_UI, true)); return null;
            case "clock": go(new Intent(AlarmClock.ACTION_SHOW_ALARMS)); return null;
            case "remind": Reminders.set(app, a); return null;
            case "forgetReminder": Reminders.forget(app, a.getString("id")); return null;
            case "torch": torch(a.getBoolean("on")); return null;
            case "volume": return volume(a);
            case "battery": {
                Intent b = app.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
                BatteryManager m = app.getSystemService(BatteryManager.class);
                return new JSONObject().put("percent", m.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)).put("charging", b != null && b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0);
            }
            case "camera": go(new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA)); return null;
            case "settings": {
                String what = a.getString("what");
                go(new Intent("wifi".equals(what) ? (Build.VERSION.SDK_INT >= 29 ? Settings.Panel.ACTION_WIFI : Settings.ACTION_WIFI_SETTINGS) : "bluetooth".equals(what) ? Settings.ACTION_BLUETOOTH_SETTINGS : Settings.ACTION_SOUND_SETTINGS)); return null;
            }
            case "assistant": try { go(new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS)); } catch (ActivityNotFoundException e) { go(new Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS)); } return null;
            case "exact": if (Build.VERSION.SDK_INT >= 31) go(new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.fromParts("package", app.getPackageName(), null))); return null;
            case "widget": {
                AppWidgetManager m = app.getSystemService(AppWidgetManager.class);
                if (m == null || !m.isRequestPinAppWidgetSupported()) throw new No("failed");
                m.requestPinAppWidget(new ComponentName(app, TalkButton.class), null, null); return null;
            }
            case "chatSave": Chats.save(app, a.getString("id"), a.getString("value")); return null;
            case "chatLoad": return Chats.load(app, a.getString("id"));
            case "chatDrop": Chats.drop(app, a.getString("id")); return null;
            case "copy": app.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("JARVIS", a.getString("text"))); return null;
            case "share": go(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, a.getString("text")), null)); return null;
            case "look": app.look(a.getBoolean("light")); return null;
            case "aiKey": {
                String key = a.getString("key").trim();
                Ask.home(a.getString("service"));
                if (!key.isEmpty() && !key.matches("[\\x21-\\x7e]{10,300}")) throw new No("bad_key");
                Keys.put(app, a.getString("service"), key); return null;
            }
            case "aiModels": case "aiAsk": return ai(a, "aiAsk".equals(name));
            case "buzz": buzz("done".equals(a.optString("kind"))); return null;
            case "ready4you": if (!MainActivity.inFront) Writing.ready(app, a.optString("title"), a.optBoolean("asks")); return null;
            case "working": working = a.getBoolean("on"); return null;
            case "aiStop": { Ask q = asking.get(a.getString("ask")); if (q != null) q.stop(); return null; }
            case "updateLook": {
                Update.Found x = Update.look(app);
                if (x == null) Keep.page(app).edit().remove("found").apply();
                return x == null ? null : new JSONObject().put("build", x.build).put("version", x.version);
            }
            case "updateGo": { boolean there = Update.go(app, false); if (!there) Keep.page(app).edit().remove("found").apply(); return there; }
            case "updateAllow": go(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.fromParts("package", app.getPackageName(), null))); return null;
            case "updateByItself": Keep.page(app).edit().putBoolean("byItself", a.getBoolean("on")).apply(); Update.plan(app); return null;
            case "erase": app.runOnUiThread(() -> app.site.close()); Keys.forget(app); Chats.forget(app); PcService.close(); Reminders.forgetAll(app); boolean self = Update.byItself(app); Keep.page(app).edit().clear().putBoolean("byItself", self).apply(); Keep.known(app, null); app.getSystemService(NotificationManager.class).cancelAll(); return null;
            case "pcPair": {
                PcService.close();
                PcLink.Known k = PcLink.pair(a.getString("code"), a.optString("address", ""), Build.MODEL);
                Keep.known(app, k);
                return new JSONObject().put("pc", k.pc);
            }
            case "pcOpen": return new JSONObject().put("pc", PcService.open(app));
            case "pcSend": if (a.has("control")) app.secret("start".equals(a.getString("control"))); PcService.send(a.toString()); return null;
            case "pcClose": PcService.close(); return null;
            case "pcForget": try { PcService.send("{\"forget\":true}"); } catch (IOException e) { /* it isn't there now; its side can be forgotten at the PC */ } PcService.close(); Keep.known(app, null); return null;
            default: throw new No("no_such_job");
        }
    }

    /** Is an online answer being written, or a website read for one? */
    boolean writing() { return working || !asking.isEmpty(); }
    private volatile boolean working;

    private void site(int id, JSONObject a) {
        Site s = app.site;
        try {
            switch (a.getString("do")) {
                case "open": s.open(a.getString("url"), (ok, what) -> done(id, ok, what)); return;
                case "look": s.look((ok, what) -> done(id, ok, what)); return;
                case "hands": s.hands(a.getBoolean("on")); break;
                case "place": s.place(a); break;
                case "close": s.close(); break;
                default: throw new JSONException("no such step");
            }
            done(id, true, null);
        } catch (JSONException | RuntimeException e) { done(id, false, "failed"); }
    }

    /** A short tick under the finger; the phone's own setting for touch feedback decides whether it comes. */
    private void buzz(boolean done) {
        app.runOnUiThread(() -> { if (app.web != null) app.web.performHapticFeedback(done && Build.VERSION.SDK_INT >= 30 ? HapticFeedbackConstants.CONFIRM : HapticFeedbackConstants.VIRTUAL_KEY); });
    }

    /** The page reads the lines of the answer itself (ask.js). */
    private JSONObject ai(JSONObject a, boolean stream) throws Exception {
        String service = a.getString("service"), home = Ask.home(service), key = Keys.get(app, service);
        if (key == null) throw new No("no_key");
        if (!stream) { Ask.Answer m = new Ask().run(home + "/models", key, null, null); return new JSONObject().put("status", m.status).put("text", m.text); }
        String mine = a.getString("ask");
        Ask q = new Ask();
        asking.put(mine, q);
        try {
            Ask.Answer r = q.run(home + "/chat/completions", key, a.getString("body"), l -> MainActivity.tell("ai", "{\"ask\":" + JSONObject.quote(mine) + ",\"line\":" + JSONObject.quote(l) + "}"));
            return new JSONObject().put("status", r.status).put("text", r.text.length() > 4000 ? r.text.substring(0, 4000) : r.text);
        } finally { asking.remove(mine); }
    }

    private void pick(int id, String what) {
        boolean pdf = "pdf".equals(what);
        Uri place = null;
        Intent i;
        if ("camera".equals(what)) {
            i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            if (Build.VERSION.SDK_INT >= 29) {
                ContentValues v = new ContentValues();
                v.put(MediaStore.Images.Media.DISPLAY_NAME, PHOTO); v.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                place = app.getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v);
                if (place != null) i.putExtra(MediaStore.EXTRA_OUTPUT, place).addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            }
        } else i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(pdf ? "application/pdf" : "image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, !pdf);
        final Uri mine = place;
        app.open(i, (ok, back) -> work.execute(() -> answer(id, new JSONObject(), x -> {
            try {
                JSONArray all = new JSONArray();
                if (!ok) return all;
                if (mine != null) return Pictures.of(app, mine);
                if (back != null && back.getClipData() != null) { for (int k = 0; k < Math.min(4, back.getClipData().getItemCount()); k++) all.put(Pictures.of(app, back.getClipData().getItemAt(k).getUri()).get(0)); return all; }
                if (back != null && back.getData() != null) return Pictures.of(app, back.getData());
                if (back != null && back.getExtras() != null && back.getExtras().get("data") instanceof Bitmap) return all.put(Pictures.one((Bitmap) back.getExtras().get("data"), 85, 1, 1));
                return all;
            } finally { if (mine != null) app.getContentResolver().delete(mine, null, null); }  // it was only for this question
        })), () -> { if (mine != null) app.getContentResolver().delete(mine, null, null); done(id, false, "no_app"); });
    }

    private boolean notices() { return app.getSystemService(NotificationManager.class).areNotificationsEnabled(); }

    private JSONObject info() throws JSONException, PackageManager.NameNotFoundException {
        String who = Settings.Secure.getString(app.getContentResolver(), "assistant");
        return new JSONObject().put("version", app.getPackageManager().getPackageInfo(app.getPackageName(), 0).versionName).put("sdk", Build.VERSION.SDK_INT).put("build", Update.mine(app)).put("mayUpdate", Update.allowed(app)).put("byItself", Update.byItself(app)).put("found", new org.json.JSONTokener(Keep.page(app).getString("found", "null")).nextValue()).put("demo", false)
                .put("ai", new JSONObject().put("google", Keys.has(app, "google")).put("groq", Keys.has(app, "groq"))).put("exact", Reminders.exact(app)).put("notify", notices()).put("assistant", who != null && who.startsWith(app.getPackageName() + "/"));
    }

    private JSONArray apps() throws JSONException {
        PackageManager p = app.getPackageManager();
        JSONArray all = new JSONArray();
        for (ResolveInfo r : p.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) if (!r.activityInfo.packageName.equals(app.getPackageName())) all.put(new JSONObject().put("label", r.loadLabel(p).toString()).put("id", r.activityInfo.packageName));
        return all;
    }

    private JSONArray contacts() throws JSONException {
        JSONArray all = new JSONArray();
        try (Cursor c = app.getContentResolver().query(ContactsContract.CommonDataKinds.Phone.CONTENT_URI, new String[]{ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER}, null, null, null)) {
            while (c != null && c.moveToNext() && all.length() < 8000) if (c.getString(0) != null && c.getString(1) != null) all.put(new JSONObject().put("name", c.getString(0)).put("number", c.getString(1)));
        }
        return all;
    }

    private void message(String number, String text, String via) throws No {
        if (!"whatsapp".equals(via)) { go(new Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", number, null)).putExtra("sms_body", text)); return; }
        String land = app.getSystemService(TelephonyManager.class).getSimCountryIso();
        String full = PhoneNumberUtils.formatNumberToE164(number, land == null || land.isEmpty() ? "IN" : land.toUpperCase(Locale.ROOT));
        if (full == null) throw new No("failed");
        go(new Intent(Intent.ACTION_VIEW, new Uri.Builder().scheme("https").authority("wa.me").appendPath(full.replace("+", "")).appendQueryParameter("text", text).build()));
    }

    private void torch(boolean on) throws No, CameraAccessException {
        CameraManager m = app.getSystemService(CameraManager.class);
        for (String c : m.getCameraIdList()) if (Boolean.TRUE.equals(m.getCameraCharacteristics(c).get(CameraCharacteristics.FLASH_INFO_AVAILABLE))) { m.setTorchMode(c, on); return; }
        throw new No("no_torch");
    }

    private int volume(JSONObject a) {
        AudioManager m = app.getSystemService(AudioManager.class);
        int most = m.getStreamMaxVolume(AudioManager.STREAM_MUSIC), is = m.getStreamVolume(AudioManager.STREAM_MUSIC), want = is;
        if (a.has("to")) want = Math.round(most * a.optInt("to") / 100f); else if (a.has("by")) want = is + a.optInt("by") * Math.max(1, Math.round(most * .15f));
        want = Math.max(0, Math.min(most, want));
        if (want != is) m.setStreamVolume(AudioManager.STREAM_MUSIC, want, AudioManager.FLAG_SHOW_UI);
        return Math.round(100f * want / most);
    }

    // ---------------------------------------------------------------- speech
    /* 0: the recogniser that never leaves the phone; 1: the usual one, asked to stay offline; 2: the usual one */
    private void listen(int id, String lang, int way) {
        main.post(() -> {
            hush();
            if (ear != null) { ear.destroy(); ear = null; }
            int w = way;
            if (w == 0 && !(Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(app))) w = 1;
            if (w > 0 && !SpeechRecognizer.isRecognitionAvailable(app)) { done(id, false, "no_ear"); return; }
            final int now = w;
            final SpeechRecognizer mine = now == 0 && Build.VERSION.SDK_INT >= 31 ? SpeechRecognizer.createOnDeviceSpeechRecognizer(app) : SpeechRecognizer.createSpeechRecognizer(app);
            ear = mine;
            mine.setRecognitionListener(new RecognitionListener() {
                private boolean over;
                private void end(boolean ok, String what) { if (over) return; over = true; if (ear == mine) ear = null; mine.destroy(); done(id, ok, what); }
                private String best(Bundle b) { List<String> r = b == null ? null : b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION); return r == null || r.isEmpty() ? "" : r.get(0); }
                @Override public void onResults(Bundle b) { String s = best(b); if (s.trim().isEmpty()) end(false, "nothing"); else end(true, s); }
                @Override public void onPartialResults(Bundle b) { String s = best(b); if (!over && !s.isEmpty()) MainActivity.tell("partial", JSONObject.quote(s)); }
                @Override public void onError(int e) {
                    if (over) return;
                    if (e == SpeechRecognizer.ERROR_NO_MATCH || e == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) { end(false, "nothing"); return; }
                    if (e == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) { end(false, "no_permission"); return; }
                    if (now < 2) { over = true; if (ear == mine) ear = null; mine.destroy(); listen(id, lang, now + 1); return; }
                    end(false, "no_ear");
                }
                @Override public void onReadyForSpeech(Bundle b) { }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float v) { }
                @Override public void onBufferReceived(byte[] b) { }
                @Override public void onEndOfSpeech() { }
                @Override public void onEvent(int t, Bundle b) { }
            });
            mine.startListening(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM).putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang)
                    .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true).putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, now < 2).putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, app.getPackageName()));
        });
    }

    private void speak(int id, String text, String lang) {
        if (voice == null) {
            voice = new TextToSpeech(app, s -> main.post(() -> { voiceReady = s == TextToSpeech.SUCCESS; if (voiceReady) speak(id, text, lang); else done(id, true, false); }));
            return;
        }
        if (!voiceReady || voice.setLanguage(Locale.forLanguageTag(lang)) < TextToSpeech.LANG_AVAILABLE) { done(id, true, false); return; }  // no voice for it: the text is on the screen
        final String mine = "s" + ++speaking;
        voice.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            private boolean over;
            private synchronized void end(String u) { if (!over && mine.equals(u)) { over = true; done(id, true, true); } }
            @Override public void onStart(String u) { }
            @Override public void onDone(String u) { end(u); }
            @Override public void onStop(String u, boolean cut) { end(u); }
            @SuppressWarnings("deprecation") @Override public void onError(String u) { end(u); }
        });
        if (voice.speak(text, TextToSpeech.QUEUE_FLUSH, null, mine) != TextToSpeech.SUCCESS) done(id, true, false);
    }

    void hush() { main.post(() -> { if (voice != null && voiceReady) voice.stop(); }); }
}
