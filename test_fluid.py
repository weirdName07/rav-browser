"""Desktop UI regressions. Exercise the actual Qt widgets with temporary settings."""
import os
from pathlib import Path
import sys
import tempfile
import traceback
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QEvent, QSettings, QTimer, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QListWidget

from browser import Browser

app = QApplication([])
app.setStyle("Fusion")
if sys.platform == "win32":
    for name in ("segoeui", "seguisb", "segoeuib"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{name}.ttf")
app.setQuitOnLastWindowClosed(False)
errors = []
def capture(*exc):
    traceback.print_exception(*exc)
    errors.append(exc)

sys.excepthook = capture
out = Path("build/frame")
out.mkdir(parents=True, exist_ok=True)
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
window = Browser(QSettings(tmp.name+"/test.ini", QSettings.IniFormat))
window.show()
app.processEvents()
pane = window.active
first = pane.tab()
window.rotate()
first.home.search.setText("first draft")
for _ in range(24):
    pane.add()
assert not pane.start.search.text()
pane.start.search.setText("second draft")
window.cycle(1)
assert pane.tab() is first and pane.start.search.text() == "first draft"
window.cycle(-1)
assert pane.start.search.text() == "second draft"
window.cycle(1)
row = pane.side.itemWidget(pane.side.item(0))
other = pane.tabs.tabData(1)
pane.set_group(other, "Design")
assert pane.side.itemWidget(pane.side.item(0)) is row
assert "Design" in pane.side.itemWidget(pane.side.item(1)).label.text()
pane.tabs.moveTab(1, 8)
assert "Design" in pane.side.itemWidget(pane.side.item(8)).label.text()
pane.close_tab(4)
assert pane.tabs.tabData(7) is other
assert pane.side.currentRow() == pane.tabs.currentIndex()
pane.side.setCurrentRow(7)
assert pane.tab() is other
other.mute(True)
assert window.snapshot()["panes"][0]["tabs"][7]["muted"]
window.rotate()
pane.close_tab(3)
window.rotate()
assert pane.side.count() == pane.tabs.count()
assert pane.side.currentRow() == pane.tabs.currentIndex() == pane.index(other)
assert pane.pages.count() == 1
assert all(tab._web is None for _, _, tab in window.all_tabs())
print("Tab row reuse, reorder, close, drafts, muted state and deferred renderer creation passed")

# Release Control immediately to skip the overlay, or hold it to see the tab trail.
index = pane.tabs.currentIndex()
QTest.keyClick(pane.address, Qt.Key_Tab, Qt.ControlModifier)
assert pane.tabs.currentIndex() == index+1
assert not pane.trail.delay.isActive()
QTest.keyPress(pane.address, Qt.Key_Tab, Qt.ControlModifier)
assert pane.tabs.currentIndex() == index+2
QTest.qWait(240)
assert pane.trail.isVisible()
pane.trail.grab().save(str(out / "cycle.png"))
QTest.keyRelease(pane.address, Qt.Key_Tab, Qt.ControlModifier)
assert not pane.trail.isVisible()

menu = pane.action_menu()
menu.show()
QTest.qWait(80)
menu.grab().save(str(out / "menu.png"))
new = next(a for a in menu.actions() if a.text().startswith("New tab"))
count = pane.tabs.count()
QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(new).center())
assert pane.tabs.count() == count+1
assert pane.tab()._web is None
pane.close_others(other)
# A saved page can appear in search before its WebEngine view exists.
pending = pane.add(background=True)
pending.pending = "https://example.org/"
pending.pending_title = "Example Domain"
pane.update_tab(pending)
pane.add()
window.rotate()
QTest.qWait(50)
window.grab().save(str(out / "tabs.png"))
window.rotate()
window.bookmarks["https://example.org/"] = "Example Domain"
window.history["https://docs.example.org/"] = "Reference"
window.bookmarks["https://www.wikipedia.org/"] = "Wikipedia"
def check_panel(name):
    dialog = app.activeModalWidget()
    try:
        assert dialog.windowFlags() & Qt.FramelessWindowHint
        dialog.grab().save(str(out / (name+".png")))
        if name == "search":
            field = dialog.findChild(QLineEdit)
            field.setText("Design")
            results = dialog.findChild(QListWidget)
            assert results.count() == 1
            QTest.keyClick(field, Qt.Key_Return)
        else:
            QTest.keyClick(dialog, Qt.Key_Escape)
    finally:
        if dialog.isVisible():
            dialog.reject()

for name, action in (("search",window.jump), ("settings",window.preferences),
                     ("library",lambda: window.library(pane, False))):
    QTimer.singleShot(150, lambda n=name: check_panel(n))
    action()
    assert not errors
assert pane.tab() is other
assert all(tab._web is None for _, _, tab in window.all_tabs())
print("Action menu, keyboard search, settings and library passed")
window.close()
app.sendPostedEvents(None, QEvent.DeferredDelete)
assert not errors
