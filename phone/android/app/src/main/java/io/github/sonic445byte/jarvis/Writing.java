package io.github.sonic445byte.jarvis;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

/** The person left while an online answer was being written: it goes on for at most three minutes, and a notice says when it is there. */
public final class Writing extends Service {
    private static final int HOLD = 5, READY = 6;
    private static final long MOST = 170_000;
    private final Handler clock = new Handler(Looper.getMainLooper());
    private long since;
    private int quiet;

    static void hold(Context c) {
        try { c.startForegroundService(new Intent(c, Writing.class)); } catch (RuntimeException e) { android.util.Log.w("JARVIS", "not kept in the background: " + e.getClass().getSimpleName()); }
    }

    /** The answer is there and nobody is looking. The title is the person's own question; a locked screen doesn't show it. */
    static void ready(Context c, String title, boolean asks) {
        c.getSystemService(NotificationManager.class).notify(READY, Reminders.paper(c, "answers", Keep.said(c, "Answers"), NotificationManager.IMPORTANCE_DEFAULT)
                .setContentTitle(Keep.said(c, asks ? "JARVIS needs you" : "JARVIS has answered")).setContentText(title).setAutoCancel(true).build());
    }

    static void seen(Context c) { c.getSystemService(NotificationManager.class).cancel(READY); }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        Notification n = Reminders.paper(this, "writing", Keep.said(this, "While an answer is written"), NotificationManager.IMPORTANCE_LOW).setContentTitle(Keep.said(this, "JARVIS is writing your answer")).build();
        try { if (Build.VERSION.SDK_INT >= 34) startForeground(HOLD, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SHORT_SERVICE); else startForeground(HOLD, n); }
        catch (RuntimeException e) { android.util.Log.w("JARVIS", "not kept in the background: " + e.getClass().getSimpleName()); end(); return START_NOT_STICKY; }
        since = System.currentTimeMillis();
        quiet = 0;
        clock.removeCallbacksAndMessages(null);
        clock.postDelayed(this::look, 500);
        return START_NOT_STICKY;
    }

    /** Ends when the person is back, or two seconds after the last word: the page needs a moment, and may ask the next question. */
    private void look() {
        quiet = MainActivity.writing() ? 0 : quiet + 1;
        if (MainActivity.inFront || quiet >= 4 || System.currentTimeMillis() - since > MOST) end(); else clock.postDelayed(this::look, 500);
    }

    private void end() { clock.removeCallbacksAndMessages(null); stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(); }

    @Override public void onTimeout(int id) { end(); }

    @Override public void onDestroy() { clock.removeCallbacksAndMessages(null); super.onDestroy(); }
}
