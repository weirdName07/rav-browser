package local.rav;

import android.webkit.WebView;

/** A blank or restored background tab has no renderer until first navigation. */
final class Tab {
    WebView web;
    AdBlock adblock;
    int previewVersion;
    boolean home = true;
    String draft = "";
    String pendingUrl = "";
    String pendingTitle = "";
    String url() {
        if (!pendingUrl.isEmpty()) return pendingUrl;
        return home || web==null || web.getUrl()==null ? "" : web.getUrl();
    }
    String title() {
        if (!pendingUrl.isEmpty()) return pendingTitle;
        if (home || web==null) return "New tab";
        String title=web.getTitle();
        return title==null || title.isEmpty() ? url() : title;
    }
}
