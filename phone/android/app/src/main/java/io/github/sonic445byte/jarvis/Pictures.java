package io.github.sonic445byte.jarvis;

import android.content.ContentResolver;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.ImageDecoder;
import android.graphics.pdf.PdfRenderer;
import android.net.Uri;
import android.os.Build;
import android.os.ParcelFileDescriptor;
import android.util.Base64;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** A chosen photo, or the pages of a chosen PDF, as small JPEG pictures. Only what the person picked is ever opened. */
final class Pictures {
    static final int PAGES = 8;
    private static final int LARGEST = 1280;

    static JSONArray of(Context c, Uri u) throws IOException, JSONException {
        String kind = c.getContentResolver().getType(u);
        return "application/pdf".equals(kind) ? pages(c.getContentResolver(), u) : new JSONArray().put(one(small(photo(c.getContentResolver(), u)), 80, 1, 1));
    }

    static JSONObject one(Bitmap b, int quality, int page, int of) throws JSONException {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, quality, o);
        b.recycle();
        return new JSONObject().put("data", "data:image/jpeg;base64," + Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP)).put("page", page).put("of", of);
    }

    static Bitmap small(Bitmap b) {
        float s = Math.min(1f, (float) LARGEST / Math.max(b.getWidth(), b.getHeight()));
        return s == 1f ? b : Bitmap.createScaledBitmap(b, Math.max(1, Math.round(b.getWidth() * s)), Math.max(1, Math.round(b.getHeight() * s)), true);
    }

    private static Bitmap photo(ContentResolver r, Uri u) throws IOException {
        if (Build.VERSION.SDK_INT >= 28) return ImageDecoder.decodeBitmap(ImageDecoder.createSource(r, u), (d, i, s) -> {
            d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            int most = Math.max(i.getSize().getWidth(), i.getSize().getHeight());
            if (most > LARGEST) d.setTargetSampleSize(Math.max(1, most / LARGEST));
        });
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        try (InputStream in = r.openInputStream(u)) { BitmapFactory.decodeStream(in, null, o); }
        o.inSampleSize = Math.max(1, Math.max(o.outWidth, o.outHeight) / LARGEST);
        o.inJustDecodeBounds = false;
        try (InputStream in = r.openInputStream(u)) { Bitmap b = BitmapFactory.decodeStream(in, null, o); if (b == null) throw new IOException("no picture"); return b; }
    }

    private static JSONArray pages(ContentResolver r, Uri u) throws IOException, JSONException {
        JSONArray all = new JSONArray();
        ParcelFileDescriptor f = r.openFileDescriptor(u, "r");
        if (f == null) throw new IOException("no file");
        try (PdfRenderer p = new PdfRenderer(f)) {
            int n = p.getPageCount();
            for (int i = 0; i < Math.min(n, PAGES); i++) try (PdfRenderer.Page page = p.openPage(i)) {
                float s = (float) LARGEST / Math.max(page.getWidth(), page.getHeight());
                Bitmap b = Bitmap.createBitmap(Math.max(1, Math.round(page.getWidth() * s)), Math.max(1, Math.round(page.getHeight() * s)), Bitmap.Config.ARGB_8888);
                b.eraseColor(Color.WHITE);
                page.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
                all.put(one(b, 70, i + 1, n));
            }
        } catch (SecurityException e) { throw new IOException("locked"); }  // a PDF with a password
        return all;
    }

    private Pictures() { }
}
