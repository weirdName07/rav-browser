package local.rav;

import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.webkit.WebView;
import android.widget.EditText;
import android.widget.Toast;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;

/** URL snapshots. No page bodies, form values, cookies or navigation stacks. */
final class Sessions {
    private final Browser browser;
    private final SharedPreferences prefs;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable write = this::checkpoint;
    private final Map<WebView, JSONArray> pending = new HashMap<>();
    private final JSONObject spaces;
    private boolean restoring;
    boolean resume;

    Sessions(Browser browser) {
        this.browser = browser;
        prefs = browser.prefs;
        resume = prefs.getBoolean("resume", false);
        spaces = parse(prefs.getString("spaces", "{}"));
    }

    private JSONObject parse(String stored) {
        try { return new JSONObject(stored); }
        catch (JSONException ignored) { return new JSONObject(); }
    }

    private static String safeUrl(String input) {
        if (input == null) return "";
        Uri url = Uri.parse(input);
        if (!"https".equals(url.getScheme()) || url.getHost()==null || url.getUserInfo()!=null) return "";
        return input;
    }

    String url(WebView tab) {
        if (pending.containsKey(tab)) return pending.get(tab).optString(0);
        if (browser.atHome.contains(tab)) return "";
        return safeUrl(tab.getUrl());
    }

    String title(WebView tab) {
        if (pending.containsKey(tab)) return pending.get(tab).optString(1);
        if (browser.atHome.contains(tab)) return "New tab";
        String title = tab.getTitle();
        return title == null || title.isEmpty() ? url(tab) : title;
    }

    String take(WebView tab) {
        JSONArray item = pending.remove(tab);
        return item==null ? "" : item.optString(0);
    }

    private JSONObject snapshot() {
        JSONArray items = new JSONArray();
        for (WebView tab : browser.tabs) {
            String url = url(tab);
            String name = url.isEmpty() ? "New tab" : title(tab);
            items.put(new JSONArray().put(url).put(name.substring(0,Math.min(120,name.length()))));
        }
        try {
            return new JSONObject().put("tabs",items).put("active",browser.tabs.indexOf(browser.current));
        } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    void changed() {
        if (resume && !restoring) {
            handler.removeCallbacks(write);
            handler.postDelayed(write,1000);
        }
    }

    void checkpoint() {
        handler.removeCallbacks(write);
        if (resume && !restoring && browser.current!=null)
            prefs.edit().putString("last",snapshot().toString()).apply();
    }

    void stop() { handler.removeCallbacks(write); }

    void toggle(boolean enabled) {
        resume = enabled;
        prefs.edit().putBoolean("resume",enabled).apply();
        if (!enabled) prefs.edit().remove("last").apply();
        checkpoint();
    }

    boolean startup() {
        return resume && restore(parse(prefs.getString("last","{}")));
    }

    private boolean restore(JSONObject state) {
        if (state==null) return false;
        JSONArray items = state.optJSONArray("tabs");
        if (items==null || items.length()==0) return false;
        restoring = true;
        int start = browser.tabs.size();
        try {
            for (int i=0;i<items.length();i++) {
                WebView tab = browser.createTab();
                JSONArray item = items.optJSONArray(i);
                if (item!=null && !safeUrl(item.optString(0)).isEmpty()) pending.put(tab,item);
            }
            int active = Math.max(0,Math.min(items.length()-1,state.optInt("active")));
            browser.select(browser.tabs.get(start+active));
        } finally { restoring=false; }
        changed();
        return true;
    }

    void show() {
        ArrayList<String> names = new ArrayList<>();
        for (Iterator<String> it=spaces.keys(); it.hasNext();) names.add(it.next());
        AlertDialog.Builder dialog = new AlertDialog.Builder(browser).setTitle("Workspaces");
        if (names.isEmpty()) dialog.setMessage("Save the current tabs together. Opening a workspace adds its tabs to this window.");
        else dialog.setItems(names.toArray(new String[0]),(d,i) -> {
            String name = names.get(i);
            JSONObject state = spaces.optJSONObject(name);
            new AlertDialog.Builder(browser).setTitle(name)
                .setMessage("Add "+state.optJSONArray("tabs").length()+" tabs to this window?")
                .setPositiveButton("Open",(a,b) -> restore(state))
                .setNeutralButton("Delete",(a,b) -> new AlertDialog.Builder(browser)
                    .setTitle("Delete saved workspace?").setMessage(name)
                    .setPositiveButton("Delete",(dialog2,n) -> { spaces.remove(name); save(); })
                    .setNegativeButton("Cancel",null).show())
                .setNegativeButton("Cancel",null).show();
        });
        dialog.setPositiveButton("Save current tabs",(d,i) -> nameWorkspace())
            .setNegativeButton("Done",null).show();
    }

    private void nameWorkspace() {
        EditText input = new EditText(browser);
        input.setSingleLine();
        input.setHint("Workspace name");
        new AlertDialog.Builder(browser).setTitle("Save workspace")
            .setMessage("Saves page titles and URLs locally on this device.").setView(input)
            .setPositiveButton("Save",(d,i) -> {
                String name = input.getText().toString().trim();
                if (name.isEmpty()) return;
                if (spaces.has(name)) new AlertDialog.Builder(browser).setTitle("Replace "+name+"?")
                    .setPositiveButton("Replace",(a,b) -> store(name))
                    .setNegativeButton("Cancel",null).show();
                else store(name);
            }).setNegativeButton("Cancel",null).show();
    }

    private void store(String name) {
        try { spaces.put(name,snapshot()); }
        catch (JSONException e) { throw new IllegalStateException(e); }
        save();
        Toast.makeText(browser,"Workspace saved",Toast.LENGTH_SHORT).show();
    }

    private void save() { prefs.edit().putString("spaces",spaces.toString()).apply(); }
}