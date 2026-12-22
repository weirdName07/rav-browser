import json
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QTime, QDate, QTimer, QByteArray, QVariantAnimation, QEasingCurve, QRect, QEvent
from PySide6.QtGui import QIcon, QPainter, QPixmap, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QWidget, QLineEdit, QToolButton, QHBoxLayout, QVBoxLayout, QLabel, QMenu, QStyledItemDelegate, QStyle
)

ROOT = Path(__file__).resolve().parent
SHARED = ROOT / "shared"
PATHS = json.loads((SHARED / "icons.json").read_text())
DEFAULTS = json.loads((SHARED / "sites.json").read_text())
MINT = "#92f4da"
WHITE = "#e1e7f3"


@lru_cache(None)
def icon(name, color=WHITE):
    if name == "mark":
        return QIcon(str(SHARED / "rav.svg"))
    weight = 3.6 if name == "menu" else 1.8
    fill = color if name == "star" and color == MINT else "none"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
    <path d="{PATHS[name]}" stroke="{color}" stroke-width="{weight}" fill="{fill}"
    stroke-linecap="round" stroke-linejoin="round"/></svg>"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return QIcon(pix)


def box(parent=None, horizontal=False, gap=0, margins=(0,0,0,0)):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(gap)
    return layout


class Tool(QToolButton):
    """Animate the hover surface only. Clicks dispatch immediately."""
    hover = 0.
    motion = None

    def fade(self, target):
        if not self.motion:
            self.motion = QVariantAnimation(self, duration=105)
            self.motion.setEasingCurve(QEasingCurve.OutCubic)
            self.motion.valueChanged.connect(self.set_hover)
        self.motion.stop()
        self.motion.setStartValue(self.hover)
        self.motion.setEndValue(target)
        self.motion.start()

    def set_hover(self, amount):
        self.hover = amount
        self.update()

    def enterEvent(self, event):
        self.fade(1.)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.fade(0.)
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        down = self.isDown()
        level = self.hover if self.isEnabled() else 0
        if self.objectName() == "edit":
            background = QColor(12,26,52,190)
        elif self.isChecked():
            background = QColor("#204043")
        else:
            background = QColor(149,201,221,round(39*level))
        if down:
            background = QColor("#32515e")
        painter.setPen(QColor(MINT) if self.hasFocus() else Qt.NoPen)
        painter.setBrush(background)
        painter.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),11,11)
        side = self.iconSize().width() - (2 if down else 0)
        target = QRect(0,0,side,side)
        target.moveCenter(self.rect().center())
        painter.setOpacity(1 if self.isEnabled() else .35)
        self.icon().paint(painter,target)
        painter.end()


class Menu(QMenu):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)


class ResultRow(QStyledItemDelegate):
    """Paint title, origin and source in one pass for long result lists."""
    def sizeHint(self, option, index):
        return QSize(0, 60)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(1,2,-1,-2)
        selected = bool(option.state & QStyle.State_Selected)
        if selected or option.state & QStyle.State_MouseOver:
            painter.setBrush(QColor("#214140" if selected else "#253347"))
            painter.setPen(QColor("#36615e") if selected else Qt.NoPen)
            painter.drawRoundedRect(rect, 13, 13)
        title, _, detail = index.data().partition("\n")
        kind = index.data(Qt.UserRole+1)
        width = rect.width() - 64
        x, y = rect.left()+48, rect.top()
        index.data(Qt.DecorationRole).paint(painter, QRect(rect.left()+14,y+17,21,21))
        font = option.font
        font.setPixelSize(12)
        painter.setFont(font)
        if kind:
            tag = painter.fontMetrics().horizontalAdvance(kind) + 24
            width -= tag+10
            badge = QRect(rect.right()-tag-12,y+15,tag,26)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#183031" if selected else "#263448"))
            painter.drawRoundedRect(badge,10,10)
            painter.setPen(QColor(MINT if selected else "#adbed4"))
            painter.drawText(badge, Qt.AlignCenter, kind)
        painter.setPen(QColor("#adbed4"))
        painter.drawText(x,y+41,painter.fontMetrics().elidedText(detail,Qt.ElideRight,width))
        font.setPixelSize(14)
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#ecf4fa"))
        painter.drawText(x,y+(23 if detail else 33),painter.fontMetrics().elidedText(title,Qt.ElideRight,width))
        painter.restore()


def tool(layout, name, tip, action, size=19):
    b = Tool()
    b.setAccessibleName(tip)
    b.setToolTip(tip)
    b.setIcon(icon(name))
    b.setIconSize(QSize(size, size))
    b.setFixedSize(34, 34)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: action())
    layout.addWidget(b)
    return b


class TabTrail(QWidget):
    """Hold Control to see nearby tabs. A short tap never waits for the overlay."""
    def __init__(self, pane):
        super().__init__(pane)
        self.pane = pane
        self.delay = QTimer(self, interval=180, singleShot=True)
        self.delay.timeout.connect(self.reveal)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def step(self):
        if self.isVisible():
            self.update()
        elif not self.delay.isActive():
            QApplication.instance().installEventFilter(self)
            self.delay.start()

    def reveal(self):
        if not self.pane.isVisible() or self.pane.tabs.count() < 2:
            self.dismiss()
            return
        self.resize(min(self.pane.width()-36, 460), 130)
        self.move((self.pane.width()-self.width())//2, self.pane.pages.y()+20)
        self.raise_()
        self.show()

    def dismiss(self):
        self.delay.stop()
        self.hide()
        QApplication.instance().removeEventFilter(self)

    def eventFilter(self, obj, event):
        if ((event.type() == QEvent.KeyRelease and event.key() == Qt.Key_Control)
                or event.type() in (QEvent.WindowDeactivate, QEvent.MouseButtonPress)
                or (event.type() == QEvent.Hide and obj is self.pane)):
            self.dismiss()
        return False

    def paintEvent(self, event):
        tabs = self.pane.tabs
        count, index = tabs.count(), tabs.currentIndex()
        if index < 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#44606f"))
        p.setBrush(QColor("#101b29"))
        p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1), 22, 22)
        n = min(count, 7 if self.width() >= 405 else 5)
        start = max(0, min(count-n, index-n//2))
        left = (self.width() - n*54)//2
        for i in range(start,start+n):
            x = left+(i-start)*54
            active = i == index
            p.setBrush(QColor("#264b4e" if active else "#202f43"))
            p.setPen(QColor(MINT) if active else Qt.NoPen)
            p.drawRoundedRect(x+4,14,46,44,14,14)
            tabs.tabIcon(i).paint(p,QRect(x+16,25,22,22))
        p.setPen(QColor(WHITE))
        tab = self.pane.tab()
        title = p.fontMetrics().elidedText(tab.label(), Qt.ElideRight, self.width()-40)
        p.drawText(QRect(8,63,self.width()-16,27), Qt.AlignCenter, title)
        p.setPen(QColor(MINT))
        position = f"{index+1} of {count}"
        if tab.group:
            position = f"{tab.group[:22]}    ·    {position}"
        p.drawText(QRect(8,89,self.width()-16,24), Qt.AlignCenter, position)
        p.end()


class Address(QLineEdit):
    def focusInEvent(self, event):
        self.just_focused = True
        super().focusInEvent(event)
        self.selectAll()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if getattr(self, "just_focused", False) and not self.hasSelectedText():
            self.selectAll()
        self.just_focused = False

    def keyPressEvent(self, event):
        self.just_focused = False
        super().keyPressEvent(event)


@lru_cache(1)
def wallpaper():
    return QPixmap(str(SHARED / "aurora.png"))


class Home(QWidget):
    def __init__(self, browser, navigate):
        super().__init__()
        self.browser = browser
        self.navigate = navigate
        self.setMinimumSize(260, 260)
        column = box(self, gap=18, margins=(16, 8, 16, 10))
        column.addStretch(4)
        brand = box(horizontal=True, gap=12)
        brand.addStretch()
        logo = QLabel()
        logo.setPixmap(icon("mark").pixmap(58, 58))
        brand.addWidget(logo)
        word = QLabel("rav")
        word.setStyleSheet("font: 600 52px 'Segoe UI'; color: white; letter-spacing:-2px")
        brand.addWidget(word)
        brand.addStretch()
        column.addLayout(brand)
        self.search = Address()
        self.search.setObjectName("hero")
        self.search.setMaximumWidth(630)
        self.search.setMinimumWidth(50)
        self.search.setFixedHeight(56)
        self.search.setTextMargins(4, 0, 4, 0)
        self.search.setPlaceholderText("Search the web or enter a URL")
        self.search.addAction(icon("search", "#405471"), QLineEdit.LeadingPosition)
        self.search.addAction(icon("forward", "#334868"), QLineEdit.TrailingPosition).triggered.connect(self.go)
        self.search.returnPressed.connect(self.go)
        line = box(horizontal=True)
        line.addStretch(1)
        line.addWidget(self.search, 50)
        line.addStretch(1)
        column.addLayout(line)
        self.links = box(horizontal=True, gap=4)
        self.links.addStretch()
        self.items = []
        self.add_link = self.tile("Add", "plus", WHITE, browser.add_site)
        self.links.addStretch()
        column.addLayout(self.links)
        column.addStretch(6)
        footer = box(horizontal=True, gap=12)
        self.time = QLabel()
        self.time.setStyleSheet("font: 500 24px 'Segoe UI'; color:white")
        footer.addWidget(self.time)
        self.date = QLabel()
        footer.addWidget(self.date)
        footer.addStretch()
        edit = tool(footer, "edit", "Customize new tab", self.customize, 16)
        edit.setObjectName("edit")
        column.addLayout(footer)
        self.tick()
        self.timer = QTimer(self, interval=15000)
        self.timer.timeout.connect(self.tick)
        self.rebuild()

    def showEvent(self, event):
        self.tick()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()

    def go(self):
        if self.search.text().strip():
            self.navigate(self.search.text())
            self.search.clear()

    def tick(self):
        self.time.setText(QTime.currentTime().toString("HH:mm"))
        self.date.setText(QDate.currentDate().toString("dddd, MMMM d"))

    def tile(self, title, glyph, color, callback):
        button = QToolButton()
        button.setObjectName("tile")
        button.setIcon(icon(glyph, color))
        button.setIconSize(QSize(25, 25))
        button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        button.setText(button.fontMetrics().elidedText(title.replace("&", "&&"), Qt.ElideRight, 70))
        button.setFixedSize(80, 74)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda: callback())
        self.links.insertWidget(max(1, self.links.count()-2), button)
        return button

    def rebuild(self):
        for b in self.items:
            self.links.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.items.clear()
        for name, url, glyph, color in self.browser.sites:
            b = self.tile(name, glyph, color, lambda url=url: self.navigate(url))
            b.setToolTip(url + "\nRight-click to remove")
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, b=b, url=url: self.remove_menu(b, pos, url))
            self.items.append(b)
        self.fit()
        self.update()

    def remove_menu(self, b, pos, url):
        menu = Menu(self)
        menu.addAction(icon("trash"), "Remove shortcut", lambda: self.browser.remove_site(url))
        menu.exec(b.mapToGlobal(pos))

    def customize(self):
        menu = Menu(self)
        menu.addAction(icon("screen"), "Solid background" if self.browser.scenic else "Aurora background", self.browser.toggle_scene)
        menu.addAction(icon("undo"), "Reset shortcuts", self.browser.reset_sites)
        menu.exec(self.cursor().pos())

    def fit(self):
        capacity = max(0, (self.width()-32)//84 - 1)
        for i, b in enumerate(self.items):
            b.setVisible(i < capacity)
        self.date.setVisible(self.width() > 370)

    def resizeEvent(self, event):
        self.fit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), "#0c1830")
        if self.browser.scenic:
            image = wallpaper()
            factor = max(self.width()/image.width(), self.height()/image.height())
            w, h = int(image.width()*factor), int(image.height()*factor)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap((self.width()-w)//2, (self.height()-h)//2, w, h, image)
        painter.end()


STYLE = """
QWidget {color:#dfe6f3; font:14px 'Segoe UI'}
QWidget#shell, QDialog, QMessageBox, QInputDialog {background:#0e1520}
QDialog#panel {background:transparent}
QWidget#surface {background:#141e2d;border:1px solid #374960;border-radius:21px}
QWidget#toolbar {background:#182332}
QToolButton {background:transparent; border:none; border-radius:10px}
QToolButton:hover {background:#293b50}
QToolButton#tile, QToolButton#edit {background:rgba(12,26,52,180);border:1px solid rgba(215,242,255,45);border-radius:17px;color:white;font:500 12px 'Segoe UI'}
QToolButton#tile {padding:9px 0 4px 0}
QToolButton#tile:hover, QToolButton#edit:hover {background:#263e63; border-color:#9cecdf}
QLineEdit {background:#0e1724; border:1px solid #304156; border-radius:18px; padding:0 11px; min-height:36px;placeholder-text-color:#91a4bd;selection-background-color:#355f83}
QLineEdit:focus {background:#111d2b;border-color:#6ecabb}
QLineEdit#filter {background:#0d1521;min-height:44px; padding:0 12px;border-radius:15px}
QLineEdit#filter:focus {border-color:#6ecabb}
QLineEdit#hero {min-height:52px; font:16px 'Segoe UI';background:rgba(249,252,255,247); color:#14243a;placeholder-text-color:#58687d; border-radius:26px;padding:0 15px;border:2px solid transparent}
QLineEdit#hero:focus {border-color:#92f4da}
QTabBar {background:transparent}
QTabBar::tab {background:transparent; padding:7px 12px; min-width:136px; max-width:210px; border:1px solid transparent;border-radius:11px;margin:1px 2px;color:#b9c9dc}
QTabBar::tab:hover {background:#1e2c40}
QTabBar::tab:selected {background:qlineargradient(x1:0, y1:0, x2:1, y2:1,stop:0 #244348,stop:1 #1d303f);border:1px solid #3d6c6d;color:#effffc}
QTabBar::close-button {margin-right:5px;image:url(shared/close.svg);width:16px;height:16px;border-radius:7px}
QTabBar::close-button:hover {background:#506579}
QListWidget {background:#101925;border:none;outline:none;padding:5px;border-radius:14px}
QListWidget::item {padding:9px;border-radius:10px;margin:1px}
QListWidget#sideTabs {background:#111b29;border-radius:0;padding:6px}
QListWidget#sideTabs::item {padding:0 5px 0 10px;border:1px solid transparent;margin:2px 0}
QListWidget::item:hover {background:#223146}
QListWidget::item:selected, QMenu::item:selected {background:#254143;color:#f2ffff}
QListWidget#sideTabs::item:selected {background:#213d42;border:1px solid #376365;border-left:3px solid #92f4da}
QMenu {background:#151f2e;border:1px solid #36455b;border-radius:17px;padding:7px;menu-scrollable:1}
QMenu::item {padding:7px 22px 7px 12px;border-radius:9px}
QMenu::item:disabled {color:#77869c}
QMenu::icon {padding-left:10px}
QMenu::separator {height:1px;background:#2c3a50;margin:5px 12px}
QWidget#quick {background:#202e40;border-radius:12px}
QPushButton {background:#26374a;padding:9px 14px;border-radius:11px;border:1px solid #34485e}
QPushButton:hover {background:#30485d;border-color:#52727d}
QPushButton:pressed {background:#1b2c3e}
QPushButton#primary {font-weight:600;background:#92f4da;color:#0e242a;border:none;padding:10px 16px}
QPushButton#primary:hover {background:#b5ffec}
QPushButton#primary:pressed {background:#71d5bb}
QPushButton:disabled {background:#232b38; color:#8191a9}
QCheckBox {spacing:10px;padding:5px 0}
QCheckBox::indicator {width:18px;height:18px;background:#0f1824;border:1px solid #475975;border-radius:6px}
QCheckBox::indicator:checked {background:#2c776b;border-color:#8df5de;image:url(shared/check.svg)}
QComboBox {padding:10px 12px;background:#202e40;border-radius:11px}
QComboBox::drop-down {border:none;width:32px}
QComboBox::down-arrow {image:url(shared/down.svg);width:16px;height:16px}
QComboBox QAbstractItemView {background:#1b2332;color:#dfe6f3;selection-background-color:#355f83}
QScrollBar:vertical {background:transparent;width:8px;margin:3px 0}
QScrollBar::handle:vertical {background:#42546a;border-radius:4px;min-height:24px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none}
QSplitter::handle {background:#354158}
QProgressBar {border:none;background:#182332}
QProgressBar::chunk {background:#92f4da}
QToolTip {background:#1a2436;color:white;border:1px solid #40506a;padding:5px}
""".replace("url(shared/", f"url({SHARED.as_posix()}/")
