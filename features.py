"""Local profile controls, window snapshots and navigation for rav."""
import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, QStandardPaths
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineProfileBuilder
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication, QDialog, QLabel, QPushButton, QCheckBox, QComboBox, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QFileDialog, QWidget
)
from ui import SHARED, box, icon, MINT, tool, ResultRow

ENGINES = json.loads((SHARED / "search.json").read_text())


def address_only(url):
    parsed = QUrl(url)
    if parsed.isValid() and parsed.scheme() in ("http", "https") and parsed.host():
        return parsed.toString(QUrl.ComponentFormattingOption(QUrl.RemoveUserInfo.value))
    return ""


class PanelTitle(QLabel):
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


def panel(parent, title, width=500):
    dialog = QDialog(parent, Qt.Dialog | Qt.FramelessWindowHint)
    dialog.setObjectName("panel")
    dialog.setAttribute(Qt.WA_TranslucentBackground)
    dialog.setWindowTitle("rav   /   " + title)
    dialog.setMinimumWidth(width)
    dialog.finished.connect(dialog.deleteLater)
    card = QWidget(objectName="surface")
    box(dialog).addWidget(card)
    layout = box(card, gap=12, margins=(20,16,20,20))
    header = box(horizontal=True, gap=11)
    logo = QLabel()
    logo.setPixmap(icon("mark").pixmap(25,25))
    header.addWidget(logo)
    heading = PanelTitle(title)
    heading.setStyleSheet("font:600 19px 'Segoe UI';color:#f0f7ff")
    header.addWidget(heading, 1)
    tool(header, "close", "Dismiss", dialog.reject, 17)
    layout.addLayout(header)
    return dialog, layout


def primary(text, action):
    return QPushButton(text, objectName="primary", clicked=action, autoDefault=False)


def prompt_text(parent, title, label, text=""):
    dialog, layout = panel(parent, title)
    layout.addWidget(description(label))
    field = QLineEdit(text)
    field.selectAll()
    field.returnPressed.connect(dialog.accept)
    layout.addWidget(field)
    row = box(horizontal=True, gap=8)
    row.addStretch()
    row.addWidget(QPushButton("Cancel", clicked=dialog.reject, autoDefault=False))
    row.addWidget(primary("Save", dialog.accept))
    layout.addLayout(row)
    field.setFocus()
    accepted = dialog.exec() == QDialog.Accepted
    return field.text(), accepted


def description(text):
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setText(text)
    label.setWordWrap(True)
    label.setStyleSheet("color:#acbdd6")
    return label


def confirm(parent, title, text):
    dialog, layout = panel(parent, title)
    layout.addWidget(description(text))
    row = box(horizontal=True, gap=8)
    row.addStretch()
    cancel = QPushButton("Cancel", clicked=dialog.reject, default=True)
    row.addWidget(cancel)
    row.addWidget(primary("Allow" if title == "Site permission" else "Confirm", dialog.accept))
    layout.addLayout(row)
    cancel.setFocus()
    return dialog.exec() == QDialog.Accepted


class Features:
    private_windows = set()

    def init_profile(self, private, profile_path):
        self.private = private
        self.engine = self.settings.value("engine", "DuckDuckGo")
        if self.engine not in ENGINES:
            self.engine = "DuckDuckGo"
        self.resume = not private and self.settings.value("resume", False, type=bool)
        self.saver = self.settings.value("saver", False, type=bool)
        self.workspaces = {} if private else json.loads(self.settings.value("workspaces", "{}"))
        self.ready = False
        self.snapshot_timer = QTimer(self, interval=1500, singleShot=True)
        self.snapshot_timer.timeout.connect(self.checkpoint)
        self.saver_timer = QTimer(self, interval=60000)
        self.saver_timer.timeout.connect(self.hibernate)
        self.saver_timer.start()
        self.saved_profile_failed = False
        self.profile = None
        if not private and self.settings.value("persistent", False, type=bool):
            builder = QWebEngineProfileBuilder()
            if profile_path:
                builder.setPersistentStoragePath(str(profile_path / "storage"))
                builder.setCachePath(str(profile_path / "cache"))
            builder.setPersistentPermissionsPolicy(QWebEngineProfile.PersistentPermissionsPolicy.StoreInMemory)
            self.profile = builder.createProfile("rav-local", QApplication.instance())
            self.saved_profile_failed = self.profile is None
        if self.profile is None:
            self.profile = QWebEngineProfile(QApplication.instance())
        self.profile.setPersistentPermissionsPolicy(QWebEngineProfile.PersistentPermissionsPolicy.StoreInMemory)
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        self.extensions = None if self.profile.isOffTheRecord() else self.profile.extensionManager()
        if self.extensions:
            self.extensions.loadFinished.connect(self.extension_result)
        self.setWindowTitle("rav   /   Private window" if private else "rav")

    def start_session(self):
        if self.saved_profile_failed:
            self.resume = False
            QMessageBox.warning(self, "rav", "Your local profile is in use or unavailable. This window uses temporary storage. Session restore is paused.")
        if self.resume:
            state = json.loads(self.settings.value("lastSession", "{}"))
            if state:
                self.restore(state, startup=True)
        self.ready = True

    def new_private(self):
        child = type(self)(self.settings, private=True)
        self.private_windows.add(child)
        child.setAttribute(Qt.WA_DeleteOnClose)
        child.destroyed.connect(lambda: self.private_windows.discard(child))
        child.show()

    def all_tabs(self):
        for pane in self.panes:
            for i in range(pane.tabs.count()):
                yield pane, i, pane.tabs.tabData(i)

    def schedule(self):
        if self.ready and self.resume:
            self.snapshot_timer.start()

    def checkpoint(self):
        if self.ready and self.resume and not self.private:
            self.settings.setValue("lastSession", json.dumps(self.snapshot()))
            self.settings.sync()

    def closeEvent(self, event):
        self.exit_media()
        self.snapshot_timer.stop()
        self.checkpoint()
        self.ready = False
        for _, _, tab in self.all_tabs():
            tab.dispose()
        self.profile.deleteLater()
        super().closeEvent(event)

    def snapshot(self):
        split = self.restore_other if self.media_tab else not self.panes[1].isHidden()
        state = {"split": split, "active": self.panes.index(self.active),
                 "sizes": [] if self.media_tab else self.splitter.sizes(), "panes": []}
        for pane in self.panes:
            tabs = []
            for i in range(pane.tabs.count()):
                tab = pane.tabs.tabData(i)
                url = address_only(tab.url())
                tabs.append({"url": url, "title": tab.label()[:100] if url else "New tab",
                             "group": tab.group, "pinned": tab.pinned, "muted": tab.muted})
            state["panes"].append({"index": pane.tabs.currentIndex(), "tabs": tabs})
        return state

    def restore(self, state, startup=False):
        # Named snapshots append to the live window. Startup reuses its empty tabs.
        for index, group in enumerate(state["panes"]):
            pane = self.panes[index]
            rows = group["tabs"]
            if not startup and not state["split"] and index and not any(r["url"] for r in rows):
                continue
            reuse = startup or (pane.tabs.count() == 1 and not pane.tab().url()
                                and (not pane.tab()._web or pane.view().url().isEmpty()) and not pane.tab().pinned)
            offset = 0 if reuse else pane.tabs.count()
            for i, row in enumerate(rows):
                tab = pane.tab() if reuse and i == 0 else pane.add(background=True)
                tab.pending = address_only(row["url"])
                tab.pending_title = row["title"]
                tab.group = row.get("group", "")
                tab.pinned = row["pinned"]
                tab.mute(row["muted"])
                pane.update_tab(tab)
            pane.tabs.setCurrentIndex(offset + group["index"])
            if not index or state["split"]:
                pane.tab().activate()
            pane.refresh(True)
        if state["split"] and self.panes[1].isHidden():
            self.split()
        if state["split"] and len(state.get("sizes", [])) == 2:
            self.splitter.setSizes(state["sizes"])
        self.active = self.panes[state["active"] if state["split"] else 0]
        self.active.location()
        self.schedule()

    def save_workspace(self):
        if self.private:
            return
        name, ok = prompt_text(self, "Save workspace",
            "Name this set of tabs and panes. Addresses and titles are saved locally.")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.workspaces and not confirm(self, "Replace workspace", f"Replace {name}?"):
            return
        self.workspaces[name] = self.snapshot()
        self.settings.setValue("workspaces", json.dumps(self.workspaces))

    def workspace_dialog(self):
        if self.private:
            return
        dialog, layout = panel(self, "Workspaces")
        layout.addWidget(description("Save both panes together. Opening a workspace adds its tabs to this window. Background pages load when selected."))
        items = QListWidget()
        layout.addWidget(items)
        def populate():
            items.clear()
            for name, state in self.workspaces.items():
                count = sum(len(p["tabs"]) for p in state["panes"])
                item = QListWidgetItem(icon("split" if state["split"] else "tabs"), f"{name}    ·    {count} tabs")
                item.setData(Qt.UserRole, name)
                items.addItem(item)
            items.setCurrentRow(0)
        def action(delete=False):
            if not items.currentItem():
                return
            name = items.currentItem().data(Qt.UserRole)
            if delete:
                if confirm(dialog, "Delete workspace", f"Delete {name}? Open tabs will stay open."):
                    del self.workspaces[name]
                    self.settings.setValue("workspaces", json.dumps(self.workspaces))
                    populate()
            else:
                dialog.accept()
                self.restore(self.workspaces[name])
        def save():
            self.save_workspace()
            populate()
        populate()
        items.itemActivated.connect(lambda: action())
        row = box(horizontal=True, gap=8)
        layout.addLayout(row)
        row.addWidget(QPushButton("Save current tabs", clicked=save))
        row.addStretch()
        row.addWidget(QPushButton("Delete", clicked=lambda: action(True)))
        row.addWidget(primary("Open", lambda: action()))
        dialog.exec()

    def jump(self, term=""):
        self.exit_media()
        dialog, layout = panel(self, "Tab search", 620)
        search = QLineEdit(placeholderText="Search tabs, groups, bookmarks and session history")
        search.setObjectName("filter")
        search.addAction(icon("search", MINT), QLineEdit.LeadingPosition)
        if isinstance(term, str):
            search.setText(term)
        layout.addWidget(search)
        results = QListWidget()
        results.setItemDelegate(ResultRow(results))
        results.setMinimumHeight(316)
        results.setMouseTracking(True)
        results.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        layout.addWidget(results)
        footer = description("")
        layout.addWidget(footer)
        choices = []
        def populate():
            choices.clear()
            results.clear()
            needle = search.text().strip().casefold()
            seen = set()
            def match(kind, title, url, tab=None, index=None):
                if needle not in (title + " " + url).casefold() or (not tab and url in seen):
                    return
                glyph = (tab.pane.tabs.tabIcon(index) if tab
                         else icon("book" if kind == "Bookmark" else "history", MINT))
                item = QListWidgetItem(glyph, f"{title[:120]}\n{url or 'rav'}")
                item.setData(Qt.UserRole+1, kind)
                item.setToolTip(url or title)
                results.addItem(item)
                choices.append((tab, url))
                seen.add(url)
            for pane, index, tab in self.all_tabs():
                title = f"{tab.group}  /  {tab.label()}" if tab.group else tab.label()
                match("Left" if pane is self.panes[0] else "Right", title, tab.url(), tab, index)
            for kind, data in [("Bookmark", self.bookmarks), ("History", self.history)]:
                for url, title in reversed(data.items()):
                    match(kind, title, url)
            results.setCurrentRow(0)
            footer.setText(f"{len(choices)} results     ·     ↑ ↓  Move     ·     Enter  Open     ·     Esc  Close"
                           if choices else "No matches. Try a page title, group or address.")
        def choose():
            i = results.currentRow()
            if i < 0 or not dialog.isVisible():
                return
            tab, url = choices[i]
            dialog.accept()
            if tab:
                pane = tab.pane
                if pane.isHidden():
                    self.split()
                pane.tabs.setCurrentIndex(pane.index(tab))
                self.active = pane
                pane.location()
            else:
                self.active.add(url)
        def step(delta):
            if choices:
                results.setCurrentRow((results.currentRow()+delta) % len(choices))
        for key, direction in [("Down", 1), ("Up",-1)]:
            QShortcut(QKeySequence(key), dialog, activated=lambda d=direction: step(d))
        search.textChanged.connect(populate)
        search.returnPressed.connect(choose)
        results.itemClicked.connect(choose)
        results.itemActivated.connect(choose)
        populate()
        search.setFocus()
        dialog.exec()

    def preferences(self):
        dialog, layout = panel(self, "Settings")
        layout.addWidget(description("Search engine"))
        engine = QComboBox()
        engine.addItems(list(ENGINES))
        engine.setCurrentText(self.engine)
        layout.addWidget(engine)
        keep = QCheckBox("Keep sign-ins and site storage after restart")
        keep.setChecked(self.settings.value("persistent", False, type=bool))
        resume = QCheckBox("Restore both panes and tabs on startup")
        resume.setChecked(self.resume)
        saver = QCheckBox("Suspend eligible background tabs after 10 minutes")
        saver.setChecked(self.saver)
        for check in (keep, resume, saver):
            layout.addWidget(check)
        layout.addWidget(description("Site storage changes take effect after restart. Turning it off leaves the existing profile on disk. Restore saves addresses and titles locally. Turning restore off removes the automatic snapshot."))
        layout.addWidget(QPushButton("Clear cookies, cache and session lists…", clicked=self.clear_data))
        layout.addWidget(primary("Save changes", dialog.accept))
        if dialog.exec() != QDialog.Accepted:
            return
        self.engine = engine.currentText()
        self.resume = resume.isChecked()
        self.saver = saver.isChecked()
        for key, value in [("engine", self.engine), ("persistent", keep.isChecked()),
                           ("resume", self.resume), ("saver", self.saver)]:
            self.settings.setValue(key, value)
        for pane in self.panes:
            pane.address.setPlaceholderText(f"Search {self.engine} or enter a URL")
        if self.resume:
            self.checkpoint()
        else:
            self.settings.remove("lastSession")
        self.settings.sync()

    def clear_data(self):
        if not confirm(self, "Clear data", "Clear this window’s cookies, HTTP cache, permission decisions, session history and closed tabs? This may sign you out. Open pages, site databases, saved workspaces and bookmarks remain."):
            return
        self.history.clear()
        for pane in self.panes:
            pane.closed.clear()
        self.profile.cookieStore().deleteAllCookies()
        self.profile.clearAllVisitedLinks()
        self.profile.clearHttpCache()
        for permission in self.profile.listAllPermissions():
            permission.reset()

    def hibernate(self):
        if self.saver:
            for _, _, tab in self.all_tabs():
                tab.suspend_if_idle()

    def extensions_dialog(self):
        if not self.extensions:
            QMessageBox.information(self, "rav   /   Extensions",
                "Enable “Keep sign-ins and site storage” in Settings, then restart rav. Extensions require a local profile.")
            return
        manager = self.extensions
        dialog, layout = panel(self, "Local extensions")
        layout.addWidget(description("Load a trusted, unpacked Manifest V3 folder for this session. Extensions can see or change site data. Some Chrome APIs are unavailable."))
        items = QListWidget()
        layout.addWidget(items)
        def refresh():
            items.clear()
            for ext in manager.extensions():
                if not ext.path() or not Path(ext.path()).is_dir():
                    continue
                state = "Enabled" if ext.isEnabled() else "Disabled"
                item = QListWidgetItem(f"{ext.name()}    ·    {state}\n{ext.id()}")
                item.setData(Qt.UserRole, ext.id())
                items.addItem(item)
            items.setCurrentRow(0)
        def load():
            path = QFileDialog.getExistingDirectory(dialog, "Select an unpacked extension folder")
            if not path:
                return
            try:
                manifest = json.loads((Path(path)/"manifest.json").read_text(encoding="utf-8-sig"))
                if manifest.get("manifest_version") != 3:
                    raise ValueError()
                scopes = list(manifest.get("permissions", [])) + list(manifest.get("host_permissions", []))
                for script in manifest.get("content_scripts", []):
                    scopes.extend(script.get("matches", []))
                summary = ", ".join(scopes) or "No listed permissions"
            except (OSError, ValueError, TypeError, AttributeError):
                QMessageBox.warning(dialog, "rav", "Select a folder containing a valid Manifest V3 manifest.json.")
                return
            if confirm(dialog, "Load extension", f"Load and enable {path} for this session?\n\nDeclared permissions and sites\n{summary}\n\nOnly continue if you trust this code."):
                manager.loadExtension(path)
        def action(mode):
            if not items.currentItem():
                return
            key = items.currentItem().data(Qt.UserRole)
            ext = next((e for e in manager.extensions() if e.id() == key), None)
            if not ext:
                return
            if mode == "Unload":
                manager.unloadExtension(ext)
            elif mode == "Toggle":
                manager.setExtensionEnabled(ext, not ext.isEnabled())
            elif ext.isEnabled() and not ext.actionPopupUrl().isEmpty():
                popup = QDialog(dialog)
                popup.resize(420, 550)
                view = QWebEngineView(self.profile)
                box(popup).addWidget(view)
                view.setUrl(ext.actionPopupUrl())
                popup.exec()
                popup.deleteLater()
            else:
                QMessageBox.information(dialog, "rav", "This extension has no enabled popup.")
            refresh()
        row = box(horizontal=True, gap=6)
        layout.addLayout(row)
        row.addWidget(QPushButton("Load folder", clicked=load))
        for name in ("Toggle", "Popup", "Unload"):
            row.addWidget(QPushButton(name, clicked=lambda checked=False, name=name: action(name)))
        refresh()
        manager.loadFinished.connect(refresh)
        manager.unloadFinished.connect(refresh)
        try:
            dialog.exec()
        finally:
            manager.loadFinished.disconnect(refresh)
            manager.unloadFinished.disconnect(refresh)
            dialog.deleteLater()

    def extension_result(self, ext):
        if ext.isLoaded():
            self.extensions.setExtensionEnabled(ext, True)
        else:
            QMessageBox.warning(self, "rav   /   Extension failed", ext.error() or "Cannot load this extension.")
