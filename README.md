# rav

A personal browser built on Chromium through Qt WebEngine for Windows and System WebView for Android. The new tab artwork and icons ship with the app. No account, model, or API key is needed.

![rav on Windows](docs/windows.png)

## Windows

Install Python 3.14 and run these commands in PowerShell from the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe browser.py
```

Double-click **rav.cmd** for subsequent launches. To build **rav.exe** with the custom icon, run **build-icon.ps1** from PowerShell. The launcher uses the local virtual environment. Keep it in the project folder. The script also regenerates the Windows ICO and Android launcher artwork from [rav.svg](shared/rav.svg).

The tab strip supports drag to reorder and a right-click menu. Use the sidebar icon for vertical tabs and the split icon for a second independent pane. Hidden panes keep their tabs running. Right-click a start page shortcut to remove it. The pencil toggles the wallpaper or restores the default shortcuts.

| Shortcut | Action |
| --- | --- |
| Ctrl+L | Select address |
| Ctrl+T / Ctrl+W / Ctrl+Shift+T | New, close or reopen tab |
| Ctrl+Tab / Ctrl+Shift+Tab | Next or previous tab |
| Alt+Left / Alt+Right | Back or forward |
| Ctrl+D / Ctrl+Shift+O | Toggle bookmark or open bookmarks |
| Ctrl+H / Ctrl+J | Session history or downloads |
| Ctrl+F | Find on page |
| Ctrl+Plus / Ctrl+Minus / Ctrl+0 | Zoom in, out or reset |
| F11 | Toggle full screen |

## Android

<img src="docs/android.png" alt="rav on the Android emulator" width="320">

Open **android/** in Android Studio with SDK 36 and JDK 17 or 21. Alternatively set JAVA_HOME and ANDROID_HOME and run the wrapper.

```powershell
.\android\gradlew.bat -p android assembleDebug
```

Install **android/app/build/outputs/apk/debug/app-debug.apk** on Android 8 or newer for testing. The existing application ID is retained for upgrades signed with the same key.

Tap the tab count to switch tabs or hold it to close the current tab. The menu includes recently closed pages, bookmarks, session history, find, share and copy. Use Add on the new tab page to save a shortcut. Hold a shortcut to remove it. Tap the pencil to toggle the wallpaper.

## Storage and boundaries

- Bookmarks, shortcuts and appearance settings persist locally without additional encryption. Saved URLs may include sensitive query parameters.
- The desktop profile is off the record. Explicit downloads remain on disk. Android WebView can retain site data and cookies between launches. Clear the app's storage in Android settings to erase them along with saved preferences.
- Each client keeps up to 500 distinct history entries in memory. Clearing the list also clears the recently closed list. Open tabs keep their back and forward stacks.
- Search terms go to DuckDuckGo. Desktop accepts explicit HTTP addresses. Android uses HTTPS and disables third-party cookies. The small [domain list](shared/blocked.txt) only blocks selected hosts. Rebuild the APK after changing shared assets.
- This is an experimental browser. Keep Qt WebEngine and Android System WebView updated. Avoid sensitive accounts while testing. Extension support, cross-device sync and full browser parity are outside this build.

## Tests and contributions

Run `.\.venv\Scripts\python.exe smoke.py` on Windows. It uses temporary settings, an offscreen window and a loopback web server. It writes an ignored **preview.png**. Build the debug APK separately to verify Android compilation and resource packaging.

Use feature branches for implementation and test branches for experiments. Commit related changes together. Keep build outputs, credentials and device data out of the repository.