package local.rav;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient.FileChooserParams;
import android.webkit.WebView;
import android.widget.Toast;
import java.util.ArrayList;
import java.util.List;

final class BrowserFiles {
    static final int PICK_DOCUMENT = 101;
    private final Browser browser;
    private ValueCallback<Uri[]> callback;
    private WebView requester;
    private boolean picking;
    private String source;

    BrowserFiles(Browser browser) { this.browser = browser; }

    boolean choose(WebView view, ValueCallback<Uri[]> cb, FileChooserParams options) {
        if (picking || browser.current.web!=view || browser.current.home || browser.deck.showing()
                || (options.getMode()!=FileChooserParams.MODE_OPEN &&
                    options.getMode()!=FileChooserParams.MODE_OPEN_MULTIPLE)) return false;
        Intent select = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        select.addCategory(Intent.CATEGORY_OPENABLE);
        String[] accepted = options.getAcceptTypes();
        select.setType(accepted.length==1 && accepted[0].contains("/") ? accepted[0] : "*/*");
        select.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,options.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE);
        try {
            browser.startActivityForResult(select,PICK_DOCUMENT);
            picking = true;
            callback = cb;
            requester = view;
            source = view.getUrl();
            return true;
        } catch (ActivityNotFoundException e) { return false; }
    }

    void cancel(WebView view) {
        if (callback!=null && view==requester) finish(null);
    }

    private void finish(Uri[] result) {
        ValueCallback<Uri[]> receiver = callback;
        requester = null;
        callback = null;
        source = null;
        if (receiver!=null) receiver.onReceiveValue(result);
    }

    void result(int status, Intent data) {
        picking = false;
        if (callback==null) return;
        List<Uri> selected = new ArrayList<>();
        if (requester==browser.current.web && !browser.current.home && source!=null && source.equals(requester.getUrl())
                && status==Activity.RESULT_OK && data!=null) {
            ClipData clip = data.getClipData();
            if (clip==null) selected.add(data.getData());
            else for (int i=0;i<clip.getItemCount();i++) selected.add(clip.getItemAt(i).getUri());
        }
        selected.removeIf(uri -> uri==null || !"content".equals(uri.getScheme()));
        finish(selected.isEmpty() ? null : selected.toArray(new Uri[0]));
    }

    void download(WebView tab, String url, String disposition, String type) {
        Uri target = Uri.parse(url);
        if (browser.current.web!=tab || browser.current.home || browser.deck.showing()) return;
        if (!"https".equalsIgnoreCase(target.getScheme()) || target.getHost()==null || target.getUserInfo()!=null) {
            Toast.makeText(browser,"Only direct HTTPS downloads are supported",Toast.LENGTH_SHORT).show();
            return;
        }
        String name = URLUtil.guessFileName(url,disposition,type).replaceAll("[^a-zA-Z0-9._() -]","_");
        if (name.isEmpty() || name.startsWith(".") || name.length()>180) name = "rav-download";
        final String filename = name;
        new Sheet(browser).setTitle("Download file?")
            .setMessage(filename+"\n"+target.getHost()+"\n\nAndroid will fetch this link without your browser cookies.")
            .setPositiveButton("Download",(d,n) -> {
                try {
                    DownloadManager.Request request = new DownloadManager.Request(target)
                        .setTitle(filename)
                        .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                    if (Build.VERSION.SDK_INT>=29)
                        request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS,filename);
                    else request.setDestinationInExternalFilesDir(browser,Environment.DIRECTORY_DOWNLOADS,filename);
                    browser.getSystemService(DownloadManager.class).enqueue(request);
                    Toast.makeText(browser,"Download queued",Toast.LENGTH_SHORT).show();
                } catch (RuntimeException error) {
                    Toast.makeText(browser,"Could not start download",Toast.LENGTH_LONG).show();
                }
            }).setNegativeButton("Cancel",null).show();
    }
}
