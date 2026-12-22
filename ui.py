import json
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QTime, QDate, QTimer, QByteArray
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QWidget, QLineEdit, QToolButton, QHBoxLayout, QVBoxLayout, QLabel, QMenu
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


def tool(layout, name, tip, action, size=19):
    b = QToolButton()
    b.setAccessibleName(tip)
    b.setToolTip(tip)
    b.setIcon(icon(name))
    b.setIconSize(QSize(size, size))
    b.setFixedSize(34, 34)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: action())
    layout.addWidget(b)
    return b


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
        self.timer.start()
        self.rebuild()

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
        menu = QMenu(self)
        menu.addAction("Remove shortcut", lambda: self.browser.remove_site(url))
        menu.exec(b.mapToGlobal(pos))

    def customize(self):
        menu = QMenu(self)
        menu.addAction("Solid background" if self.browser.scenic else "Aurora background", self.browser.toggle_scene)
        menu.addAction("Reset shortcuts", self.browser.reset_sites)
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
QWidget#shell, QDialog, QMessageBox, QInputDialog {background:#111621}
QWidget#toolbar {background:#1c2332}
QToolButton {background:transparent; border:none; border-radius:9px}
QToolButton:hover, QToolButton:checked {background:#323e54}
QToolButton:pressed {background:#41526a}
QToolButton#tile, QToolButton#edit {background:rgba(12,26,52,180);border:1px solid rgba(215,242,255,45);border-radius:17px;color:white;font:500 12px 'Segoe UI'}
QToolButton#tile {padding:9px 0 4px 0}
QToolButton#tile:hover, QToolButton#edit:hover {background:#263e63; border-color:#9cecdf}
QLineEdit {background:#101622; border:1px solid #303d52; border-radius:18px; padding:0 9px; min-height:34px;selection-background-color:#355f83}
QLineEdit:focus {border-color:#75ddcf}
QLineEdit#hero {min-height:52px; font:16px 'Segoe UI';background:rgba(249,252,255,247); color:#14243a;placeholder-text-color:#58687d; border-radius:26px;padding:0 15px;border:2px solid transparent}
QLineEdit#hero:focus {border-color:#92f4da}
QTabBar {background:transparent}
QTabBar::tab {background:#111621; padding:8px 12px; min-width:76px; max-width:206px; border-radius:10px;margin:1px}
QTabBar::tab:hover {background:#202a3a}
QTabBar::tab:selected {background:#303d52;color:white}
QTabBar::close-button {image:url(shared/close.svg);width:14px;height:14px;border-radius:6px}
QTabBar::close-button:hover {background:#5a6881}
QListWidget {background:#141c29;border:none;outline:none;padding:4px}
QListWidget::item {padding:9px;border-radius:8px;margin:1px}
QListWidget#sideTabs::item {padding:0 4px 0 9px}
QListWidget::item:hover {background:#243045}
QListWidget::item:selected, QMenu::item:selected {background:#31445b; color:white}
QMenu {background:#1b2332;border:1px solid #344158; padding:6px}
QMenu::item {padding:8px 30px 8px 22px;border-radius:6px}
QMenu::separator {height:1px;background:#354153;margin:5px}
QPushButton {background:#31445b;padding:7px 14px;border-radius:7px}
QPushButton:hover {background:#405670}
QPushButton:disabled {background:#232b38; color:#8191a9}
QCheckBox {spacing:9px;padding:6px 0}
QComboBox {padding:8px 12px;background:#202a3a;border-radius:9px}
QComboBox QAbstractItemView {background:#1b2332;color:#dfe6f3;selection-background-color:#355f83}
QSplitter::handle {background:#354158}
QProgressBar {border:none;background:#1c2332}
QProgressBar::chunk {background:#92f4da}
QToolTip {background:#1a2436;color:white;border:1px solid #40506a;padding:5px}
"""
