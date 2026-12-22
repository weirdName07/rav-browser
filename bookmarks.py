"""Read and write the HTML bookmark files exported by browsers."""
from html import escape
from html.parser import HTMLParser
from PySide6.QtCore import QUrl


class BookmarkReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}
        self.target = ""
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        url = QUrl(dict(attrs).get("href") or "")
        self.target = ""
        self.parts.clear()
        if (url.isValid() and url.scheme() in ("https","http") and url.host()
                and not url.userInfo()):
            self.target = url.toString(QUrl.FullyEncoded)

    def handle_data(self, data):
        if self.target:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.target:
            self.links[self.target] = "".join(self.parts).strip() or self.target
            self.target = ""


def read_bookmarks(path):
    reader = BookmarkReader()
    reader.feed(path.read_text(encoding="utf-8-sig", errors="replace"))
    reader.close()
    return reader.links


def write_bookmarks(path, links):
    rows = ["<!DOCTYPE NETSCAPE-Bookmark-file-1>",
            '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
            "<TITLE>rav bookmarks</TITLE>", "<H1>rav bookmarks</H1>", "<DL><p>"]
    for url, title in links.items():
        rows.append(f'    <DT><A HREF="{escape(url)}">{escape(title)}</A>')
    rows.append("</DL><p>")
    path.write_text("\n".join(rows)+"\n", encoding="utf-8")