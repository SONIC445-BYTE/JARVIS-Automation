package io.github.sonic445byte.jarvis;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/**
 * The encrypted line to JARVIS on the PC, in the same Wi-Fi. Plain Java, so the tests run it
 * on a computer against the real other end (AgentCore/phone_link).
 *
 * The PC has a certificate it made itself. Whether it is the right one is settled once, by the
 * 16 characters it shows on its screen (80 random bits): both ends prove that they know them,
 * bound to that very certificate, so somebody in between can't pass the proof on. After that
 * only this certificate is accepted, and the phone shows a secret of its own.
 */
final class PcLink {
    interface Ear {
        void json(String text);
        void picture(byte[] jpeg, String about);
        void gone();
    }

    /** Short reasons the page knows: wrong, not_found, fake. */
    static final class Refused extends IOException {
        Refused(String why) { super(why); }
    }

    static final class Known {
        String address = "", mark = "", id = "", token = "", pc = "";
        int port = PORT;
    }

    static final int PORT = 47827;
    private static final int LARGEST = 4 << 20, QUIET = 45_000;
    private SSLSocket socket;
    private DataOutputStream out;
    private volatile boolean closed;

    // ---------------------------------------------------------------- finding it

    /** Asks the whole Wi-Fi "JARVIS?"; answers are {address, port, first half of its mark}. */
    static List<String[]> look(int ms) {
        List<String[]> found = new ArrayList<>();
        try (DatagramSocket s = new DatagramSocket()) {
            s.setBroadcast(true);
            s.setSoTimeout(250);
            byte[] ask = "JARVIS?1".getBytes(StandardCharsets.US_ASCII);
            List<InetAddress> to = new ArrayList<>();
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback()) continue;
                for (InterfaceAddress a : n.getInterfaceAddresses()) if (a.getBroadcast() != null) to.add(a.getBroadcast());
            }
            long end = System.currentTimeMillis() + ms, again = 0;
            while (System.currentTimeMillis() < end) {
                if (System.currentTimeMillis() >= again) {
                    for (InetAddress a : to) try { s.send(new DatagramPacket(ask, ask.length, a, PORT)); } catch (IOException e) { /* that network doesn't carry it */ }
                    again = System.currentTimeMillis() + 700;
                }
                DatagramPacket p = new DatagramPacket(new byte[200], 200);
                try { s.receive(p); } catch (SocketTimeoutException e) { continue; }
                String[] said = new String(p.getData(), 0, p.getLength(), StandardCharsets.US_ASCII).split(" ");
                if (said.length == 3 && said[0].equals("JARVIS!1") && said[1].matches("\\d{2,5}") && said[2].matches("[0-9a-f]{32}")) {
                    String[] one = {p.getAddress().getHostAddress(), said[1], said[2]};
                    boolean had = false;
                    for (String[] f : found) had |= f[0].equals(one[0]);
                    if (!had) found.add(one);
                }
            }
        } catch (IOException e) { /* no Wi-Fi: nothing found */ }
        return found;
    }

    // ---------------------------------------------------------------- pairing

    static Known pair(String code, String address, String phone) throws IOException {
        List<String[]> to = new ArrayList<>();
        if (!address.isEmpty()) {
            Matcher m = Pattern.compile("([0-9a-zA-Z.\\-]+)(?::(\\d{2,5}))?").matcher(address);
            if (!m.matches()) throw new Refused("not_found");
            to.add(new String[]{m.group(1), m.group(2) == null ? String.valueOf(PORT) : m.group(2), ""});
        } else to.addAll(look(3000));
        String why = "not_found";
        for (String[] t : to) {
            try { return pairWith(code, t[0], Integer.parseInt(t[1]), phone); } catch (Refused e) { why = e.getMessage(); } catch (IOException e) { /* the next one */ }
        }
        throw new Refused(why);
    }

    private static Known pairWith(String code, String address, int port, String phone) throws IOException {
        PcLink l = new PcLink();
        try {
            String mark = l.dial(address, port, null);
            byte[] key = sha("jarvis-pair-v1|" + code);
            String mine = random();
            l.send("{\"hello\":\"pair\",\"nonce\":\"" + mine + "\"}");
            String a = l.next();
            String theirs = field(a, "nonce");
            if (theirs.isEmpty()) throw new Refused("wrong");  // not showing a code now
            String bound = "|" + mark + "|" + mine + "|" + theirs;
            if (!same(field(a, "proof"), hmac(key, "pc" + bound))) throw new Refused("wrong");  // a mistyped code, or not our PC
            l.send("{\"proof\":\"" + hmac(key, "phone" + bound) + "\",\"name\":\"" + phone.replaceAll("[^A-Za-z0-9 ._-]", "") + "\"}");
            String b = l.next();
            Known k = new Known();
            k.address = address; k.port = port; k.mark = mark; k.id = field(b, "id"); k.token = field(b, "token"); k.pc = text(b, "pc");
            if (k.id.isEmpty() || k.token.length() != 64) throw new Refused("wrong");
            return k;
        } finally { l.close(); }
    }

    // ---------------------------------------------------------------- the open line

    /** Connects and stays; what comes is handed to `ear` from its own thread. */
    void open(Known k, Ear ear) throws IOException {
        IOException last = null;
        boolean fake = false;
        List<String[]> to = new ArrayList<>();
        to.add(new String[]{k.address, String.valueOf(k.port)});
        for (int round = 0; round < 2; round++) {
            for (String[] t : to) {
                try {
                    dial(t[0], Integer.parseInt(t[1]), k.mark);
                    send("{\"hello\":\"open\",\"id\":\"" + k.id + "\",\"token\":\"" + k.token + "\"}");
                    if (!next().matches("(?s).*\"open\"\\s*:\\s*true.*")) { drop(); throw new Refused("wrong"); }
                    k.address = t[0]; k.port = Integer.parseInt(t[1]);
                    Thread r = new Thread(() -> read(ear), "pc-link");
                    r.setDaemon(true);
                    r.start();
                    return;
                } catch (IOException e) { drop(); if ("wrong".equals(e.getMessage())) throw e; fake |= "fake".equals(e.getMessage()); last = e; }
            }
            to.clear();  // the router may have given the PC another address
            for (String[] f : look(2500)) if (k.mark.startsWith(f[2])) to.add(f);
        }
        throw new Refused(fake && last != null ? "fake" : "not_found");
    }

    private String dial(String address, int port, String expected) throws IOException {
        final String[] seen = new String[1];
        try {
            SSLContext tls = SSLContext.getInstance("TLS");
            tls.init(null, new TrustManager[]{new X509TrustManager() {
                @Override public void checkClientTrusted(X509Certificate[] c, String how) throws CertificateException { throw new CertificateException("not a server"); }
                @Override public void checkServerTrusted(X509Certificate[] c, String how) throws CertificateException {
                    if (c == null || c.length == 0) throw new CertificateException("no certificate");
                    seen[0] = hex(digest(c[0].getEncoded()));
                    if (expected != null && !same(seen[0], expected)) throw new CertificateException("another PC");
                }
                @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            }}, new SecureRandom());
            socket = (SSLSocket) tls.getSocketFactory().createSocket();
            socket.connect(new InetSocketAddress(address, port), 4000);
            socket.setSoTimeout(8000);
            socket.setTcpNoDelay(true);
            socket.startHandshake();
        } catch (IOException e) {
            for (Throwable t = e; t != null; t = t.getCause()) if (t instanceof CertificateException) throw new Refused("fake");
            throw e;
        } catch (java.security.GeneralSecurityException e) { throw new IOException(e); }
        if (seen[0] == null) throw new Refused("fake");
        in = new DataInputStream(new BufferedInputStream(socket.getInputStream(), 1 << 16));
        out = new DataOutputStream(socket.getOutputStream());
        return seen[0];
    }

    private DataInputStream in;
    private byte kind;

    private byte[] frame() throws IOException {
        int n = in.readInt();
        kind = in.readByte();
        if (n < 0 || n > LARGEST) throw new IOException("too large");
        byte[] b = new byte[n];
        in.readFully(b);
        return b;
    }

    private String next() throws IOException {
        byte[] b = frame();
        if (kind != 'J') throw new IOException("unexpected");
        return new String(b, StandardCharsets.UTF_8);
    }

    private void read(Ear ear) {
        String about = "{}";
        try {
            socket.setSoTimeout(QUIET);  // the PC says "still here" every 15 seconds
            while (!closed) {
                byte[] b = frame();
                if (kind == 'P') { ear.picture(b, about); continue; }
                String s = new String(b, StandardCharsets.UTF_8);
                if (s.startsWith("{\"picture\"") && !s.contains("\"held\"")) about = s; else if (!s.startsWith("{\"tick\"")) ear.json(s);
            }
        } catch (IOException e) { /* gone */ } finally { boolean mine = closed; close(); if (!mine) ear.gone(); }
    }

    synchronized void send(String json) throws IOException {
        if (out == null) throw new IOException("closed");
        byte[] b = json.getBytes(StandardCharsets.UTF_8);
        byte[] all = new byte[b.length + 5];
        all[0] = (byte) (b.length >>> 24); all[1] = (byte) (b.length >>> 16); all[2] = (byte) (b.length >>> 8); all[3] = (byte) b.length; all[4] = 'J';
        System.arraycopy(b, 0, all, 5, b.length);
        out.write(all);
        out.flush();
    }

    private void drop() { SSLSocket s = socket; socket = null; out = null; if (s != null) try { s.close(); } catch (IOException e) { /* closed already */ } }

    void close() { closed = true; drop(); }

    // ---------------------------------------------------------------- small tools

    static String field(String json, String name) {  // only for what we ask for ourselves: letters and digits
        Matcher m = Pattern.compile("\"" + name + "\"\\s*:\\s*\"([0-9A-Za-z]{1,128})\"").matcher(json);
        return m.find() ? m.group(1) : "";
    }

    static String text(String json, String name) {
        Matcher m = Pattern.compile("\"" + name + "\"\\s*:\\s*\"([^\"\\\\]{1,60})\"").matcher(json);
        return m.find() ? m.group(1) : "PC";
    }

    static boolean same(String a, String b) { return MessageDigest.isEqual(a.getBytes(StandardCharsets.US_ASCII), b.getBytes(StandardCharsets.US_ASCII)); }

    static String random() { byte[] b = new byte[32]; new SecureRandom().nextBytes(b); return hex(b); }

    static String hex(byte[] b) { StringBuilder s = new StringBuilder(); for (byte x : b) s.append(Character.forDigit(x >> 4 & 15, 16)).append(Character.forDigit(x & 15, 16)); return s.toString(); }

    static byte[] digest(byte[] b) {
        try { return MessageDigest.getInstance("SHA-256").digest(b); } catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    static byte[] sha(String s) { return digest(s.getBytes(StandardCharsets.UTF_8)); }

    static String hmac(byte[] key, String text) {
        try { Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(key, "HmacSHA256")); return hex(m.doFinal(text.getBytes(StandardCharsets.UTF_8))); } catch (java.security.GeneralSecurityException e) { throw new IllegalStateException(e); }
    }
}
