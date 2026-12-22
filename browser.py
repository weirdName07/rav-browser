import json
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

from PySide6.QtCore import Qt, QUrl, QSettings, QSize, QStandardPaths
from PySide6.QtGui import QShortcut, QIcon, QColor
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineUrlRequestInterceptor, QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QTabBar, QSplitter, QStackedWidget, QListWidget, QListWidgetItem,
    QMenu, QLineEdit, QProgressBar, QDialog, QPushButton, QInputDialog, QFileDialog, QMessageBox
)
from features import Features, ENGINES, address_only, confirm, panel, description
from ui import Home, box, icon, tool, Address, STYLE, ROOT, SHARED, DEFAULTS, MINT, WHITE

BLOCKED = set((SHARED / "blocked.txt").read_text().split())


def blocked(host):
    host = host.lower().rstrip(".")
    while host:
        if host in BLOCKED:
            return True
        host = host.partition(".")[2]
    return False


def destination(text, engine="DuckDuckGo"):
    text = text.strip()
    if not text:
        return QUrl("about:blank")
    if " " not in text and ("." in text or text.startswith(("https://", "http://", "localhost"))):
        url = QUrl(text if "://" in text else "https://" + text)
        if url.isValid() and url.scheme() in ("http", "https") and url.host():
            return url
    return QUrl(ENGINES[engine] + quote_plus(text))


class Filter(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, request):
        if blocked(request.requestUrl().host()):
            request.block(True)


class Tab(QStackedWidget):
    def __init__(self, pane):
        super().__init__()
        self.pane = pane
        self.home = Home(pane.browser, self.open)
        self.pending = ""
        self.pending_title = ""
        self.pinned = False
        self.idle_since = time.monotonic()
        self.web = QWebEngineView(pane.browser.profile)
        self.web.page().permissionRequested.connect(self.permission)
        self.web.page().audioMutedChanged.connect(self.changed)
        self.web.page().lifecycleStateChanged.connect(self.changed)
        self.web.page().visibleChanged.connect(self.visibility)
        self.web.page().printRequested.connect(self.export_pdf)
        self.web.page().pdfPrintingFinished.connect(self.print_finished)
        self.inspector = None
        self.web.page().setBackgroundColor(QColor("#101622"))
        self.addWidget(self.home)
        self.addWidget(self.web)
        self.progress = 100
        self.web.urlChanged.connect(self.changed)
        self.web.titleChanged.connect(self.changed)
        self.web.iconChanged.connect(self.changed)
        self.web.loadStarted.connect(lambda: self.loading(1))
        self.web.loadProgress.connect(self.loading)
        self.web.loadFinished.connect(self.finished)
        self.web.page().newWindowRequested.connect(self.popup)
        self.web.page().windowCloseRequested.connect(self.close_requested)

    def permission(self, request):
        labels = {"MediaAudioCapture": "microphone", "MediaVideoCapture": "camera",
                  "MediaAudioVideoCapture": "camera and microphone", "Geolocation": "location"}
        name = labels.get(request.permissionType().name)
        url = self.web.url()
        origin = request.origin()
        if (name and self.web.isVisible() and self.pane.browser.isActiveWindow()
                and url.scheme() == origin.scheme() == "https" and url.host() == origin.host()
                and url.port(443) == origin.port(443)
                and confirm(self, "Site permission", f"Allow {origin.toString()} to use your {name}?")
                and self.web.url() == url and self.web.isVisible()):
            request.grant()
        else:
            request.deny()

    def export_pdf(self):
        if self.currentWidget() != self.web or not self.isVisible():
            return
        path, _ = QFileDialog.getSaveFileName(self, "rav   /   Save as PDF", "page.pdf", "PDF (*.pdf)")
        if path:
            self.web.page().printToPdf(path)

    def print_finished(self, path, ok):
        if not ok:
            QMessageBox.warning(self, "rav", "Could not save the PDF.")

    def inspect(self):
        if self.currentWidget() != self.web:
            return
        if self.inspector is None:
            self.inspector = QWebEngineView(self.pane.browser.profile, self)
            self.inspector.setWindowFlag(Qt.Window)
            self.inspector.setWindowTitle("rav   /   Developer tools")
            self.inspector.resize(950, 700)
            self.web.page().setDevToolsPage(self.inspector.page())
        self.inspector.show()
        self.inspector.raise_()

    def visibility(self, visible):
        self.idle_since = time.monotonic()

    def suspend_if_idle(self):
        page = self.web.page()
        states = QWebEnginePage.LifecycleState
        if (not self.pinned and not self.pending and not self.web.isVisible()
                and not page.recentlyAudible() and not page.isLoading() and not self.inspector
                and time.monotonic() - self.idle_since >= 600
                and page.recommendedState() in (states.Discarded, states.Frozen)):
            page.setLifecycleState(page.recommendedState())

    def activate(self):
        if self.pending:
            self.open(self.pending)
        elif self.web.page().lifecycleState() != QWebEnginePage.LifecycleState.Active:
            self.web.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)

    def close_requested(self):
        self.pane.close_tab(self.pane.index(self))

    def popup(self, request):
        if request.isUserInitiated():
            new = self.pane.add()
            new.setCurrentWidget(new.web)
            request.openIn(new.web.page())

    def url(self):
        return self.pending or (self.web.url().toString() if self.currentWidget() == self.web else "")

    def label(self):
        if self.pending:
            return self.pending_title or self.pending
        return (self.web.title() or self.web.url().host() or "Loading…") if self.currentWidget() == self.web else "New tab"

    def open(self, text):
        if not text.strip():
            return
        self.pending = ""
        self.pane.address.setModified(False)
        self.setCurrentWidget(self.web)
        self.web.setUrl(destination(text, self.pane.browser.engine))
        self.web.setFocus()
        self.changed()

    def changed(self):
        self.pane.update_tab(self)

    def loading(self, value):
        self.progress = value
        if self == self.pane.tab():
            self.pane.refresh()

    def finished(self, ok):
        self.loading(100)
        if ok and self.web.url().scheme() in ("http", "https"):
            history = self.pane.browser.history
            key = address_only(self.web.url().toString())
            history.pop(key, None)
            history[key] = self.web.title()
            if len(history) > 500:
                history.pop(next(iter(history)))


class Pane(QWidget):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.closed = []
        self.setMinimumWidth(340)
        layout = box(self)
        strip = box(horizontal=True, gap=2, margins=(6,4,6,4))
        layout.addLayout(strip)
        if browser.private:
            badge = QLabel("Private")
            badge.setStyleSheet("color:#cbb3ff;padding:4px")
            strip.addWidget(badge)
        self.side_button = tool(strip, "side", "Toggle vertical tabs", browser.rotate)
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setElideMode(Qt.ElideRight)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.tab_menu)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.switch)
        self.tabs.tabMoved.connect(self.sync_list)
        self.tabs.tabMoved.connect(browser.schedule)
        strip.addWidget(self.tabs)
        tool(strip, "plus", "New tab   Ctrl+T", self.add)
        strip.addStretch()
        self.jump_button = tool(strip, "search", "Search tabs and saved pages   Ctrl+Shift+A", browser.jump, 17)
        if not browser.private:
            tool(strip, "tabs", "Workspaces   Ctrl+Shift+S", browser.workspace_dialog, 17)
        self.split_button = tool(strip, "split", "Toggle split view", browser.split)
        tool(strip, "menu", "rav menu", self.menu)
        toolbar = QWidget(objectName="toolbar")
        layout.addWidget(toolbar)
        nav = box(toolbar, True, 1, (7,5,7,5))
        self.back_button = tool(nav, "back", "Back", self.back)
        self.next_button = tool(nav, "forward", "Forward", self.forward)
        self.reload_button = tool(nav, "reload", "Reload or stop", self.reload)
        self.home_button = tool(nav, "home", "New tab page", self.home)
        self.address = Address()
        self.address.setPlaceholderText(f"Search {browser.engine} or enter a URL")
        self.address.setMinimumWidth(60)
        self.address.returnPressed.connect(lambda: self.tab().open(self.address.text()))
        self.indicator = self.address.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.indicator.triggered.connect(self.info)
        self.star = self.address.addAction(icon("star"), QLineEdit.TrailingPosition)
        self.star.triggered.connect(self.bookmark)
        nav.addWidget(self.address, 1)
        tool(nav, "book", "Bookmarks   Ctrl+Shift+O", lambda: browser.library(self, True))
        self.download_button = tool(nav, "download", "Downloads   Ctrl+J", browser.downloads_menu)
        self.progress = QProgressBar(textVisible=False)
        self.progress.setFixedHeight(2)
        layout.addWidget(self.progress)
        content = box(horizontal=True)
        layout.addLayout(content, 1)
        self.side = QListWidget()
        self.side.setFixedWidth(180)
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side.setContextMenuPolicy(Qt.CustomContextMenu)
        self.side.customContextMenuRequested.connect(self.tab_menu)
        self.side.currentRowChanged.connect(self.tabs.setCurrentIndex)
        content.addWidget(self.side)
        self.pages = QStackedWidget()
        content.addWidget(self.pages, 1)
        self.find_bar = QWidget()
        find = box(self.find_bar, True, 4, (10,4,10,4))
        self.query = QLineEdit(placeholderText="Find on page")
        self.query.returnPressed.connect(self.find)
        find.addWidget(self.query)
        tool(find, "up", "Previous match", lambda: self.find(True))
        tool(find, "down", "Next match", self.find)
        tool(find, "close", "Close search", self.end_find)
        layout.addWidget(self.find_bar)
        self.find_bar.hide()
        self.add()
        self.orientation()

    def resizeEvent(self, event):
        wide = self.width() > 530
        self.home_button.setVisible(wide)
        self.download_button.setVisible(wide)
        self.side.setFixedWidth(194 if wide else 126)
        if self.browser.vertical:
            self.sync_list()

    def tab(self):
        return self.pages.currentWidget()

    def view(self):
        return self.tab().web

    def index(self, tab):
        return next((i for i in range(self.tabs.count()) if self.tabs.tabData(i) == tab), -1)

    def add(self, url="", background=False):
        tab = Tab(self)
        self.pages.addWidget(tab)
        i = self.tabs.addTab(icon("mark"), "New tab")
        self.tabs.setTabData(i, tab)
        if background:
            self.sync_list()
            return tab
        self.tabs.setCurrentIndex(i)
        self.switch(i)
        self.sync_list()
        if url:
            tab.open(url)
        else:
            self.location()
        return tab

    def switch(self, index):
        tab = self.tabs.tabData(index)
        if tab:
            self.end_find()
            self.pages.setCurrentWidget(tab)
            if not self.isHidden():
                tab.activate()
            self.side.blockSignals(True)
            self.side.setCurrentRow(index)
            self.side.blockSignals(False)
            self.browser.schedule()
            self.refresh(True)

    def sync_list(self):
        self.side.blockSignals(True)
        self.side.clear()
        for i in range(self.tabs.count()):
            item = QListWidgetItem(self.tabs.tabIcon(i), self.tabs.tabText(i).replace("&&", "&"))
            item.setToolTip(self.tabs.tabToolTip(i))
            self.side.addItem(item)
            if self.browser.vertical:
                item.setSizeHint(QSize(0, 38))
                title = item.text()
                item.setText("")
                item.setIcon(QIcon())
                row = QWidget()
                controls = box(row, True)
                symbol = QLabel()
                symbol.setPixmap(self.tabs.tabIcon(i).pixmap(16,16))
                controls.addWidget(symbol)
                label = QLabel()
                label.setTextFormat(Qt.PlainText)
                label.setText(label.fontMetrics().elidedText(title, Qt.ElideRight, self.side.width()-92))
                controls.setSpacing(6)
                controls.addWidget(label, 1)
                tool(controls, "close", "Close tab", lambda item=item: self.close_tab(self.side.row(item)), 15)
                self.side.setItemWidget(item, row)
        self.side.setCurrentRow(self.tabs.currentIndex())
        self.side.blockSignals(False)

    def orientation(self):
        vertical = self.browser.vertical
        self.side.setVisible(vertical)
        self.tabs.setVisible(not vertical)
        self.side_button.setIcon(icon("side", MINT if vertical else WHITE))
        self.sync_list()

    def close_tab(self, i):
        tab = self.tabs.tabData(i)
        if not tab:
            return
        if tab.url() and QUrl(tab.url()).scheme() in ("http", "https"):
            self.closed = (self.closed + [tab.url()])[-25:]
        self.browser.schedule()
        self.tabs.removeTab(i)
        self.pages.removeWidget(tab)
        tab.web.stop()
        tab.deleteLater()
        if not self.tabs.count():
            self.add()
        self.sync_list()

    def reopen(self):
        if self.closed:
            self.add(self.closed.pop())

    def update_tab(self, tab):
        i = self.index(tab)
        if i < 0:
            return
        self.browser.schedule()
        prefix = ("◆ " if tab.pinned else "") + ("Muted · " if tab.web.page().isAudioMuted() else "")
        self.tabs.setTabText(i, prefix + tab.label()[:32].replace("&", "&&"))
        self.tabs.setTabToolTip(i, tab.url() or "New tab")
        fav = tab.web.icon()
        self.tabs.setTabIcon(i, fav if tab.url() and not fav.isNull() else icon("mark"))
        self.sync_list()
        if tab == self.tab():
            self.refresh()

    def refresh(self, force=False):
        t = self.tab()
        if not t:
            return
        url = t.url()
        page = t.currentWidget() == t.web
        if force or not self.address.isModified() or not self.address.hasFocus():
            if self.address.text() != url:
                self.address.setText(url)
        self.indicator.setIcon(icon("lock" if url.startswith("https://") else "globe" if page else "search"))
        self.star.setVisible(url.startswith(("https://","http://")))
        self.star.setIcon(icon("star", MINT if url in self.browser.bookmarks else WHITE))
        self.back_button.setEnabled(page)
        self.next_button.setEnabled(t.web.history().canGoForward() if page else bool(t.web.url().host()))
        self.reload_button.setEnabled(page)
        self.reload_button.setIcon(icon("close" if t.progress < 100 else "reload"))
        self.progress.setValue(t.progress if page and t.progress < 100 else 0)

    def location(self):
        self.address.setFocus()
        self.address.selectAll()

    def home(self):
        self.view().stop()
        self.tab().setCurrentWidget(self.tab().home)
        self.update_tab(self.tab())
        self.refresh(True)
        self.location()

    def back(self):
        if self.tab().currentWidget() == self.view():
            if self.view().history().canGoBack():
                self.view().back()
            else:
                self.home()

    def forward(self):
        if self.tab().currentWidget() == self.view():
            self.view().forward()
        elif self.view().url().host():
            self.tab().setCurrentWidget(self.view())
            self.update_tab(self.tab())

    def reload(self):
        if self.tab().progress < 100:
            self.view().stop()
        elif self.tab().url():
            self.view().reload()

    def info(self):
        if not self.tab().url():
            self.location()
            return
        origin = self.view().url().adjusted(QUrl.ComponentFormattingOption(
            (QUrl.RemovePath | QUrl.RemoveQuery | QUrl.RemoveFragment | QUrl.RemoveUserInfo).value))
        dialog, layout = panel(self, "Site controls")
        layout.addWidget(description(origin.toString()))
        grants = self.browser.profile.listPermissionsForOrigin(origin)
        if grants:
            for grant in grants:
                layout.addWidget(description(f"{grant.permissionType().name}    ·    {grant.state().name}"))
        else:
            layout.addWidget(description("No stored permission decisions for this origin."))
        def reset():
            for grant in grants:
                grant.reset()
            dialog.accept()
        layout.addWidget(QPushButton("Reset permission decisions", clicked=reset))
        layout.addWidget(QPushButton("Done", clicked=dialog.accept))
        dialog.exec()

    def bookmark(self):
        url = self.tab().url()
        if not url.startswith(("https://","http://")):
            return
        marks = self.browser.bookmarks
        if url in marks:
            del marks[url]
        else:
            marks[url] = self.tab().label()
        self.browser.save()

    def start_find(self):
        if self.tab().url():
            self.find_bar.show()
            self.query.setFocus()
            self.query.selectAll()
        else:
            self.tab().home.search.setFocus()

    def find(self, reverse=False):
        self.view().findText(self.query.text(), QWebEnginePage.FindBackward if reverse else QWebEnginePage.FindFlags())

    def end_find(self):
        if not self.find_bar.isHidden():
            self.view().findText("")
            self.find_bar.hide()

    def zoom(self, delta):
        view = self.view()
        view.setZoomFactor(max(.3, min(4, view.zoomFactor()+delta)) if delta else 1)

    def pin(self, tab):
        tab.pinned = not tab.pinned
        target = sum(1 for i in range(self.tabs.count()) if self.tabs.tabData(i).pinned and self.tabs.tabData(i) != tab)
        self.tabs.moveTab(self.index(tab), target)
        tab.changed()

    def close_others(self, keep):
        for i in reversed(range(self.tabs.count())):
            tab = self.tabs.tabData(i)
            if tab is not keep and not tab.pinned:
                self.close_tab(i)

    def tab_menu(self, pos):
        i = self.side.indexAt(pos).row() if self.browser.vertical else self.tabs.tabAt(pos)
        if i < 0:
            return
        tab = self.tabs.tabData(i)
        menu = QMenu(self)
        menu.addAction("Unpin" if tab.pinned else "Pin", lambda: self.pin(tab))
        page = tab.web.page()
        menu.addAction("Unmute tab" if page.isAudioMuted() else "Mute tab",
                       lambda: page.setAudioMuted(not page.isAudioMuted()))
        menu.addAction("Duplicate", lambda: self.add(tab.url()))
        menu.addAction("Close other unpinned tabs", lambda: self.close_others(tab))
        menu.addAction("Open in other pane", lambda: self.browser.other(self, tab.url()))
        menu.addAction("Close tab", lambda: self.close_tab(self.index(tab)))
        menu.addAction("Reopen closed tab", self.reopen).setEnabled(bool(self.closed))
        menu.exec(self.cursor().pos())

    def menu(self):
        m = QMenu(self)
        m.addAction(icon("plus"), "New tab    Ctrl+T", lambda: self.add())
        m.addAction(icon("shield"), "New private window    Ctrl+Shift+N", self.browser.new_private)
        m.addAction(icon("tabs"), "Search tabs    Ctrl+Shift+A", self.browser.jump)
        if not self.browser.private:
            m.addAction("Workspaces    Ctrl+Shift+S", self.browser.workspace_dialog)
        m.addAction("Reopen closed tab    Ctrl+Shift+T", self.reopen).setEnabled(bool(self.closed))
        m.addAction("Close tab    Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex()))
        m.addSeparator()
        m.addAction(icon("book"), "Bookmarks", lambda: self.browser.library(self, True))
        m.addAction(icon("history"), "Session history    Ctrl+H", lambda: self.browser.library(self, False))
        m.addAction(icon("download"), "Downloads    Ctrl+J", self.browser.downloads_menu)
        m.addAction(icon("search"), "Find on page    Ctrl+F", self.start_find)
        m.addAction(icon("copy"), "Copy address", lambda: QApplication.clipboard().setText(self.tab().url()))
        m.addSeparator()
        zoom = m.addMenu(f"Zoom    {self.view().zoomFactor():.0%}")
        for name, delta in [("Zoom in",.1), ("Reset",0), ("Zoom out",-.1)]:
            zoom.addAction(name, lambda checked=False, d=delta: self.zoom(d))
        m.addAction("Full screen    F11", self.browser.fullscreen)
        m.addAction("Horizontal tabs" if self.browser.vertical else "Vertical tabs", self.browser.rotate)
        m.addAction("Toggle split view", self.browser.split)
        m.addAction("Save page as PDF    Ctrl+P", self.tab().export_pdf)
        m.addAction(icon("code"), "Developer tools    F12", self.tab().inspect)
        m.addSeparator()
        if not self.browser.private:
            m.addAction("Extensions", self.browser.extensions_dialog)
            m.addAction("Settings    Ctrl+,", self.browser.preferences)
        else:
            m.addAction("Clear browsing data", self.browser.clear_data)
        m.exec(self.cursor().pos())


class Browser(Features, QWidget):
    def __init__(self, settings=None, private=False, profile_path=None):
        super().__init__(objectName="shell")
        self.setWindowTitle("rav")
        self.setWindowIcon(QIcon(str(ROOT / "rav.ico")))
        self.setStyleSheet(STYLE)
        self.resize(1300, 840)
        self.settings = settings or QSettings("rav", "Browser")
        self.init_profile(private, profile_path)
        self.vertical = self.settings.value("vertical", False, type=bool)
        self.scenic = self.settings.value("scenic", True, type=bool)
        self.bookmarks = {} if private else json.loads(self.settings.value("bookmarks", "{}"))
        self.sites = DEFAULTS.copy() if private else json.loads(self.settings.value("sites", json.dumps(DEFAULTS)))
        self.history = {}
        self.downloads = []
        layout = box(self)
        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter)
        self.panes = [Pane(self), Pane(self)]
        for pane in self.panes:
            self.splitter.addWidget(pane)
        self.panes[1].hide()
        self.active = self.panes[0]
        self.active.location()
        QApplication.instance().focusChanged.connect(self.focus_changed)
        profile = self.profile
        self.splitter.splitterMoved.connect(self.schedule)
        self.interceptor = Filter(profile)
        profile.setUrlRequestInterceptor(self.interceptor)
        profile.downloadRequested.connect(self.download)
        shortcuts = {
            "Ctrl+Shift+N": self.new_private,
            "Ctrl+Shift+A": self.jump,
            "Ctrl+K": self.jump,
            "Ctrl+P": lambda: self.active.tab().export_pdf(),
            "F12": lambda: self.active.tab().inspect(),
            "Ctrl+T": lambda: self.active.add(),
            "Ctrl+Shift+T": lambda: self.active.reopen(),
            "Ctrl+W": lambda: self.active.close_tab(self.active.tabs.currentIndex()),
            "Ctrl+L": lambda: self.active.location(),
            "Ctrl+R": lambda: self.active.reload(),
            "F5": lambda: self.active.reload(),
            "Alt+Left": lambda: self.active.back(),
            "Alt+Right": lambda: self.active.forward(),
            "Alt+Home": lambda: self.active.home(),
            "Ctrl+D": lambda: self.active.bookmark(),
            "Ctrl+Shift+O": lambda: self.library(self.active, True),
            "Ctrl+H": lambda: self.library(self.active, False),
            "Ctrl+J": self.downloads_menu,
            "Ctrl+F": lambda: self.active.start_find(),
            "Ctrl+Tab": lambda: self.cycle(1),
            "Ctrl+Shift+Tab": lambda: self.cycle(-1),
            "Ctrl+=": lambda: self.active.zoom(.1),
            "Ctrl++": lambda: self.active.zoom(.1),
            "Ctrl+-": lambda: self.active.zoom(-.1),
            "Ctrl+0": lambda: self.active.zoom(0),
            "F11": self.fullscreen,
            "Escape": self.escape,
        }
        if not private:
            shortcuts["Ctrl+Shift+S"] = self.workspace_dialog
            shortcuts["Ctrl+,"] = self.preferences
        for key, action in shortcuts.items():
            QShortcut(key, self, activated=action)
        for number in range(1,10):
            QShortcut(f"Ctrl+{number}", self, activated=lambda n=number: self.select_number(n))
        self.start_session()

    def select_number(self, n):
        tabs = self.active.tabs
        if n == 9 or n <= tabs.count():
            tabs.setCurrentIndex(tabs.count()-1 if n == 9 else n-1)

    def cycle(self, delta):
        tabs = self.active.tabs
        tabs.setCurrentIndex((tabs.currentIndex()+delta) % tabs.count())

    def escape(self):
        pane = self.active
        if pane.find_bar.isVisible():
            pane.end_find()
        elif self.isFullScreen():
            self.showNormal()
        else:
            pane.refresh(True)
            pane.view().stop()

    def fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def focus_changed(self, old, new):
        for pane in self.panes:
            if new and pane.isAncestorOf(new):
                self.active = pane

    def rotate(self):
        self.vertical = not self.vertical
        for pane in self.panes:
            pane.orientation()
        if not self.private:
            self.settings.setValue("vertical", self.vertical)

    def split(self):
        right = self.panes[1]
        opening = right.isHidden()
        right.setVisible(opening)
        if opening:
            self.splitter.setSizes([1,1])
            right.tab().activate()
        self.schedule()
        for pane in self.panes:
            pane.split_button.setIcon(icon("split", MINT if opening else WHITE))
        self.active = right if opening else self.panes[0]
        self.active.location()

    def other(self, source, url):
        if self.panes[1].isHidden():
            self.split()
        target = self.panes[1] if source == self.panes[0] else self.panes[0]
        if target.tab().url():
            target.add(url)
        else:
            target.tab().open(url)

    def save(self, rebuild=False):
        if not self.private:
            self.settings.setValue("bookmarks", json.dumps(self.bookmarks))
            self.settings.setValue("sites", json.dumps(self.sites))
            self.settings.setValue("scenic", self.scenic)
        for pane in self.panes:
            pane.refresh()
            if rebuild:
                for i in range(pane.pages.count()):
                    pane.pages.widget(i).home.rebuild()

    def add_site(self):
        text, ok = QInputDialog.getText(self, "rav", "Shortcut URL")
        if ok and text.strip():
            url = destination(text)
            name, ok = QInputDialog.getText(self, "rav", "Shortcut name", text=url.host())
            if ok and name.strip():
                self.sites = [[name.strip(), url.toString(), "globe", MINT]] + [
                    site for site in self.sites if site[1] != url.toString()]
                self.save(True)

    def remove_site(self, url):
        self.sites = [site for site in self.sites if site[1] != url]
        self.save(True)

    def reset_sites(self):
        self.sites = DEFAULTS.copy()
        self.save(True)

    def toggle_scene(self):
        self.scenic = not self.scenic
        self.save(True)

    def library(self, pane, marks):
        data = self.bookmarks if marks else self.history
        dialog = QDialog(self)
        dialog.setWindowTitle("rav   /   " + ("Bookmarks" if marks else "Session history"))
        dialog.resize(530, 480)
        layout = box(dialog, gap=10, margins=(14,14,14,14))
        search = QLineEdit(placeholderText="Search titles and addresses")
        layout.addWidget(search)
        items = QListWidget()
        layout.addWidget(items)
        def populate():
            items.clear()
            for url, title in reversed(data.items()):
                if search.text().casefold() in (title+" "+url).casefold():
                    item = QListWidgetItem((title or url)[:65]+"\n"+url)
                    item.setData(Qt.UserRole, url)
                    items.addItem(item)
            items.setCurrentRow(0)
        def open_item():
            if items.currentItem():
                pane.add(items.currentItem().data(Qt.UserRole))
                dialog.accept()
        def remove():
            if marks and items.currentItem():
                data.pop(items.currentItem().data(Qt.UserRole), None)
                self.save()
            elif not marks:
                data.clear()
                for p in self.panes:
                    p.closed.clear()
            populate()
        populate()
        search.textChanged.connect(populate)
        items.itemActivated.connect(open_item)
        search.returnPressed.connect(open_item)
        controls = box(horizontal=True)
        layout.addLayout(controls)
        controls.addWidget(QPushButton("Remove" if marks else "Clear list", clicked=remove, autoDefault=False))
        controls.addStretch()
        controls.addWidget(QPushButton("Open in new tab", clicked=open_item, autoDefault=False))
        dialog.exec()

    def download(self, request):
        directory = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        target, _ = QFileDialog.getSaveFileName(self, "rav   /   Save download",
            str(Path(directory) / Path(request.suggestedFileName()).name))
        if not target:
            request.cancel()
            return
        request.setDownloadDirectory(str(Path(target).parent))
        request.setDownloadFileName(Path(target).name)
        self.downloads.append(request)
        request.accept()

    def downloads_menu(self):
        menu = QMenu(self)
        if not self.downloads:
            menu.addAction("No downloads this session").setEnabled(False)
        for req in reversed(self.downloads):
            status = req.state().name.removeprefix("Download")
            label = f"{req.downloadFileName()}   ·   {status}"
            if req.isFinished():
                menu.addAction(label).setEnabled(False)
            else:
                menu.addAction(label + "   ·   Cancel", req.cancel)
        menu.exec(self.cursor().pos())


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("rav.browser.desktop")
    app = QApplication(sys.argv)
    app.setApplicationName("rav")
    app.setWindowIcon(QIcon(str(ROOT / "rav.ico")))
    app.setStyle("Fusion")
    window = Browser()
    window.show()
    sys.exit(app.exec())
