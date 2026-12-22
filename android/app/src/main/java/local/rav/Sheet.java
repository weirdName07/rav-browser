package local.rav;

import android.app.Dialog;
import android.content.DialogInterface;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.view.*;
import android.view.animation.DecelerateInterpolator;
import android.widget.*;

/** Shared bottom panel for rav actions, forms and confirmations. */
final class Sheet {
    static final int SURFACE=0xff141c29, RAISED=0xff202b3c, MUTED=0xff9badc4;
    final Browser b;
    final Dialog dialog;
    final LinearLayout card, body, header;
    final TextView title;
    private String positive, negative, neutral;
    private DialogInterface.OnClickListener yes, no, extra;

    Sheet(Browser browser) {
        b=browser;
        dialog=new Dialog(b,android.R.style.Theme_Material_Dialog_NoActionBar);
        Window w=dialog.getWindow();
        w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        w.setGravity(Gravity.BOTTOM);
        w.setDimAmount(.48f);
        w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        w.setWindowAnimations(0);
        dialog.setCanceledOnTouchOutside(true);
        card=b.row(true);
        card.setGravity(Gravity.TOP);
        GradientDrawable surface=b.shape(SURFACE,26);
        surface.setStroke(b.dp(1),0xff2d394b);
        card.setBackground(surface);
        card.setPadding(b.dp(14),b.dp(10),b.dp(14),b.dp(14));
        header=b.row(false);
        title=b.label("",20,Color.WHITE);
        title.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        title.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        title.setPadding(b.dp(8),0,b.dp(8),0);
        header.addView(title,new LinearLayout.LayoutParams(0,b.dp(48),1));
        b.button(header,R.drawable.ic_close,"Dismiss",dialog::dismiss);
        card.addView(header,-1,-2);
        ScrollView scroll=new ScrollView(b);
        scroll.setVerticalScrollBarEnabled(false);
        body=b.row(true);
        body.setGravity(Gravity.TOP);
        body.setPadding(0,b.dp(6),0,b.dp(4));
        scroll.addView(body,-1,-2);
        card.addView(scroll,new LinearLayout.LayoutParams(-1,-2,1));
        FrameLayout wrap=new FrameLayout(b);
        wrap.setPadding(b.dp(10),b.dp(12),b.dp(10),b.dp(12));
        wrap.addView(card,-1,-2);
        dialog.setContentView(wrap);
    }

    static Drawable ripple(Browser b,int base,int radius) {
        return new RippleDrawable(ColorStateList.valueOf(0x328af1de),b.shape(base,radius),b.shape(Color.WHITE,radius));
    }

    static void input(Browser b,EditText field) {
        field.setBackground(b.shape(0xff0d1521,16));
        field.setTextColor(Browser.CLOUD);
        field.setHintTextColor(MUTED);
        field.setTextSize(15);
        field.setSingleLine();
        field.setPadding(b.dp(15),0,b.dp(15),0);
        field.setMinHeight(b.dp(48));
    }

    static void styleButton(Browser b, TextView button, boolean primary) {
        button.setAllCaps(false);
        button.setGravity(Gravity.CENTER);
        button.setTextColor(primary ? Browser.NIGHT : Browser.CLOUD);
        button.setTextSize(14);
        button.setPadding(b.dp(12),0,b.dp(12),0);
        button.setBackground(ripple(b,primary ? Browser.MINT : RAISED,16));
        button.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
    }

    Sheet setTitle(String name) {title.setText(name); return this;}
    Sheet setMessage(String message) {
        TextView detail=b.label(message,15,MUTED);
        detail.setSingleLine(false);
        detail.setGravity(Gravity.START);
        detail.setPadding(b.dp(8),0,b.dp(8),b.dp(16));
        detail.setLineSpacing(b.dp(3),1);
        body.addView(detail,-1,-2);
        return this;
    }
    Sheet setView(View view) {
        if (view instanceof EditText) input(b,(EditText)view);
        body.addView(view,-1,-2);
        return this;
    }
    Sheet setPositiveButton(String text, DialogInterface.OnClickListener callback) {
        positive=text; yes=callback; return this;
    }
    Sheet setNegativeButton(String text, DialogInterface.OnClickListener callback) {
        negative=text; no=callback; return this;
    }
    Sheet setNeutralButton(String text, DialogInterface.OnClickListener callback) {
        neutral=text; extra=callback; return this;
    }
    private void addAction(LinearLayout bar,String text,DialogInterface.OnClickListener callback,boolean primary) {
        if(text==null) return;
        TextView action=b.label(text,14,Browser.CLOUD);
        styleButton(b,action,primary);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,b.dp(46));
        lp.setMargins(b.dp(6),b.dp(10),0,0);
        bar.addView(action,lp);
        action.setOnClickListener(v -> {dialog.dismiss(); if(callback!=null) callback.onClick(dialog,0);});
    }

    LinearLayout group() {
        LinearLayout group=b.row(true);
        group.setBackground(b.shape(RAISED,18));
        group.setClipToOutline(true);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.setMargins(0,0,0,b.dp(8));
        body.addView(group,lp);
        return group;
    }

    void item(LinearLayout group,int icon,String name,String detail,boolean enabled,Runnable action) {
        LinearLayout row=b.row(false);
        row.setBackground(ripple(b,Color.TRANSPARENT,12));
        row.setPadding(b.dp(15),0,b.dp(14),0);
        ImageView glyph=new ImageView(b);
        glyph.setImageResource(icon);
        glyph.setColorFilter(name.equals("Close tab") ? 0xffff9f9f : Browser.MINT);
        row.addView(glyph,b.dp(20),b.dp(20));
        TextView text=b.label(name,15,Browser.CLOUD);
        text.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        text.setPadding(b.dp(14),0,0,0);
        row.addView(text,new LinearLayout.LayoutParams(0,-1,1));
        if (detail!=null) row.addView(b.label(detail,12,MUTED));
        if (enabled) row.setOnClickListener(v -> { dialog.dismiss(); action.run(); });
        else row.setAlpha(.43f);
        group.addView(row,-1,b.dp(49));
    }

    Sheet setItems(String[] names,DialogInterface.OnClickListener callback) {
        LinearLayout list=group();
        for (int i=0;i<names.length;i++) {
            final int index=i;
            item(list,R.drawable.ic_layers,names[i],null,true,() -> callback.onClick(dialog,index));
        }
        return this;
    }

    void show() {
        if(b.isFinishing() || b.isDestroyed()) return;
        LinearLayout actions=b.row(false);
        actions.setGravity(Gravity.END);
        addAction(actions,neutral,extra,false);
        addAction(actions,negative,no,false);
        addAction(actions,positive,yes,true);
        card.addView(actions,-1,-2);
        Window w=dialog.getWindow();
        w.setLayout(Math.min(b.dp(500),b.getResources().getDisplayMetrics().widthPixels),-2);
        dialog.show();
        card.setTranslationY(b.dp(22));
        card.setAlpha(.6f);
        card.animate().translationY(0).alpha(1).setDuration(150).setInterpolator(new DecelerateInterpolator()).start();
    }
}