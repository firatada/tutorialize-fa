"""Desktop shortcut target: starts the Voice to Text server if it is not
running yet, then opens the app in the default browser. No console window."""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8765"
PAGE = "http://tutorialize.localhost:8765"  # what the person sees; app.py PAGE_HOST


def running():
    try:
        with urllib.request.urlopen(URL + "/api/health", timeout=1) as r:
            return json.load(r).get("app") == "voice-to-text"
    except Exception:
        return False


if not running():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    # its output goes to server.log from the first line, so a server that dies while starting says why
    with open(ROOT / "data" / "server.log", "ab") as out:
        subprocess.Popen([str(pythonw), str(ROOT / "app.py")], cwd=ROOT, close_fds=True,
                         env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
                         stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    for _ in range(60):
        time.sleep(0.5)
        if running():
            break
    else:
        ctypes.windll.user32.MessageBoxW(
            None, f"The Voice to Text server did not start.\nDetails: {ROOT / 'data' / 'server.log'}",
            "Voice to Text", 0x10)
        sys.exit(1)

webbrowser.open(PAGE)
