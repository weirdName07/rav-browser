"""Repeatable UI-thread timings for the Windows browser shell. No network access."""
from math import ceil
from statistics import median
import tempfile
from time import perf_counter

from PySide6.QtCore import QSettings, Qt, QCoreApplication, QEvent
from browser import Browser, QApplication


def sample(action, n):
    values = []
    for i in range(n):
        t = perf_counter()
        action(i)
        app.processEvents()
        values.append((perf_counter()-t)*1000)
    return f"median {median(values):.2f} ms  p95 {sorted(values)[ceil(n*.95)-1]:.2f} ms"


app = QApplication([])
app.setStyle("Fusion")
temp = tempfile.TemporaryDirectory()
window = Browser(QSettings(temp.name+"/test.ini", QSettings.IniFormat))
window.setAttribute(Qt.WA_DontShowOnScreen)
window.show()
app.processEvents()
pane = window.active
window.rotate()
print("Open 24 vertical blank tabs",sample(lambda i:pane.add(),24), flush=True)
print("Switch among 25 tabs",sample(lambda i:window.cycle(1),100), flush=True)
print("Refresh unchanged title/icon",sample(lambda i:pane.update_tab(pane.tab()),75), flush=True)


def change_title(i):
    pane.set_group(pane.tab(), f"Title {i}")


print("Change single tab label",sample(change_title,75), flush=True)
print("Close 20 tabs",sample(lambda i:pane.close_tab(pane.tabs.count()-1),20), flush=True)
window.close()
QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
