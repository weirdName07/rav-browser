"""Windows-only checks for the real window frame at the current display scale."""
import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import sys
import tempfile
import traceback

from PySide6.QtCore import Qt, QSettings, QPoint, QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from browser import Browser
import window_frame as frame

app = QApplication([])
app.setStyle("Fusion")
app.setQuitOnLastWindowClosed(False)
assert app.platformName() == "windows"
u = frame.user32
u.GetWindowRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
u.GetClientRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
u.ClientToScreen.argtypes = [wt.HWND, ct.POINTER(wt.POINT)]
u.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u.SendMessageW.restype = wt.LPARAM

errors = []
def capture(*exc):
    traceback.print_exception(*exc)
    errors.append(exc)

sys.excepthook = capture
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
settings = QSettings(tmp.name+"/test.ini", QSettings.IniFormat)
out = Path("build/frame")
out.mkdir(parents=True, exist_ok=True)
w = Browser(settings)
w.setAttribute(Qt.WA_ShowWithoutActivating)
w.setWindowOpacity(0)
w.resize(1180, 760)
w.show()
QTest.qWait(200)
h = int(w.winId())
p, other = w.panes

def rectangles():
    outer, client, origin = wt.RECT(), wt.RECT(), wt.POINT()
    assert u.GetWindowRect(h, ct.byref(outer))
    assert u.GetClientRect(h, ct.byref(client))
    assert u.ClientToScreen(h, ct.byref(origin))
    return (outer.left, outer.top, outer.right, outer.bottom), (origin.x, origin.y, origin.x+client.right, origin.y+client.bottom)

def center(widget):
    return widget.mapTo(w, widget.rect().center())

def hit(pt):
    pos = wt.POINT(round(pt.x()*w.devicePixelRatioF()), round(pt.y()*w.devicePixelRatioF()))
    assert u.ClientToScreen(h, ct.byref(pos))
    coords = (pos.x & 65535) | ((pos.y & 65535) << 16)
    return u.SendMessageW(h, frame.WM_NCHITTEST, 0, coords)

def click_maximize(cancel=False):
    pt = center(w.controls.maximize)
    pos = wt.POINT(round(pt.x()*w.devicePixelRatioF()), round(pt.y()*w.devicePixelRatioF()))
    client = (pos.x & 65535) | ((pos.y & 65535) << 16)
    assert u.ClientToScreen(h, ct.byref(pos))
    screen = (pos.x & 65535) | ((pos.y & 65535) << 16)
    u.SendMessageW(h, frame.WM_NCLBUTTONDOWN, frame.HTMAXBUTTON, screen)
    assert w.controls.maximize.isDown()
    u.SendMessageW(h, frame.WM_LBUTTONUP, 0, 0 if cancel else client)
    assert not w.controls.maximize.isDown()

def check_controls(owner):
    assert w.controls.parent() == owner.header
    assert w.controls.isVisible()
    assert w.controls.mapTo(w,QPoint(0,0)).y() == 0
    assert w.controls.mapTo(w,QPoint(w.controls.width(),0)).x() == w.width()
    assert hit(center(w.controls.maximize)) == frame.HTMAXBUTTON
    for widget in (w.controls.minimize, w.controls.close_button, owner.side_button,
                   owner.address, owner.new_tab_button, owner.split_button):
        assert hit(center(widget)) == frame.HTCLIENT, widget.accessibleName()

try:
    print("Window and client bounds", rectangles(), "scale", w.devicePixelRatioF())
    assert rectangles()[0] == rectangles()[1]
    assert u.GetWindowLongW(h, frame.GWL_STYLE) & frame.FRAME_STYLE == frame.FRAME_STYLE
    check_controls(p)
    assert hit(QPoint(w.width()//2,20)) == frame.HTCAPTION
    assert hit(center(p.tabs)) == frame.HTCLIENT
    assert hit(QPoint(1, 1)) == frame.HTTOPLEFT
    assert hit(QPoint(w.width()-2, w.height()-2)) == frame.HTBOTTOMRIGHT
    assert hit(QPoint(1,100)) == frame.HTLEFT
    w.grab().save(str(out/"horizontal.png"))
    w.rotate()
    QTest.qWait(80)
    assert p.inline and p.header.isAncestorOf(p.address)
    check_controls(p)
    assert p.pages.mapTo(w,QPoint()).y() < 70
    assert any(hit(QPoint(x,20)) == frame.HTCAPTION for x in range(0, w.width(),10))
    w.grab().save(str(out/"vertical.png"))
    w.split()
    QTest.qWait(80)
    check_controls(other)
    assert not p.inline and not other.inline
    w.grab(QRect(0,0,w.width(),155)).save(str(out/"split.png"))
    w.split()
    w.resize(710, 610)
    QTest.qWait(80)
    assert not p.inline
    check_controls(p)
    w.resize(1150,700)
    QTest.qWait(80)
    assert p.inline
    w.rotate()
    QTest.qWait(80)
    click_maximize(cancel=True)
    assert not w.isMaximized()
    click_maximize()
    QTest.qWait(250)
    print("Maximized bounds", rectangles(), w.geometry(), w.screen().availableGeometry())
    assert w.isMaximized()
    assert w.controls.maximize.accessibleName() == "Restore"
    assert w.geometry() == w.screen().availableGeometry()
    check_controls(p)
    assert hit(QPoint(1, 120)) == frame.HTCLIENT
    w.fullscreen()
    QTest.qWait(150)
    assert w.isFullScreen() and not w.controls.isVisible()
    w.escape()
    QTest.qWait(150)
    assert w.isMaximized() and w.controls.isVisible()
    click_maximize()
    QTest.qWait(150)
    assert not w.isMaximized()
    assert rectangles()[0] == rectangles()[1]
    w.controls.minimize.click()
    QTest.qWait(100)
    assert w.isMinimized()
    w.showNormal()
    QTest.qWait(100)
    check_controls(p)
    assert not errors
    print("Windows integrated frame checks passed")
finally:
    w.controls.close_button.click()
    app.processEvents()
    assert not w.isVisible()