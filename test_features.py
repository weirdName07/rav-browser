"""Integration checks for rav's profile, extensions, session and workspace features."""
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QEvent, QSettings, QTimer, QUrl
from PySide6.QtWidgets import QDialog, QListWidget, QLineEdit
from PySide6.QtTest import QTest
from browser import QApplication, Browser, destination
from features import address_only

errors = []
def capture(*exc):
    traceback.print_exception(*exc)
    errors.append(exc)

sys.excepthook = capture
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyle("Fusion")
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
root = Path(tmp.name)
config = QSettings(str(root / "rav.ini"), QSettings.IniFormat)

def wait(check):
    for i in range(400):
        if check():
            return
        QTest.qWait(30)
    raise AssertionError("Timed out waiting for " + str(check))

def close(window):
    window.close()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()

assert address_only("https://user:pass@example.org/p?x=1#frag") == "https://example.org/p?x=1#frag"
assert address_only("javascript:1") == ""
assert destination("a & b", "Google").toEncoded().endsWith(b"a+%26+b")
from bookmarks import read_bookmarks, write_bookmarks
html = root / "bookmarks.html"
html.write_text('<A HREF="javascript:void(0)">skip</A><a href="file:///example">ignore</a>'
                '<a href="https://example.test/a?x=1&amp;y=2">A &amp; B</a>')
links = read_bookmarks(html)
assert links == {"https://example.test/a?x=1&y=2": "A & B"}
write_bookmarks(html, links)
assert read_bookmarks(html) == links
config.setValue("persistent", True)
config.setValue("resume", True)
window = Browser(config, profile_path=root)
window.show()
app.processEvents()
assert not window.profile.isOffTheRecord()
assert window.extensions
assert str(root.resolve()) in str(Path(window.profile.persistentStoragePath()).resolve())
print("Local profile ready", flush=True)

fixture = root / "extension"
fixture.mkdir()
(fixture / "manifest.json").write_text(json.dumps({
    "manifest_version":3, "version":"1.0", "name":"rav integration fixture",
    "action":{"default_popup":"popup.html"}
}))
(fixture / "popup.html").write_text("<h1>rav extension</h1>")
extensions = []
window.extensions.loadFinished.connect(extensions.append)
window.extensions.loadExtension(str(fixture))
wait(lambda: extensions)
ext = extensions[0]
assert ext.isLoaded(), ext.error()
wait(lambda: any(e.id()==ext.id() and e.isEnabled() for e in window.extensions.extensions()))
print("Extension loaded", flush=True)
for open_dialog in (window.extensions_dialog, window.preferences, window.workspace_dialog):
    QTimer.singleShot(80, lambda: app.activeModalWidget().reject())
    open_dialog()
window.extensions.unloadExtension(ext)
wait(lambda: not any(e.id()==ext.id() for e in window.extensions.extensions()))
print("Local extension unloaded", flush=True)

p = window.active
p.tab().setCurrentWidget(p.view())
p.view().setHtml("<title>Local</title><p>rav</p>", QUrl("https://local.test/first"))
wait(lambda: "https://local.test/first" in window.history)
p.set_group(p.tab(), "Reference")
p.pin(p.tab())
p.view().page().setAudioMuted(True)
p.add()
window.split()
window.panes[1].add()
window.enter_media(window.panes[1].tab(), "example.test")
assert window.media_exit.isVisible() and window.panes[0].isHidden()
assert window.snapshot()["split"]
window.escape()
assert window.panes[0].isVisible() and window.panes[1].toolbar.isVisible()
window.checkpoint()
saved = json.loads(config.value("lastSession"))
assert saved["panes"][0]["tabs"][0]["muted"]
assert saved["panes"][0]["tabs"][0]["pinned"]
assert saved["split"] and saved["panes"][0]["index"] == 1
window.workspaces["Research"] = saved
config.setValue("workspaces", json.dumps(window.workspaces))
config.sync()
before = Path(config.fileName()).read_bytes()
private = Browser(config, private=True)
private.show()
assert private.profile.isOffTheRecord() and private.extensions is None
assert not private.resume and not private.workspaces
private.bookmarks["https://private.test/"] = "Private"
private.rotate()
private.save()
private.checkpoint()
close(private)
config.sync()
assert before == Path(config.fileName()).read_bytes()
print("Isolated private window verified", flush=True)
close(window)
config.setValue("persistent", False)
restored = Browser(config)
restored.show()
app.processEvents()
assert not restored.panes[1].isHidden()
p = restored.panes[0]
assert p.tabs.count() == 2
inactive = p.tabs.tabData(0)
assert inactive.group == "Reference"
assert inactive.pending == "https://local.test/first"
assert inactive.web.url().isEmpty() and inactive.pinned and inactive.web.page().isAudioMuted()
restored.restore(restored.workspaces["Research"])
assert p.tabs.count()==4 and restored.panes[1].tabs.count()==4
def check_jump():
    dialog = app.activeModalWidget()
    dialog.findChild(QLineEdit).setText("reference")
    count = dialog.findChild(QListWidget).count()
    dialog.reject()
    assert count == 2
QTimer.singleShot(100, check_jump)
restored.jump()
close(restored)
assert not errors
print("Session restore, lazy tabs, jump and workspace checks passed")
