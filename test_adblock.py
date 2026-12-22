"""Exercise the network interceptor, page CSS and player behavior without contacting ad services."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
from threading import Thread
import traceback

from PySide6.QtCore import QEvent, QSettings, Qt, QTimer, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from browser import Browser, blocked
from adblock import DOMAINS, SCRIPT

assert len(DOMAINS) > 6000
for host, path in [
    ("DoubleClick.NET.", "/"), ("ad.ads.youtube.com", "/"), ("analytics.163.com", "/"),
    ("site.test","/path/adsbygoogle.js"), ("site.test","/player/VMAP.xml"),
    ("site.test","/feed/vast"), ("site.test","/ads/2026/banner.webp"),
    ("www.youtube.com","/api/stats/ads"), ("m.youtube.com","/get_midroll_info"),
    ("site.test","/player/preroll.mp4")
]:
    assert blocked(host,path), (host,path)
for host, path in [
    ("notdoubleclick.net", "/"), ("doubleclick.net.example.org", "/"),
    ("youtube.com.example.org", "/api/stats/ads"), ("example.org","/adventure"),
    ("example.org","/downloads/video.mp4"), ("example.org","/podcasts/vastness.mp4"),
    ("example.org","/news/ads-policy"), ("www.youtube.com","/youtubei/v1/player"),
    ("www.youtube.com","/watch"), ("rr1.googlevideo.com","/videoplayback"),
    ("i.ytimg.com","/vi/example/default.jpg"), ("localhost","/vast.xml-guide")
]:
    assert not blocked(host,path), (host,path)
print("Host and path boundaries passed")

requests = []
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        requests.append(self.path)
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "text/html" if self.path == "/" else "application/javascript")
        self.end_headers()
        if self.path == "/":
            self.wfile.write(b"""<!doctype html><div class="ad-banner">advert</div>
                <main>News</main><script src="/ads.js"></script>
                <script src="/normal.js?next=/pagead/ads.js"></script>
                <script src="/player/vast.xml"></script>
                <iframe src="/adserver/creative"></iframe>
                <video id="movie"></video><button class="ytp-skip-ad-button">Skip</button>
                <script>
                  document.querySelector('button').onclick=()=>window.hit=true;
                  document.querySelector('video').dispatchEvent(new Event('playing'));
                  const div = document.createElement('aside');
                  div.setAttribute('data-ad-slot','test');
                  document.body.append(div);
                </script>""")
        elif self.path.startswith("/normal.js"):
            self.wfile.write(b"window.normal = true;")
        else:
            self.wfile.write(b"window.adLoaded = true;")
    def log_message(self,*args):
        pass

errors = []
def capture(*exc):
    traceback.print_exception(*exc)
    errors.append(exc)

sys.excepthook = capture
app = QApplication([])
app.setStyle("Fusion")
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
window = Browser(QSettings(tmp.name+"/test.ini", QSettings.IniFormat))
window.setAttribute(Qt.WA_DontShowOnScreen)
window.show()
app.processEvents()
pane = window.active
web = pane.view()
loaded = []
web.loadFinished.connect(loaded.append)

def wait(check):
    for _ in range(500):
        if errors:
            raise AssertionError(errors)
        if check():
            return
        QTest.qWait(40)
    raise AssertionError((requests, loaded, web.url().toString()))

def evaluate(code, world=0):
    result = []
    web.page().runJavaScript(code, world, result.append)
    wait(lambda: result)
    return result[0]

def check_page(enabled):
    wait(lambda: loaded)
    assert loaded.pop()
    assert evaluate("!!window.normal && !window.hit && !!document.querySelector('video')") is True
    assert evaluate("!!window.adLoaded") is not enabled
    assert evaluate("getComputedStyle(document.querySelector('main')).display") != "none"
    for selector in (".ad-banner", "aside"):
        hidden = evaluate(f"getComputedStyle(document.querySelector('{selector}')).display === 'none'")
        assert hidden is enabled, (selector,hidden,enabled)
    assert pane.shield.isVisible() and pane.tab().adblock.enabled is enabled

def toggle():
    def accept():
        dialog = app.activeModalWidget()
        if pane.tab().adblock.enabled:
            out = Path("build/frame")
            out.mkdir(parents=True,exist_ok=True)
            dialog.grab().save(str(out/"shield.png"))
        dialog.accept()
    QTimer.singleShot(100, accept)
    pane.shield.trigger()

try:
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        pane.tab().open(f"http://127.0.0.1:{server.server_port}/")
        check_page(True)
        assert "/ads.js" not in requests and "/player/vast.xml" not in requests
        assert "/adserver/creative" not in requests
        assert pane.tab().adblock.count >= 3
        toggle()
        check_page(False)
        assert "/ads.js" in requests and "/player/vast.xml" in requests
        pane.add()
        assert pane.view() and pane.tab().adblock.enabled
        pane.close_tab(1)
        assert not pane.tab().adblock.enabled
        toggle()
        check_page(True)
        server.shutdown()
    print("Real Chromium request filtering, dynamic slots and per-tab pause/resume passed")
    web.setHtml("""<!doctype html>
        <ytd-ad-slot-renderer>promoted</ytd-ad-slot-renderer>
        <div id="movie_player"><video></video>
        <button class="ytp-skip-ad-button">Skip ad</button></div>
        <script>
            window.skips=0;
            document.querySelector('button').onclick=()=>window.skips++;
        </script>""", QUrl("https://www.youtube.com/watch?v=fixture"))
    wait(lambda: loaded)
    # setHtml uses a data document with a synthetic base URL. Run the exact bundled
    # script in the application world here. Normal injection is tested on loopback above.
    evaluate(SCRIPT, 1)
    assert evaluate("getComputedStyle(document.querySelector('ytd-ad-slot-renderer')).display") == "none", evaluate("location.href")
    play = "document.querySelector('video').dispatchEvent(new Event('playing')); window.skips"
    assert evaluate(play) == 0
    assert evaluate("document.querySelector('#movie_player').className='ad-showing';"+play) == 1
    assert evaluate(play) == 1
    # A player may reuse its skip control for a later mid-roll in the same document.
    assert evaluate("document.querySelector('#movie_player').className='';"+play) == 1
    assert evaluate("document.querySelector('#movie_player').className='ad-showing';"+play) == 2
    assert evaluate("""(()=>{
        const v = document.createElement('video');
        document.body.append(v);
        let position = 1, duration = 30, start = 0;
        Object.defineProperties(v, {
            duration:{get:()=>duration}, paused:{value:false}, currentSrc:{value:'clip'},
            currentTime:{get:()=>position,set:t=>position=t},
            seekable:{value:{length:1,start:()=>start,end:()=>duration}}
        });
        const play = () => {v.dispatchEvent(new Event('playing'));return position};
        if (play() !== 1) return false;
        v.dataset.adVideo = 'true';
        duration = Infinity;
        if (play() !== 1) return false;
        duration = 30; start = 5;
        if (play() !== 1) return false;
        start = 0;
        return play() > 29 && v.playbackRate === 1 && !v.muted;
    })()""", 1)
    assert not errors
    print("YouTube-layout fixture skipped the marked ad only")
finally:
    window.close()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
