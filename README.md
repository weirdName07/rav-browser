# rav

A personal browser built on Chromium through Qt WebEngine for Windows and System WebView for Android. The new tab artwork and icons ship with the app. No account, model, or API key is needed.

See [platform coverage and known gaps](docs/coverage.md) for the features and test scope in 0.5, including [earlier timing results](docs/coverage.md#performance-checks).

![rav on Windows](docs/windows.png)

## Ad blocking

New and restored tabs start with filtering on. On Windows, select the [address bar shield](docs/windows-shield.png). On Android, open **⋮ → [Ad blocking](docs/android-shield.png)** on a website. If a player or sign-in form breaks, select **Pause for this tab**. Pausing or resuming reloads the page and affects that tab until you change it again or close the tab. The counter includes blocked network requests over the tab's lifetime. It excludes hidden elements and skipped videos.

The filter matches requests for embedded resources against local host and path rules, hides common ad slots and sponsored YouTube cards, and tries to skip marked video ads. Some ads will remain, especially sponsorships recorded into a video and ads delivered inside the content stream. See [filter behavior and tests](docs/coverage.md#ad-blocking-checks).

## Windows

Install Python 3.14 and run these commands in PowerShell from the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe browser.py
```

Double-click **rav.cmd** for subsequent launches. To build **rav.exe** with the custom icon, run **build-icon.ps1** from PowerShell. The launcher uses the local virtual environment. Keep it in the project folder. The script also regenerates the Windows ICO and Android launcher artwork from [rav.svg](shared/rav.svg).

Window controls share the tab row. Drag its empty space to move the window or double-click there to maximize and restore. With [vertical tabs](docs/windows-vertical.png), the address bar moves into the top row when the window is wide enough. A split window has one set of window controls in its right pane.

Tap **Ctrl+Tab** for an immediate switch. Hold Ctrl after pressing Tab to see nearby tabs, the current title and your position. Press Ctrl+Shift+Tab to go back. Open **[tab search](docs/windows-search.png)** with Ctrl+K, move with the arrow keys and press Enter. The **[rav menu](docs/windows-menu.png)** has quick controls for layout, split view, full screen and bookmarks.

The tab strip supports drag to reorder and a right-click menu. Right-click a tab to pin, mute, duplicate or group it. Search group names with Ctrl+K. Groups are local to a pane and can be muted together. Use the sidebar icon for vertical tabs and the split icon for a second independent pane. Hidden panes keep their tabs open. Optional memory saving lets Qt freeze or discard eligible background pages. Right-click a start page shortcut to remove it. The pencil toggles the wallpaper or restores the default shortcuts.

| Shortcut | Action |
| --- | --- |
| Ctrl+L | Select address with local URL suggestions |
| Ctrl+Shift+N | Open an isolated private window |
| Ctrl+K or Ctrl+Shift+A | Search both panes, bookmarks and session history |
| Ctrl+Shift+S | Save or open a workspace |
| Ctrl+, | Search engine, storage, session restore and memory settings |
| Ctrl+1 through Ctrl+8 / Ctrl+9 | Select tab by position or jump to the last |
| Ctrl+P / F12 | Save page as PDF or open Developer Tools |
| Ctrl+T / Ctrl+W / Ctrl+Shift+T | New, close or reopen tab |
| Ctrl+Tab / Ctrl+Shift+Tab | Next or previous tab |
| Alt+Left / Alt+Right | Back or forward |
| Ctrl+D / Ctrl+Shift+O | Toggle bookmark or open bookmarks |
| Ctrl+H / Ctrl+J | Session history or downloads |
| Ctrl+F | Find on page |
| Ctrl+Plus / Ctrl+Minus / Ctrl+0 | Zoom in, out or reset |
| F11 | Toggle full screen |

### Moving from another browser

Export bookmarks as HTML in your current browser. Open **Bookmarks → Import HTML** in rav. The import keeps HTTP and HTTPS links and flattens folders. Existing entries with matching URLs stay intact. **Export HTML** writes a local file.

Enable **Keep sign-ins and site storage** in Settings and restart to use a persistent Qt profile. Turning it off returns to temporary browsing on the next launch and leaves the previous profile on disk. **Extensions → Load folder** accepts trusted unpacked Manifest V3 extensions for the current session. Some APIs and store integrations are unavailable. A private window has a separate temporary profile with temporary bookmarks and shortcuts. Explicit file downloads and exported files remain on disk.

## Android

<img src="docs/android-tabs.png" alt="Searchable Android tab previews" width="280"> <img src="docs/android-menu.png" alt="Android menu on a webpage" width="280"> <img src="docs/android-history.png" alt="Empty session history" width="280">

Open **android/** in Android Studio with SDK 36 and JDK 17 or 21. Alternatively set JAVA_HOME and ANDROID_HOME and run the wrapper.

```powershell
.\android\gradlew.bat -p android assembleDebug
```

Install **android/app/build/outputs/apk/debug/app-debug.apk** on Android 8 or newer for testing. The existing application ID is retained for upgrades signed with the same key.

Swipe left or right **along the bottom toolbar** to switch tabs. Tap the count for a searchable preview grid. Switch to the [compact list](docs/android-list.png) with the top-right layout button. Tap a card to resume it or its × to close it. Hold the toolbar count to close the current tab.

The menu includes recently closed pages, bookmarks, session history, and workspaces. On a webpage it also includes find, share, copy, desktop mode, and printing. Use Add on the new tab page to save a shortcut. Hold a shortcut to remove it. Tap the pencil to toggle the wallpaper.

Use **Settings** to choose a search engine, enable startup restore or clear browsing data. Open **Workspaces** to save a set of tabs, then select a saved name to append or delete it. Android downloads use the system download manager and send no WebView cookies. Direct HTTPS files work best. Android 8 and 9 save into app-specific Downloads. Long-press HTTPS links for open, copy or share actions.

## Storage and boundaries

- Bookmarks, shortcuts, named workspaces and appearance settings persist locally without additional app encryption. Automatic snapshots are opt-in. Saved titles and URLs may include sensitive query parameters. Turning off startup restore removes its snapshot and leaves named workspaces alone.
- Snapshots restore web addresses, not form text, scroll position or back stacks. Active pages reload and background addresses wait for selection. Opening a named workspace adds tabs to the current window.
- The default desktop profile is off the record. Explicit downloads remain on disk. Android WebView can retain site data and cookies between launches. Clear the app's storage in Android settings to erase them along with saved preferences.
- Android keeps up to 18 small page previews in memory. Closing a tab or clearing browsing data drops its preview. After a restart, a restored background tab shows a placeholder until you visit it.
- Each client keeps up to 500 distinct history entries in memory. Clearing the list also clears the recently closed list. The separate Android data-clearing action also clears open tabs’ back stacks.
- Submitted queries go to your chosen search provider, initially DuckDuckGo. Desktop accepts explicit HTTP addresses. Android uses HTTPS and disables third-party cookies. The filter runs locally and makes no remote lookups.
- This is an experimental browser. Keep Qt WebEngine and Android System WebView updated. Avoid sensitive accounts while testing. Cross-device sync, full extension compatibility and browser parity remain open.

### Filter data

The [bundled hosts](shared/adaway.txt) are adapted from [AdAway](https://github.com/AdAway/adaway.github.io) by Kicelo, Dominik Schuermann and [other contributors](https://github.com/AdAway/adaway.github.io/commits/master) under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The importer removes loopback mappings and localhost, normalizes, sorts and deduplicates the names. rav also matches their subdomains. To refresh the snapshot, download the [upstream hosts file](https://raw.githubusercontent.com/AdAway/adaway.github.io/master/hosts.txt), run `python tools/update_adaway.py path/to/hosts.txt` and review the changes. The app ships its own [additional hosts](shared/blocked.txt), [path rules](shared/ad-paths.txt) and [page script](shared/adblock.js). Rebuild the APK after changing shared assets.

## Tests and contributions

Run `.\.venv\Scripts\python.exe smoke.py` on Windows. It uses temporary settings, an offscreen window and a loopback web server. It writes an ignored **preview.png**. Set the environment variable **RAV_TEST_WINDOWS** to **1** to test with the native Windows backend instead. Run `.\.venv\Scripts\python.exe test_features.py` for the profile, bookmark format, extension and workspace checks.

Run `.\.venv\Scripts\python.exe test_frame.py` on Windows to verify the window bounds, hit targets, maximize and restore controls, full screen and split layout with temporary settings. The test writes desktop previews to **build/frame/**.

Run `.\.venv\Scripts\python.exe test_fluid.py` for keyboard navigation, sidebar updates, menu and panel tests. Run `.\.venv\Scripts\python.exe bench_tabs.py` for a local desktop timing sample. Both use temporary settings.

Build the debug APK and install it on a fresh disposable English-language emulator. With ANDROID_HOME set, run `python android/smoke_android.py emulator-5554` using its actual serial. The test changes the emulator's rav settings, creates a workspace and force-stops rav to verify startup restoration. Use `--port` to select a dedicated ADB server.

Use feature branches for implementation and test branches for experiments. Commit related changes together. Keep build outputs, credentials and device data out of the repository.
