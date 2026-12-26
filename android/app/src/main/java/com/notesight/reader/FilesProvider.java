package com.notesight.reader;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.Locale;

/**
 * Lets another app open one file: the one to share, or the one where the camera leaves its photo.
 * Only an app that was given the address of a file can open it.
 */
public final class FilesProvider extends ContentProvider {
    static final String OUTGOING = "outgoing";
    static final String CAMERA = "camera";

    static File folder(Context context, String name) {
        return new File(context.getCacheDir(), name);
    }

    static Uri address(Context context, String folder, File file) {
        return new Uri.Builder().scheme("content").authority(context.getPackageName() + ".files").appendPath(folder).appendPath(file.getName()).build();
    }

    private File find(Uri address) throws FileNotFoundException {
        java.util.List<String> path = address.getPathSegments();
        if (path.size() == 2 && (path.get(0).equals(OUTGOING) || path.get(0).equals(CAMERA))) {
            File folder = folder(getContext(), path.get(0));
            File file = new File(folder, path.get(1));
            try {
                if (file.getCanonicalFile().getParentFile().equals(folder.getCanonicalFile())) return file;
            } catch (IOException error) {
                // Not one of ours
            }
        }
        throw new FileNotFoundException(address.toString());
    }

    @Override
    public ParcelFileDescriptor openFile(Uri address, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(find(address), ParcelFileDescriptor.parseMode(mode));
    }

    @Override
    public Cursor query(Uri address, String[] columns, String selection, String[] arguments, String order) {
        File file;
        try {
            file = find(address);
        } catch (FileNotFoundException error) {
            return null;
        }
        String[] wanted = columns == null ? new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE} : columns;
        MatrixCursor cursor = new MatrixCursor(wanted, 1);
        MatrixCursor.RowBuilder row = cursor.newRow();
        for (String column : wanted) {
            if (column.equals(OpenableColumns.DISPLAY_NAME)) row.add(column, file.getName());
            if (column.equals(OpenableColumns.SIZE)) row.add(column, file.length());
        }
        return cursor;
    }

    @Override
    public String getType(Uri address) {
        String name = String.valueOf(address.getLastPathSegment());
        String type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT));
        return type == null ? "application/octet-stream" : type;
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Uri insert(Uri address, ContentValues values) {
        throw new UnsupportedOperationException();
    }

    @Override
    public int delete(Uri address, String selection, String[] arguments) {
        throw new UnsupportedOperationException();
    }

    @Override
    public int update(Uri address, ContentValues values, String selection, String[] arguments) {
        throw new UnsupportedOperationException();
    }
}
