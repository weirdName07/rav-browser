import os
import tempfile
if not os.environ.get("RAV_TEST_WINDOWS"):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QT_OPENGL"] = "software"
from browser import QApplication, Browser, blocked, destination, QWebEngineProfile
from PySide6.QtCore import QTimer, QEventLoop, QSettings, QUrl

assert blocked("ads.doubleclick.net")
assert not blocked("notdoubleclick.net")
assert destination("example.org").scheme() == "https"
assert destination("two words").host() == "duckduckgo.com"
assert destination("file:///test.html").scheme() == "https"
app = QApplication([])
from PySide6.QtGui import QFontDatabase
for font in ["segoeui", "seguisb", "segoeuib"]:
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+font+".ttf")
app.setStyle("Fusion")
temp = tempfile.TemporaryDirectory()
settings = QSettings(temp.name+"/test.ini", QSettings.IniFormat)
window = Browser(settings)
if os.environ.get("RAV_TEST_WINDOWS"):
    from PySide6.QtCore import Qt
    window.setAttribute(Qt.WA_DontShowOnScreen)
window.show()
app.processEvents()
if not os.environ.get("RAV_TEST_WINDOWS"):
    window.grab().save("preview.png")
assert not window.windowIcon().isNull()
assert window.profile.isOffTheRecord()
pane = window.active
first = pane.tab()
pane.add()
assert pane.tabs.count() == 2
pane.tabs.moveTab(1, 0)
assert pane.tabs.tabData(1) == first
pane.close_tab(0)
assert pane.tab() == first
window.split()
assert window.active != pane
window.split()
assert window.active == pane
window.rotate()
assert pane.side.isVisible()
pane.add()
app.processEvents()
assert pane.side.count() == 2
from PySide6.QtWidgets import QToolButton
pane.side.itemWidget(pane.side.item(1)).findChild(QToolButton).click()
assert pane.tabs.count() == 1 and pane.tab() == first
window.split()
app.processEvents()
assert window.active == window.panes[1]
window.split()
window.rotate()
window.remove_site(window.sites[0][1])
assert len(window.sites) == 4
window.reset_sites()
assert len(window.sites) == 5
loop = QEventLoop()
result = []
def loaded(ok):
    def read(text):
        result.append(text)
        loop.quit()
    pane.view().page().toPlainText(read)
pane.view().loadFinished.connect(loaded)
pane.tab().setCurrentWidget(pane.view())
pane.view().setHtml("<title>Test</title><main>rav smoke test</main>", QUrl("https://example.test/"))
QTimer.singleShot(60000, loop.quit)
loop.exec()
assert result == ["rav smoke test"], result
pane.bookmark()
assert "https://example.test/" in window.bookmarks
pane.start_find()
pane.query.setText("rav")
pane.find()
pane.end_find()
pane.zoom(.1)
assert pane.view().zoomFactor() > 1
pane.home()
pane.forward()
assert pane.tab().url() == "https://example.test/"
for marks in (True, False):
    QTimer.singleShot(50, lambda: app.activeModalWidget().reject())
    window.library(pane, marks)
pane.close_tab(0)
assert pane.closed == ["https://example.test/"]
assert pane.tabs.count() == 1
# Exercise real navigation without contacting an external service.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from PySide6.QtTest import QTest

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        if self.path == "/download":
            self.send_header("Content-Disposition", 'attachment; filename="test.txt"')
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        try:
            self.wfile.write(f"<title>rav</title><p>{self.path}</p>".encode())
        except ConnectionError:
            # Chromium may cancel a favicon fetch while switching pages.
            if self.path != "/favicon.ico":
                raise

    def log_message(self, *args):
        pass

def wait_for(predicate):
    for n in range(250):
        if predicate():
            return
        QTest.qWait(40)
    raise AssertionError("Page navigation timed out at " + pane.address.text())

with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    pane.tab().home.search.setText(base+"/first")
    pane.tab().home.search.returnPressed.emit()
    wait_for(lambda: base+"/first" in window.history)
    assert pane.address.text() == base+"/first"
    pane.location()
    pane.address.setText(base+"/second")
    pane.address.returnPressed.emit()
    wait_for(lambda: base+"/second" in window.history)
    pane.back()
    wait_for(lambda: pane.address.text() == base+"/first" and not pane.view().page().isLoading())
    pane.forward()
    wait_for(lambda: pane.address.text() == base+"/second" and not pane.view().page().isLoading())
    pane.close_tab(0)
    pane.reopen()
    wait_for(lambda: pane.tab().url() == base+"/second" and pane.tab().progress == 100)
    # Trigger a real Chromium download into temporary storage.
    from PySide6.QtWidgets import QFileDialog
    from pathlib import Path
    from unittest.mock import patch
    target = Path(temp.name) / "test.txt"
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
        pane.view().page().download(QUrl(base+"/download"))
        wait_for(lambda: window.downloads and window.downloads[0].isFinished())
    assert b"/download" in target.read_bytes()
    QTimer.singleShot(100, lambda: app.activeModalWidget().reject())
    window.downloads_menu()
    pane.address.setText("first")
    pane.suggest("first")
    assert pane.suggestions.completionCount() == 1
    pane.suggestions.popup().hide()
    server.shutdown()
window.close()
settings.sync()
assert "example.test" in settings.value("bookmarks")
assert settings.value("vertical", type=bool) is False
print("rav desktop smoke test passed")
