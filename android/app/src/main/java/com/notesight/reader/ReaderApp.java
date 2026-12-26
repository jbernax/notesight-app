package com.notesight.reader;

import android.app.Application;
import android.content.res.AssetFileDescriptor;
import com.notesight.reader.core.Library;
import com.notesight.reader.core.LocalSite;
import com.notesight.reader.core.ModelHost;
import com.notesight.reader.core.Outgoing;
import com.notesight.reader.core.Texts;
import java.io.File;
import java.io.FileInputStream;
import java.nio.channels.FileChannel;

/** Holds the scores, which outlive both the screen and the service that reads them. */
public final class ReaderApp extends Application {
    final Texts texts = new Texts();
    Library library;
    Outgoing outgoing;
    /** Whether people can see the app, and so don't need to be told that a score is ready. */
    volatile boolean visible;

    @Override
    public void onCreate() {
        super.onCreate();
        library = new Library(new File(getNoBackupFilesDir(), "library"), texts);
        outgoing = new Outgoing(FilesProvider.folder(this, FilesProvider.OUTGOING));
        library.bringOver(new File(getNoBackupFilesDir(), "score"));
    }

    LocalSite.Files files() {
        return path -> getAssets().open(path);
    }

    /** Models are read straight from the app's file, without a copy in memory. */
    ModelHost.Models models() {
        return path -> {
            try (AssetFileDescriptor file = getAssets().openFd("engine/" + path);
                    FileChannel channel = new FileInputStream(file.getFileDescriptor()).getChannel()) {
                return channel.map(FileChannel.MapMode.READ_ONLY, file.getStartOffset(), file.getLength());
            }
        };
    }
}
