package local.rav;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.webkit.WebView;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Deterministic WebView checks for a disposable emulator. No live ad service needed. */
public final class AdBlockTest extends Instrumentation {
    private WebView web;
    private Tab tab;

    @Override public void onCreate(Bundle extras) {
        super.onCreate(extras);
        start();
    }

    private String evaluate(String js) throws InterruptedException {
        ArrayBlockingQueue<String> result=new ArrayBlockingQueue<>(1);
        runOnMainSync(() -> web.evaluateJavascript(js,result::offer));
        return result.poll(10,TimeUnit.SECONDS);
    }

    @Override public void onStart() {
        Bundle result=new Bundle();
        try {
            Browser app=(Browser)startActivitySync(new Intent(getTargetContext(),Browser.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            runOnMainSync(() -> {
                app.newTab();
                tab=app.current;
                app.ensureRenderer(tab);
                web=tab.web;
                tab.home=false;
                app.showPage();
                web.loadDataWithBaseURL("https://www.youtube.com/watch?v=fixture",
                    "<!doctype html><main>News</main><div class='ad-banner'>Ad</div>"
                    +"<ytm-ad-slot-renderer>Sponsored</ytm-ad-slot-renderer>"
                    +"<img src='https://example.invalid/player/vast.xml'>"
                    +"<div id='movie_player'><video></video><button class='ytp-skip-ad-button'>Skip</button></div>"
                    +"<script>window.skips=0;document.querySelector('button').onclick=()=>window.skips++</script>",
                    "text/html","UTF-8",null);
            });
            for (int i=0;i<100;i++) {
                if ("true".equals(evaluate("window.skips===0 && document.readyState==='complete'"))
                        && tab.adblock.count.get()>0) break;
                Thread.sleep(150);
            }
            if (tab.adblock.count.get()<1) throw new AssertionError("VAST request escaped");
            String checks="(()=>{const visible=s=>getComputedStyle(document.querySelector(s)).display!=='none';"
                +"if (!visible('main') || visible('.ad-banner') || visible('ytm-ad-slot-renderer')) return 'CSS';"
                +"const play=()=>document.querySelector('video').dispatchEvent(new Event('playing'));"
                +"play(); if(window.skips!==0) return 'normal player';"
                +"document.querySelector('#movie_player').className='ad-showing'; play(); play();"
                +"return window.skips===1;})()";
            String value=evaluate(checks);
            if (!"true".equals(value)) throw new AssertionError("Document script failed: "+value);
            result.putString("stream","PASS network, cosmetic filtering and player controls");
            finish(Activity.RESULT_OK,result);
        } catch (Throwable failure) {
            result.putString("stream",android.util.Log.getStackTraceString(failure));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
