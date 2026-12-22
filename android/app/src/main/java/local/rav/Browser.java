package local.rav;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.text.TextUtils;
import android.text.InputType;
import android.view.*;
import android.view.inputmethod.*;
import android.webkit.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.util.*;

public class Browser extends Activity {
    static final int NIGHT = 0xff111621, PANEL = 0xff202b3d, MINT = 0xff92f4da, CLOUD = 0xffe1e7f3;
    final Set<String> blocked = new HashSet<>();
    final ArrayList<WebView> tabs = new ArrayList<>();
    final ArrayDeque<String> closed = new ArrayDeque<>();
    final LinkedHashMap<String,String> history = new LinkedHashMap<>();
    final Set<WebView> atHome = new HashSet<>();
    SharedPreferences prefs;
    FrameLayout content;
    LinearLayout root, findBar;
    View home;
    EditText address, query;
    ImageButton bookmark, reload, back, forward;
    TextView count;
    ProgressBar progress;
    WebView current;
    JSONArray sites;
    JSONObject bookmarks, engines;
    Sessions sessions;
    BrowserFiles files;
    View video;
    WebChromeClient.CustomViewCallback videoCallback;
    final Set<WebView> desktopTabs = new HashSet<>();

    int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    LinearLayout row(boolean vertical) {
        LinearLayout line = new LinearLayout(this);
        line.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        line.setGravity(Gravity.CENTER);
        return line;
    }

    GradientDrawable shape(int color, int radius) {
        GradientDrawable g = new GradientDrawable();
        g.setCornerRadius(dp(radius));
        g.setColor(color);
        return g;
    }

    TextView label(String text, int size, int color) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        t.setSingleLine();
        t.setEllipsize(TextUtils.TruncateAt.END);
        return t;
    }

    ImageButton button(LinearLayout row, int image, String name, Runnable action) {
        ImageButton b = new ImageButton(this);
        b.setImageResource(image);
        b.setColorFilter(CLOUD);
        b.setBackgroundResource(android.R.drawable.list_selector_background);
        b.setContentDescription(name);
        b.setTooltipText(name);
        b.setOnClickListener(v -> action.run());
        row.addView(b,dp(46),dp(48));
        return b;
    }

    String read(String asset) throws IOException {
        try (BufferedReader input = new BufferedReader(new InputStreamReader(getAssets().open(asset)))) {
            StringBuilder s = new StringBuilder();
            String line;
            while ((line = input.readLine()) != null) s.append(line).append("\n");
            return s.toString();
        }
    }

    public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("rav", MODE_PRIVATE);
        try {
            Collections.addAll(blocked, read("blocked.txt").trim().split("\\s+"));
            engines = new JSONObject(read("search.json"));
            sites = new JSONArray(prefs.getString("sites", read("sites.json")));
            bookmarks = new JSONObject(prefs.getString("bookmarks", "{}"));
        } catch (Exception e) { throw new IllegalStateException(e); }
        sessions = new Sessions(this);
        files = new BrowserFiles(this);
        root = row(true);
        root.setBackgroundColor(NIGHT);
        root.setFocusableInTouchMode(true);
        root.setOnApplyWindowInsetsListener((v,i) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets bars = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return i;
            }
            v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(),
                i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(root);
        LinearLayout bar = row(false);
        root.addView(bar,-1,dp(58));
        button(bar,R.drawable.ic_home,"rav home",this::showHome);
        LinearLayout pill = row(false);
        pill.setBackground(shape(PANEL,24));
        bar.addView(pill,new LinearLayout.LayoutParams(0,dp(44),1));
        address = field("Search or enter URL");
        address.setSelectAllOnFocus(true);
        address.setTextSize(15);
        address.setPadding(dp(15),0,0,0);
        pill.addView(address,new LinearLayout.LayoutParams(0,-1,1));
        bookmark = button(pill,R.drawable.ic_star,"Toggle bookmark",this::mark);
        reload = button(bar,R.drawable.ic_reload,"Reload or stop",() -> {
            if (current.getProgress()<100) current.stopLoading(); else current.reload();
        });
        progress = new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        progress.setProgressTintList(android.content.res.ColorStateList.valueOf(MINT));
        root.addView(progress,-1,dp(2));
        content = new FrameLayout(this);
        root.addView(content,new LinearLayout.LayoutParams(-1,0,1));
        buildHome();
        findBar = row(false);
        query = field("Find on page");
        query.setOnEditorActionListener((v,id,e) -> {
            current.findAllAsync(v.getText().toString());
            hideKeys();
            return true;
        });
        findBar.addView(query,new LinearLayout.LayoutParams(0,-1,1));
        button(findBar,R.drawable.ic_up,"Previous match",() -> current.findNext(false));
        button(findBar,R.drawable.ic_down,"Next match",() -> current.findNext(true));
        button(findBar,R.drawable.ic_close,"Close find",this::endFind);
        root.addView(findBar,-1,dp(48));
        findBar.setVisibility(View.GONE);
        LinearLayout bottom = row(false);
        root.addView(bottom,-1,dp(58));
        back = button(bottom,R.drawable.ic_back,"Back",this::goBack);
        forward = button(bottom,R.drawable.ic_forward,"Forward",() -> {
            if (atHome.remove(current)) showPage(); else current.goForward();
        });
        ImageButton plus = button(bottom,R.drawable.ic_plus,"New tab",this::newTab);
        plus.setColorFilter(NIGHT);
        plus.setBackground(shape(MINT,16));
        count = label("1",14,CLOUD);
        count.setBackgroundResource(R.drawable.ic_tabs);
        count.setOnClickListener(v -> switcher());
        count.setOnLongClickListener(v -> { close(current); return true; });
        bottom.addView(count,dp(32),dp(32));
        button(bottom,R.drawable.ic_menu,"rav menu",this::menu);
        for (int i=0;i<5;i++) {
            View child = bottom.getChildAt(i);
            LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams)child.getLayoutParams();
            lp.width = lp.height = dp(i==3 ? 34 : 44);
            lp.setMargins(dp(8),0,dp(8),0);
        }
        if (!sessions.startup()) newTab();
        acceptLink(getIntent());
        if (Build.VERSION.SDK_INT >= 33) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
            android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::systemBack);
    }

    private void acceptLink(Intent intent) {
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return;
        Uri url = intent.getData();
        if (url==null || url.getHost()==null || url.getUserInfo()!=null ||
                !("https".equals(url.getScheme()) || "http".equals(url.getScheme()))) return;
        if (!atHome.contains(current)) newTab();
        navigate(url.buildUpon().scheme("https").build().toString());
    }

    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        acceptLink(intent);
    }

    EditText field(String hint) {
        EditText e = new EditText(this);
        e.setBackground(null);
        e.setHint(hint);
        e.setSingleLine();
        e.setTextColor(CLOUD);
        e.setHintTextColor(0xffb2bfd6);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        e.setImeOptions(EditorInfo.IME_ACTION_GO);
        e.setOnEditorActionListener((v,id,event) -> {
            if (event == null || event.getAction()==KeyEvent.ACTION_DOWN) {
                String value = v.getText().toString().trim();
                if (!value.isEmpty()) {
                    if (v!=address) v.setText("");
                    navigate(destination(value));
                }
            }
            return true;
        });
        return e;
    }

    String destination(String s) {
        String host = s.replaceFirst("(?i)^https?://","");
        if (!host.contains(" ") && (host.contains(".") || host.startsWith("localhost")))
            return "https://" + host;
        String engine = prefs.getString("engine","DuckDuckGo");
        return engines.optString(engine,"https://duckduckgo.com/?q=") + Uri.encode(s);
    }

    void buildHome() {
        FrameLayout layer = new FrameLayout(this);
        home = layer;
        layer.setBackgroundColor(0xff0c1830);
        ImageView bg = new ImageView(this);
        bg.setScaleType(ImageView.ScaleType.CENTER_CROP);
        try (InputStream stream = getAssets().open("aurora.png")) {
            bg.setImageBitmap(BitmapFactory.decodeStream(stream));
        } catch (IOException e) { throw new IllegalStateException(e); }
        layer.addView(bg,-1,-1);
        bg.setVisibility(prefs.getBoolean("scenic",true) ? View.VISIBLE : View.INVISIBLE);
        ScrollView scroller = new ScrollView(this);
        scroller.setFillViewport(true);
        layer.addView(scroller,-1,-1);
        LinearLayout group = row(true);
        group.setPadding(0,dp(12),0,dp(70));
        scroller.addView(group,-1,-2);
        LinearLayout brand = row(false);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.mark);
        brand.addView(logo,dp(48),dp(48));
        TextView word = label("rav",46,Color.WHITE);
        word.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        word.setLetterSpacing(-0.02f);
        word.setPadding(dp(10),0,0,dp(5));
        brand.addView(word);
        group.addView(brand);
        EditText search = field("Search the web or enter a URL");
        search.setBackground(shape(0xf8f8fbff,29));
        search.setTextColor(NIGHT);
        search.setTextSize(15);
        search.setHintTextColor(0xff51627d);
        search.setPadding(dp(17),0,dp(17),0);
        Drawable glass = getDrawable(R.drawable.ic_search).mutate();
        glass.setTint(0xff405471);
        search.setCompoundDrawablesWithIntrinsicBounds(glass,null,null,null);
        search.setCompoundDrawablePadding(dp(10));
        LinearLayout.LayoutParams bounds = new LinearLayout.LayoutParams(-1,dp(54));
        bounds.setMargins(dp(20),dp(18),dp(20),dp(18));
        group.addView(search,bounds);
        GridLayout tiles = new GridLayout(this);
        int width = getResources().getConfiguration().screenWidthDp;
        tiles.setColumnCount(width >= 530 ? 6 : 3);
        group.addView(tiles,-2,-2);
        for (int i=0;i<=sites.length();i++) {
            JSONArray site = sites.optJSONArray(i);
            final int index = i;
            TextView tile = label(site==null ? "Add" : site.optString(0),11,Color.WHITE);
            int res = site==null ? R.drawable.ic_plus : getResources().getIdentifier(
                "ic_"+site.optString(2),"drawable",getPackageName());
            Drawable glyph = getDrawable(res).mutate();
            glyph.setTint(site==null ? MINT : Color.parseColor(site.optString(3)));
            tile.setCompoundDrawablesWithIntrinsicBounds(null,glyph,null,null);
            tile.setCompoundDrawablePadding(dp(7));
            tile.setPadding(dp(2),dp(11),dp(2),dp(8));
            GradientDrawable tileBg = shape(0xcc0c1a34,16);
            tileBg.setStroke(dp(1),0x37ffffff);
            tile.setBackground(tileBg);
            tile.setOnClickListener(v -> {
                if (site==null) addSite(); else navigate(site.optString(1));
            });
            if (site!=null) tile.setOnLongClickListener(v -> {
                new AlertDialog.Builder(this).setTitle("Remove "+site.optString(0)+"?")
                    .setPositiveButton("Remove",(d,n) -> { sites.remove(index); saveSites(); })
                    .setNegativeButton("Cancel",null).show();
                return true;
            });
            GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
            lp.width = dp(width < 340 ? 72 : 78);
            lp.height = dp(68);
            lp.setMargins(dp(4),dp(4),dp(4),dp(4));
            tiles.addView(tile,lp);
        }
        ImageButton edit = new ImageButton(this);
        edit.setBackground(shape(0xaa111921,22));
        edit.setImageResource(R.drawable.ic_edit);
        edit.setContentDescription("Toggle wallpaper");
        edit.setOnClickListener(v -> {
            boolean show = bg.getVisibility()!=View.VISIBLE;
            bg.setVisibility(show ? View.VISIBLE : View.INVISIBLE);
            prefs.edit().putBoolean("scenic", show).apply();
        });
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(dp(42),dp(42),Gravity.END|Gravity.BOTTOM);
        corner.setMargins(0,0,dp(14),dp(14));
        layer.addView(edit,corner);
    }

    public void onConfigurationChanged(android.content.res.Configuration config) {
        super.onConfigurationChanged(config);
        buildHome();
        if (atHome.contains(current)) showHome();
    }

    void addSite() {
        LinearLayout box = row(true);
        box.setPadding(dp(18),dp(6),dp(18),0);
        EditText name = new EditText(this), link = new EditText(this);
        name.setHint("Name");
        link.setHint("Website address");
        box.addView(name,-1,-2);
        box.addView(link,-1,-2);
        new AlertDialog.Builder(this).setTitle("Add shortcut").setView(box)
            .setPositiveButton("Add",(d,n) -> {
                String url = link.getText().toString().trim();
                if (url.isEmpty()) return;
                JSONArray next = new JSONArray();
                next.put(new JSONArray().put(name.length()==0 ? url : name.getText().toString())
                    .put(destination(url)).put("globe").put("#92f4da"));
                for (int i=0;i<sites.length();i++) next.put(sites.opt(i));
                sites=next;
                saveSites();
            }).setNegativeButton("Cancel",null).show();
    }

    void saveSites() {
        prefs.edit().putString("sites",sites.toString()).apply();
        buildHome();
        showHome();
    }

    void newTab() {
        select(createTab());
    }

    WebView createTab() {
        WebView w = new WebView(this);
        WebSettings settings = w.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBuiltInZoomControls(true);
        settings.setDisplayZoomControls(false);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(w,false);
        w.setDownloadListener((url,agent,disposition,type,length) -> files.download(w,url,disposition,type));
        w.setOnLongClickListener(v -> linkMenu(w));
        w.setWebViewClient(new WebViewClient() {
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return !"https".equalsIgnoreCase(req.getUrl().getScheme());
            }
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                String host = req.getUrl().getHost();
                if (host == null) return null;
                host = host.toLowerCase(Locale.ROOT);
                while (!host.isEmpty()) {
                    if (blocked.contains(host)) return new WebResourceResponse("text/plain","UTF-8",
                        new ByteArrayInputStream(new byte[0]));
                    int dot = host.indexOf('.');
                    if (dot < 0) break;
                    host = host.substring(dot+1);
                }
                return null;
            }
            public void onPageStarted(WebView v,String url,Bitmap icon) {
                files.cancel(v);
                if (v == current && !atHome.contains(v)) {
                    address.setText(url);
                    refresh();
                }
            }
            public void doUpdateVisitedHistory(WebView v,String url,boolean reload) {
                sessions.changed();
                if (v == current) refresh();
            }
            public void onPageFinished(WebView v,String url) {
                sessions.changed();
                if (url!=null && url.startsWith("https://")) {
                    history.remove(url);
                    history.put(url,v.getTitle()==null ? url : v.getTitle());
                    if (history.size()>500) history.remove(history.keySet().iterator().next());
                }
                if (v == current) refresh();
            }
        });
        w.setWebChromeClient(new WebChromeClient() {
            public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> cb,FileChooserParams params) {
                return files.choose(view,cb,params);
            }
            public void onShowCustomView(View v, CustomViewCallback done) {
                if (w!=current || atHome.contains(w) || video!=null) {
                    done.onCustomViewHidden();
                    return;
                }
                video = v;
                videoCallback = done;
                addContentView(video,new FrameLayout.LayoutParams(-1,-1));
                root.setVisibility(View.INVISIBLE);
                if (Build.VERSION.SDK_INT>=30) getWindow().getInsetsController().hide(WindowInsets.Type.systemBars());
            }
            public void onHideCustomView() { if (w==current) exitVideo(); }
            public void onProgressChanged(WebView v,int p) {
                if (v==current && !atHome.contains(v)) loading(p);
            }
        });
        tabs.add(w);
        atHome.add(w);
        return w;
    }

    void loading(int p) {
        progress.setProgress(p==100 ? 0 : p);
        reload.setImageResource(p==100 ? R.drawable.ic_reload : R.drawable.ic_close);
    }

    String url() {
        return atHome.contains(current) || current.getUrl()==null ? "" : current.getUrl();
    }

    void refresh() {
        boolean start = atHome.contains(current);
        if (!address.hasFocus()) address.setText(url());
        count.setText(String.valueOf(tabs.size()));
        count.setContentDescription(tabs.size()+(tabs.size()==1 ? " tab" : " tabs")+". Hold to close tab");
        bookmark.setColorFilter(bookmarks.has(url()) ? MINT : CLOUD);
        bookmark.setVisibility(url().startsWith("https://") ? View.VISIBLE : View.GONE);
        reload.setEnabled(!start);
        reload.setAlpha(start ? .4f : 1f);
        back.setEnabled(!start);
        forward.setEnabled(start ? current.getUrl()!=null : current.canGoForward());
        back.setAlpha(back.isEnabled() ? 1f : .4f);
        forward.setAlpha(forward.isEnabled() ? 1f : .4f);
        loading(start ? 100 : current.getProgress());
    }

    void hideKeys() {
        root.requestFocus();
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(root.getWindowToken(),0);
    }

    void select(WebView w) {
        exitVideo();
        endFind();
        current=w;
        String pending = sessions.take(w);
        if (pending.isEmpty()) showPage(); else navigate(pending);
        sessions.changed();
    }

    void showPage() {
        sessions.changed();
        hideKeys();
        content.removeAllViews();
        content.addView(atHome.contains(current) ? home : current,-1,-1);
        refresh();
    }

    void showHome() {
        endFind();
        current.stopLoading();
        atHome.add(current);
        showPage();
    }

    void navigate(String url) {
        if (!url.startsWith("https://")) return;
        endFind();
        atHome.remove(current);
        showPage();
        current.loadUrl(url);
        address.setText(url);
    }

    void close(WebView w) {
        int index=tabs.indexOf(w);
        if (index<0) return;
        String saved = sessions.url(w);
        sessions.take(w);
        files.cancel(w);
        desktopTabs.remove(w);
        if (!saved.isEmpty()) {
            closed.push(saved);
            if (closed.size()>25) closed.removeLast();
        }
        tabs.remove(index);
        atHome.remove(w);
        if (w==current) {
            content.removeAllViews();
            current=null;
            if (tabs.isEmpty()) newTab(); else select(tabs.get(Math.min(index,tabs.size()-1)));
        }
        w.destroy();
        sessions.changed();
        refresh();
    }

    void switcher() {
        LinearLayout list = row(true);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(list,-1,-2);
        LinearLayout container = row(true);
        EditText search = new EditText(this);
        search.setHint("Search tabs");
        search.setSingleLine();
        search.setPadding(dp(20),dp(10),dp(20),dp(10));
        container.addView(search,-1,-2);
        container.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("rav   /   Tabs")
            .setView(container).setPositiveButton("New tab",(d,n) -> newTab()).create();
        for (WebView w: tabs) {
            LinearLayout line = row(false);
            String title = sessions.title(w);
            line.setTag((title+" "+sessions.url(w)).toLowerCase(Locale.ROOT));
            TextView name = label(title,16,w==current ? MINT : CLOUD);
            name.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
            name.setPadding(dp(20),0,0,0);
            name.setOnClickListener(v -> {dialog.dismiss(); select(w);});
            line.addView(name,new LinearLayout.LayoutParams(0,dp(52),1));
            button(line,R.drawable.ic_close,"Close tab",() -> {dialog.dismiss(); close(w);});
            list.addView(line,-1,-2);
        }
        search.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(android.text.Editable text) {
                String term = text.toString().toLowerCase(Locale.ROOT);
                for (int i=0;i<list.getChildCount();i++) {
                    View item=list.getChildAt(i);
                    item.setVisibility(item.getTag().toString().contains(term) ? View.VISIBLE : View.GONE);
                }
            }
        });
        dialog.show();
    }

    void mark() {
        String url=url();
        if (url.isEmpty()) return;
        try {
            if (bookmarks.has(url)) bookmarks.remove(url);
            else bookmarks.put(url,current.getTitle()==null ? url : current.getTitle());
        } catch (JSONException e) { throw new IllegalArgumentException(e); }
        prefs.edit().putString("bookmarks",bookmarks.toString()).apply();
        refresh();
        Toast.makeText(this,bookmarks.has(url) ? "Bookmark saved" : "Bookmark removed",Toast.LENGTH_SHORT).show();
    }

    void library(boolean saved) {
        ArrayList<String> keys=new ArrayList<>();
        if (saved) {
            Iterator<String> it=bookmarks.keys();
            while (it.hasNext()) keys.add(it.next());
        } else keys.addAll(history.keySet());
        Collections.reverse(keys);
        String[] labels=new String[keys.size()];
        for(int i=0;i<keys.size();i++) {
            String url=keys.get(i);
            labels[i]=(saved ? bookmarks.optString(url) : history.get(url))+"\n"+Uri.parse(url).getHost();
        }
        AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle(saved ? "Bookmarks" : "Session history");
        if (keys.isEmpty()) dialog.setMessage(saved ? "Star a page to save it here." : "No pages visited yet.");
        else dialog.setItems(labels,(d,i) -> navigate(keys.get(i)));
        if (!saved) dialog.setNeutralButton("Clear list",(d,i) -> {history.clear(); closed.clear();});
        dialog.setNegativeButton("Done",null).show();
    }

    void endFind() {
        if (current!=null) current.clearMatches();
        findBar.setVisibility(View.GONE);
        hideKeys();
    }

    boolean linkMenu(WebView web) {
        WebView.HitTestResult hit = web.getHitTestResult();
        String target = hit.getExtra();
        if ((hit.getType()!=WebView.HitTestResult.SRC_ANCHOR_TYPE &&
             hit.getType()!=WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE) ||
             target==null || !target.startsWith("https://")) return false;
        new AlertDialog.Builder(this).setTitle(Uri.parse(target).getHost())
            .setItems(new String[]{"Open in new tab","Copy link","Share link"},(d,index) -> {
                if (index==0) { newTab(); navigate(target); }
                if (index==1) getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("rav",target));
                if (index==2) startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND)
                    .setType("text/plain").putExtra(Intent.EXTRA_TEXT,target),"Share link"));
            }).show();
        return true;
    }

    void exitVideo() {
        if (video==null) return;
        ((ViewGroup)video.getParent()).removeView(video);
        video=null;
        root.setVisibility(View.VISIBLE);
        if (Build.VERSION.SDK_INT>=30) getWindow().getInsetsController().show(WindowInsets.Type.systemBars());
        videoCallback.onCustomViewHidden();
        videoCallback=null;
    }

    void preferences() {
        LinearLayout controls = row(true);
        controls.setPadding(dp(24),dp(12),dp(24),dp(12));
        ArrayList<String> choices = new ArrayList<>();
        for (Iterator<String> it=engines.keys();it.hasNext();) choices.add(it.next());
        controls.addView(label("Search engine",15,MINT),-1,-2);
        Spinner engine = new Spinner(this);
        engine.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,choices));
        engine.setSelection(choices.indexOf(prefs.getString("engine","DuckDuckGo")));
        controls.addView(engine,-1,dp(52));
        CheckBox restore = new CheckBox(this);
        restore.setText("Restore tabs on startup");
        restore.setChecked(sessions.resume);
        controls.addView(restore,-1,-2);
        TextView detail = label("Saves URLs and titles locally. Turning this off deletes the automatic snapshot. Named workspaces stay saved.",14,CLOUD);
        detail.setSingleLine(false);
        detail.setGravity(Gravity.START);
        controls.addView(detail,-1,-2);
        Button clear = new Button(this);
        clear.setText("Clear browsing data");
        clear.setAllCaps(false);
        clear.setOnClickListener(v -> new AlertDialog.Builder(this).setTitle("Clear browsing data?")
            .setMessage("Remove cookies, WebView cache, web storage and session lists? This can sign you out. Open tabs and saved links remain.")
            .setPositiveButton("Clear",(d,n) -> {
                CookieManager.getInstance().removeAllCookies(null);
                WebStorage.getInstance().deleteAllData();
                current.clearCache(true);
                history.clear();
                closed.clear();
                for (WebView tab: tabs) tab.clearHistory();
            }).setNegativeButton("Cancel",null).show());
        controls.addView(clear,-1,-2);
        new AlertDialog.Builder(this).setTitle("Settings").setView(controls)
            .setPositiveButton("Save",(d,n) -> {
                prefs.edit().putString("engine",engine.getSelectedItem().toString()).apply();
                sessions.toggle(restore.isChecked());
            }).setNegativeButton("Cancel",null).show();
    }

    void toggleDesktop() {
        WebSettings s = current.getSettings();
        if (desktopTabs.remove(current)) s.setUserAgentString(null);
        else {
            desktopTabs.add(current);
            s.setUserAgentString(WebSettings.getDefaultUserAgent(this)
                .replaceFirst("[(][^)]*[)]","(X11; Linux x86_64)").replace(" Mobile",""));
        }
        current.reload();
    }

    void menu() {
        String[] choices={"New tab","Reopen closed tab","Bookmarks","Session history","Find on page",
            "Share page","Copy link","Close tab","Workspaces","Downloads",
            desktopTabs.contains(current) ? "Mobile site" : "Desktop site","Print / Save PDF","Settings"};
        new AlertDialog.Builder(this).setTitle("rav").setItems(choices,(d,i) -> {
            if (((i>=4 && i<=6) || i==10 || i==11) && url().isEmpty()) {
                Toast.makeText(this,"Open a website first",Toast.LENGTH_SHORT).show();
                return;
            }
            switch(i) {
                case 0: newTab(); break;
                case 1:
                    if (!closed.isEmpty()) {newTab(); navigate(closed.pop());}
                    else Toast.makeText(this,"No closed pages",Toast.LENGTH_SHORT).show();
                    break;
                case 2: library(true); break;
                case 3: library(false); break;
                case 4:
                    findBar.setVisibility(View.VISIBLE);
                    query.requestFocus();
                    query.selectAll();
                    query.postDelayed(() -> getSystemService(InputMethodManager.class)
                        .showSoftInput(query,InputMethodManager.SHOW_IMPLICIT),150);
                    break;
                case 5:
                    startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND)
                        .setType("text/plain").putExtra(Intent.EXTRA_TEXT,url()),"Share page"));
                    break;
                case 6: getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("rav",url())); break;
                case 7: close(current); break;
                case 8: sessions.show(); break;
                case 9:
                    try { startActivity(new Intent(DownloadManager.ACTION_VIEW_DOWNLOADS)); }
                    catch (ActivityNotFoundException e) { Toast.makeText(this,"Open Downloads in Files",Toast.LENGTH_SHORT).show(); }
                    break;
                case 10: toggleDesktop(); break;
                case 11:
                    getSystemService(android.print.PrintManager.class).print("rav page",
                        current.createPrintDocumentAdapter("rav page"),null);
                    break;
                case 12: preferences(); break;
            }
        }).show();
    }

    void goBack() {
        if (current.canGoBack()) current.goBack(); else showHome();
    }

    void systemBack() {
        if (video!=null) exitVideo();
        else if (findBar.isShown()) endFind();
        else if (!atHome.contains(current)) goBack();
        else if (tabs.size()>1) close(current);
        else moveTaskToBack(true);
    }

    public void onBackPressed() { systemBack(); }

    protected void onActivityResult(int code,int status,Intent data) {
        if (code==BrowserFiles.PICK_DOCUMENT) files.result(status,data);
        else super.onActivityResult(code,status,data);
    }

    protected void onStop() {
        sessions.checkpoint();
        super.onStop();
    }

    protected void onDestroy() {
        sessions.stop();
        exitVideo();
        files.cancel(current);
        content.removeAllViews();
        for (WebView w:tabs) w.destroy();
        super.onDestroy();
    }
}
