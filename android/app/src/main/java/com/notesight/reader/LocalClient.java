package com.notesight.reader;

import android.annotation.SuppressLint;
import android.content.pm.ApplicationInfo;
import android.net.Uri;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import com.notesight.reader.core.LocalSite;
import com.notesight.reader.core.Reply;
import java.io.ByteArrayInputStream;

/** Makes a web view show the app's own pages and nothing else. */
final class LocalClient extends WebViewClient {
    /** Not a real address: every request is answered here, and the app has no internet permission. */
    static final String ADDRESS = "https://localhost/";

    private final LocalSite site;
    private final Runnable whenLost;

    private LocalClient(LocalSite site, Runnable whenLost) {
        this.site = site;
        this.whenLost = whenLost;
    }

    /** whenLost: Android stopped the process that runs the page, usually to get memory back. */
    @SuppressLint("SetJavaScriptEnabled") // The pages come with the app
    static void open(WebView view, String page, LocalSite site, Runnable whenLost) {
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(true);
        // The page decides how wide it is (app/src/device/main.ts)
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        // For the preferences of the person
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setGeolocationEnabled(false);
        settings.setBlockNetworkLoads(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        boolean debuggable = (view.getContext().getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        WebView.setWebContentsDebuggingEnabled(debuggable);
        view.setWebViewClient(new LocalClient(site, whenLost));
        view.loadUrl(ADDRESS + page);
    }

    @Override
    public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
        Uri url = request.getUrl();
        // Made by the page itself, in memory
        if ("blob".equals(url.getScheme()) || "data".equals(url.getScheme())) return null;
        if (!url.toString().startsWith(ADDRESS) || !"GET".equals(request.getMethod()) || url.getPath() == null) {
            return new WebResourceResponse("text/plain", "utf-8", 403, "Forbidden", null, new ByteArrayInputStream(new byte[0]));
        }
        Reply reply = site.answer(url.getPath().substring(1), request.getRequestHeaders());
        String encoding = reply.type.startsWith("text/") || reply.type.endsWith("json") ? "utf-8" : null;
        return new WebResourceResponse(reply.type, encoding, reply.status, reply.status == 200 ? "OK" : "Error", LocalSite.HEADERS, reply.body);
    }

    @Override
    public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
        return !request.getUrl().toString().startsWith(ADDRESS);
    }

    @Override
    public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
        whenLost.run();
        return true;
    }
}
