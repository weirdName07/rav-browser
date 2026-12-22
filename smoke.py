import os
import tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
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
window.show()
app.processEvents()
window.grab().save("preview.png")
assert QWebEngineProfile.defaultProfile().isOffTheRecord()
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
window.close()
print("rav desktop smoke test passed")