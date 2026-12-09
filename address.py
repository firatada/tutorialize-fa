"""Where the app answers: port 8765, and the next free one when another program holds it. The server
writes the port it took to data/port.txt; the tray, the recorder and the shortcut read it from there."""
import json
import socket
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
FILE = DATA / "port.txt"
HOST = "127.0.0.1"
PAGE_HOST = "tutorialize.localhost"  # what the person sees in the browser
FIRST, LAST = 8765, 8784


def folder(new, old):
    """A data folder by the name a person sees ("workday sessions", "meeting sessions"). A folder still
    under its old name is renamed once; if something holds it open the old name is used until the next
    start, so nothing is ever left pointing at a folder that is not there."""
    n, o = DATA / new, DATA / old
    if not n.exists() and o.exists():
        try:
            o.rename(n)
        except OSError:
            return o
    return n


def port():
    try:
        return int(FILE.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return FIRST


def url():
    return f"http://{HOST}:{port()}"


def page():
    return f"http://{PAGE_HOST}:{port()}"


def answering():
    """Whether it is this app that answers there: another program on the port is not."""
    try:
        with urllib.request.urlopen(url() + "/api/health", timeout=1) as r:
            return json.load(r).get("app") == "voice-to-text"
    except Exception:
        return False


def take():
    """The first free port, written down. A plain bind: it fails where anyone already listens, which
    the web server's own bind (SO_REUSEADDR) would not on Windows."""
    for p in range(FIRST, LAST + 1):
        with socket.socket() as s:
            try:
                s.bind((HOST, p))
            except OSError:
                continue
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(str(p), encoding="ascii")
        return p
    raise SystemExit(f"No free port from {FIRST} to {LAST}.")
