package io.github.sonic445byte.jarvis;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import java.util.Calendar;
import java.util.Map;
import org.json.JSONException;
import org.json.JSONObject;

/** Reminders ring also when the app is closed and after the phone was switched off. */
public final class Reminders extends BroadcastReceiver {
    private static final String RING = "io.github.sonic445byte.jarvis.RING";

    static void set(Context c, JSONObject r) throws JSONException {
        Keep.reminders(c).edit().putString(r.getString("id"), r.toString()).apply();
        plan(c, r);
    }

    static void forget(Context c, String id) {
        Keep.reminders(c).edit().remove(id).apply();
        c.getSystemService(AlarmManager.class).cancel(ring(c, id));
        c.getSystemService(NotificationManager.class).cancel(id, 1);
    }

    static void forgetAll(Context c) { for (String id : Keep.reminders(c).getAll().keySet()) forget(c, id); }

    static boolean exact(Context c) { return Build.VERSION.SDK_INT < 31 || c.getSystemService(AlarmManager.class).canScheduleExactAlarms(); }

    private static PendingIntent ring(Context c, String id) {
        Intent i = new Intent(RING, Uri.parse("jarvis:" + Uri.encode(id)), c, Reminders.class).putExtra("id", id);
        return PendingIntent.getBroadcast(c, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static void plan(Context c, JSONObject r) throws JSONException {
        AlarmManager a = c.getSystemService(AlarmManager.class);
        long at = r.getLong("at");
        if (exact(c)) a.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, ring(c, r.getString("id")));
        else a.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, ring(c, r.getString("id")));  // up to some minutes late
    }

    /** The next time of a daily or weekly one, by the clock on the wall. */
    static long next(long at, String every, long now) {
        Calendar d = Calendar.getInstance();
        d.setTimeInMillis(at);
        while (d.getTimeInMillis() <= now) d.add(Calendar.DAY_OF_MONTH, "week".equals(every) ? 7 : 1);
        return d.getTimeInMillis();
    }

    @Override public void onReceive(Context c, Intent i) {
        try {
            if (RING.equals(i.getAction())) { fire(c, i.getStringExtra("id")); return; }
            if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(i.getAction())) Update.done(c);
            for (Map.Entry<String, ?> e : Keep.reminders(c).getAll().entrySet()) {  // after a restart, an update or a new clock
                JSONObject r = new JSONObject(String.valueOf(e.getValue()));
                if (r.getLong("at") <= System.currentTimeMillis()) fire(c, e.getKey()); else plan(c, r);  // missed while the phone was off: say it now
            }
        } catch (JSONException e) { android.util.Log.w("JARVIS", "a reminder can't be read"); }
    }

    private static void fire(Context c, String id) throws JSONException {
        String had = Keep.reminders(c).getString(id, null);
        if (had == null) return;
        JSONObject r = new JSONObject(had);
        show(c, id, r.getString("text"));
        String every = r.optString("every", "");
        if (every.isEmpty()) Keep.reminders(c).edit().remove(id).apply(); else set(c, r.put("at", next(r.getLong("at"), every, System.currentTimeMillis())));
        MainActivity.tell("look", "null");
    }

    static Notification.Builder paper(Context c, String channel, String name, int importance) {
        NotificationManager m = c.getSystemService(NotificationManager.class);
        NotificationChannel n = new NotificationChannel(channel, name, importance);
        if (importance >= NotificationManager.IMPORTANCE_HIGH) { n.enableVibration(true); n.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION), new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT).build()); }
        m.createNotificationChannel(n);
        PendingIntent open = PendingIntent.getActivity(c, 0, new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(c, channel).setSmallIcon(R.drawable.note).setColor(c.getColor(R.color.violet)).setContentIntent(open).setVisibility(Notification.VISIBILITY_PRIVATE);
    }

    private static void show(Context c, String id, String text) {
        c.getSystemService(NotificationManager.class).notify(id, 1, paper(c, "reminders", Keep.said(c, "Reminders"), NotificationManager.IMPORTANCE_HIGH)
                .setContentTitle(text).setStyle(new Notification.BigTextStyle().bigText(text)).setCategory(Notification.CATEGORY_REMINDER).setAutoCancel(true).setShowWhen(true).build());
    }
}
