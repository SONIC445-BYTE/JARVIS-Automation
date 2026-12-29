package io.github.sonic445byte.jarvis;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Runs the phone's own PcLink on a computer, against the real other end (tests/test_phone_link.py).
 *  java ... LinkTry pair CODE HOST:PORT   |   open HOST PORT MARK ID TOKEN MESSAGE */
final class LinkTry {
    public static void main(String[] a) throws Exception {
        System.setOut(new java.io.PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.out), true, "UTF-8"));  // on Windows it would be something else
        try {
            if (a[0].equals("pair")) {
                PcLink.Known k = PcLink.pair(a[1], a[2], "Test phone \"<x>");
                System.out.println("PAIRED " + k.address + " " + k.port + " " + k.mark + " " + k.id + " " + k.token + " " + k.pc);
                return;
            }
            PcLink.Known k = new PcLink.Known();
            k.address = a[1]; k.port = Integer.parseInt(a[2]); k.mark = a[3]; k.id = a[4]; k.token = a[5];
            CountDownLatch over = new CountDownLatch(1);
            PcLink l = new PcLink();
            l.open(k, new PcLink.Ear() {
                @Override public void json(String s) { System.out.println("HEARD " + s); if (s.contains("\"bye\"")) over.countDown(); }
                @Override public void picture(byte[] j, String about) { System.out.println("PICTURE " + j.length + " " + about); }
                @Override public void gone() { System.out.println("GONE"); over.countDown(); }
            });
            System.out.println("OPEN");
            l.send(a[6]);
            over.await(15, TimeUnit.SECONDS);
            l.close();
        } catch (PcLink.Refused e) { System.out.println("REFUSED " + e.getMessage()); }
    }
}
