import json
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

from PySide6.QtCore import QObject, QPoint, Qt, QUrl, QSettings, QSize, QStandardPaths, QStringListModel, QTimer
from PySide6.QtGui import QShortcut, QIcon, QColor, QDesktopServices
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QTabBar, QSplitter, QStackedWidget, QListWidget, QListWidgetItem,
    QWidgetAction, QLineEdit, QCompleter, QProgressBar, QPushButton, QFileDialog, QMessageBox
)
from adblock import AdBlock, blocked
from features import Features, ENGINES, address_only, confirm, panel, description, prompt_text, primary
from bookmarks import read_bookmarks, write_bookmarks
from window_frame import WindowFrame
from ui import Home, box, icon, tool, Address, STYLE, ROOT, DEFAULTS, MINT, WHITE, Menu, ResultRow, TabTrail


def destination(text, engine="DuckDuckGo"):
    text = text.strip()
    if not text:
        return QUrl("about:blank")
    if " " not in text and ("." in text or text.startswith(("https://", "http://", "localhost"))):
        url = QUrl(text if "://" in text else "https://" + text)
        if url.isValid() and url.scheme() in ("http", "https") and url.host():
            return url
    return QUrl(ENGINES[engine] + quote_plus(text))


class Tab(QObject):
    """Lightweight tab state. Each pane shares one home view across its tabs."""
    def __init__(self, pane):
        super().__init__(pane)
        self.pane = pane
        self.home = pane.start
        self.view = self.home
        self.draft = ""
        self._web = None
        self._muted = False
        self.progress = 100
        self.inspector = None
        self.pending = ""
        self.pending_title = ""
        self.group = ""
        self.pinned = False
        self.idle_since = time.monotonic()

    @property
    def web(self):
        if self._web is None:
            self.create_web()
        return self._web

    @property
    def muted(self):
        return self._web.page().isAudioMuted() if self._web else self._muted

    def mute(self, value):
        self._muted = value
        if self._web:
            self._web.page().setAudioMuted(value)
        else:
            self.changed()

    def create_web(self):
        self._web = web = QWebEngineView(self.pane.browser.profile)
        self.pane.pages.addWidget(web)
        web.settings().setAttribute(QWebEngineSettings.FullScreenSupportEnabled, True)
        page = web.page()
        self.adblock = AdBlock(page)
        page.setAudioMuted(self._muted)
        page.setBackgroundColor(QColor("#101622"))
        page.fullScreenRequested.connect(self.fullscreen_request)
        page.permissionRequested.connect(self.permission)
        page.audioMutedChanged.connect(self.changed)
        page.lifecycleStateChanged.connect(self.changed)
        page.visibleChanged.connect(self.visibility)
        page.printRequested.connect(self.export_pdf)
        page.pdfPrintingFinished.connect(self.print_finished)
        web.urlChanged.connect(self.changed)
        web.titleChanged.connect(self.changed)
        web.iconChanged.connect(self.changed)
        web.loadStarted.connect(lambda: self.loading(1))
        web.loadProgress.connect(self.loading)
        web.loadFinished.connect(self.finished)
        page.newWindowRequested.connect(self.popup)
        page.windowCloseRequested.connect(self.close_requested)

    def setCurrentWidget(self, view):
        self.view = view
        if self.pane.tab() is self:
            self.pane.pages.setCurrentWidget(view)

    def dispose(self):
        if self._web:
            self.pane.pages.removeWidget(self._web)
            self._web.stop()
            self._web.deleteLater()
        self.deleteLater()

    def fullscreen_request(self, request):
        browser = self.pane.browser
        if request.toggleOn():
            if browser.media_tab or not self.web.isVisible() or not browser.isActiveWindow():
                request.reject()
                return
            request.accept()
            browser.enter_media(self, request.origin().host())
        else:
            request.accept()
            if browser.media_tab == self:
                browser.exit_media(False)

    def permission(self, request):
        labels = {"MediaAudioCapture": "microphone", "MediaVideoCapture": "camera",
                  "MediaAudioVideoCapture": "camera and microphone", "Geolocation": "location"}
        name = labels.get(request.permissionType().name)
        url = self.web.url()
        origin = request.origin()
        if (name and self.web.isVisible() and self.pane.browser.isActiveWindow()
                and url.scheme() == origin.scheme() == "https" and url.host() == origin.host()
                and url.port(443) == origin.port(443)
                and confirm(self.pane, "Site permission", f"Allow {origin.toString()} to use your {name}?")
                and self.web.url() == url and self.web.isVisible()):
            request.grant()
        else:
            request.deny()

    def export_pdf(self):
        if self.view is self.home or not self.view.isVisible():
            return
        path, _ = QFileDialog.getSaveFileName(self.pane, "rav   /   Save as PDF", "page.pdf", "PDF (*.pdf)")
        if path:
            self.web.page().printToPdf(path)

    def print_finished(self, path, ok):
        if not ok:
            QMessageBox.warning(self.pane, "rav", "Could not save the PDF.")

    def inspect(self):
        if self.view is self.home:
            return
        if self.inspector is None:
            self.inspector = QWebEngineView(self.pane.browser.profile, self.web)
            self.inspector.setWindowFlag(Qt.Window)
            self.inspector.setWindowTitle("rav   /   Developer tools")
            self.inspector.resize(950, 700)
            self.web.page().setDevToolsPage(self.inspector.page())
        self.inspector.show()
        self.inspector.raise_()

    def visibility(self, visible):
        self.idle_since = time.monotonic()

    def suspend_if_idle(self):
        if self._web is None:
            return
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
        elif self._web and self.web.page().lifecycleState() != QWebEnginePage.LifecycleState.Active:
            self.web.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)

    def close_requested(self):
        self.pane.close_tab(self.pane.index(self))

    def popup(self, request):
        if request.isUserInitiated():
            new = self.pane.add()
            new.setCurrentWidget(new.web)
            request.openIn(new.web.page())

    def url(self):
        return self.pending or (self.web.url().toString() if self.view is not self.home else "")

    def label(self):
        if self.pending:
            return self.pending_title or self.pending
        return (self.web.title() or self.web.url().host() or "Loading…") if self.view is not self.home else "New tab"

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
        changed = (self.progress < 100) != (value < 100)
        self.progress = value
        if self == self.pane.tab() and self.view is not self.home:
            if changed:
                self.pane.refresh()
            else:
                self.pane.progress.setValue(value if value < 100 else 0)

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
        self.header = QWidget()
        caption = box(self.header, True)
        self.strip = strip = box(horizontal=True, gap=2, margins=(7,4,6,4))
        caption.addLayout(strip, 1)
        self.header.setProperty("captionDrag", True)
        self.inline = False
        self.in_split = False
        layout.addWidget(self.header)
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
        self.tabs.tabMoved.connect(lambda *_: self.sync_list())
        self.tabs.tabMoved.connect(browser.schedule)
        strip.addWidget(self.tabs)
        self.new_tab_button = tool(strip, "plus", "New tab   Ctrl+T", self.add)
        strip.addSpacing(36)
        strip.addStretch()
        self.jump_button = tool(strip, "search", "Search tabs and saved pages   Ctrl+Shift+A", browser.jump, 17)
        self.workspace_button = None
        if not browser.private:
            self.workspace_button = tool(strip, "layers", "Workspaces   Ctrl+Shift+S", browser.workspace_dialog, 17)
        self.split_button = tool(strip, "split", "Toggle split view", browser.split)
        self.menu_button = tool(strip, "menu", "rav menu", self.menu)
        self.toolbar = toolbar = QWidget(objectName="toolbar")
        layout.addWidget(toolbar)
        nav = box(toolbar, True, 1, (7,5,7,5))
        self.back_button = tool(nav, "back", "Back", self.back)
        self.next_button = tool(nav, "forward", "Forward", self.forward)
        self.reload_button = tool(nav, "reload", "Reload or stop", self.reload)
        self.home_button = tool(nav, "home", "New tab page", self.home)
        self.address = Address()
        self.address.setPlaceholderText(f"Search {browser.engine} or enter a URL")
        self.address.setMinimumWidth(60)
        self.suggestion_model = QStringListModel(self)
        self.suggestions = QCompleter(self.suggestion_model, self)
        self.suggestions.setCaseSensitivity(Qt.CaseInsensitive)
        self.suggestions.setFilterMode(Qt.MatchContains)
        self.suggestions.setMaxVisibleItems(7)
        self.address.setCompleter(self.suggestions)
        self.address.textEdited.connect(self.suggest)
        self.suggestions.popup().setStyleSheet(
            "QListView{background:#172133;color:#e1e7f3;border:1px solid #324761;padding:6px}"
            "QListView::item{padding:8px}QListView::item:selected{background:#324761}")
        self.address.returnPressed.connect(lambda: self.tab().open(self.address.text()))
        self.indicator = self.address.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.indicator.triggered.connect(self.info)
        self.shield = self.address.addAction(icon("shield", MINT), QLineEdit.TrailingPosition)
        self.shield.triggered.connect(self.ad_controls)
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
        self.side = QListWidget(objectName="sideTabs")
        self.side.setFixedWidth(180)
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side.setContextMenuPolicy(Qt.CustomContextMenu)
        self.side.customContextMenuRequested.connect(self.tab_menu)
        self.side.currentRowChanged.connect(self.tabs.setCurrentIndex)
        content.addWidget(self.side)
        self.current_tab = None
        self.pages = QStackedWidget()
        self.trail = TabTrail(self)
        self.start = Home(browser, lambda url: self.tab().open(url))
        self.pages.addWidget(self.start)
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

    def arrange_header(self):
        # With tabs on the left, the address bar fits directly into the title row.
        inline = self.browser.vertical and not self.in_split and self.width() >= 850
        if inline != self.inline:
            self.inline = inline
            if inline:
                index = self.strip.indexOf(self.new_tab_button) + 1
                self.strip.insertWidget(index, self.toolbar, 10)
            else:
                self.layout().insertWidget(1, self.toolbar)
            self.toolbar.setObjectName("integratedNav" if inline else "toolbar")
            self.toolbar.style().unpolish(self.toolbar)
            self.toolbar.style().polish(self.toolbar)
            self.toolbar.setVisible(not self.browser.media_tab)
        self.jump_button.setVisible(self.width() >= 535)
        if self.workspace_button:
            self.workspace_button.setVisible(self.width() >= 580)

    def resizeEvent(self, event):
        self.arrange_header()
        wide = self.width() > 530
        self.home_button.setVisible(wide)
        self.download_button.setVisible(wide)
        width = 206 if wide else 132
        if self.side.width() != width:
            self.side.setFixedWidth(width)
            self.sync_list()

    def tab(self):
        return self.current_tab

    def view(self):
        return self.tab().web

    def index(self, tab):
        return next((i for i in range(self.tabs.count()) if self.tabs.tabData(i) == tab), -1)

    def add(self, url="", background=False):
        tab = Tab(self)
        i = self.tabs.addTab(icon("mark"), "New tab")
        self.tabs.setTabData(i, tab)
        self.sync_list(i)
        if background:
            return tab
        if self.tabs.currentIndex() == i:
            self.switch(i)  # The first currentChanged arrives before setTabData.
        else:
            self.tabs.setCurrentIndex(i)
        if url:
            tab.open(url)
        else:
            self.location()
        return tab

    def switch(self, index):
        tab = self.tabs.tabData(index)
        if not tab:
            return
        if self.browser.media_tab and self.browser.media_tab is not tab:
            self.browser.exit_media()
        self.end_find()
        if self.current_tab is not tab:
            if self.current_tab:
                self.current_tab.draft = self.start.search.text()
            if self.start.search.text() != tab.draft:
                self.start.search.setText(tab.draft)
            self.current_tab = tab
            if not self.isHidden():
                tab.activate()
            if self.pages.currentWidget() is not tab.view:
                self.pages.setCurrentWidget(tab.view)
        if self.browser.vertical:
            self.side.blockSignals(True)
            self.side.setCurrentRow(index)
            self.side.blockSignals(False)
        self.browser.schedule()
        self.refresh(True)

    def sync_list(self, changed=None):
        # A title or favicon change should only touch the row that owns it.
        if not self.browser.vertical:
            return
        self.side.blockSignals(True)
        try:
            for i in range(self.side.count(), self.tabs.count()):
                item = QListWidgetItem()
                item.setSizeHint(QSize(0, 41))
                self.side.addItem(item)
                row = QWidget()
                controls = box(row, True, gap=8)
                row.symbol = QLabel()
                controls.addWidget(row.symbol)
                row.label = QLabel()
                row.label.setTextFormat(Qt.PlainText)
                controls.addWidget(row.label, 1)
                close = tool(controls, "close", "Close tab", lambda item=item: self.close_tab(self.side.row(item)), 14)
                close.setFixedSize(26,26)
                self.side.setItemWidget(item, row)
            for i in range(self.tabs.count()) if changed is None else (changed,):
                item = self.side.item(i)
                row = self.side.itemWidget(item)
                title = self.tabs.tabText(i).replace("&&", "&")
                item.setToolTip(self.tabs.tabToolTip(i))
                item.setData(Qt.AccessibleTextRole, title)
                row.symbol.setPixmap(self.tabs.tabIcon(i).pixmap(17,17))
                row.label.setText(row.label.fontMetrics().elidedText(title, Qt.ElideRight, self.side.width()-92))
            if changed is None:
                self.side.setCurrentRow(self.tabs.currentIndex())
        finally:
            self.side.blockSignals(False)

    def orientation(self):
        vertical = self.browser.vertical
        self.side.setVisible(vertical)
        self.tabs.setVisible(not vertical)
        self.arrange_header()
        self.side_button.setIcon(icon("side", MINT if vertical else WHITE))
        self.sync_list()

    def close_tab(self, i):
        tab = self.tabs.tabData(i)
        if not tab:
            return
        if tab.url() and QUrl(tab.url()).scheme() in ("http", "https"):
            self.closed = (self.closed + [tab.url()])[-25:]
        if self.browser.media_tab is tab:
            self.browser.exit_media()
        self.browser.schedule()
        if self.side.count() > i:
            self.side.blockSignals(True)
            self.side.takeItem(i)
            self.side.blockSignals(False)
        if self.current_tab is tab:
            self.end_find()
        self.tabs.removeTab(i)
        if not self.tabs.count():
            self.current_tab = None
            self.add()
        tab.dispose()

    def reopen(self):
        if self.closed:
            self.add(self.closed.pop())

    def update_tab(self, tab):
        i = self.index(tab)
        if i < 0:
            return
        self.browser.schedule()
        prefix = ("◆ " if tab.pinned else "") + ("Muted · " if tab.muted else "")
        if tab.group:
            prefix += tab.group[:16].replace("&", "&&") + "  /  "
        title = prefix + tab.label()[:40].replace("&", "&&")
        tooltip = tab.url() or "New tab"
        fav = tab._web.icon() if tab._web and tab.url() else QIcon()
        fav = icon("mark") if fav.isNull() else fav
        if (title != self.tabs.tabText(i) or tooltip != self.tabs.tabToolTip(i)
                or self.tabs.tabIcon(i).cacheKey() != fav.cacheKey()):
            self.tabs.setTabText(i, title)
            self.tabs.setTabToolTip(i, tooltip)
            self.tabs.setTabIcon(i, fav)
            self.sync_list(i)
        if tab == self.tab():
            self.refresh()

    def refresh(self, force=False):
        t = self.tab()
        if not t:
            return
        url = t.url()
        page = t.view is not t.home
        if force or not self.address.isModified() or not self.address.hasFocus():
            if self.address.text() != url:
                self.address.setText(url)
        self.indicator.setIcon(icon("lock" if url.startswith("https://") else "globe" if page else "search"))
        self.shield.setVisible(page and url.startswith(("https://", "http://")))
        if page:
            enabled = t.adblock.enabled
            self.shield.setIcon(icon("shield" if enabled else "shieldoff", MINT if enabled else "#ffb489"))
            self.shield.setToolTip("Ad blocking is " + ("on" if enabled else "paused") + " in this tab")
        self.star.setVisible(url.startswith(("https://","http://")))
        self.star.setIcon(icon("star", MINT if url in self.browser.bookmarks else WHITE))
        self.back_button.setEnabled(page)
        self.next_button.setEnabled(t.web.history().canGoForward() if page else bool(t._web and t.web.url().host()))
        self.reload_button.setEnabled(page)
        self.reload_button.setIcon(icon("close" if page and t.progress < 100 else "reload"))
        self.progress.setValue(t.progress if page and t.progress < 100 else 0)

    def suggest(self, text):
        if not text.strip():
            self.suggestions.popup().hide()
            return
        urls = dict.fromkeys([*reversed(self.browser.bookmarks), *reversed(self.browser.history)])
        self.suggestion_model.setStringList(list(urls))
        self.suggestions.setCompletionPrefix(text)
        self.suggestions.complete()

    def location(self):
        self.browser.exit_media()
        self.address.setFocus()
        self.address.selectAll()

    def home(self):
        if self.tab()._web:
            self.view().stop()
        self.tab().setCurrentWidget(self.tab().home)
        self.update_tab(self.tab())
        self.refresh(True)
        self.location()

    def back(self):
        if self.tab().view is not self.start:
            if self.view().history().canGoBack():
                self.view().back()
            else:
                self.home()

    def forward(self):
        if self.tab().view is not self.start:
            self.view().forward()
        elif self.tab()._web and self.view().url().host():
            self.tab().setCurrentWidget(self.view())
            self.update_tab(self.tab())

    def reload(self):
        if self.tab().progress < 100:
            self.view().stop()
        elif self.tab().url():
            self.view().reload()

    def ad_controls(self):
        tab = self.tab()
        if tab.view is self.start:
            return
        blocker = tab.adblock
        dialog, layout = panel(self, "Ad blocking", 430)
        status = "On" if blocker.enabled else "Paused"
        layout.addWidget(description(f"{status} in this tab    ·    {blocker.count} requests blocked"))
        layout.addWidget(description(
            "Filters known ads and trackers, hides ad slots and skips supported video ads. "
            "The count includes network requests only. Changing this setting reloads the page "
            "and applies until you close this tab."))
        action = "Pause for this tab" if blocker.enabled else "Resume blocking"
        layout.addWidget(primary(action, dialog.accept))
        if dialog.exec() and self.tab() is tab and tab.view is not self.start:
            blocker.toggle()
            self.refresh()
            tab.web.reload()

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
        url = address_only(url)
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
        if self.tab().view is self.start:
            return
        view = self.view()
        view.setZoomFactor(max(.3, min(4, view.zoomFactor()+delta)) if delta else 1)

    def set_group(self, tab, name):
        tab.group = name.strip()
        if tab.group:
            members = [i for i in range(self.tabs.count()) if self.tabs.tabData(i).group == tab.group
                       and self.tabs.tabData(i) is not tab]
            if members:
                current = self.index(tab)
                self.tabs.moveTab(current, members[-1] + int(current > members[-1]))
        tab.changed()

    def group_menu(self, menu, tab):
        groups = menu.addMenu(icon("layers", MINT), "Tab group")
        def create():
            name, ok = prompt_text(self, "New group", "Group name")
            if ok and name.strip():
                self.set_group(tab, name[:40])
        groups.addAction("New group…", create)
        members = [self.tabs.tabData(i) for i in range(self.tabs.count())]
        for name in sorted({t.group for t in members if t.group and t.group != tab.group}):
            groups.addAction(name.replace("&", "&&"), lambda checked=False, name=name: self.set_group(tab, name))
        if tab.group:
            group = [t for t in members if t.group == tab.group]
            groups.addSeparator()
            groups.addAction("Remove from group", lambda: self.set_group(tab, ""))
            groups.addAction("Find group tabs", lambda: self.browser.jump(tab.group))
            def mute():
                muted = not all(t.muted for t in group)
                for t in group:
                    t.mute(muted)
            groups.addAction("Unmute group" if all(t.muted for t in group)
                             else "Mute group", mute)
            def close_group():
                if confirm(self, "Close group", f"Close all unpinned tabs in {tab.group}?"):
                    for t in group:
                        if not t.pinned:
                            self.close_tab(self.index(t))
            groups.addAction("Close unpinned group tabs", close_group)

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
        menu = Menu(self)
        self.group_menu(menu, tab)
        menu.addAction(icon("pin"), "Unpin" if tab.pinned else "Pin", lambda: self.pin(tab))
        menu.addAction(icon("tune"), "Unmute tab" if tab.muted else "Mute tab",
                       lambda: tab.mute(not tab.muted))
        menu.addAction(icon("copy"), "Duplicate", lambda: self.add(tab.url()))
        menu.addAction(icon("trash"), "Close other unpinned tabs", lambda: self.close_others(tab))
        menu.addAction(icon("split"), "Open in other pane", lambda: self.browser.other(self, tab.url()))
        menu.addAction(icon("close"), "Close tab", lambda: self.close_tab(self.index(tab)))
        menu.addAction(icon("undo"), "Reopen closed tab", self.reopen).setEnabled(bool(self.closed))
        menu.exec(self.cursor().pos())

    def action_menu(self):
        m = Menu(self)
        page = self.tab().view is not self.start
        bar = QWidget(objectName="quick")
        line = box(bar, True, 4, (9, 6, 6, 6))
        logo = QLabel()
        logo.setPixmap(icon("mark").pixmap(23,23))
        line.addWidget(logo)
        word = QLabel("rav")
        word.setStyleSheet("font:600 19px 'Segoe UI';padding-left:3px;color:white")
        line.addWidget(word)
        line.addStretch()
        def quick(glyph, label, action, enabled=True):
            def run():
                m.close()
                action()
            key = tool(line, glyph, label, run, 17)
            key.setEnabled(enabled)
        quick("side", "Horizontal tabs" if self.browser.vertical else "Vertical tabs", self.browser.rotate)
        quick("split", "Toggle split view", self.browser.split)
        quick("expand", "Full screen   F11", self.browser.fullscreen)
        quick("star", "Toggle bookmark   Ctrl+D", self.bookmark, page)
        header = QWidgetAction(m)
        header.setDefaultWidget(bar)
        m.addAction(header)
        def entry(glyph, name, action, shortcut="", enabled=True):
            label = name + ("\t" + shortcut if shortcut else "")
            m.addAction(icon(glyph, MINT), label, lambda: action()).setEnabled(enabled)
        entry("newtab", "New tab", self.add, "Ctrl+T")
        entry("shield", "New private window", self.browser.new_private, "Ctrl+Shift+N")
        entry("search", "Search tabs", self.browser.jump, "Ctrl+K")
        if not self.browser.private:
            entry("layers", "Workspaces", self.browser.workspace_dialog, "Ctrl+Shift+S")
        entry("undo", "Reopen closed tab", self.reopen, "Ctrl+Shift+T", bool(self.closed))
        entry("close", "Close tab", lambda: self.close_tab(self.tabs.currentIndex()), "Ctrl+W")
        m.addSeparator()
        entry("book", "Bookmarks", lambda: self.browser.library(self, True), "Ctrl+Shift+O")
        entry("history", "Session history", lambda: self.browser.library(self, False), "Ctrl+H")
        entry("download", "Downloads", self.browser.downloads_menu, "Ctrl+J")
        if page:
            m.addSeparator()
            entry("shield" if self.tab().adblock.enabled else "shieldoff", "Ad blocking", self.ad_controls)
            entry("search", "Find on page", self.start_find, "Ctrl+F")
            entry("copy", "Copy address", lambda: QApplication.clipboard().setText(self.tab().url()))
            zoom = m.addMenu(icon("expand", MINT), f"Zoom    {self.view().zoomFactor():.0%}")
            for name, delta in [("Zoom in",.1), ("Reset",0), ("Zoom out",-.1)]:
                zoom.addAction(name, lambda checked=False, d=delta: self.zoom(d))
            entry("print", "Save page as PDF", self.tab().export_pdf, "Ctrl+P")
            entry("code", "Developer tools", self.tab().inspect, "F12")
        m.addSeparator()
        if not self.browser.private:
            entry("extension", "Extensions", self.browser.extensions_dialog)
            entry("tune", "Settings", self.browser.preferences, "Ctrl+,")
        else:
            entry("trash", "Clear browsing data", self.browser.clear_data)
        return m

    def menu(self):
        m = self.action_menu()
        anchor = self.menu_button
        m.popup(anchor.mapToGlobal(QPoint(anchor.width()-m.sizeHint().width(), anchor.height()+5)))


class Browser(Features, WindowFrame):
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
        self.media_tab = None
        self.media_exit = QPushButton()
        self.media_exit.setFixedHeight(30)
        self.media_exit.clicked.connect(lambda: self.exit_media())
        self.media_exit.hide()
        layout.addWidget(self.media_exit)
        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter)
        self.panes = [Pane(self), Pane(self)]
        for pane in self.panes:
            self.splitter.addWidget(pane)
        self.panes[1].hide()
        self.attach_controls(self.panes[0].header)
        self.active = self.panes[0]
        self.active.location()
        QApplication.instance().focusChanged.connect(self.focus_changed)
        profile = self.profile
        self.splitter.splitterMoved.connect(self.schedule)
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
        if QApplication.keyboardModifiers() & Qt.ControlModifier and tabs.count() > 1:
            self.active.trail.step()

    def enter_media(self, tab, origin):
        self.media_tab = tab
        self.active = pane = tab.pane
        self.before_media = self.windowState()
        self.media_other = next(p for p in self.panes if p is not pane)
        self.restore_other = not self.media_other.isHidden()
        self.media_other.hide()
        pane.end_find()
        for widget in (pane.header, pane.toolbar, pane.side, pane.progress):
            widget.hide()
        self.media_exit.setText(f"rav    ·    {origin}    ·    Exit full screen (Esc)")
        self.media_exit.show()
        self.showFullScreen()

    def exit_media(self, notify=True):
        if not self.media_tab:
            return
        tab = self.media_tab
        self.media_tab = None
        if notify:
            tab.web.page().triggerAction(QWebEnginePage.ExitFullScreen)
        self.media_exit.hide()
        self.media_other.setVisible(self.restore_other)
        pane = tab.pane
        pane.header.show()
        pane.toolbar.show()
        pane.progress.show()
        pane.orientation()
        self.setWindowState(self.before_media)

    def escape(self):
        pane = self.active
        if pane.find_bar.isVisible():
            pane.end_find()
        elif self.media_tab:
            self.exit_media()
        elif self.isFullScreen():
            self.fullscreen()
        else:
            pane.refresh(True)
            if pane.tab()._web:
                pane.view().stop()

    def fullscreen(self):
        if self.media_tab:
            self.exit_media()
        elif self.isFullScreen():
            self.setWindowState(getattr(self, "before_fullscreen", Qt.WindowNoState))
        else:
            self.before_fullscreen = self.windowState()
            self.showFullScreen()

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
        self.exit_media()
        right = self.panes[1]
        opening = right.isHidden()
        for pane in self.panes:
            pane.in_split = opening
            pane.arrange_header()
        self.attach_controls(right.header if opening else self.panes[0].header)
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
                pane.start.rebuild()

    def add_site(self):
        text, ok = prompt_text(self, "Add shortcut", "Shortcut URL")
        if ok and text.strip():
            url = destination(text)
            name, ok = prompt_text(self, "Add shortcut", "Shortcut name", text=url.host())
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
        dialog, layout = panel(self, "Bookmarks" if marks else "Session history", 640)
        dialog.resize(640, 480)
        search = QLineEdit(placeholderText="Search titles and addresses", objectName="filter")
        search.addAction(icon("search", MINT), QLineEdit.LeadingPosition)
        layout.addWidget(search)
        items = QListWidget()
        items.setItemDelegate(ResultRow(items))
        items.setMouseTracking(True)
        items.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        layout.addWidget(items)
        empty = QWidget()
        hint = box(empty, gap=12)
        hint.addStretch()
        glyph = QLabel(alignment=Qt.AlignCenter)
        glyph.setPixmap(icon("book" if marks else "history", MINT).pixmap(38,38))
        hint.addWidget(glyph)
        message = description("")
        message.setAlignment(Qt.AlignCenter)
        hint.addWidget(message)
        hint.addStretch()
        layout.addWidget(empty, 1)
        def populate():
            items.clear()
            for url, title in reversed(data.items()):
                if search.text().casefold() in (title+" "+url).casefold():
                    item = QListWidgetItem(icon("book" if marks else "history", MINT), (title or url)[:120]+"\n"+url)
                    item.setData(Qt.UserRole, url)
                    items.addItem(item)
            items.setCurrentRow(0)
            items.setVisible(bool(items.count()))
            empty.setVisible(not items.count())
            message.setText("No matches" if search.text() else
                            "Star a page to save it here." if marks else "Pages you visit during this session will appear here.")
            remove_button.setEnabled(bool(items.count()))
            open_button.setEnabled(bool(items.count()))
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
        def transfer(importing):
            try:
                if importing:
                    path, _ = QFileDialog.getOpenFileName(dialog, "Import bookmarks", "", "HTML (*.html *.htm)")
                    if not path:
                        return
                    links = read_bookmarks(Path(path))
                    additions = {url: title for url, title in links.items() if url not in data}
                    if not additions:
                        QMessageBox.information(dialog, "rav", "No new web bookmarks found.")
                        return
                    if confirm(dialog, "Import bookmarks", f"Add {len(additions)} web links? Folders are flattened. Existing bookmarks are kept."):
                        data.update(additions)
                        self.save()
                        populate()
                else:
                    path, _ = QFileDialog.getSaveFileName(dialog, "Export bookmarks", "rav-bookmarks.html", "HTML (*.html)")
                    if path:
                        write_bookmarks(Path(path), data)
            except OSError as error:
                QMessageBox.warning(dialog, "rav", str(error))
        search.textChanged.connect(populate)
        items.itemActivated.connect(open_item)
        search.returnPressed.connect(open_item)
        controls = box(horizontal=True, gap=6)
        layout.addLayout(controls)
        if marks:
            controls.addWidget(QPushButton("Import HTML", clicked=lambda: transfer(True), autoDefault=False))
            controls.addWidget(QPushButton("Export HTML", clicked=lambda: transfer(False), autoDefault=False))
        remove_button = QPushButton("Remove" if marks else "Clear list", clicked=remove, autoDefault=False)
        controls.addWidget(remove_button)
        controls.addStretch()
        open_button = primary("Open in new tab", open_item)
        controls.addWidget(open_button)
        populate()
        search.setFocus()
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
        dialog, layout = panel(self, "Downloads", 580)
        items = QListWidget()
        layout.addWidget(items)
        details = description("")
        layout.addWidget(details)
        row = box(horizontal=True, gap=8)
        layout.addLayout(row)
        clear = QPushButton("Clear finished")
        folder = QPushButton("Show folder")
        pause = QPushButton("Pause")
        cancel = QPushButton("Cancel")
        row.addWidget(clear)
        row.addStretch()
        for button in (folder, pause, cancel):
            row.addWidget(button)

        def selected():
            i = items.currentRow()
            return self.downloads[-i-1] if 0 <= i < len(self.downloads) else None

        def refresh():
            if items.count() != len(self.downloads):
                items.clear()
                for req in reversed(self.downloads):
                    items.addItem(QListWidgetItem(icon("download"), req.downloadFileName()))
                items.setCurrentRow(0)
            for i, req in enumerate(reversed(self.downloads)):
                status = "Paused" if req.isPaused() else req.state().name.removeprefix("Download")
                total = req.totalBytes()
                amount = f"{req.receivedBytes()/1048576:.2f} MB"
                if total > 0:
                    amount += f"  /  {total/1048576:.2f} MB"
                items.item(i).setText(f"{req.downloadFileName()}\n{status}    ·    {amount}")
            req = selected()
            folder.setEnabled(req is not None)
            pause.setEnabled(req is not None and not req.isFinished())
            pause.setText("Resume" if req and req.isPaused() else "Pause")
            cancel.setEnabled(pause.isEnabled())
            clear.setEnabled(any(d.isFinished() for d in self.downloads))
            details.setText(req.downloadDirectory() if req else "No downloads selected.")

        def clear_finished():
            self.downloads = [d for d in self.downloads if not d.isFinished()]
            refresh()

        def toggle():
            req = selected()
            if req and not req.isFinished():
                req.resume() if req.isPaused() else req.pause()
                refresh()

        folder.clicked.connect(lambda: selected() and QDesktopServices.openUrl(
            QUrl.fromLocalFile(selected().downloadDirectory())))
        cancel.clicked.connect(lambda: selected() and selected().cancel())
        pause.clicked.connect(toggle)
        clear.clicked.connect(clear_finished)
        timer = QTimer(dialog, interval=400)
        timer.timeout.connect(refresh)
        refresh()
        timer.start()
        dialog.exec()
        timer.stop()
        dialog.deleteLater()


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
