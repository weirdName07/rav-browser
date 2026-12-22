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
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewOutcomeReceiver;
import androidx.webkit.WebViewStartUpResult;
import androidx.webkit.WebViewStartupException;
import androidx.webkit.WebViewStartUpConfig;
import org.json.*;
import java.io.*;
import java.util.*;

public class Browser extends Activity {
    static final int NIGHT = 0xff111621, PANEL = 0xff202b3d, MINT = 0xff92f4da, CLOUD = 0xffe1e7f3;
    String adScript;
    final ArrayList<Tab> tabs = new ArrayList<>();
    final ArrayDeque<String> closed = new ArrayDeque<>();
    final LinkedHashMap<String,String> history = new LinkedHashMap<>();
    TabDeck deck;
    Bitmap wallpaper;
    ImageView backdrop;
    SharedPreferences prefs;
    FrameLayout content;
    LinearLayout root, findBar;
    View home;
    EditText address, query, homeSearch;
    ImageButton bookmark, reload, back, forward;
    TextView count;
    ProgressBar progress;
    Tab current;
    boolean loading;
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
        b.setBackground(Sheet.ripple(this,Color.TRANSPARENT,18));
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
            adScript = read("adblock.js");
            engines = new JSONObject(read("search.json"));
            sites = new JSONArray(prefs.getString("sites", read("sites.json")));
            bookmarks = new JSONObject(prefs.getString("bookmarks", "{}"));
        } catch (Exception e) { throw new IllegalStateException(e); }
        sessions = new Sessions(this);
        deck = new TabDeck(this);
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
            if (loading) current.web.stopLoading(); else current.web.reload();
        });
        progress = new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        progress.setProgressTintList(android.content.res.ColorStateList.valueOf(MINT));
        root.addView(progress,-1,dp(2));
        content = new FrameLayout(this);
        root.addView(content,new LinearLayout.LayoutParams(-1,0,1));
        buildHome();
        new Thread(() -> {
            try (InputStream stream = getAssets().open("aurora.png")) {
                Bitmap decoded=BitmapFactory.decodeStream(stream);
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    wallpaper=decoded;
                    backdrop.setImageBitmap(decoded);
                    deck.refresh();
                });
            } catch (IOException ignored) { /* Solid background remains available. */ }
        },"rav-wallpaper").start();
        findBar = row(false);
        query = field("Find on page");
        query.setOnEditorActionListener((v,id,e) -> {
            current.web.findAllAsync(v.getText().toString());
            hideKeys();
            return true;
        });
        findBar.addView(query,new LinearLayout.LayoutParams(0,-1,1));
        button(findBar,R.drawable.ic_up,"Previous match",() -> current.web.findNext(false));
        button(findBar,R.drawable.ic_down,"Next match",() -> current.web.findNext(true));
        button(findBar,R.drawable.ic_close,"Close find",this::endFind);
        root.addView(findBar,-1,dp(48));
        findBar.setVisibility(View.GONE);
        LinearLayout bottom = new LinearLayout(this) {
            float x, y;
            public boolean onInterceptTouchEvent(MotionEvent event) {
                if (event.getActionMasked()==MotionEvent.ACTION_DOWN) {
                    x=event.getX();
                    y=event.getY();
                }
                return event.getActionMasked()==MotionEvent.ACTION_MOVE &&
                    Math.abs(event.getX()-x)>dp(16) && Math.abs(event.getX()-x)>2*Math.abs(event.getY()-y);
            }
            public boolean onTouchEvent(MotionEvent event) {
                float dx=event.getX()-x;
                if (event.getActionMasked()==MotionEvent.ACTION_UP && Math.abs(dx)>dp(44)
                        && Math.abs(dx)>Math.abs(event.getY()-y) && tabs.size()>1) {
                    int next=tabs.indexOf(current)+(dx<0 ? 1 : -1);
                    select(tabs.get(Math.floorMod(next,tabs.size())));
                }
                return true;
            }
        };
        bottom.setGravity(Gravity.CENTER);
        root.addView(bottom,-1,dp(58));
        back = button(bottom,R.drawable.ic_back,"Back",this::goBack);
        forward = button(bottom,R.drawable.ic_forward,"Forward",() -> {
            if (current.home) { current.home=false; showPage(); } else current.web.goForward();
        });
        ImageButton plus = button(bottom,R.drawable.ic_plus,"New tab",this::newTab);
        plus.setColorFilter(NIGHT);
        plus.setBackground(Sheet.ripple(this,MINT,17));
        count = label("1",14,CLOUD);
        GradientDrawable counter=shape(0xff1d2a3d,13);
        counter.setStroke(dp(1),0xff41566c);
        count.setBackground(counter);
        count.setForeground(Sheet.ripple(this,Color.TRANSPARENT,13));
        count.setTypeface(Typeface.DEFAULT_BOLD);
        count.setOnClickListener(v -> deck.show());
        count.setOnLongClickListener(v -> { close(current); return true; });
        bottom.addView(count,dp(32),dp(32));
        button(bottom,R.drawable.ic_menu,"rav menu",this::menu);
        for (int i=0;i<5;i++) {
            View child = bottom.getChildAt(i);
            LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams)child.getLayoutParams();
            lp.width = lp.height = dp(i==3 ? 40 : 46);
            int gap=dp(Math.max(0,Math.min(18,(getResources().getConfiguration().screenWidthDp-236)/10)));
            lp.setMargins(gap,0,gap,0);
        }
        if (!sessions.startup()) newTab();
        acceptLink(getIntent());
        // Let the first frame render before starting the process-wide WebView engine.
        if (current.web==null) root.postOnAnimationDelayed(() -> {
            if (isDestroyed() || isFinishing() || current.web!=null) return;
            WebViewStartUpConfig config=new WebViewStartUpConfig.Builder(
                task -> new Thread(task,"rav-web-start").start()).build();
            WebViewOutcomeReceiver<WebViewStartUpResult,WebViewStartupException> ready=result -> {};
            WebViewCompat.startUpWebView(getApplicationContext(),config,ready);
        },200);
        if (Build.VERSION.SDK_INT >= 33) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
            android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::systemBack);
    }

    private void acceptLink(Intent intent) {
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return;
        Uri url = intent.getData();
        if (url==null || url.getHost()==null || url.getUserInfo()!=null ||
                !("https".equals(url.getScheme()) || "http".equals(url.getScheme()))) return;
        deck.hide();
        if (!current.home) newTab();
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
        backdrop=bg;
        bg.setImageBitmap(wallpaper);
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
        if (homeSearch!=null) search.setText(homeSearch.getText());
        homeSearch=search;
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
            tile.setForeground(Sheet.ripple(this,Color.TRANSPARENT,16));
            tile.setOnClickListener(v -> {
                if (site==null) addSite(); else navigate(site.optString(1));
            });
            if (site!=null) tile.setOnLongClickListener(v -> {
                new Sheet(this).setTitle("Remove "+site.optString(0)+"?")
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
        edit.setBackground(Sheet.ripple(this,0xaa111921,22));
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
        boolean showing=deck.showing();
        deck.hide();
        buildHome();
        if (current.home) showPage();
        if (showing) deck.show();
    }

    void addSite() {
        LinearLayout box = row(true);
        box.setPadding(dp(18),dp(6),dp(18),0);
        EditText name = new EditText(this), link = new EditText(this);
        Sheet.input(this,name);
        Sheet.input(this,link);
        name.setHint("Name");
        link.setHint("Website address");
        box.addView(name,-1,-2);
        box.addView(new View(this),-1,dp(8));
        box.addView(link,-1,-2);
        new Sheet(this).setTitle("Add shortcut").setView(box)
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

    Tab createTab() {
        Tab tab=new Tab();
        tabs.add(tab);
        return tab;
    }

    void ensureRenderer(Tab tab) {
        if (tab.web!=null) return;
        WebView w = tab.web = new WebView(this);
        WebSettings settings = w.getSettings();
        settings.setJavaScriptEnabled(true);
        tab.adblock = new AdBlock(w, adScript);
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
                return tab.adblock.intercept(req);
            }
            public void onPageStarted(WebView v,String url,Bitmap icon) {
                files.cancel(v);
                deck.forget(tab);
                if (tab==current && !tab.home) refresh();
            }
            public void doUpdateVisitedHistory(WebView v,String url,boolean reload) {
                sessions.changed();
                if (tab==current) refresh();
            }
            public void onPageFinished(WebView v,String url) {
                tab.adblock.finished();
                sessions.changed();
                if (url!=null && url.startsWith("https://")) {
                    history.remove(url);
                    history.put(url,v.getTitle()==null ? url : v.getTitle());
                    if (history.size()>500) history.remove(history.keySet().iterator().next());
                }
                if (tab==current) {
                    refresh();
                    w.postDelayed(() -> deck.capture(tab),200);
                }
                deck.refresh();
            }
        });
        w.setWebChromeClient(new WebChromeClient() {
            public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> cb,FileChooserParams params) {
                return files.choose(view,cb,params);
            }
            public void onShowCustomView(View v, CustomViewCallback done) {
                if (tab!=current || tab.home || deck.showing() || video!=null) {
                    done.onCustomViewHidden();
                    return;
                }
                video = v;
                videoCallback = done;
                addContentView(video,new FrameLayout.LayoutParams(-1,-1));
                root.setVisibility(View.INVISIBLE);
                if (Build.VERSION.SDK_INT>=30) getWindow().getInsetsController().hide(WindowInsets.Type.systemBars());
            }
            public void onHideCustomView() { if (tab==current) exitVideo(); }
            public void onProgressChanged(WebView v,int p) {
                if (tab==current && !tab.home) loading(p);
            }
        });
    }

    void loading(int p) {
        progress.setProgress(p==100 ? 0 : p);
        if (loading==(p<100)) return;
        loading=p<100;
        reload.setImageResource(p==100 ? R.drawable.ic_reload : R.drawable.ic_close);
    }

    String url() {
        return current.url();
    }

    void refresh() {
        boolean start=current.home;
        String url=url();
        if (!address.hasFocus() && !TextUtils.equals(address.getText(),url)) address.setText(url);
        String n=String.valueOf(tabs.size());
        if (!TextUtils.equals(count.getText(),n) || count.getContentDescription()==null) {
            count.setText(n);
            count.setContentDescription(n+(tabs.size()==1 ? " tab" : " tabs")+". Hold to close tab");
        }
        bookmark.setColorFilter(bookmarks.has(url) ? MINT : CLOUD);
        bookmark.setVisibility(url.startsWith("https://") ? View.VISIBLE : View.GONE);
        reload.setEnabled(!start);
        reload.setAlpha(start ? .4f : 1f);
        back.setEnabled(!start);
        forward.setEnabled(current.web!=null && (start ? current.web.getUrl()!=null : current.web.canGoForward()));
        back.setAlpha(back.isEnabled() ? 1f : .4f);
        forward.setAlpha(forward.isEnabled() ? 1f : .4f);
        loading(start ? 100 : current.web.getProgress());
    }

    void hideKeys() {
        root.requestFocus();
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(root.getWindowToken(),0);
    }

    void select(Tab tab) {
        exitVideo();
        endFind();
        if (current!=tab) {
            deck.capture(current);
            if (current!=null && current.home) current.draft=homeSearch.getText().toString();
            homeSearch.setText(tab.draft);
        }
        current=tab;
        String pending=tab.pendingUrl;
        tab.pendingUrl=tab.pendingTitle="";
        if (pending.isEmpty()) showPage(); else navigate(pending);
    }

    void showPage() {
        sessions.changed();
        if (!deck.showing() && !root.isFocused()) hideKeys();
        View next=current.home ? home : current.web;
        if (content.getChildAt(0)!=next) {
            content.removeAllViews();
            content.addView(next,-1,-1);
        }
        refresh();
    }

    void showHome() {
        endFind();
        if (current.web!=null) current.web.stopLoading();
        current.home=true;
        deck.forget(current);
        showPage();
    }

    void navigate(String url) {
        if (!url.startsWith("https://")) return;
        endFind();
        ensureRenderer(current);
        current.home=false;
        current.draft="";
        homeSearch.setText("");
        showPage();
        current.web.loadUrl(url);
        address.setText(url);
    }

    void close(Tab tab) {
        int index=tabs.indexOf(tab);
        if (index<0) return;
        String saved=Sessions.safeUrl(tab.url());
        files.cancel(tab.web);
        desktopTabs.remove(tab.web);
        deck.forget(tab);
        if (!saved.isEmpty()) {
            closed.push(saved);
            if (closed.size()>25) closed.removeLast();
        }
        tabs.remove(index);
        if (tab==current) {
            content.removeAllViews();
            current=null;
            if (tabs.isEmpty()) newTab(); else select(tabs.get(Math.min(index,tabs.size()-1)));
        } else {
            sessions.changed();
            refresh();
        }
        if (tab.web!=null) tab.web.destroy();
    }

    void mark() {
        String url=url();
        if (url.isEmpty()) return;
        try {
            if (bookmarks.has(url)) bookmarks.remove(url);
            else bookmarks.put(url,current.title());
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
        Sheet sheet=new Sheet(this).setTitle(saved ? "Bookmarks" : "Session history");
        if (keys.isEmpty()) {
            ImageView icon=new ImageView(this);
            icon.setImageResource(saved ? R.drawable.ic_star : R.drawable.ic_history);
            icon.setColorFilter(MINT);
            icon.setPadding(dp(15),dp(15),dp(15),dp(15));
            icon.setBackground(shape(0xff20403f,24));
            sheet.body.setGravity(Gravity.CENTER_HORIZONTAL);
            sheet.body.addView(icon,dp(64),dp(64));
            TextView empty=label(saved ? "No bookmarks yet" : "No pages visited yet",17,CLOUD);
            sheet.body.addView(empty,-1,dp(44));
            sheet.body.addView(label(saved ? "Star a page to save it here." : "Pages appear here during this session.",14,Sheet.MUTED),-1,-2);
        } else {
            ListView list=new ListView(this);
            list.setDivider(null);
            list.setAdapter(new BaseAdapter() {
                public int getCount() { return keys.size(); }
                public String getItem(int i) { return keys.get(i); }
                public long getItemId(int i) { return i; }
                public View getView(int i,View reuse,ViewGroup parent) {
                    LinearLayout link=(LinearLayout)reuse;
                    if (link==null) {
                        link=row(true);
                        link.setPadding(dp(14),dp(10),dp(14),dp(10));
                        link.setBackground(Sheet.ripple(Browser.this,Sheet.RAISED,14));
                        for (int j=0;j<2;j++) {
                            TextView text=label("",j==0 ? 15 : 13,j==0 ? CLOUD : Sheet.MUTED);
                            text.setGravity(Gravity.START);
                            link.addView(text,-1,-2);
                        }
                    }
                    String url=getItem(i);
                    ((TextView)link.getChildAt(0)).setText(saved ? bookmarks.optString(url) : history.get(url));
                    ((TextView)link.getChildAt(1)).setText(Uri.parse(url).getHost());
                    return link;
                }
            });
            list.setOnItemClickListener((p,v,i,id) -> { sheet.dialog.dismiss(); navigate(keys.get(i)); });
            sheet.card.removeViewAt(1);
            sheet.card.addView(list,new LinearLayout.LayoutParams(-1,-2,1));
            if (!saved) sheet.setNeutralButton("Clear list",(d,i) -> {history.clear(); closed.clear();});
        }
        sheet.setPositiveButton("Done",null).show();
    }

    void endFind() {
        if (findBar.getVisibility()!=View.VISIBLE) return;
        if (current!=null && current.web!=null) current.web.clearMatches();
        findBar.setVisibility(View.GONE);
        hideKeys();
    }

    boolean linkMenu(WebView web) {
        WebView.HitTestResult hit = web.getHitTestResult();
        String target = hit.getExtra();
        if ((hit.getType()!=WebView.HitTestResult.SRC_ANCHOR_TYPE &&
             hit.getType()!=WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE) ||
             target==null || !target.startsWith("https://")) return false;
        Sheet sheet=new Sheet(this).setTitle(Uri.parse(target).getHost());
        LinearLayout group=sheet.group();
        sheet.item(group,R.drawable.ic_newtab,"Open in new tab",null,true,() -> { newTab(); navigate(target); });
        sheet.item(group,R.drawable.ic_copy,"Copy link",null,true,() -> getSystemService(ClipboardManager.class)
            .setPrimaryClip(ClipData.newPlainText("rav",target)));
        sheet.item(group,R.drawable.ic_share,"Share link",null,true,() -> startActivity(Intent.createChooser(
            new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT,target),"Share link")));
        sheet.show();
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
        controls.setPadding(dp(6),dp(4),dp(6),dp(6));
        TextView engine=label(prefs.getString("engine","DuckDuckGo"),15,MINT);
        Sheet.styleButton(this,engine,false);
        engine.setCompoundDrawablesWithIntrinsicBounds(R.drawable.ic_search,0,R.drawable.ic_down,0);
        engine.setOnClickListener(v -> {
            Sheet options=new Sheet(this).setTitle("Search engine");
            LinearLayout list=options.group();
            for (Iterator<String> it=engines.keys();it.hasNext();) {
                String name=it.next();
                options.item(list,name.contentEquals(engine.getText()) ? R.drawable.ic_check : R.drawable.ic_globe,
                    name,null,true,() -> engine.setText(name));
            }
            options.show();
        });
        controls.addView(label("Search engine",14,Sheet.MUTED),-1,dp(32));
        controls.addView(engine,-1,dp(48));
        Switch restore = new Switch(this);
        restore.setTextColor(CLOUD);
        restore.setTextSize(15);
        restore.setThumbTintList(new android.content.res.ColorStateList(
            new int[][]{{android.R.attr.state_checked},{}},new int[]{MINT,Sheet.MUTED}));
        restore.setText("Restore tabs on startup");
        restore.setChecked(sessions.resume);
        controls.addView(restore,-1,dp(58));
        TextView detail = label("Saves URLs and titles locally. Turning this off deletes the automatic snapshot. Named workspaces stay saved.",14,CLOUD);
        detail.setSingleLine(false);
        detail.setGravity(Gravity.START);
        detail.setTextColor(Sheet.MUTED);
        detail.setPadding(0,0,0,dp(16));
        controls.addView(detail,-1,-2);
        TextView clear=label("Clear browsing data",15,CLOUD);
        Sheet.styleButton(this,clear,false);
        clear.setTextColor(0xffffadad);
        clear.setOnClickListener(v -> new Sheet(this).setTitle("Clear browsing data?")
            .setMessage("Remove cookies, WebView cache, web storage and session lists? This can sign you out. Open tabs and saved links remain.")
            .setPositiveButton("Clear",(d,n) -> {
                CookieManager.getInstance().removeAllCookies(null);
                WebStorage.getInstance().deleteAllData();
                ensureRenderer(current);
                current.web.clearCache(true);
                deck.clear();
                history.clear();
                closed.clear();
                for (Tab tab: tabs) if (tab.web!=null) tab.web.clearHistory();
            }).setNegativeButton("Cancel",null).show());
        controls.addView(clear,-1,dp(48));
        new Sheet(this).setTitle("Settings").setView(controls)
            .setPositiveButton("Save",(d,n) -> {
                prefs.edit().putString("engine",engine.getText().toString()).apply();
                sessions.toggle(restore.isChecked());
            }).setNegativeButton("Cancel",null).show();
    }

    void toggleDesktop() {
        WebSettings s = current.web.getSettings();
        if (desktopTabs.remove(current.web)) s.setUserAgentString(null);
        else {
            desktopTabs.add(current.web);
            s.setUserAgentString(WebSettings.getDefaultUserAgent(this)
                .replaceFirst("[(][^)]*[)]","(X11; Linux x86_64)").replace(" Mobile",""));
        }
        current.web.reload();
    }

    void adControls(Tab tab) {
        AdBlock filter=tab.adblock;
        String status=filter.enabled ? "On" : "Paused";
        new Sheet(this).setTitle("Ad blocking")
            .setMessage(status+" in this tab    ·    "+filter.count.get()+" requests blocked")
            .setMessage("Filters known ads and trackers, hides ad slots and skips supported video ads. "
                +"Only network requests are counted. Changes reload this page and apply until you close this tab.")
            .setPositiveButton(filter.enabled ? "Pause for this tab" : "Resume blocking",(d,n) -> {
                if (current==tab && !tab.home) filter.toggle();
            }).setNegativeButton("Cancel",null).show();
    }

    void menu() {
        Sheet sheet=new Sheet(this).setTitle("rav");
        Drawable logo=getDrawable(R.drawable.mark).mutate();
        logo.setBounds(0,0,dp(26),dp(26));
        sheet.title.setCompoundDrawables(logo,null,null,null);
        sheet.title.setCompoundDrawablePadding(dp(10));
        LinearLayout quick=row(false);
        boolean page=!url().isEmpty();
        quickAction(sheet,quick,R.drawable.ic_back,"Back",back);
        quickAction(sheet,quick,R.drawable.ic_forward,"Forward",forward);
        quickAction(sheet,quick,R.drawable.ic_star,"Toggle bookmark",bookmark);
        quickAction(sheet,quick,loading ? R.drawable.ic_close : R.drawable.ic_reload,"Reload or stop",reload);
        quickAction(sheet,quick,R.drawable.ic_tabs,"Show tabs",count);
        sheet.body.addView(quick,-1,dp(62));
        if (page) {
            Tab tab=current;
            AdBlock filter=tab.adblock;
            sheet.item(sheet.group(),filter.enabled ? R.drawable.ic_shield : R.drawable.ic_shieldoff,
                "Ad blocking",filter.enabled ? filter.count.get()+" blocked" : "Paused",true,() -> adControls(tab));
        }
        LinearLayout group=sheet.group();
        sheet.item(group,R.drawable.ic_newtab,"New tab",null,true,this::newTab);
        sheet.item(group,R.drawable.ic_undo,"Reopen closed tab",null,!closed.isEmpty(),() -> {
            newTab();
            navigate(closed.pop());
        });
        sheet.item(group,R.drawable.ic_layers,"Workspaces",null,true,sessions::show);
        group=sheet.group();
        sheet.item(group,R.drawable.ic_book,"Bookmarks",String.valueOf(bookmarks.length()),true,() -> library(true));
        sheet.item(group,R.drawable.ic_history,"Session history",String.valueOf(history.size()),true,() -> library(false));
        sheet.item(group,R.drawable.ic_download,"Downloads",null,true,() -> {
            try { startActivity(new Intent(DownloadManager.ACTION_VIEW_DOWNLOADS)); }
            catch (ActivityNotFoundException e) { Toast.makeText(this,"Open Downloads in Files",Toast.LENGTH_SHORT).show(); }
        });
        sheet.item(group,R.drawable.ic_tune,"Settings",null,true,this::preferences);
        if (page) {
            group=sheet.group();
            sheet.item(group,R.drawable.ic_search,"Find on page",null,true,() -> {
                findBar.setVisibility(View.VISIBLE);
                query.requestFocus();
                query.selectAll();
                query.post(() -> getSystemService(InputMethodManager.class)
                    .showSoftInput(query,InputMethodManager.SHOW_IMPLICIT));
            });
            sheet.item(group,R.drawable.ic_share,"Share page",null,true,() -> startActivity(
                Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain")
                    .putExtra(Intent.EXTRA_TEXT,url()),"Share page")));
            sheet.item(group,R.drawable.ic_copy,"Copy link",null,true,() ->
                getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("rav",url())));
            sheet.item(group,R.drawable.ic_screen,desktopTabs.contains(current.web) ? "Mobile site" : "Desktop site",
                null,true,this::toggleDesktop);
            sheet.item(group,R.drawable.ic_print,"Print / Save PDF",null,true,() ->
                getSystemService(android.print.PrintManager.class).print("rav page",
                    current.web.createPrintDocumentAdapter("rav page"),null));
        }
        sheet.item(sheet.group(),R.drawable.ic_close,"Close tab",null,true,() -> close(current));
        sheet.show();
    }

    void quickAction(Sheet sheet,LinearLayout row,int icon,String label,View target) {
        ImageButton key=button(row,icon,label,() -> {sheet.dialog.dismiss(); target.performClick();});
        boolean enabled=target.isEnabled() && target.getVisibility()==View.VISIBLE;
        key.setBackground(Sheet.ripple(this,Sheet.RAISED,19));
        key.setEnabled(enabled);
        if (!enabled) key.setAlpha(.42f);
        if (target==bookmark && bookmarks.has(url())) key.setColorFilter(MINT);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(48),1);
        lp.setMargins(dp(4),0,dp(4),0);
        key.setLayoutParams(lp);
    }

    void goBack() {
        if (!current.home && current.web.canGoBack()) current.web.goBack(); else showHome();
    }

    void systemBack() {
        if (video!=null) exitVideo();
        else if (deck.showing()) deck.hide();
        else if (findBar.isShown()) endFind();
        else if (!current.home) goBack();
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
        deck.hide();
        deck.clear();
        files.cancel(current.web);
        content.removeAllViews();
        for (Tab tab:tabs) if (tab.web!=null) tab.web.destroy();
        super.onDestroy();
    }
}
