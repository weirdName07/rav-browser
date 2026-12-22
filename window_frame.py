"""Integrate Windows caption controls into rav's tab strip.

Keep movement, resizing, system menus and snapping in the Windows window
manager. Qt owns the visual controls, including their accessible names.
"""
import sys
from PySide6.QtCore import Qt, QEvent, QPoint, QTimer
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import QApplication, QTabBar, QToolButton, QWidget, QHBoxLayout, QSizePolicy

if sys.platform == "win32":
    import ctypes as ct
    from ctypes import wintypes as wt

    user32 = ct.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongW.argtypes = [wt.HWND, ct.c_int]
    user32.SetWindowLongW.argtypes = [wt.HWND, ct.c_int, wt.LONG]
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT]
    user32.ScreenToClient.argtypes = [wt.HWND, ct.POINTER(wt.POINT)]
    user32.IsZoomed.argtypes = [wt.HWND]
    user32.SetCapture.argtypes = [wt.HWND]
    user32.SetCapture.restype = wt.HWND
    user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
    user32.MonitorFromWindow.restype = wt.HANDLE
    user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ct.c_void_p]

    class MonitorInfo(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("monitor", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]

    class MouseTrack(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("flags", wt.DWORD), ("hwnd", wt.HWND), ("time", wt.DWORD)]

    GWL_STYLE = -16
    WS_CAPTION = 0x00C00000
    WS_THICKFRAME = 0x00040000
    WS_SYSMENU = 0x00080000
    WS_MINIMIZEBOX = 0x00020000
    WS_MAXIMIZEBOX = 0x00010000
    FRAME_STYLE = WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
    WM_NCCALCSIZE, WM_NCHITTEST = 0x83, 0x84
    WM_NCMOUSEMOVE, WM_NCMOUSELEAVE = 0xA0, 0x2A2
    WM_NCLBUTTONDOWN, WM_LBUTTONUP, WM_CAPTURECHANGED = 0xA1, 0x202, 0x215
    HTCLIENT, HTCAPTION, HTMAXBUTTON = 1, 2, 9
    HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 10, 11, 12, 13, 14
    HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 15, 16, 17


class CaptionButton(QToolButton):
    def __init__(self, name, callback):
        super().__init__()
        self.setObjectName("caption" + name)
        self.setFixedWidth(46)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.NoFocus)
        self.set_label(name)
        self.native_hover = False
        self.clicked.connect(callback)

    def set_label(self, name):
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        name = self.accessibleName()
        if self.underMouse() or self.native_hover or self.isDown():
            color = "#c42b3a" if name == "Close" else "#35425a"
            painter.fillRect(self.rect(), QColor(color).lighter(120 if self.isDown() else 100))
        painter.translate(self.width()//2, self.height()//2)
        painter.setPen(QPen(QColor("#e0e6f1"), 1))
        if name == "Minimize":
            painter.drawLine(-5, 0, 5, 0)
        elif name == "Maximize":
            painter.drawRect(-5, -5, 10, 10)
        elif name == "Restore":
            painter.drawRect(-5, -3, 8, 8)
            painter.drawPolyline([QPoint(-3,-4), QPoint(-3,-5), QPoint(5,-5), QPoint(5,3), QPoint(4,3)])
        else:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.drawLine(-5, -5, 5, 5)
            painter.drawLine(-5, 5, 5, -5)
        painter.end()


class WindowControls(QWidget):
    def __init__(self, window):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.minimize = CaptionButton("Minimize", window.showMinimized)
        self.maximize = CaptionButton("Maximize", window.toggle_maximize)
        self.close_button = CaptionButton("Close", window.close)
        for button in (self.minimize, self.maximize, self.close_button):
            row.addWidget(button)
        self.setFixedWidth(138)


class WindowFrame(QWidget):
    """Top-level browser frame. Other platforms keep their native decoration."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._windows = QApplication.platformName() == "windows"
        self.integrated = sys.platform == "win32" and QApplication.platformName() in ("windows", "offscreen")
        self._max_pressed = False
        self.controls = None
        if self.integrated:
            self.setWindowFlag(Qt.FramelessWindowHint)
            self.controls = WindowControls(self)

    def attach_controls(self, header):
        if self.controls is None:
            return
        header.layout().addWidget(self.controls)
        self.controls.setVisible(not self.isFullScreen())

    def toggle_maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def showEvent(self, event):
        super().showEvent(event)
        if self._windows:
            self._apply_style()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and getattr(self, "controls", None):
            self.controls.maximize.set_label("Restore" if self.isMaximized() else "Maximize")
            self.controls.setVisible(not self.isFullScreen())
            if self._windows and not self.isFullScreen():
                QTimer.singleShot(0, self, self._apply_style)

    def _apply_style(self):
        if not self.isVisible() or self.isFullScreen():
            return
        hwnd = int(self.winId())
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        if style & FRAME_STYLE != FRAME_STYLE:
            user32.SetWindowLongW(hwnd, GWL_STYLE, style | FRAME_STYLE)
            # SWP_FRAMECHANGED without moving, resizing, reordering or activating.
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37)

    def _hit_test(self, point):
        if self.isFullScreen():
            return HTCLIENT
        x, y = point.x(), point.y()
        if not self.isMaximized():
            left, right = x < 5, x >= self.width()-5
            if y < 5:
                return HTTOPLEFT if left else HTTOPRIGHT if right else HTTOP
            if y >= self.height()-5:
                return HTBOTTOMLEFT if left else HTBOTTOMRIGHT if right else HTBOTTOM
            if left or right:
                return HTLEFT if left else HTRIGHT
        child = self.childAt(point)
        if child is self.controls.maximize:
            return HTMAXBUTTON
        if child and child.property("captionDrag"):
            return HTCAPTION
        if isinstance(child, QTabBar) and child.tabAt(child.mapFrom(self, point)) < 0:
            return HTCAPTION
        return HTCLIENT

    def nativeEvent(self, kind, message):
        if not getattr(self, "_windows", False) or self.controls is None:
            return super().nativeEvent(kind, message)
        msg = wt.MSG.from_address(int(message))
        if msg.message == WM_NCCALCSIZE and msg.lParam:
            # Both NCCALCSIZE_PARAMS and RECT begin with the new client rect.
            # Maximized windows overhang the display by the invisible resize border.
            if user32.IsZoomed(msg.hWnd) and not self.isFullScreen():
                info = MonitorInfo()
                info.size = ct.sizeof(info)
                monitor = user32.MonitorFromWindow(msg.hWnd, 2)
                if user32.GetMonitorInfoW(monitor, ct.byref(info)):
                    ct.memmove(msg.lParam, ct.byref(info.work), ct.sizeof(wt.RECT))
            return True, 0
        if msg.message == WM_NCHITTEST:
            # Use signed monitor coordinates, then convert physical client pixels to Qt units.
            pos = wt.POINT(ct.c_short(msg.lParam).value, ct.c_short(msg.lParam >> 16).value)
            user32.ScreenToClient(msg.hWnd, ct.byref(pos))
            scale = self.devicePixelRatioF()
            return True, self._hit_test(QPoint(int(pos.x/scale), int(pos.y/scale)))
        # HTMAXBUTTON gives Windows the Snap target, so Qt does not receive
        # the normal press. Capture the release to allow dragging off to cancel.
        if msg.message == WM_NCLBUTTONDOWN and msg.wParam == HTMAXBUTTON:
            user32.SetCapture(msg.hWnd)
            self._max_pressed = True
            self.controls.maximize.setDown(True)
            return True, 0
        if self._max_pressed and msg.message in (WM_LBUTTONUP, WM_CAPTURECHANGED):
            self._max_pressed = False
            button = self.controls.maximize
            button.setDown(False)
            if msg.message == WM_LBUTTONUP:
                user32.ReleaseCapture()
                scale = self.devicePixelRatioF()
                point = QPoint(int(ct.c_short(msg.lParam).value / scale),
                               int(ct.c_short(msg.lParam >> 16).value / scale))
                if self.childAt(point) is button:
                    button.click()
                return True, 0
        if msg.message in (WM_NCMOUSEMOVE, WM_NCMOUSELEAVE):
            button = self.controls.maximize
            hover = msg.message == WM_NCMOUSEMOVE and msg.wParam == HTMAXBUTTON
            if hover != button.native_hover:
                button.native_hover = hover
                button.update()
                if hover:
                    # TME_LEAVE | TME_NONCLIENT for the Windows Snap Layouts target.
                    track = MouseTrack(ct.sizeof(MouseTrack), 0x12, msg.hWnd, 0)
                    user32.TrackMouseEvent(ct.byref(track))
        return super().nativeEvent(kind, message)
