package local.rav;

import android.content.res.AssetManager;
import android.net.Uri;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import androidx.webkit.ScriptHandler;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import java.io.*;
import java.util.Collections;
import java.util.concurrent.atomic.AtomicInteger;

/** One instance per live tab. No Java objects are exposed to web content. */
final class AdBlock {
    private final WebView web;
    private final AssetManager assets;
    private final String script;
    private static volatile AdRules rules;
    private final boolean atStart;
    private ScriptHandler handler;
    final AtomicInteger count = new AtomicInteger();
    volatile boolean enabled = true;

    AdBlock(WebView web, String script) {
        this.web=web;
        this.script=script;
        assets=web.getContext().getAssets();
        atStart=WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT);
        install();
    }

    // shouldInterceptRequest runs off the UI thread. Avoid disk IO during app launch.
    private static synchronized AdRules readRules(AssetManager assets) {
        if (rules==null) {
            try {
                rules=new AdRules(new InputStreamReader(assets.open("blocked.txt")),
                    new InputStreamReader(assets.open("adaway.txt")),
                    new InputStreamReader(assets.open("ad-paths.txt")));
            } catch (IOException error) { throw new IllegalStateException(error); }
        }
        return rules;
    }

    WebResourceResponse intercept(WebResourceRequest request) {
        if (!enabled || request.isForMainFrame()) return null;
        Uri url=request.getUrl();
        if (!"https".equals(url.getScheme()) && !"http".equals(url.getScheme())) return null;
        AdRules filter=rules;
        if (filter==null) filter=readRules(assets);
        if (!filter.blocked(url.getHost(),url.getPath())) return null;
        count.incrementAndGet();
        return new WebResourceResponse("text/plain","UTF-8",204,"No Content",
            Collections.singletonMap("Cache-Control","no-store"),new ByteArrayInputStream(new byte[0]));
    }

    private void install() {
        if (atStart) handler=WebViewCompat.addDocumentStartJavaScript(web,script,Collections.singleton("*"));
    }

    void finished() {
        if (!atStart && enabled) web.evaluateJavascript(script,null);
    }

    void toggle() {
        enabled=!enabled;
        if (enabled) install();
        else if (handler!=null) {
            handler.remove();
            handler=null;
        }
        web.reload();
    }
}
