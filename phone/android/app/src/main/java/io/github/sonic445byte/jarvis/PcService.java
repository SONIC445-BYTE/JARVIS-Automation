package io.github.sonic445byte.jarvis;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.os.IBinder;
import android.util.Base64;
import java.io.IOException;
import org.json.JSONException;
import org.json.JSONObject;

/** Holds the line to the PC while the app is in the background, so its questions and "done" still arrive. */
public final class PcService extends Service implements PcLink.Ear {
    private static final String STOP = "stop", YES = "yes", NO = "no", LEAVE = "leave";
    private static volatile PcLink link;
    private static volatile String pc = "PC", asked = "";
    private static volatile boolean watched;  // the app is in front: no notification needed
    private static PcService self;

    /** From a worker thread. */
    static String open(Context c) throws IOException {
        PcLink.Known k = Keep.known(c);
        if (k == null) throw new PcLink.Refused("not_found");
        if (link != null) return k.pc;
        PcLink l = new PcLink();
        l.open(k, new PcLink.Ear() {
            @Override public void json(String s) { if (self != null) self.json(s); else MainActivity.tell("pc", s); }
            @Override public void picture(byte[] j, String about) { if (self != null) self.picture(j, about); }
            @Override public void gone() { link = null; asked = ""; MainActivity.tell("pc", "{\"down\":true}"); if (self != null) self.end(); }
        });
        Keep.known(c, k);  // it may have a new address
        pc = k.pc;
        link = l;
        try { c.startForegroundService(new Intent(c, PcService.class)); } catch (RuntimeException e) { android.util.Log.w("JARVIS", "not kept in the background: " + e.getClass().getSimpleName()); }
        l.send("{\"look\":true}");
        return k.pc;
    }

    static void send(String json) throws IOException {
        PcLink l = link;
        if (l == null) throw new IOException("closed");
        if (json.contains("\"answer\"") || json.contains("\"stop\"")) quiet();
        l.send(json);
    }

    static void close() {
        PcLink l = link;
        link = null;
        asked = "";
        if (l != null) l.close();
        if (self != null) self.end();
    }

    static void watched(boolean now) { watched = now; if (now) quiet(); }

    private static void quiet() { if (self != null) self.getSystemService(NotificationManager.class).cancel(3); }

    private void end() { quiet(); stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(); }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        self = this;
        Notification n = Reminders.paper(this, "pc", "PC", NotificationManager.IMPORTANCE_LOW).setContentTitle(pc).setContentText("JARVIS").setOngoing(true)
                .addAction(act(STOP, "Stop")).addAction(act(LEAVE, "Disconnect")).build();
        if (Build.VERSION.SDK_INT >= 34) startForeground(2, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE); else startForeground(2, n);
        String what = i == null ? null : i.getAction();
        if (link == null) { end(); return START_NOT_STICKY; }
        if (LEAVE.equals(what)) { MainActivity.tell("pc", "{\"down\":true}"); new Thread(PcService::close).start(); return START_NOT_STICKY; }
        String say = STOP.equals(what) ? "{\"stop\":true}" : (YES.equals(what) || NO.equals(what)) && !asked.isEmpty() && asked.equals(i.getStringExtra("ask")) ? "{\"answer\":{\"id\":" + JSONObject.quote(asked) + ",\"yes\":" + YES.equals(what) + "}}" : null;
        if (say != null) new Thread(() -> { try { send(say); } catch (IOException e) { android.util.Log.w("JARVIS", "the PC is gone"); } }).start();
        return START_NOT_STICKY;
    }

    @Override public void onDestroy() { self = null; super.onDestroy(); }

    private Notification.Action act(String what, String label) {
        Intent i = new Intent(what, null, this, PcService.class).putExtra("ask", asked);
        PendingIntent p = PendingIntent.getForegroundService(this, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Action.Builder b = new Notification.Action.Builder(Icon.createWithResource(this, R.drawable.note), Keep.said(this, label), p);
        if (Build.VERSION.SDK_INT >= 31 && (YES.equals(what) || NO.equals(what))) b.setAuthenticationRequired(true);  // not from a locked phone
        return b.build();
    }

    @Override public void json(String s) {
        MainActivity.tell("pc", s);
        try {
            JSONObject o = new JSONObject(s);
            if (o.has("ask")) {
                JSONObject a = o.optJSONObject("ask");
                asked = a == null || !a.optBoolean("here", true) ? "" : a.getString("id");
                if (a == null) quiet(); else if (!watched) {
                    Notification.Builder b = Reminders.paper(this, "questions", Keep.said(this, "Questions from the PC"), NotificationManager.IMPORTANCE_HIGH).setContentTitle(pc).setContentText(Keep.said(this, a.getString("text"))).setStyle(new Notification.BigTextStyle().bigText(Keep.said(this, a.getString("text")))).setAutoCancel(true);
                    if (!asked.isEmpty() && Build.VERSION.SDK_INT >= 31) b.addAction(act(YES, "Yes")).addAction(act(NO, "No"));
                    getSystemService(NotificationManager.class).notify(3, b.build());
                }
            }
            JSONObject d = o.optJSONObject("done");
            if (d != null && !watched) getSystemService(NotificationManager.class).notify(4, Reminders.paper(this, "done", Keep.said(this, "Done on the PC"), NotificationManager.IMPORTANCE_DEFAULT).setContentTitle(pc).setContentText(Keep.said(this, d.optString("text"))).setAutoCancel(true).build());
        } catch (JSONException e) { android.util.Log.w("JARVIS", "the PC said something unreadable"); }
    }

    @Override public void picture(byte[] jpeg, String about) { MainActivity.tell("pc", "{\"picture\":{\"data\":\"data:image/jpeg;base64," + Base64.encodeToString(jpeg, Base64.NO_WRAP) + "\"}}"); }

    @Override public void gone() { /* see open() */ }
}
