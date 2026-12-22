# rav 0.3 feature coverage

This is a comparison of specific workflows. A browser that can render a website still needs its own tab manager, history, permission UI, extension support and update system.

| Workflow | Windows | Android |
| --- | --- | --- |
| Browse and search | Five engines, local URL suggestions, back/forward, zoom, find | Same engines, HTTPS, pinch zoom, find, desktop site mode and inbound web links |
| Manage tabs | Reorder, group, pin, mute, duplicate, reopen, vertical tabs, independent split panes | Switch, filter by title or URL, close, reopen and long-press links |
| Find open pages | Ctrl+K searches both panes, group names, bookmarks and session history locally | Search tabs in the tab switcher |
| Pick up work | Named snapshots and optional automatic restore, including pane selections, order, pinned and muted state | Named snapshots and optional automatic restore, including order and active tab |
| Files | Native upload picker, downloads with progress controls and save page as PDF | Document picker, confirmed direct HTTPS downloads, Android print service and Save PDF |
| Bookmarks | Star, search, delete, import and export HTML | Star, list and unstar |
| Profiles | Temporary by default, opt-in persistent profile, isolated private windows | One WebView profile with site storage |
| Privacy | Selected domain blocking, prompts for camera, microphone and location, permission reset and clearing controls | Selected domain blocking, third-party cookies off, data clearing controls |
| Extensions | Load trusted unpacked Manifest V3 folders in a persistent profile for this session | No extension manager |
| Performance | Optional background suspension, deferred loading of restored tabs | Deferred loading of restored tabs |
| Inspection | DevTools via F12 | No built-in network panel |

## What the tests cover

The desktop suites exercise Qt with temporary settings, a loopback HTTP server and a local Manifest V3 fixture. They cover address handling, bookmark round trips, rendering, tab navigation and recovery, private window isolation, profile creation, download completion, local suggestions and workspace restoration. The extension test loads, enables and unloads a minimal package. It does not certify third-party extensions. The Android smoke script covers creating and closing tabs, the switcher search field, saving and appending a workspace, enabling session recovery and restarting the activity process. It uses blank tabs. In a separate Android emulator check, an incoming HTTPS page rendered again after a cold start with four tabs.

Manual checks still needed include large workspaces, real-site authentication and uploads, camera and microphone hardware, streaming media, file downloads requiring authorization, printer integration, long-running memory use and physical Android devices.

## Remaining work

1. Establish supported engine update and release channels. Add a Windows installer, signed release builds, crash recovery tests, and regression coverage for real sign-ins and media.
2. Add collapsible groups, multiple named profiles, Android private browsing, per-site data controls, better filtering and a resource monitor. Evaluate broader Chromium embedding options against concrete extension and media compatibility cases.
3. Design an optional user-controlled synchronization system and encrypted storage. A Google account can be used on websites, but the [Chromium API key documentation](https://www.chromium.org/developers/how-tos/api-keys/) describes restrictions on browser sign-in credentials. No Chrome Sync integration is included.
4. Keep assistant and agent features out of this build. The [Comet overview](https://www.perplexity.ai/comet) includes them in the product's core functionality.

## Reference points

[Chrome tab management](https://support.google.com/chrome/answer/2391819) and [Chrome performance controls](https://support.google.com/chrome/answer/12929150) describe the benchmark workflows. [Qt's extension manager](https://doc.qt.io/qt-6/qwebengineextensionmanager.html) specifies the local package and profile constraints. [Android's WebView guide](https://developer.android.com/develop/ui/views/layout/webapps/webview) explains which browser behaviors an embedding app supplies itself.