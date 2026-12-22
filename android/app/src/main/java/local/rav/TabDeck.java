package local.rav;

import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.text.*;
import android.util.LruCache;
import android.view.*;
import android.view.animation.DecelerateInterpolator;
import android.widget.*;
import java.util.*;

/** In-memory, viewport-sized previews and a recycled grid of open tabs. */
final class TabDeck {
    private final Browser b;
    private final LruCache<Tab, Bitmap> previews = new LruCache<>(18);
    private final ArrayList<Tab> visible = new ArrayList<>();
    private LinearLayout panel;
    private GridView grid;
    private TextView heading, empty;
    private EditText search;
    private ImageButton mode;
    private boolean compact;
    private final Cards cards = new Cards();

    TabDeck(Browser browser) {
        b=browser;
        compact=b.prefs.getBoolean("compactTabs",false);
    }

    boolean showing() { return panel!=null; }
    void refresh() { if (showing()) filter(); }
    void forget(Tab tab) { tab.previewVersion++; previews.remove(tab); }
    void clear() {
        for (Tab t:b.tabs) t.previewVersion++;
        previews.evictAll();
    }

    void capture(Tab tab) {
        if (tab==null || tab!=b.current || tab.home || tab.web==null || showing() ||
                b.video!=null || !tab.web.isShown() || tab.web.getWidth()==0 || tab.web.getHeight()==0) return;
        int version=++tab.previewVersion;
        String url=tab.url();
        int[] xy=new int[2];
        tab.web.getLocationInWindow(xy);
        int width=tab.web.getWidth();
        int height=Math.min(tab.web.getHeight(),(int)(width*1.22));
        Rect source=new Rect(xy[0],xy[1],xy[0]+width,xy[1]+height);
        Bitmap bitmap=Bitmap.createBitmap(320,Math.max(1,320*height/width),Bitmap.Config.ARGB_8888);
        try {
            PixelCopy.request(b.getWindow(),source,bitmap,status -> {
                if (status==PixelCopy.SUCCESS && !b.isDestroyed() && b.tabs.contains(tab)
                        && version==tab.previewVersion && !tab.home && url.equals(tab.url())) {
                    previews.put(tab,bitmap);
                    if (showing()) cards.notifyDataSetChanged();
                }
            }, b.root.getHandler());
        } catch (IllegalArgumentException ignored) {
            // The activity can lose its drawing surface during rotation.
        }
    }

    void show() {
        if (showing()) return;
        capture(b.current);
        b.endFind();
        panel=b.row(true);
        panel.setGravity(Gravity.TOP);
        panel.setClickable(true);
        panel.setFocusableInTouchMode(true);
        panel.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,
            new int[]{0xff142533,0xff0c121e,0xff101629}));
        panel.setOnApplyWindowInsetsListener((v,i) -> {
            v.setPadding(i.getSystemWindowInsetLeft()+b.dp(15),i.getSystemWindowInsetTop()+b.dp(6),
                         i.getSystemWindowInsetRight()+b.dp(15),i.getSystemWindowInsetBottom()+b.dp(6));
            return i;
        });
        LinearLayout top=b.row(false);
        ImageView logo=new ImageView(b);
        logo.setImageResource(R.drawable.mark);
        top.addView(logo,b.dp(28),b.dp(28));
        heading=b.label("",22,Color.WHITE);
        heading.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        heading.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        heading.setPadding(b.dp(12),0,0,0);
        top.addView(heading,new LinearLayout.LayoutParams(0,b.dp(54),1));
        mode=b.button(top,R.drawable.ic_list,"Change layout",() -> {
            compact=!compact;
            b.prefs.edit().putBoolean("compactTabs",compact).apply();
            layout();
        });
        b.button(top,R.drawable.ic_close,"Done",this::hide);
        panel.addView(top,-1,-2);
        search=new EditText(b);
        Sheet.input(b,search);
        search.setHint("Search tabs");
        search.setBackground(b.shape(0xff202e40,22));
        search.setCompoundDrawablesWithIntrinsicBounds(R.drawable.ic_search,0,0,0);
        search.setCompoundDrawablePadding(b.dp(10));
        search.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
        search.setOnEditorActionListener((v,id,e) -> {
            if (!visible.isEmpty()) open(visible.get(0));
            return true;
        });
        search.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s,int i,int n,int a) {}
            public void onTextChanged(CharSequence s,int i,int n,int a) {}
            public void afterTextChanged(Editable value) { filter(); }
        });
        panel.addView(search,-1,b.dp(48));
        FrameLayout main=new FrameLayout(b);
        grid=new GridView(b);
        grid.setVerticalSpacing(b.dp(12));
        grid.setHorizontalSpacing(b.dp(12));
        grid.setPadding(0,b.dp(16),0,b.dp(12));
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setVerticalScrollBarEnabled(false);
        grid.setSelector(android.R.color.transparent);
        main.addView(grid,-1,-1);
        empty=b.label("No matching tabs",16,Sheet.MUTED);
        main.addView(empty,-1,-1);
        panel.addView(main,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout bar=b.row(false);
        ImageButton history=b.button(bar,R.drawable.ic_history,"Session history",() -> {hide();b.library(false);});
        history.setBackground(Sheet.ripple(b,Sheet.RAISED,18));
        TextView plus=b.label("New tab",16,Browser.NIGHT);
        Sheet.styleButton(b,plus,true);
        plus.setCompoundDrawablesWithIntrinsicBounds(R.drawable.ic_plus,0,0,0);
        plus.setCompoundDrawableTintList(android.content.res.ColorStateList.valueOf(Browser.NIGHT));
        plus.setCompoundDrawablePadding(b.dp(6));
        plus.setPadding(b.dp(16),0,b.dp(20),0);
        plus.setOnClickListener(v -> {b.newTab(); hide();});
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,b.dp(48));
        lp.setMargins(b.dp(18),0,b.dp(18),0);
        bar.addView(plus,lp);
        b.button(bar,R.drawable.ic_layers,"Workspaces",() -> {hide(); b.sessions.show();})
            .setBackground(Sheet.ripple(b,Sheet.RAISED,18));
        panel.addView(bar,-1,b.dp(60));
        b.root.setVisibility(View.INVISIBLE);
        b.addContentView(panel,new ViewGroup.LayoutParams(-1,-1));
        panel.requestApplyInsets();
        panel.requestFocus();
        grid.setAdapter(cards);
        filter();
        layout();
        panel.setAlpha(.82f);
        panel.setTranslationY(b.dp(16));
        panel.animate().alpha(1).translationY(0).setDuration(150).setInterpolator(new DecelerateInterpolator()).start();
    }

    private void layout() {
        int width=b.getResources().getConfiguration().screenWidthDp;
        grid.setNumColumns(compact ? 1 : Math.max(2,width/180));
        mode.setImageResource(compact ? R.drawable.ic_grid : R.drawable.ic_list);
        mode.setContentDescription(compact ? "Grid view" : "List view");
        mode.setTooltipText(mode.getContentDescription());
        cards.notifyDataSetChanged();
        grid.setSelection(Math.max(0,visible.indexOf(b.current)));
    }

    void hide() {
        if (!showing()) return;
        panel.animate().cancel();
        grid.setAdapter(null);
        ((ViewGroup)panel.getParent()).removeView(panel);
        panel=null;
        search=null;
        grid=null;
        heading=empty=null;
        mode=null;
        visible.clear();
        b.root.setVisibility(View.VISIBLE);
        b.hideKeys();
    }

    private void open(Tab tab) {
        if (tab!=b.current) b.select(tab);
        hide();
    }

    private void filter() {
        if (!showing()) return;
        String match=search.getText().toString().toLowerCase(Locale.ROOT).trim();
        visible.clear();
        for (Tab t:b.tabs) {
            if (match.isEmpty() || (t.title()+" "+t.url()).toLowerCase(Locale.ROOT).contains(match)) visible.add(t);
        }
        int n=b.tabs.size();
        heading.setText(n+" "+(n==1 ? "tab" : "tabs"));
        empty.setVisibility(visible.isEmpty() ? View.VISIBLE : View.GONE);
        cards.notifyDataSetChanged();
    }

    private class Cards extends BaseAdapter {
        public int getCount() { return visible.size(); }
        public Tab getItem(int i) { return visible.get(i); }
        public long getItemId(int i) { return i; }
        public View getView(int index, View reuse, ViewGroup parent) {
            Card card=reuse instanceof Card ? (Card)reuse : new Card();
            card.bind(getItem(index));
            return card;
        }
    }

    private class Card extends LinearLayout {
        final TextView title;
        final ImageView favicon, cover, emblem;
        final FrameLayout preview;
        Tab tab;
        Card() {
            super(b);
            setOrientation(VERTICAL);
            setPadding(b.dp(3),b.dp(2),b.dp(3),b.dp(3));
            LinearLayout line=b.row(false);
            favicon=new ImageView(b);
            LinearLayout.LayoutParams fl=new LinearLayout.LayoutParams(b.dp(17),b.dp(17));
            fl.setMargins(b.dp(8),0,b.dp(7),0);
            line.addView(favicon,fl);
            title=b.label("",13,Browser.CLOUD);
            title.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
            line.addView(title,new LinearLayout.LayoutParams(0,-1,1));
            ImageButton close=b.button(line,R.drawable.ic_close,"Close tab",() -> {
                b.close(tab);
                filter();
                if (b.tabs.size()==1 && b.current.home && b.current.pendingUrl.isEmpty()) hide();
            });
            close.setPadding(b.dp(13),b.dp(13),b.dp(13),b.dp(13));
            close.setScaleType(ImageView.ScaleType.FIT_CENTER);
            close.setLayoutParams(new LinearLayout.LayoutParams(b.dp(44),b.dp(46)));
            addView(line,-1,b.dp(46));
            preview=new FrameLayout(b) {
                private final Path mask=new Path();
                protected void onSizeChanged(int width,int height,int oldWidth,int oldHeight) {
                    super.onSizeChanged(width,height,oldWidth,oldHeight);
                    mask.rewind();
                    mask.addRoundRect(0,0,width,height,b.dp(15),b.dp(15),Path.Direction.CW);
                }
                protected void dispatchDraw(Canvas canvas) {
                    int save=canvas.save();
                    canvas.clipPath(mask);
                    super.dispatchDraw(canvas);
                    canvas.restoreToCount(save);
                }
            };
            preview.setBackground(b.shape(0xff101927,15));
            cover=new ImageView(b);
            cover.setScaleType(ImageView.ScaleType.CENTER_CROP);
            preview.addView(cover,-1,-1);
            emblem=new ImageView(b);
            preview.addView(emblem,new FrameLayout.LayoutParams(b.dp(38),b.dp(38),Gravity.CENTER));
            addView(preview,new LinearLayout.LayoutParams(-1,0,1));
            setOnClickListener(v -> open(tab));
            setForeground(Sheet.ripple(b,Color.TRANSPARENT,19));
        }

        void bind(Tab t) {
            tab=t;
            boolean active=t==b.current;
            GradientDrawable tile=b.shape(active ? 0xff244540 : Sheet.RAISED,19);
            tile.setStroke(b.dp(active ? 2 : 1),active ? Browser.MINT : 0xff344355);
            setBackground(tile);
            setLayoutParams(new AbsListView.LayoutParams(-1,b.dp(compact ? 56 : 229)));
            setGravity(Gravity.CENTER_VERTICAL);
            title.setText(t.title());
            title.setTextColor(active ? Browser.MINT : Browser.CLOUD);
            setContentDescription("Open "+t.title()+(active ? ", active" : ""));
            Bitmap fav=t.web==null ? null : t.web.getFavicon();
            boolean home=t.url().isEmpty();
            if (home) favicon.setImageResource(R.drawable.mark);
            else if (fav!=null) favicon.setImageBitmap(fav);
            else favicon.setImageResource(R.drawable.ic_globe);
            preview.setVisibility(compact ? GONE : VISIBLE);
            Bitmap image=home ? (b.prefs.getBoolean("scenic",true) ? b.wallpaper : null) : previews.get(t);
            cover.setImageBitmap(image);
            emblem.setVisibility(home || image==null ? VISIBLE : GONE);
            if (home) emblem.setImageResource(R.drawable.mark);
            else if (fav!=null) emblem.setImageBitmap(fav);
            else emblem.setImageResource(R.drawable.ic_globe);
        }
    }
}
