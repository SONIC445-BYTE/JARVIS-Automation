package io.github.sonic445byte.jarvis;

/** The phone's own line to an online AI, tried against a stand-in on this PC: url, key, body ("-" for none), stop after n lines (0: never). */
public final class AskTry {
    public static void main(String[] a) throws Exception {
        java.io.PrintStream out = new java.io.PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.out), true, "UTF-8");
        Ask q = new Ask();
        int stop = Integer.parseInt(a[3]);
        int[] n = {0};
        Ask.Answer r = q.run(a[0], a[1], "-".equals(a[2]) ? null : a[2], "-".equals(a[2]) ? null : l -> { out.println("LINE " + l); if (++n[0] == stop) q.stop(); });
        out.println("END " + r.status + " " + r.text);
    }
}
