"""rav's offline network filter and document script. One switch per browsing tab."""
import re

from PySide6.QtWebEngineCore import QWebEngineScript, QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor

from ui import SHARED


def lines(name):
    for line in (SHARED / name).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line


DOMAINS = frozenset([*lines("blocked.txt"), *lines("adaway.txt")])
PATHS = {}
for rule in lines("ad-paths.txt"):
    scope, pattern = rule.split(" ", 1)
    PATHS.setdefault(scope, []).append(re.compile(pattern, re.I | re.ASCII))

SCRIPT = (SHARED / "adblock.js").read_text(encoding="utf-8")


def blocked(host, path=""):
    """Only use the request hostname and path. Never inspect query values or bodies."""
    host = host.lower().rstrip(".")
    if not host:
        return False
    if len(path) > 4096:
        path = ""
    while host:
        if host in DOMAINS:
            return True
        if host in PATHS and any(rule.search(path) for rule in PATHS[host]):
            return True
        host = host.partition(".")[2]
    return bool(path) and any(rule.search(path) for rule in PATHS["*"])


class AdBlock(QWebEngineUrlRequestInterceptor):
    def __init__(self, page):
        super().__init__(page)
        self.enabled = True
        self.count = 0
        self.script = QWebEngineScript()
        self.script.setName("rav ad filtering")
        self.script.setInjectionPoint(QWebEngineScript.DocumentCreation)
        self.script.setWorldId(QWebEngineScript.ApplicationWorld)
        self.script.setRunsOnSubFrames(True)
        self.script.setSourceCode(SCRIPT)
        page.scripts().insert(self.script)
        page.setUrlRequestInterceptor(self)

    def interceptRequest(self, request):
        if not self.enabled or request.resourceType() == QWebEngineUrlRequestInfo.ResourceTypeMainFrame:
            return
        url = request.requestUrl()
        if url.scheme() in ("https", "http", "wss", "ws") and blocked(url.host(), url.path()):
            request.block(True)
            self.count += 1

    def toggle(self):
        self.enabled = not self.enabled
        scripts = self.parent().scripts()
        if self.enabled:
            scripts.insert(self.script)
        else:
            scripts.remove(self.script)
