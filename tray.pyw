"""The tray icon of Voice to Text: its panel holds the meeting recorder and the workday recorder.

  pythonw tray.pyw              start the icon (nothing is recorded until a Record or Start is pressed)
  pythonw tray.pyw --autostart  also register it to start at sign-in, for this user only
  pythonw tray.pyw --show       open the panel once it is up (also: a second start opens the first one's)

A left click opens the panel (static/panel.html, served by the app, drawn in a WebView2 window beside
the clock): the meeting recorder (meeting.py) on its first tab, the workday recorder on its second. A
right click opens the workday recorder's own menu, as it was before the panel. Without pywebview the
menu is all there is, on either button.

The icon is red while either recorder records and amber while one is paused.

The workday recorder's menu always shows Start, Pause and Stop (the ones that do
not apply right now are greyed, never hidden, so the three are always where they were), where the
recording is kept on disk, and the way to it in the app. Three states, each its own picture:
  not recording   a grey play sign
  recording       a red dot
  paused          an amber pause sign; nothing is seen or heard
A pause longer than PAUSE_LIMIT stops the recording by itself, and says so: the session has ended
anyway, and a sign still saying "paused" hours later is a sign that lies.
Stop closes the session, has the app take it in at once, opens the app on it and says where it is.
The Voice to Text server is kept running too (below normal priority), so a session is transcribed
during the day rather than all at once in the evening.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from ctypes import wintypes as W
from pathlib import Path

import address
import updater

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SESSIONS = DATA / "sessions"
MUTEX = "Local\\VoiceToText.Tray"
STOP_EVENT = "Local\\VoiceToText.Capture.Stop"
PAUSE_EVENT = "Local\\VoiceToText.Capture.Pause"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "VoiceToTextRecorder"
WATCH_EVERY = 5      # seconds between looks at the recorder
STOP_WAIT = 15       # a recorder asked to stop gets this long to close its session before it is ended
PAUSE_LIMIT = 300    # the recorder ends a session paused this long (its IDLE_END); the sign follows it

# A notification holds 255 characters and a title 63; both are written to fit.
WHAT = ("Recorded: a picture of your screen each time it changes, your microphone, this computer's "
        "sound, clicks and window titles. Never: what you type, password managers, private windows. "
        "It all stays on this computer.")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = W.HANDLE
kernel32.CreateEventW.restype = W.HANDLE
kernel32.OpenProcess.restype = W.HANDLE
kernel32.OpenEventW.restype = W.HANDLE
user32 =ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowW.restype = W.HWND
user32.SetWindowPos.argtypes = [W.HWND, ctypes.c_ssize_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
user32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_long]

# The meeting recorder (meeting.py): its files, and the named events it is driven by
MEETING_DIR = DATA / "meeting"
MEETING_STATUS = MEETING_DIR / "status.json"
MEETING_LEVELS = MEETING_DIR / "levels.json"
MEETING_CFG = MEETING_DIR / "cfg.json"
LEVELS_CFG = MEETING_DIR / "levels-cfg.json"
PANEL_PREFS = MEETING_DIR / "prefs.json"   # the panel's own choices: WebView2 runs private, it keeps no storage
MEETING_STOP = "Local\\VoiceToText.Meeting.Stop"
MEETING_PAUSE = "Local\\VoiceToText.Meeting.Pause"
SHOW_EVENT = "Local\\VoiceToText.Tray.Show"  # the app's "Open the Recorder" sets it
# Quit from outside (install, uninstall, a restart): a killed tray cannot take its icon out of the
# notification area, which then keeps a dead copy of it until the mouse passes over it
QUIT_EVENT = "Local\\VoiceToText.Tray.Quit"
MEETING_SAVE_WAIT = 600  # seconds a stopped meeting gets to hand its file to the app before the tray stops watching
PANEL_TITLE = "Voice to Text Recorder"
PANEL_CSS_W = 360        # the page's width (panel.css .panel), in CSS px
PANEL_GAP = 12           # CSS px between the panel and the screen's edge
PANEL_KEY = (1, 2, 3)    # the see-through colour: never used by the page (Panel.see_through)
CHECK_EVENT = "Local\\VoiceToText.Tray.CheckUpdates"  # release.py sets it: look for an update now
NIN_BALLOONUSERCLICK = 0x0405  # what the icon is told when its notification is clicked
UPDATE_FIRST = 60       # seconds after start before the first look for an update
UPDATE_EVERY = 6 * 3600  # seconds between looks (updater.py; never without <install>\update-from.txt)
UPDATE_SOON = 20         # after release.py says it published: look again this often until it is seen,
UPDATE_SOON_FOR = 300    # for at most this long (GitHub's list did not have the release yet, 2026-12-06)
BLINK_EVERY = 0.6        # seconds the update dot stays lit, then dark (a 1.2 s blink)

DATA.mkdir(exist_ok=True)
MEETING_DIR.mkdir(exist_ok=True)
sys.stdout = sys.stderr = open(DATA / "tray.log", "a", encoding="utf-8", buffering=1)  # pythonw has no console


def dpi_aware():
    """Per-monitor DPI aware before any window exists, so Windows scales none of them and the panel is
    placed in the screen's real pixels."""
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_ssize_t(-4)):  # PER_MONITOR_AWARE_V2
            return
    except AttributeError:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def log(msg):
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def clean_env():
    """A tray started from a terminal hands that terminal's variables to every child. Started from a
    Claude Code session it carried the session's own markers, which change how a child behaves."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "CLAUDECODE"))}


def python(windowless=True):
    exe = Path(sys.executable)
    return str(exe.with_name("pythonw.exe" if windowless else "python.exe"))


server_running = address.answering


_starting = threading.Lock()  # setup and the panel both ask at once: one server, not two


def ensure_server(wait=0):
    with _starting:
        if not server_running():
            # Below normal: the sessions are transcribed while the person goes on working, and their
            # own programs come first. The transcript is ready by evening either way. Its output goes
            # to server.log from the first line, so a server that dies while starting says why.
            with open(DATA / "server.log", "ab") as out:
                subprocess.Popen([python(), str(ROOT / "app.py")], cwd=ROOT,
                                 env={**clean_env(), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
                                 close_fds=True,
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                                 | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
            log("server started")
            for _ in range(10):  # the next caller finds it listening instead of starting another
                if server_running():
                    break
                time.sleep(0.5)
    for _ in range(int(wait * 2)):
        if server_running():
            return True
        time.sleep(0.5)
    return server_running()


def import_now():
    """Ask the app to take in the session just closed, and return what it took in."""
    try:
        req = urllib.request.Request(address.url() + "/api/sessions/import", data=b"", method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except Exception as e:
        log(f"import failed: {e}")
        return None


def latest_session():
    """The newest session folder: the one being recorded, or the last one that was."""
    try:
        return max((p for p in SESSIONS.iterdir() if p.is_dir()), key=lambda p: p.name)
    except (OSError, ValueError):
        return None


def recording_of(folder):
    """The app's recording ({id, title}) for a session folder, or None while it is not taken in yet."""
    try:
        with urllib.request.urlopen(address.url() + "/api/recordings", timeout=3) as r:
            return next(({"id": x["id"], "title": x["title"]} for x in json.load(r)
                         if x.get("session_dir") == folder.name), None)
    except Exception:
        return None


def register_autostart():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, f'"{python()}" "{Path(__file__).resolve()}"')
    log("registered to start at sign-in")


class Recorder:
    def __init__(self):
        self.proc, self.state, self.lock = None, "idle", threading.Lock()
        self.paused_at = None
        self.stop_event = kernel32.CreateEventW(None, True, False, STOP_EVENT)
        self.pause_event = kernel32.CreateEventW(None, True, False, PAUSE_EVENT)
        kernel32.ResetEvent(self.pause_event)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def launch(self):
        with self.lock:
            if self.alive():
                return
            kernel32.ResetEvent(self.stop_event)
            # python.exe, not pythonw: its hooks child talks over pipes. CREATE_NO_WINDOW keeps it unseen.
            self.proc = subprocess.Popen([python(False), "-I", str(ROOT / "capture.py")], cwd=ROOT,
                                         env=clean_env(), stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
            log(f"recorder started (pid {self.proc.pid})")

    def end(self):
        with self.lock:
            if not self.alive():
                return
            kernel32.SetEvent(self.stop_event)  # it closes the session and its sound file itself
            try:
                self.proc.wait(STOP_WAIT)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                log("recorder did not stop in time and was ended")
            log("recorder stopped")


def pid_alive(pid):
    h = kernel32.OpenProcess(0x00100000, False, int(pid)) if pid else None  # SYNCHRONIZE
    if not h:
        return False
    try:
        return kernel32.WaitForSingleObject(W.HANDLE(h), 0) != 0
    finally:
        kernel32.CloseHandle(W.HANDLE(h))


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_last_status = {}


def read_status():
    """The meeting recorder's status.json. It is replaced 20 times a second, and a read that meets the
    replace fails; the last good read stands for it, or the panel took the recorder for one still
    starting and greyed Pause out for a moment (2026-12-03)."""
    global _last_status
    st = read_json(MEETING_STATUS)
    if st or not MEETING_STATUS.exists():
        _last_status = st
    return _last_status


class Meeting:
    """The meeting recorder, run as its own process (meeting.py) so a tray that ends never ends a
    meeting; its status file and named events are how any tray, this one or the next, follows it."""

    def __init__(self):
        self.proc = self.listener = None
        self.listen_key = None
        self.stop_event = kernel32.CreateEventW(None, True, False, MEETING_STOP)
        self.pause_event = kernel32.CreateEventW(None, True, False, MEETING_PAUSE)
        self.levels_stop = kernel32.CreateEventW(None, True, False, MEETING_STOP + ".Levels")
        self.lock = threading.Lock()
        self.watching = None  # the pid whose end the tray is waiting for, to show what it saved

    def status(self):
        """What the recorder says of itself, or `starting` while its process is up and has not said yet."""
        st = read_status()
        mine = self.proc is not None and self.proc.poll() is None
        if mine and st.get("pid") != self.proc.pid:
            return {"state": "starting"}
        if st.get("state") in ("recording", "paused", "stopping", "closing") and not pid_alive(st.get("pid")):
            return {"state": "failed", "why": "The meeting recorder ended without saving. What it sent as it "
                    "went is in the app.", "id": st.get("id"), "title": st.get("title")}
        return st

    def busy(self):
        return self.status().get("state") in ("starting", "recording", "paused", "stopping", "closing")

    def start(self, cfg):
        with self.lock:
            if self.busy():
                return {"error": "A meeting is already being recorded."}
            self._quiet()  # under the lock already
            MEETING_CFG.write_text(json.dumps(cfg), encoding="utf-8")
            kernel32.ResetEvent(self.stop_event)
            kernel32.ResetEvent(self.pause_event)
            # python.exe under CREATE_NO_WINDOW: unseen, and its errors still reach meeting.out
            self.proc = subprocess.Popen([python(False), "-I", str(ROOT / "meeting.py"), str(MEETING_CFG)],
                                         cwd=ROOT, env=clean_env(), stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
            log(f"meeting recorder started (pid {self.proc.pid})")
            return {"ok": True}

    def pause(self, on):
        (kernel32.SetEvent if on else kernel32.ResetEvent)(self.pause_event)

    def stop(self):
        kernel32.ResetEvent(self.pause_event)
        kernel32.SetEvent(self.stop_event)

    def listen(self, cfg):
        """The meters before a recording: a listener for the chosen sources, restarted when they change."""
        key = json.dumps([cfg.get("mic"), cfg.get("mic_name"), cfg.get("system")])
        with self.lock:
            if self.busy():
                return
            if self.listener and self.listener.poll() is None and key == self.listen_key:
                return
            self._quiet()
            LEVELS_CFG.write_text(json.dumps({**cfg, "parent": os.getpid()}), encoding="utf-8")
            kernel32.ResetEvent(self.levels_stop)
            self.listen_key = key
            self.listener = subprocess.Popen([python(False), "-I", str(ROOT / "meeting.py"), "--levels",
                                              str(LEVELS_CFG)], cwd=ROOT, env=clean_env(),
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

    def quiet(self):
        with self.lock:
            self._quiet()

    def _quiet(self):
        if self.listener and self.listener.poll() is None:
            kernel32.SetEvent(self.levels_stop)
            try:
                self.listener.wait(3)  # the device has to be let go before a recording opens it
            except subprocess.TimeoutExpired:
                self.listener.kill()
        self.listener = self.listen_key = None

    def levels(self):
        st = read_json(MEETING_LEVELS)
        if self.listener and self.listener.poll() is None and time.time() - st.get("t", 0) < 1.5:
            return st.get("levels", {})
        return {}


class Panel:
    """The panel's window: shown beside the clock, sized to its page, hidden rather than closed."""

    def __init__(self):
        self.win = self.hwnd = None
        self.shown = False
        self.css_h = 480
        self.dpr = 1.0
        self.zoom = 1.0      # below 1 when the screen is too short for the page: it is scaled, never cut
        self.rect = None     # where it was last put, so an unchanged fit moves nothing
        self.loaded = None   # the address the panel's page was loaded from
        self.solid = None    # device px from the window's top to the highest thing the page draws
        self.front = False   # the panel was the window in front when last looked at (note_front)
        self.on_top = False  # kept above every window, from show() to the first click outside it
        self.want_show = "--show" in sys.argv

    def ready(self, win):
        """Runs once WebView2 is up. The window is shown and hidden by pywebview itself: WinForms has to
        know it is visible, or WebView2 draws nothing in it (a window shown by SetWindowPos stayed white)."""
        self.win = win
        for _ in range(100):
            self.hwnd = user32.FindWindowW(None, PANEL_TITLE)
            if self.hwnd:
                break
            time.sleep(0.1)
        if not self.hwnd:
            log("panel window not found")
            return
        self.see_through()
        threading.Thread(target=self.pass_clicks, daemon=True).start()
        if self.want_show:
            self.show()

    def see_through(self):
        """The window is as tall as the work area and never resized; what the page leaves empty above
        the panel is see-through and lets clicks through (a colour key: WebView2 draws an empty page in
        the form's colour, and Windows leaves out every pixel of that colour). Resized to the page on
        every change, the window's top edge moved and WebView2 drew one frame of the old picture
        shifted: the panel blinked at every press (owner, 2026-12-05). pywebview's own `transparent`
        left the empty part grey and catching clicks here."""
        from System import Func, Type
        from System.Drawing import Color
        from webview.platforms.winforms import BrowserView
        for _ in range(100):  # pywebview registers the form a moment after the window exists
            form = BrowserView.instances.get(self.win.uid)
            if form and getattr(form, "browser", None):
                break
            time.sleep(0.1)
        else:
            log("panel: no form to make see-through")
            return

        def key():
            form.BackColor = form.TransparencyKey = Color.FromArgb(255, *PANEL_KEY)
            form.browser.webview.DefaultBackgroundColor = Color.Transparent
        try:
            form.Invoke(Func[Type](key))
        except Exception as e:
            log(f"panel not made see-through: {e!r}")

    def place(self):
        """The whole height of the work area in its corner, the page's width wide; when the work area
        is shorter than the page, the whole of it scaled down to fit."""
        work = W.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA: the taskbar's screen
        gap = round(PANEL_GAP * self.dpr)
        need = self.css_h * self.dpr
        room = work.bottom - work.top - 2 * gap
        self.zoom = min(1.0, room / need) if need > 0 else 1.0
        w = round(PANEL_CSS_W * self.dpr * self.zoom)
        return work.right - w - gap, work.top + gap, w, room

    def show(self):
        if not self.hwnd:
            self.want_show = True
            return
        try:  # a page that never loaded (the app was down: the browser's error page) is loaded again
            got = self.win.evaluate_js("[!!document.getElementById('panel'), !!window.panelReady, devicePixelRatio]")
            here, ready, self.dpr = got[0], got[1], float(got[2] or 1)
            if not here:
                self.loaded = address.url()
                self.win.load_url(self.loaded + "/panel")
            elif self.loaded != address.url():  # the app answers on another port now
                # by the page itself: pywebview's load_url clears its "loaded" mark and it did not come
                # back, so every later call into the page hung 20 s (2026-12-07)
                self.loaded = address.url()
                self.win.evaluate_js(f"location.replace('{self.loaded}/panel')")
            elif ready:
                self.win.evaluate_js("panelShown()")
        except Exception as e:
            log(f"panel page: {e!r}")
        x, y, w, h = self.rect = self.place()
        user32.SetWindowPos(self.hwnd, 0, x, y, w, h, 0x0010 | 0x0004)  # NOZORDER: placed while hidden, then shown where it is
        self.win.show()
        ex = user32.GetWindowLongW(self.hwnd, -20)
        if ex & 0x40000 or not ex & 0x80:  # WinForms' Show put the taskbar button back: off again
            user32.ShowWindow(self.hwnd, 0)  # the style is read when the window is shown, so hidden first
            user32.SetWindowLongW(self.hwnd, -20, (ex | 0x80) & ~0x40000)  # WS_EX_TOOLWINDOW, not APPWINDOW
            user32.ShowWindow(self.hwnd, 5)  # SW_SHOW: WinForms reads this one and knows it is visible
        # On top from the moment it opens until the first click outside it (pass_clicks), then an
        # ordinary window. Never on top for good: it stood over whatever was being filmed (owner,
        # 2026-12-03). Never only brought forward once either: another window (the Field Agents panel)
        # came over it, and a click on the panel went to that window (owner, 2026-12-06).
        # WinForms' TopMost, set on the window's thread: pywebview's `win.on_top` sets it from this
        # thread while holding the GIL, the window's thread (which must answer the SetWindowPos it
        # sends) was waiting for the GIL, and the tray froze (2026-12-03). Invoke lets the GIL go.
        self.set_top(True)
        user32.SetForegroundWindow(self.hwnd)
        self.shown = self.front = True

    def set_top(self, on):
        from System import Func, Type
        from webview.platforms.winforms import BrowserView
        form = BrowserView.instances.get(self.win.uid)
        if not form:
            return
        self.on_top = on

        def put():
            form.TopMost = on

        form.Invoke(Func[Type](put))

    def hide(self):
        if self.win:
            self.win.hide()
        self.shown = False
        try:
            self.win.evaluate_js("panelHidden()")
        except Exception:
            pass

    def toggle(self):
        """A click on the icon closes the panel only when it is the window in front. Shown but behind
        other windows (it is never kept on top), the click brings it forward: closing it there changed
        nothing on screen, and a second click was needed to see it (owner, 2026-12-05)."""
        try:
            self.hide() if self.shown and self.front else self.show()
        except Exception as e:  # on its own thread an error would vanish, and the click with it
            log(f"panel toggle: {e!r}")

    def note_front(self):
        """Whether the panel is the window in front, the taskbar aside: a click on the icon puts the
        taskbar in front before the click arrives."""
        fg = user32.GetForegroundWindow()
        if fg == self.hwnd:
            self.front = True
        elif fg:
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(fg, name, 64)
            if name.value not in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow"):
                self.front = False

    def pass_clicks(self):
        """Clicks reach the panel only where the page draws something (the panel, a list opened above
        it): elsewhere in this tall see-through window the window lets them through to what is under
        it (WS_EX_TRANSPARENT, switched as the pointer moves). The colour key alone hides the empty
        part but WebView2's window still caught the clicks there."""
        through = None
        while True:
            time.sleep(0.04)
            if not (self.shown and self.hwnd and self.rect):
                continue
            self.note_front()
            pt = W.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            x, y, w, h = self.rect
            top = y + (self.solid if self.solid is not None else h - self.css_h * self.dpr * self.zoom)
            want = not (x <= pt.x < x + w and top <= pt.y < y + h)
            # a press outside the drawn part (either button down now) lets the panel go back among the
            # other windows: the person has turned to something else. Only the "down now" bit: the
            # "pressed since the last look" bit is shared with every other caller and dropped the panel
            # at once after the very click that opened it.
            if self.on_top and want and any(user32.GetAsyncKeyState(b) & 0x8000 for b in (0x01, 0x02)):
                try:
                    self.set_top(False)
                except Exception as e:
                    log(f"panel off top: {e!r}")
            if want != through:
                ex = user32.GetWindowLongW(self.hwnd, -20)
                user32.SetWindowLongW(self.hwnd, -20, ex | 0x20 if want else ex & ~0x20)
                through = want

    def set_solid(self, css_top, dpr):
        """The page's highest drawn point, in CSS px from the window's top."""
        self.solid = max(0.0, float(css_top)) * (float(dpr) or 1.0)

    def fit(self, css_h, dpr):
        """The page measured itself: the window takes its height, its bottom kept where it was."""
        self.css_h, self.dpr = max(120, float(css_h)), float(dpr) or 1.0
        rect = self.place()
        if self.shown and self.hwnd and rect != self.rect:
            self.rect = rect
            user32.SetWindowPos(self.hwnd, 0, *rect, 0x0010 | 0x0004)  # SWP_NOACTIVATE | SWP_NOZORDER: never made topmost
        return self.zoom


LOGO = ROOT / "static" / "logo-tile.png"  # the icon without its rays, so it fills the small square; not under static/brand, which the package leaves out


def draw(state, badge=False):
    """The product's own icon. While recording it carries a red dot in its bottom right corner, while
    paused two amber bars, so the state reads at the size of a tray icon. With `badge`, a blue dot in
    its top right corner: a new version is ready (a click on the icon shows it)."""
    from PIL import Image, ImageDraw
    n = 64
    im = Image.open(LOGO).convert("RGBA").resize((n, n), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    if state == "recording":  # a white ring keeps each sign apart from the orange
        d.ellipse((n - 30, n - 30, n, n), fill=(255, 255, 255, 255))
        d.ellipse((n - 26, n - 26, n - 4, n - 4), fill=(229, 57, 53, 255))
    elif state == "paused":
        d.ellipse((n - 30, n - 30, n, n), fill=(255, 255, 255, 255))
        d.rectangle((n - 22, n - 23, n - 17, n - 7), fill=(240, 150, 0, 255))
        d.rectangle((n - 13, n - 23, n - 8, n - 7), fill=(240, 150, 0, 255))
    if badge:
        d.ellipse((n - 30, 0, n, 30), fill=(255, 255, 255, 255))
        d.ellipse((n - 26, 4, n - 4, 26), fill=(27, 77, 245, 255))
    return im


WORDMARK = ROOT / "static" / "logo-wordmark.png"
BRAND = "Tutorialize FA"  # the menu's first line: drawn as the logo on a white bar, this text if that fails
BAR_W, BAR_H, MARK_H = 232, 50, 30  # at 96 dpi: the bar, and the logo's height inside it


class BrandBar:
    """The logo on a white bar, centred, as the menu's first item. A native menu draws text only, so the
    item is owner-drawn: Windows asks for its size (WM_MEASUREITEM) and for its picture (WM_DRAWITEM) and
    the window that owns the menu answers. The item is greyed, so it never lights up or answers a click."""

    WM_MEASUREITEM, WM_DRAWITEM = 0x002C, 0x002B

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.c, self.w = ctypes, wintypes
        self.bitmap = None
        self.size = (0, 0)

    def scale(self):
        try:
            return self.c.windll.user32.GetDpiForSystem() / 96
        except Exception:
            return 1.0

    def measure(self, wparam, lparam):
        c = self.c

        class MEASURE(c.Structure):
            _fields_ = [("CtlType", self.w.UINT), ("CtlID", self.w.UINT), ("itemID", self.w.UINT),
                        ("itemWidth", self.w.UINT), ("itemHeight", self.w.UINT), ("itemData", c.c_size_t)]
        m = c.cast(lparam, c.POINTER(MEASURE)).contents
        if m.CtlType != 1:  # ODT_MENU
            return 0
        k = self.scale()
        m.itemWidth, m.itemHeight = round(BAR_W * k), round(BAR_H * k)
        return 1

    def make_bitmap(self):
        from PIL import Image
        c, k = self.c, self.scale()
        mark = Image.open(WORDMARK).convert("RGBA")
        h = round(MARK_H * k)
        mark = mark.resize((round(mark.width * h / mark.height), h), Image.LANCZOS)
        bar = Image.new("RGBA", (round(BAR_W * k), round(BAR_H * k)), (255, 255, 255, 255))
        bar.alpha_composite(mark, ((bar.width - mark.width) // 2, (bar.height - mark.height) // 2))
        raw = bar.convert("RGBA").tobytes("raw", "BGRA")
        gdi = c.windll.gdi32
        gdi.CreateBitmap.restype = self.w.HBITMAP
        self.bitmap = gdi.CreateBitmap(bar.width, bar.height, 1, 32, raw)
        self.size = bar.size

    def draw(self, wparam, lparam):
        c, w = self.c, self.w

        class DRAW(c.Structure):
            _fields_ = [("CtlType", w.UINT), ("CtlID", w.UINT), ("itemID", w.UINT), ("itemAction", w.UINT),
                        ("itemState", w.UINT), ("hwndItem", w.HWND), ("hDC", w.HDC), ("rcItem", w.RECT),
                        ("itemData", c.c_size_t)]
        d = c.cast(lparam, c.POINTER(DRAW)).contents
        if d.CtlType != 1:
            return 0
        if self.bitmap is None:
            self.make_bitmap()
        user32, gdi = c.windll.user32, c.windll.gdi32
        for fn, args in ((gdi.CreateCompatibleDC, [w.HDC]), (gdi.SelectObject, [w.HDC, w.HGDIOBJ]),
                         (gdi.BitBlt, [w.HDC, c.c_int, c.c_int, c.c_int, c.c_int, w.HDC, c.c_int, c.c_int, w.DWORD]),
                         (gdi.DeleteDC, [w.HDC]), (user32.FillRect, [w.HDC, c.POINTER(w.RECT), w.HBRUSH])):
            fn.argtypes = args
        gdi.CreateCompatibleDC.restype = w.HDC
        gdi.SelectObject.restype = w.HGDIOBJ
        gdi.GetStockObject.restype = w.HGDIOBJ
        r = d.rcItem
        user32.FillRect(d.hDC, c.byref(r), gdi.GetStockObject(0))  # WHITE_BRUSH
        mem = gdi.CreateCompatibleDC(d.hDC)
        old = gdi.SelectObject(mem, self.bitmap)
        bw, bh = self.size
        x = r.left + max(0, (r.right - r.left - bw) // 2)
        y = r.top + max(0, (r.bottom - r.top - bh) // 2)
        gdi.BitBlt(d.hDC, x, y, bw, bh, mem, 0, 0, 0x00CC0020)  # SRCCOPY
        gdi.SelectObject(mem, old)
        gdi.DeleteDC(mem)
        return 1


TIPS = {"idle": "Voice to Text: not recording", "recording": "Voice to Text: recording your screen",
        "paused": "Voice to Text: paused"}
STATUS = {"idle": "Not recording", "recording": "Recording your screen", "paused": "Paused: nothing is recorded"}


def short(path):
    """A path short enough for a menu line: the project folder and what is under it."""
    p = Path(path)
    return "…\\" + str(p.relative_to(ROOT.parent)) if ROOT.parent in p.parents else str(p)


TIPS_MEETING = "Voice to Text: recording a meeting"
CTX = {}  # what the panel's page reaches through Api: the recorders, the panel, the icon's actions
DEVICES_LOCK = threading.Lock()


class Api:
    """What the panel's page may ask of the tray (window.pywebview.api). Nothing here holds a window:
    pywebview walks this object, and a window on it is walked too."""

    def state(self):
        rec, meeting = CTX["rec"], CTX["meeting"]
        left = None
        if rec.state == "paused" and rec.paused_at is not None:
            left = max(0, round(PAUSE_LIMIT - (time.monotonic() - rec.paused_at)))
        up = CTX.get("update") or {}
        return {"meeting": meeting.status(), "levels": meeting.levels(),
                "workday": {"state": rec.state, "left": left, "status": STATUS[rec.state]},
                "update": {"version": up["version"], "state": CTX.get("updating"),
                           "error": CTX.get("update_error")} if up else None}

    def update(self):
        """The panel's update notice was pressed: None when the update has started, else why not."""
        return CTX["begin_update"]()

    def levels(self):
        """The meters alone, asked for many times a second: the recording's while one runs, else the listener's."""
        st = read_status()
        if st.get("state") in ("recording", "paused", "stopping", "closing") and pid_alive(st.get("pid")):
            return st.get("levels") or {}
        return CTX["meeting"].levels()

    def devices(self):
        # one at a time, and one answer for calls that come together: PortAudio is not thread-safe, and
        # two lists made at once (the panel shown twice quickly) lost the WASAPI host and then crashed
        # the tray (2026-12-03)
        with DEVICES_LOCK:
            if time.monotonic() - CTX.get("devices_at", -9) < 1.0:
                return CTX["devices"]
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            import meeting
            CTX["devices"], CTX["devices_at"] = meeting.devices(), time.monotonic()
            return CTX["devices"]

    def highlight(self, target):
        """What was just picked to be filmed comes forward (behind the panel, which keeps the focus) and a
        frame is drawn round it for a moment, so the person sees what the film will hold."""
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        import meeting
        if target.get("kind") == "window":
            hwnd = int(target["hwnd"])
            if not user32.IsWindow(hwnd):
                return
            if user32.IsIconic(hwnd):
                wp = meeting.WINDOWPLACEMENT()
                wp.length = ctypes.sizeof(wp)
                user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
                user32.ShowWindow(hwnd, 3 if wp.flags & 2 else 4)  # back maximised (WPF_RESTORETOMAXIMIZED) or
                time.sleep(0.3)                                    # as it was, without the focus; the restore
            panel = CTX["panel"].hwnd                              # animation ends before its size is read
            user32.SetWindowPos(hwnd, panel, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # right behind the panel
            rect = meeting.window_rect(hwnd)
        else:
            s = next((s for s in meeting.screens() if s["idx"] == int(target.get("idx", 0))), None)
            if not s:
                return
            rect = s["rect"]
        subprocess.Popen([python(), "-I", str(ROOT / "highlight.py"), *map(str, rect)], cwd=ROOT)

    def prefs(self):
        return read_json(PANEL_PREFS)

    def save_prefs(self, prefs):
        try:
            PANEL_PREFS.write_text(json.dumps(prefs), encoding="utf-8")
        except OSError as e:
            log(f"prefs not saved: {e}")

    def listen(self, cfg):
        threading.Thread(target=CTX["meeting"].listen, args=(cfg,), daemon=True).start()

    def quiet(self):
        threading.Thread(target=CTX["meeting"].quiet, daemon=True).start()

    def meeting_start(self, cfg):
        threading.Thread(target=ensure_server, daemon=True).start()
        CTX["stop_pressed"] = False
        got = CTX["meeting"].start(cfg)
        CTX["repaint"]()
        return got

    def meeting_pause(self, on):
        CTX["meeting"].pause(bool(on))

    def meeting_stop(self):
        CTX["stop_pressed"] = True
        CTX["meeting"].stop()

    def workday(self, action):
        CTX["actions"][action]()

    def what(self):
        return WHAT

    def open_folder(self):
        os.startfile(str(latest_session() or SESSIONS))

    def open_last(self):
        CTX["actions"]["open_last"]()

    def open_recording(self, rid=None):
        if not ensure_server(wait=30):  # the app is started first, so the browser never meets a dead address
            return False
        webbrowser.open(f"{address.page()}/#recording-{int(rid)}" if rid else address.page())
        CTX["panel"].hide()
        return True

    def hide(self):
        CTX["panel"].hide()

    def fit(self, css_h, dpr):
        return CTX["panel"].fit(css_h, dpr)

    def solid(self, css_top, dpr):
        CTX["panel"].set_solid(css_top, dpr)

    def log(self, text):
        log(f"panel: {str(text)[:500]}")  # the page's own errors: WebView2 has no console here


def main():
    dpi_aware()
    mutex = kernel32.CreateMutexW(None, False, MUTEX)
    if ctypes.get_last_error() == 183:
        show = kernel32.OpenEventW(0x0002, False, SHOW_EVENT)  # one tray only: this start opens its panel
        if show:
            kernel32.SetEvent(W.HANDLE(show))
        return
    if "--autostart" in sys.argv:
        register_autostart()
    import pystray
    from pystray._util import win32 as pw
    try:
        import webview
    except ImportError:
        webview = None
        log("pywebview missing: the menu is the only way in")

    rec, meeting, panel = Recorder(), Meeting(), Panel()

    class Icon(pystray.Icon):
        """A left click opens the panel; a right click the workday recorder's menu. Without the
        panel either button opens the menu: pystray runs a default item on a left click, and a person
        clicking the sign expects to see what it can do, not to have it act. (`_on_notify` is
        pystray's own; check it again after an upgrade.)"""

        def _create_window(self, atom):
            hwnd = super()._create_window(atom)
            pystray.Icon._HWND_TO_ICON[hwnd] = self  # the window that owns the menu gets the drawing messages too
            return hwnd

        def _create_menu_item(self, descriptor, callbacks):
            if descriptor is not pystray.Menu.SEPARATOR and descriptor.text == BRAND:
                return pw.MENUITEMINFO(cbSize=ctypes.sizeof(pw.MENUITEMINFO),
                                       fMask=pw.MIIM_ID | pw.MIIM_STATE | pw.MIIM_FTYPE | pw.MIIM_DATA,
                                       wID=len(callbacks), fState=pw.MFS_DISABLED, fType=pw.MFT_OWNERDRAW)
            return super()._create_menu_item(descriptor, callbacks)

        def _on_notify(self, wparam, lparam):
            if lparam == pw.WM_LBUTTONUP and webview:
                threading.Thread(target=panel.toggle, daemon=True).start()
                return
            if lparam == NIN_BALLOONUSERCLICK and webview and update:  # "Update available" was clicked:
                threading.Thread(target=panel.show, daemon=True).start()  # the panel holds the notice
                return
            if lparam in (pw.WM_LBUTTONUP, pw.WM_RBUTTONUP):
                self.update_menu()  # the folder line and the greyed items as they are this moment
                lparam = pw.WM_RBUTTONUP
            return super()._on_notify(wparam, lparam)

    painted = [None]

    def repaint(icon=None):
        """One sign for both recorders: red while either records, amber while one is paused."""
        icon = icon or CTX.get("icon")
        m = meeting.status().get("state")
        if rec.state == "recording" or m in ("starting", "recording", "stopping", "closing"):
            state = "recording"
        elif rec.state == "paused" or m == "paused":
            state = "paused"
        else:
            state = "idle"
        tip = TIPS_MEETING if m in ("starting", "recording", "paused", "stopping", "closing") and rec.state == "idle" \
            else TIPS[rec.state if rec.state != "idle" else state]
        badge = bool(update)
        if badge:
            tip += f" · version {update['version']} is ready"
        # the dot blinks until the update is installed (owner, 2026-12-05); it stands still while a
        # recording runs (the update waits for it), while installing, and when Windows' animations are off
        lit = badge and (blink[0] or state == "recording" or bool(CTX.get("updating")) or not animations())
        if icon and painted[0] != (state, tip, lit):
            changed = not painted[0] or painted[0][:2] != (state, tip)
            painted[0] = (state, tip, lit)
            icon.icon, icon.title = draw(state, lit), tip
            if changed:  # a blink alone leaves the menu as it is
                icon.update_menu()

    blink = [True]

    def animations():
        on = W.BOOL(True)
        user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
        return bool(on.value)

    def blink_badge():
        while True:
            time.sleep(BLINK_EVERY)
            if update or not blink[0]:
                blink[0] = not blink[0] if update else True
                repaint()

    def show(icon, state):
        rec.state = state
        rec.paused_at = time.monotonic() if state == "paused" else None
        repaint(icon)

    def start(icon, item=None):
        if rec.state == "paused":
            return resume(icon)
        threading.Thread(target=ensure_server, daemon=True).start()
        rec.launch()
        show(icon, "recording")
        icon.notify(WHAT, "Recording started")

    def pause(icon, item=None):
        kernel32.SetEvent(rec.pause_event)
        show(icon, "paused")
        icon.notify("Nothing is seen or heard until you resume. After 5 minutes paused it stops and saves.",
                    "Recording paused")

    def resume(icon, item=None):
        kernel32.ResetEvent(rec.pause_event)
        show(icon, "recording")
        icon.notify("Recording your screen again.", "Recording resumed")

    def stop(icon, item=None):  # pystray passes at most (icon, item) to an action
        stop_saying(icon, None)

    def stop_saying(icon, why):
        kernel32.ResetEvent(rec.pause_event)
        show(icon, "idle")

        def finish():
            rec.end()
            if not ensure_server(wait=30):
                icon.notify(f"Saved in {short(SESSIONS)}. Open Voice to Text to see it.", "Recording stopped")
                return
            got = import_now()
            if not got:  # a long pause ends the session in the recorder; the app may have it already
                folder = latest_session()
                found = recording_of(folder) if folder else None
                got = [found] if found else []
            if got:
                last = got[-1]
                if why is None:  # a person pressed Stop: show them what they recorded
                    webbrowser.open(f"{address.page()}/#recording-{last['id']}")
                icon.notify(f"{why + ' ' if why else ''}Saved as \"{last['title']}\". Its sound is in "
                            f"{short(DATA / 'recordings' / 'audio')}.", "Recording stopped")
            else:
                icon.notify("Nothing was kept: under 20 seconds with almost nothing on screen and nothing said.",
                            "Recording stopped")
        threading.Thread(target=finish, daemon=True).start()

    def open_folder(icon, item):
        os.startfile(str(latest_session() or SESSIONS))

    def open_app(icon, item):
        def go():
            ensure_server(wait=30)
            folder = latest_session()
            found = recording_of(folder) if folder else None
            webbrowser.open(f"{address.page()}/#recording-{found['id']}" if found else address.page())
        threading.Thread(target=go, daemon=True).start()

    def quit_(icon, item):
        kernel32.ResetEvent(rec.pause_event)
        rec.end()
        meeting.quiet()
        if meeting.busy():  # a meeting being recorded is saved, not lost
            meeting.stop()
        icon.stop()
        if CTX.get("window"):
            CTX["window"].destroy()

    def folder_line(item):
        folder = latest_session()
        return f"Open the folder: {short(folder) if folder else short(SESSIONS)}"

    update = {}  # the release waiting to be installed, as updater.check() gave it

    def begin_update():
        """Starts the update; None once it has started, else the sentence that says why not."""
        if CTX.get("updating"):
            return None
        if rec.state != "idle" or meeting.busy():
            return "Stop the recording first, then update. Nothing recorded is lost."
        found = dict(update)
        if updater.previewing():  # this development folder already holds that version through git
            updater.seen(found["version"])
            update.clear()
            repaint(icon)
            icon.update_menu()
            icon.notify(f"Preview only: this development folder is already version {found['version']}, so "
                        "nothing was installed. A customer's copy closes now and opens again by itself.",
                        "Update preview")
            return None
        CTX["updating"], CTX["update_error"] = "working", None

        def go():
            try:
                updater.install(found)  # its installer closes this tray and starts the new one
                log(f"update to {found['version']} started")
            except Exception as e:
                log(f"update failed: {e!r}")
                CTX["updating"] = None
                CTX["update_error"] = (f"The update could not be installed: {str(e)[:150]}. "
                                       "This version keeps working.")
                if not panel.shown:  # an open panel already says it on the notice that was pressed
                    icon.notify(CTX["update_error"], "Update not installed")
        threading.Thread(target=go, daemon=True).start()
        return None

    def update_now(icon, item):
        why = begin_update()
        if why:
            icon.notify(why, "Update waits for the recording")
        elif CTX.get("updating"):  # not after a preview, which has said its own
            icon.notify(f"Installing version {update.get('version')}. Voice to Text closes and opens again "
                        "by itself in about a minute. Your recordings stay as they are.", "Updating Voice to Text")

    items = [
        # bold and first while a release waits; hidden otherwise
        pystray.MenuItem(lambda item: f"Update to version {update.get('version')} (restarts the app, about a minute)",
                         update_now, default=True, visible=lambda item: bool(update)),
        pystray.MenuItem(lambda item: STATUS[rec.state], None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda item: "Resume recording" if rec.state == "paused" else "Record workday",
                         start, enabled=lambda item: rec.state != "recording"),
        pystray.MenuItem("Pause recording", pause, enabled=lambda item: rec.state == "recording"),
        pystray.MenuItem("Stop recording", stop, enabled=lambda item: rec.state != "idle"),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(folder_line, open_folder),
        pystray.MenuItem("Open the last recording in Voice to Text", open_app),
        pystray.MenuItem("What is recorded", lambda icon, item: icon.notify(WHAT, "What is recorded")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_),
    ]
    if webview:
        items[1:1] = [pystray.MenuItem("Open the recorder panel", lambda icon, item: panel.show()),
                      pystray.Menu.SEPARATOR]  # after the Update item, which stays first
    items.insert(0, pystray.MenuItem(BRAND, None, enabled=False))  # the logo bar, above even the Update line
    icon = Icon("voice-to-text-recorder", draw("idle"), TIPS["idle"], pystray.Menu(*items))
    bar = BrandBar()
    icon._message_handlers[BrandBar.WM_MEASUREITEM] = bar.measure
    icon._message_handlers[BrandBar.WM_DRAWITEM] = bar.draw

    CTX.update(rec=rec, meeting=meeting, panel=panel, icon=icon, repaint=repaint, update=update,
               begin_update=begin_update, actions={
        "start": lambda: start(icon), "pause": lambda: pause(icon), "resume": lambda: resume(icon),
        "stop": lambda: stop(icon), "open_last": lambda: open_app(icon, None)})

    def watch():
        while True:
            time.sleep(WATCH_EVERY)
            if rec.state == "paused" and time.monotonic() - rec.paused_at > PAUSE_LIMIT:
                log("paused past the limit: stopped")
                stop_saying(icon, "Paused for more than 5 minutes, so it stopped.")
            elif rec.state != "idle" and not rec.alive():
                code = rec.proc.returncode if rec.proc else None
                log(f"recorder was not running (exit {code}); starting it again")
                rec.launch()

    def follow_meeting():
        """Keeps the sign on the meeting's state, and shows what a meeting saved once it has."""
        last = None
        while True:
            time.sleep(0.5)
            try:
                st = meeting.status()
                now = st.get("state")
                if now != last:
                    repaint(icon)
                if last in ("starting", "recording", "paused", "stopping", "closing") and now in ("done", "failed"):
                    if now == "done" and st.get("id"):
                        log(f"meeting saved as recording {st['id']}")
                        if CTX.get("stop_pressed"):  # a person pressed Stop: show them what they recorded
                            webbrowser.open(f"{address.page()}/#recording-{st['id']}")
                            panel.hide()
                        icon.notify(f"Saved as \"{st.get('title')}\" in Voice to Text.", "Meeting recorded")
                    elif now == "failed":
                        log(f"meeting failed: {st.get('why')}")
                        if not panel.shown:
                            icon.notify((st.get("why") or "It could not be recorded.")[:250], "Meeting not recorded")
                last = now
            except Exception as e:
                log(f"follow_meeting: {e!r}")

    def look_for_updates():
        """Says once per release that an update is ready, and keeps the menu's Update item on it."""
        done = updater.finished()
        if done:
            wanted, ok = done
            icon.notify(f"Voice to Text is now version {wanted}." if ok else
                        f"The update to version {wanted} did not finish; this is still version "
                        f"{updater.current()}. Details: downloads\\update.log", "Updated" if ok else "Update not installed")
        check = W.HANDLE(kernel32.CreateEventW(None, False, False, CHECK_EVENT))  # auto-reset
        # release.py's word starts a few quick looks, not one: the look it woke at once found nothing,
        # GitHub's list of releases had not yet caught up with the one just published (owner, 2026-12-06)
        soon = time.time() + UPDATE_SOON_FOR if kernel32.WaitForSingleObject(check, UPDATE_FIRST * 1000) == 0 else 0
        told = None
        while True:
            try:
                found = updater.check()
            except Exception as e:  # offline, a proxy, GitHub down: the next look tries again
                log(f"update check: {e!r}")
                found = None
            if not CTX.get("updating"):
                update.clear()
                update.update(found or {})
            repaint(icon)  # the dot on the icon, and its tooltip
            icon.update_menu()
            if found and found["version"] != told:
                told = found["version"]
                log(f"update {told} available")
                icon.notify(f"Version {told} is ready. Click here, or the Voice to Text icon, to update.",
                            "Update available")
            wait = UPDATE_SOON if not found and time.time() < soon else UPDATE_EVERY
            if kernel32.WaitForSingleObject(check, wait * 1000) == 0:  # or at once, when release.py publishes
                soon = time.time() + UPDATE_SOON_FOR

    def wait_show():
        ev = kernel32.CreateEventW(None, False, False, SHOW_EVENT)  # auto-reset: one show per set
        while True:
            if kernel32.WaitForSingleObject(W.HANDLE(ev), 0xFFFFFFFF) == 0:
                panel.show()

    def wait_quit():
        ev = kernel32.CreateEventW(None, True, False, QUIT_EVENT)
        # A quit set before this tray existed was meant for the one before it: the installer keeps
        # the event open and set while it starts this one, which would otherwise quit at once.
        kernel32.ResetEvent(W.HANDLE(ev))
        if kernel32.WaitForSingleObject(W.HANDLE(ev), 0xFFFFFFFF) == 0:
            log("asked to quit")
            quit_(icon, None)

    def setup(icon):
        icon.visible = True
        threading.Thread(target=ensure_server, daemon=True).start()
        threading.Thread(target=watch, daemon=True).start()
        threading.Thread(target=follow_meeting, daemon=True).start()
        threading.Thread(target=wait_quit, daemon=True).start()
        threading.Thread(target=look_for_updates, daemon=True).start()
        threading.Thread(target=blink_badge, daemon=True).start()
        if not webview:
            icon.notify("Click the icon and choose Record Workday to begin.", "Voice to Text recorder is ready")

    log("tray started")
    if not webview:
        icon.run(setup)
    else:
        icon.run_detached()
        setup(icon)
        threading.Thread(target=wait_show, daemon=True).start()
        ensure_server(wait=30)  # the panel is the app's page: the app has to be up to draw it
        panel.loaded = address.url()
        window = webview.create_window(PANEL_TITLE, url=panel.loaded + "/panel", js_api=Api(), width=PANEL_CSS_W,
                                       height=480, min_size=(0, 0), frameless=True, easy_drag=False,
                                       hidden=True, on_top=False, shadow=False, background_color="#FFFFFF")
        # no window shadow: it would be drawn round the whole see-through window; the page draws its own edge
        CTX["window"] = window
        webview.start(panel.ready, window, gui="edgechromium", private_mode=True)
        icon.stop()
    log("tray quit")
    kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()