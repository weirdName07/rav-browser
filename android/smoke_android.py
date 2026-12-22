"""Run against a disposable, English-language Android emulator with a fresh rav install."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import time
from xml.etree import ElementTree

parser = argparse.ArgumentParser()
parser.add_argument("serial", help="Disposable emulator serial, e.g. emulator-5554")
parser.add_argument("--port", default="5037")
args = parser.parse_args()
if not re.fullmatch(r"emulator-\d+", args.serial):
    parser.error("Use a disposable emulator for this test.")
adb = Path(os.environ["ANDROID_HOME"]) / "platform-tools" / ("adb.exe" if os.name=="nt" else "adb")
package = "local.lumen"
activity = package + "/local.rav.Browser"

def shell(*parts):
    return subprocess.check_output([adb, "-P", args.port, "-s", args.serial, "shell", *parts],
                                   text=True, encoding="utf-8", errors="replace", timeout=45)

def screen():
    shell("uiautomator","dump","/sdcard/rav-ui.xml")
    tree = ElementTree.fromstring(shell("cat","/sdcard/rav-ui.xml"))
    return [n.attrib for n in tree.iter("node")]

def find(label):
    for _ in range(3):
        try:
            nodes = screen()
        except (subprocess.CalledProcessError, ElementTree.ParseError):
            if _ == 2:
                raise
            time.sleep(2)
            continue
        for node in nodes:
            if node.get("package")==package and label.casefold() in (
                    node["text"].casefold(), node["content-desc"].casefold()):
                return node
        time.sleep(1)
    raise AssertionError((label, [(n["text"],n["content-desc"]) for n in nodes if n["text"] or n["content-desc"]]))

def tap(label):
    node = find(label)
    x,y,r,b = map(int,re.findall(r"\d+",node["bounds"]))
    shell("input","tap",str((x+r)//2),str((y+b)//2))
    print("Tapped", label, flush=True)
    time.sleep(.5)

def launch():
    shell("am","start","-W","-n",activity)

def run():
    launch()
    find("1 tab. Hold to close tab")
    tap("New tab")
    tap("2 tabs. Hold to close tab")
    tap("List view")
    tap("Grid view")
    tap("Search tabs")
    shell("input","text","nomatch")
    find("No matching tabs")
    for _ in "nomatch":
        shell("input","keyevent","KEYCODE_DEL")
    find("Search tabs")
    tap("Close tab")
    find("1 tab. Hold to close tab")
    tap("rav menu")
    tap("Session history")
    find("No pages visited yet")
    tap("Done")
    tap("New tab")
    tap("rav menu")
    tap("Workspaces")
    tap("Save current tabs")
    tap("Workspace name")
    shell("input","text","Research")
    tap("Save")
    check_restore()

def check_restore():
    tap("rav menu")
    tap("Workspaces")
    tap("Research")
    tap("Open")
    find("4 tabs. Hold to close tab")
    tap("rav menu")
    tap("Settings")
    tap("Restore tabs on startup")
    tap("Save")
    time.sleep(2)
    shell("am","force-stop",package)
    launch()
    find("4 tabs. Hold to close tab")
    print("Android grid, list, filtering, close, empty history, workspace append and startup restore passed")

if __name__=="__main__":
    run()
