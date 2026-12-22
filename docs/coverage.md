# rav 0.5 feature coverage

This is a comparison of specific workflows. A browser that can render a website still needs its own tab manager, history, permission UI, extension support and update system.

| Workflow | Windows | Android |
| --- | --- | --- |
| Browse and search | Five engines, local URL suggestions, back/forward, zoom, find | Same engines, HTTPS, pinch zoom, find, desktop site mode and inbound web links |
| Manage tabs | Reorder, group, pin, mute, duplicate, reopen, vertical tabs, independent split panes | Swipe the toolbar, grid and list layouts, title and URL filtering, close, reopen and long-press links |
| Find open pages | Ctrl+Tab overlay and Ctrl+K search across panes, groups, bookmarks and history | Search tab titles and URLs with in-memory previews |
| Pick up work | Named snapshots and optional automatic restore, including pane selections, order, pinned and muted state | Named snapshots and optional automatic restore, including order and active tab |
| Files | Native upload picker, downloads with progress controls and save page as PDF | Document picker, confirmed direct HTTPS downloads, Android print service and Save PDF |
| Bookmarks | Star, search, delete, import and export HTML | Star, list and unstar |
| Profiles | Temporary by default, opt-in persistent profile, isolated private windows | One WebView profile with site storage |
| Ad blocking | Network and page filtering, video rules and per-tab shield | Same rules and per-tab controls in the menu |
| Privacy | Prompts for camera, microphone and location, permission reset and clearing controls | Third-party cookies off, data clearing controls |
| Extensions | Load trusted unpacked Manifest V3 folders in a persistent profile for this session | No extension manager |
| Performance | Optional background suspension, shared home page per pane, incremental sidebar updates and deferred web views | Deferred web views, asynchronous engine startup, recycled preview cards and background wallpaper decoding |
| Inspection | DevTools via F12 | No built-in network panel |

## What the tests cover

The desktop suites exercise Qt with temporary settings, a loopback HTTP server and a local Manifest V3 fixture. They cover address handling, bookmark round trips, rendering, tab navigation and recovery, private window isolation, profile creation, download completion, local suggestions and workspace restoration. The extension test loads, enables and unloads a minimal package. It does not certify third-party extensions. Desktop UI tests also send Ctrl+Tab and replay click and keyboard events against the menu, tab search and settings. They check that blank tabs share the start page while preserving separate drafts and that a title update leaves unrelated sidebar widgets intact.

The Android smoke script covers creating and closing tabs, switching layouts, filtering to an empty result and back, empty session history, saving and appending a workspace, enabling session recovery and restarting the activity process. It uses blank tabs. Separate emulator checks covered an incoming HTTPS page, a captured preview, history, tab filtering by domain and a swipe on the bottom toolbar.

Manual checks still needed include large workspaces, real-site authentication and uploads, camera and microphone hardware, streaming media, file downloads requiring authorization, printer integration, long-running memory use and physical Android devices.

## Ad blocking checks

The 0.5 snapshot has 6,571 unique hosts. The network filter checks subresources, including frames, against hosts and path patterns. It ignores query values, bodies and top-level navigation. The page script hides matching elements as the DOM changes. On YouTube it looks for a visible skip control while the player is showing an ad. It can advance a short, fully seekable clip when the player marks it as advertising. Older Android WebViews without document-start support get page cleanup in the top frame after loading. Page changes, cached resources, server-inserted ads and creator sponsorships can limit coverage. If content is hidden incorrectly, pause filtering for that tab.

- Run `python test_adblock.py` in the Windows virtual environment. A local server checks which requests arrive. The test also covers dynamic slots, normal content, pause and resume, independent tabs, repeated skip controls and simulated seekable and live timelines.
- On a disposable emulator with the debug APK installed, build `assembleDebugAndroidTest`, install the test APK and run `adb shell am instrument -w local.lumen.test/local.rav.AdBlockTest`. This starts the activity and uses a synthetic document to exercise network blocking and the actual WebView page script.
- Live checks confirmed the Windows script was active on YouTube and a public video played in Android WebView. The skip checks used controlled player layouts. The live checks do not establish an ad removal rate.

## Performance checks

The same [benchmark](../bench_tabs.py) ran against `b18305d` and rav 0.4 on one Windows PC with the Android emulator closed. Each run opened an invisible Qt window with temporary settings and vertical tabs. Times cover the UI command and processing pending Qt events. Actual screen presentation, network traffic, and rendering loaded websites are outside this measurement.

| Windows operation | Samples | Previous median | 0.4 median | Previous p95 | 0.4 p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Open a blank tab | 24 | 45.44 ms | 8.41 ms | 74.61 ms | 10.42 ms |
| Switch among 25 blank tabs | 100 | 8.21 ms | 2.39 ms | 12.32 ms | 7.07 ms |
| Refresh an unchanged title and icon | 75 | 46.91 ms | 0.50 ms | 55.94 ms | 0.85 ms |
| Change one tab label via its group | 75 | 51.69 ms | 6.16 ms | 63.46 ms | 10.56 ms |
| Close a tab | 20 | 41.64 ms | 6.57 ms | 91.37 ms | 9.60 ms |

For Android, three cold launches to a blank tab on the same disposable emulator gave the following `am start -S -W` TotalTime samples. The debug builds ran with session restore disabled.

| Android build | Run 1 | Run 2 | Run 3 | Median |
| --- | ---: | ---: | ---: | ---: |
| 0.3 | 9,104 ms | 11,531 ms | 10,466 ms | 10,466 ms |
| 0.4 with engine warmup | 7,234 ms | 3,444 ms | 2,921 ms | 3,444 ms |

The Android samples measure the first screen. WebView begins [asynchronous startup](https://developer.android.com/reference/androidx/webkit/WebViewCompat#startUpWebView(android.content.Context,androidx.webkit.WebViewStartUpConfig,androidx.webkit.WebViewOutcomeReceiver)) after the blank home screen appears. An incoming link or a restored active website can still require immediate engine initialization. The last preview clipping adjustment was checked separately with a four-tab restore. First-page load time and performance on physical phones need separate measurement.

## Remaining work

1. Establish supported engine update and release channels. Add a Windows installer, signed release builds, crash recovery tests, and regression coverage for real sign-ins and media.
2. Add collapsible groups, multiple named profiles, Android private browsing, per-site data controls, better filtering and a resource monitor. Evaluate broader Chromium embedding options against concrete extension and media compatibility cases.
3. Design an optional user-controlled synchronization system and encrypted storage. A Google account can be used on websites, but the [Chromium API key documentation](https://www.chromium.org/developers/how-tos/api-keys/) describes restrictions on browser sign-in credentials. No Chrome Sync integration is included.
4. Keep assistant and agent features out of this build. The [Comet overview](https://www.perplexity.ai/comet) includes them in the product's core functionality.

## Reference points

[Chrome tab management](https://support.google.com/chrome/answer/2391819) and [Chrome performance controls](https://support.google.com/chrome/answer/12929150) describe the benchmark workflows. [Qt's extension manager](https://doc.qt.io/qt-6/qwebengineextensionmanager.html) specifies the local package and profile constraints. [Android's WebView guide](https://developer.android.com/develop/ui/views/layout/webapps/webview) explains which browser behaviors an embedding app supplies itself.
