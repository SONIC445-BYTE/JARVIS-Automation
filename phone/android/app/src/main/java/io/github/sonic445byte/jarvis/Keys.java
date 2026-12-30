package io.github.sonic445byte.jarvis;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** The person's keys for online AIs, locked with a key that never leaves the phone's own safe (Android Keystore). */
final class Keys {
    private static final String SAFE = "AndroidKeyStore", NAME = "jarvis";

    private static SharedPreferences kept(Context c) { return c.getSharedPreferences("keys", Context.MODE_PRIVATE); }

    private static SecretKey lock() throws GeneralSecurityException, java.io.IOException {
        KeyStore s = KeyStore.getInstance(SAFE);
        s.load(null);
        if (s.containsAlias(NAME)) return (SecretKey) s.getKey(NAME, null);
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, SAFE);
        g.init(new KeyGenParameterSpec.Builder(NAME, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return g.generateKey();
    }

    static boolean has(Context c, String service) { return kept(c).contains(service); }

    static void put(Context c, String service, String key) throws GeneralSecurityException, java.io.IOException {
        if (key.isEmpty()) { kept(c).edit().remove(service).apply(); return; }
        Cipher x = Cipher.getInstance("AES/GCM/NoPadding");
        x.init(Cipher.ENCRYPT_MODE, lock());
        byte[] text = x.doFinal(key.getBytes(StandardCharsets.UTF_8));
        kept(c).edit().putString(service, Base64.encodeToString(x.getIV(), Base64.NO_WRAP) + "." + Base64.encodeToString(text, Base64.NO_WRAP)).apply();
    }

    /** null: there is none, or it can't be opened any more (then it is forgotten). */
    static String get(Context c, String service) {
        String had = kept(c).getString(service, null);
        if (had == null) return null;
        try {
            String[] p = had.split("\\.");
            Cipher x = Cipher.getInstance("AES/GCM/NoPadding");
            x.init(Cipher.DECRYPT_MODE, lock(), new GCMParameterSpec(128, Base64.decode(p[0], Base64.NO_WRAP)));
            return new String(x.doFinal(Base64.decode(p[1], Base64.NO_WRAP)), StandardCharsets.UTF_8);
        } catch (GeneralSecurityException | java.io.IOException | RuntimeException e) { kept(c).edit().remove(service).apply(); return null; }
    }

    static void forget(Context c) { kept(c).edit().clear().apply(); }

    private Keys() { }
}
