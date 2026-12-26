package com.notesight.reader;

import android.content.Context;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import android.print.PageRange;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintDocumentInfo;
import android.print.PrintManager;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/** Hands a finished PDF to Android's print screen, which also saves and scales it. */
final class PdfPrinter extends PrintDocumentAdapter {
    private final File file;

    private PdfPrinter(File file) {
        this.file = file;
    }

    static void print(Context context, File file) {
        context.getSystemService(PrintManager.class).print(file.getName(), new PdfPrinter(file), null);
    }

    @Override
    public void onLayout(PrintAttributes before, PrintAttributes now, CancellationSignal cancelled, LayoutResultCallback callback, Bundle extras) {
        callback.onLayoutFinished(
                new PrintDocumentInfo.Builder(file.getName()).setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).build(), before == null);
    }

    @Override
    public void onWrite(PageRange[] pages, ParcelFileDescriptor destination, CancellationSignal cancelled, WriteResultCallback callback) {
        try (InputStream in = new FileInputStream(file); OutputStream out = new FileOutputStream(destination.getFileDescriptor())) {
            copy(in, out);
            callback.onWriteFinished(new PageRange[] {PageRange.ALL_PAGES});
        } catch (IOException error) {
            callback.onWriteFailed(error.getMessage());
        }
    }

    static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] part = new byte[1 << 16];
        for (int size = in.read(part); size >= 0; size = in.read(part)) out.write(part, 0, size);
    }
}
