package io.github.sonic445byte.jarvis;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONException;
import org.json.JSONObject;

/** What stays on the phone. Private to this app; never part of a backup (see the manifest). */
final class Keep {
    static SharedPreferences page(Context c) { return c.getSharedPreferences("page", Context.MODE_PRIVATE); }
    static SharedPreferences reminders(Context c) { return c.getSharedPreferences("reminders", Context.MODE_PRIVATE); }
    static SharedPreferences pc(Context c) { return c.getSharedPreferences("pc", Context.MODE_PRIVATE); }

    static PcLink.Known known(Context c) {
        String had = pc(c).getString("known", null);
        if (had == null) return null;
        try {
            JSONObject o = new JSONObject(had);
            PcLink.Known k = new PcLink.Known();
            k.address = o.getString("address"); k.port = o.getInt("port"); k.mark = o.getString("mark"); k.id = o.getString("id"); k.token = o.getString("token"); k.pc = o.getString("pc");
            return k;
        } catch (JSONException e) { return null; }
    }

    static void known(Context c, PcLink.Known k) {
        if (k == null) { pc(c).edit().clear().apply(); return; }
        try { pc(c).edit().putString("known", new JSONObject().put("address", k.address).put("port", k.port).put("mark", k.mark).put("id", k.id).put("token", k.token).put("pc", k.pc).toString()).apply(); } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    /** What the PC and the notifications say, in the person's language. The page keeps the list (words.js, SAID). */
    static String said(Context c, String english) {
        String had = page(c).getString("said", null);
        if (had == null) return english;
        try {
            JSONObject all = new JSONObject(had);
            for (java.util.Iterator<String> i = all.keys(); i.hasNext(); ) {
                String k = i.next();
                int star = k.indexOf('*');
                if (star < 0 ? k.equals(english) : english.length() >= k.length() && english.startsWith(k.substring(0, star)) && english.endsWith(k.substring(star + 1)))
                    return star < 0 ? all.getString(k) : all.getString(k).replace("*", english.substring(star, english.length() - (k.length() - star - 1)));
            }
        } catch (JSONException e) { android.util.Log.w("JARVIS", "the words can't be read"); }
        return english;
    }

    private Keep() { }
}
