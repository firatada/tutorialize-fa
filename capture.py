"""The workday recorder: one frame each time the screen reaches a new state, the sound of the
session, and the events that say what happened, written to data/sessions/<id>/ for the app to
import as a recording. The rules it follows are in the mindmap's screen-capture.md.

  python capture.py           the recorder (the tray starts it; a named event stops it)
  python capture.py --hooks   the input hooks alone, one JSON line per event on stdout

The hooks run in a process of their own. Windows removes a low-level hook, silently, when its
callback is late, and this process spends its time grabbing and comparing screens; a hook that
waited behind that for the interpreter would be gone without a word. The hooks process does nothing
but receive the events and hand them on.

A session folder holds:
  frames/f_NNNNN.jpg   N - 1 is the second of the session the frame was taken at (the lesson tools
                       read 1 fps frames by that convention, so a gap simply means nothing changed)
  events.jsonl         {"t": seconds, "k": kind, ...}; never what was typed, only that typing stopped
                       and whether a field was left with Enter or Tab
  audio.ogg            16 kHz stereo Opus: the microphone panned left, this computer's sound right,
                       panned the way the browser recorder pans them, so the app labels the sides
  session.json         when it ran, which sources were live, what it contained
"""
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from ctypes import wintypes as W
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # the tray runs this with -I, which leaves the script's folder off the path
import address
DATA = ROOT / "data"
SESSIONS = address.folder("workday sessions", "sessions")
PROFILES = DATA / "capture-profiles.json"
SETTINGS = DATA / "capture.json"        # optional: {"exclude_exe": [...], "exclude_title": [...]}
LOG = DATA / "capture.log"

MUTEX = "Local\\VoiceToText.Capture"
STOP_EVENT = "Local\\VoiceToText.Capture.Stop"
PAUSE_EVENT = "Local\\VoiceToText.Capture.Pause"   # set while paused: no frame, no event, silence for sound

TICK = 0.1                 # the main loop's step
SETTLE_MIN = 0.15          # an interface needs this long to answer a click before it is worth a look
SETTLE_MAX = 1.5           # a screen still moving after this long is taken as it is
TYPING_PAUSE = 0.6         # no key for this long: the field is as full as it is going to get
POLL_EVENTS = 1.5          # how often an application whose events arrive is looked at between events
POLL_PIXELS = 0.5          # the same for one that draws its own controls, an elevated one, or one being measured
SPEECH_POLL = 1.0          # while someone talks the screen is looked at at least this often
SPEECH_FLOOR = 3.0         # and a frame is kept at least this often, if anything at all moved
SPEECH_HOLD = 2.0          # speech is taken to go on this long after the last word heard
BUSY_POLLS = 5             # a screen that changed on this many looks in a row with no input is playing something
BUSY_EVERY = 10.0          # and is then kept only this often
SCALE = 8                  # frames are compared at 1/8 of their size
BLOCK = 4                  # in blocks of 4 x 4 small pixels (32 x 32 on screen)
BLOCK_DIFF = 6             # mean grey difference that makes a block changed
MIN_BLOCKS = 4             # fewer changed blocks is a caret, a badge, a hover: dropped
MIN_BLOCKS_SPEECH = 2      # while someone explains, a smaller change is still a step
CURSOR_ZONE = 40           # screen pixels round the pointer whose changes are its own (hover), unless it clicked
IDLE_END = 300             # no input and no speech for this long ends the session
MIN_KEEP = 20              # a session shorter than this, silent and nearly empty, is not kept
MOVE_EVERY = 0.5           # the pointer's position is noted at most this often
MOVE_MIN = 8               # and only when it moved this far
JPEG_QUALITY = 85          # the frame is the picture a lesson ships: there is no recording to cut it from
PROBE_SECONDS = 600        # an application is measured over its first ten minutes in front
PROBE_CLICKS = 20          # and at least this many clicks, or the count says nothing
PROBE_RATIO = 0.5          # fewer object events than this per click: it draws its own controls
MEETING_SECONDS = 120      # this long with a call in front, and
MEETING_SPEECH = 60        # this much speech, makes the session a meeting
PREROLL = 4.0              # seconds of sound kept before the word that started a session

RATE = 16000
LAG = 0.25                 # the sound is mixed this far behind the clock, so every device has delivered
SOURCE_PAN = 0.55          # the meeting recorder's panning (meeting.py, app.py): part of the file format

EXCLUDE_EXE = {"keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe", "lastpass.exe",
               "dashlane.exe", "enpass.exe", "nordpass.exe", "credentialuibroker.exe", "consent.exe"}
EXCLUDE_TITLE = ("inprivate", "incognito", "private browsing", "gizli pencere")
MEETING_EXE = {"teams.exe", "ms-teams.exe", "zoom.exe", "webex.exe", "ciscocollabhost.exe",
               "slack.exe", "skype.exe"}
MEETING_TITLE = ("meet -", "meet.google.com", "zoom meeting", "| microsoft teams", "toplant")
LOCK_EXE = {"lockapp.exe", "logonui.exe"}

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
LRESULT = ctypes.c_ssize_t


# ---------------------------------------------------------------------------------------------
# the hooks process
# ---------------------------------------------------------------------------------------------

class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", W.POINT), ("mouseData", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", W.DWORD), ("scanCode", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, W.HINSTANCE, W.DWORD]
user32.SetWindowsHookExW.restype = W.HHOOK
user32.CallNextHookEx.argtypes = [W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.SetWinEventHook.argtypes = [W.DWORD, W.DWORD, W.HMODULE, WINEVENTPROC, W.DWORD, W.DWORD, W.DWORD]
user32.SetWinEventHook.restype = W.HANDLE
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.GetForegroundWindow.restype = W.HWND
kernel32.GetModuleHandleW.restype = W.HMODULE

WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_MOUSEWHEEL = 0x0201, 0x0204, 0x0207, 0x020A
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
VK_RETURN, VK_TAB = 0x0D, 0x09
EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MENUSTART, EVENT_SYSTEM_MENUPOPUPSTART = 0x0003, 0x0004, 0x0006
EVENT_SYSTEM_DIALOGSTART, EVENT_SYSTEM_SCROLLINGEND = 0x0010, 0x0013
EVENT_OBJECT_FOCUS, EVENT_OBJECT_NAMECHANGE, EVENT_OBJECT_VALUECHANGE = 0x8005, 0x800C, 0x800E
WINEVENT_OUTOFCONTEXT, WINEVENT_SKIPOWNPROCESS = 0x0000, 0x0002


def window_pid(hwnd):
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def hooks_main():
    """Receive every click, key and window event and hand it on as fast as it came. The callbacks
    only queue; a thread of its own writes, so a full pipe can never hold a hook up."""
    out = queue.SimpleQueue()

    def writer():
        try:
            while True:
                sys.stdout.write(json.dumps(out.get()) + "\n")
                sys.stdout.flush()
        except Exception:
            os._exit(0)  # the recorder is gone

    def watch_parent():
        sys.stdin.read()  # end of input: the recorder that started this has exited
        os._exit(0)

    threading.Thread(target=writer, daemon=True).start()
    threading.Thread(target=watch_parent, daemon=True).start()
    clock = time.monotonic

    def mouse(n, w, l):
        if n == 0:
            if w in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN):
                m = ctypes.cast(l, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                out.put({"t": clock(), "k": "click", "x": m.pt.x, "y": m.pt.y,
                         "b": {WM_LBUTTONDOWN: "L", WM_RBUTTONDOWN: "R"}.get(w, "M")})
            elif w == WM_MOUSEWHEEL:
                out.put({"t": clock(), "k": "wheel"})
        return user32.CallNextHookEx(None, n, w, l)

    def keyboard(n, w, l):
        if n == 0 and w in (WM_KEYDOWN, WM_SYSKEYDOWN):
            vk = ctypes.cast(l, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents.vkCode
            # Never which key: only that one was pressed, and whether it was one that ends a field.
            out.put({"t": clock(), "k": "key", "end": "enter" if vk == VK_RETURN else "tab" if vk == VK_TAB else None})
        return user32.CallNextHookEx(None, n, w, l)

    def winevent(hook, event, hwnd, obj, child, thread, ms):
        if not hwnd:
            return
        t = clock()
        if event == EVENT_SYSTEM_FOREGROUND:
            out.put({"t": t, "k": "fg"})
        elif event == EVENT_OBJECT_NAMECHANGE:
            if obj == 0 and hwnd == user32.GetForegroundWindow():  # the window's own title
                out.put({"t": t, "k": "title"})
        elif event in (EVENT_OBJECT_FOCUS, EVENT_OBJECT_VALUECHANGE):
            out.put({"t": t, "k": "obj", "pid": window_pid(hwnd), "what": "focus" if event == EVENT_OBJECT_FOCUS else "value"})
        elif event in (EVENT_SYSTEM_MENUSTART, EVENT_SYSTEM_MENUPOPUPSTART, EVENT_SYSTEM_DIALOGSTART):
            out.put({"t": t, "k": "popup"})
        elif event == EVENT_SYSTEM_SCROLLINGEND:
            out.put({"t": t, "k": "scrollend"})

    procs = [HOOKPROC(mouse), HOOKPROC(keyboard), WINEVENTPROC(winevent)]  # held, or they are collected
    mod = kernel32.GetModuleHandleW(None)
    hooks = [user32.SetWindowsHookExW(14, procs[0], mod, 0), user32.SetWindowsHookExW(13, procs[1], mod, 0)]
    for ev in (EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MENUSTART, EVENT_SYSTEM_MENUPOPUPSTART,
               EVENT_SYSTEM_DIALOGSTART, EVENT_SYSTEM_SCROLLINGEND, EVENT_OBJECT_FOCUS,
               EVENT_OBJECT_NAMECHANGE, EVENT_OBJECT_VALUECHANGE):
        hooks.append(user32.SetWinEventHook(ev, ev, None, procs[2], 0, 0,
                                            WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS))
    out.put({"t": clock(), "k": "hooks", "ok": [bool(h) for h in hooks]})
    msg = W.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


# ---------------------------------------------------------------------------------------------
# the foreground window
# ---------------------------------------------------------------------------------------------

class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]


user32.MonitorFromWindow.argtypes = [W.HWND, W.DWORD]
user32.MonitorFromWindow.restype = W.HMONITOR
user32.GetMonitorInfoW.argtypes = [W.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
kernel32.OpenProcess.restype = W.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
advapi32.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, ctypes.POINTER(W.HANDLE)]
advapi32.GetTokenInformation.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD)]


def process_info(pid):
    """The program's full path, and whether it runs elevated. An elevated window's input is out of
    this process's reach, so it is looked at on a timer instead."""
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return "", True  # out of reach is treated as elevated: the timer is the safe side
    try:
        buf, size = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
        exe = buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ""
        tok, elevated = W.HANDLE(), False
        if advapi32.OpenProcessToken(h, 0x0008, ctypes.byref(tok)):  # TOKEN_QUERY
            val, n = W.DWORD(), W.DWORD()
            if advapi32.GetTokenInformation(tok, 20, ctypes.byref(val), 4, ctypes.byref(n)):  # TokenElevation
                elevated = bool(val.value)
            kernel32.CloseHandle(tok)
        return exe, elevated
    finally:
        kernel32.CloseHandle(h)


def foreground():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = window_pid(hwnd)
    exe, elevated = process_info(pid)
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
    r = mi.rcWork  # the work area: the taskbar, its clock and its badges are not the work
    own = pid == os.getpid()
    return {"hwnd": hwnd, "pid": pid, "exe": exe, "name": Path(exe).name.lower() if exe else "",
            "title": buf.value, "elevated": elevated and not own,
            "area": (r.left, r.top, r.right, r.bottom)}


def words(title):
    import re
    return re.sub(r"[\W_]+", " ", title.casefold()).strip()


def excluded(fg, settings):
    names = EXCLUDE_EXE | {n.lower() for n in settings.get("exclude_exe", [])}
    titles = EXCLUDE_TITLE + tuple(t.lower() for t in settings.get("exclude_title", []))
    title = fg["title"].lower()
    return fg["name"] in names or any(t in title for t in titles)


def is_meeting(fg):
    title = fg["title"].lower()
    return fg["name"] in MEETING_EXE or any(t in title for t in MEETING_TITLE)


# ---------------------------------------------------------------------------------------------
# what the screen looks like, and whether it changed
# ---------------------------------------------------------------------------------------------

def grab(area):
    from PIL import ImageGrab  # GDI: the pointer is never drawn into the picture
    return ImageGrab.grab(bbox=area, all_screens=True)


def small(img):
    import numpy as np
    return np.asarray(img.reduce(SCALE).convert("L"), dtype=np.int16)


def changed_blocks(a, b, cursor=None):
    """How many 32 x 32 blocks of the screen differ, leaving out the pointer's own neighbourhood."""
    import numpy as np
    if a is None or b is None or a.shape != b.shape:
        return 10 ** 6
    h, w = (a.shape[0] // BLOCK) * BLOCK, (a.shape[1] // BLOCK) * BLOCK
    d = np.abs(a[:h, :w] - b[:h, :w]).reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK).mean(axis=(1, 3))
    hot = d > BLOCK_DIFF
    if cursor is not None:
        cx, cy = cursor[0] / (SCALE * BLOCK), cursor[1] / (SCALE * BLOCK)
        r = CURSOR_ZONE / (SCALE * BLOCK) + 0.5
        ys, xs = np.ogrid[:hot.shape[0], :hot.shape[1]]
        hot &= ((xs + 0.5 - cx) ** 2 + (ys + 0.5 - cy) ** 2) > r * r
    return int(hot.sum())


def cursor_pos():
    p = W.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


# ---------------------------------------------------------------------------------------------
# sound: the microphone and this computer's own output, on one clock
# ---------------------------------------------------------------------------------------------

class Source:
    """One device, collected as it arrives and resampled to 16 kHz mono."""

    def __init__(self, pa, info, loopback):
        import av
        import pyaudiowpatch as pyaudio
        self.rate, self.ch = int(info["defaultSampleRate"]), max(1, int(info["maxInputChannels"]))
        self.raw, self.lock, self.ready = [], threading.Lock(), []
        self.resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
        self.stream = pa.open(format=pyaudio.paFloat32, channels=self.ch, rate=self.rate, input=True,
                              input_device_index=info["index"], frames_per_buffer=self.rate // 50,
                              stream_callback=self.callback)
        self.name, self.loopback = info["name"], loopback

    def callback(self, data, frames, timing, status):
        import pyaudiowpatch as pyaudio
        with self.lock:
            self.raw.append(data)
        return None, pyaudio.paContinue

    def drain(self):
        """Everything delivered since the last call, at 16 kHz mono."""
        import av
        import numpy as np
        with self.lock:
            raw, self.raw = self.raw, []
        if raw:
            x = np.frombuffer(b"".join(raw), dtype=np.float32).reshape(-1, self.ch).mean(axis=1)
            frame = av.AudioFrame.from_ndarray(x.reshape(1, -1).astype(np.float32), format="flt", layout="mono")
            frame.sample_rate = self.rate
            for f in self.resampler.resample(frame):
                self.ready.append(f.to_ndarray().reshape(-1))
        return self.ready

    def take(self, n):
        """Exactly n samples. A source that delivered less is padded with silence: this computer's
        output delivers nothing at all while nothing plays, and the clock must not stop for it. One
        that is far ahead loses its oldest sound, which is what keeps two device clocks together."""
        import numpy as np
        ready = self.drain()  # first: asking `self.ready` before draining left every session silent
        buf = np.concatenate(ready) if ready else np.zeros(0, np.float32)
        if buf.size > n + RATE // 2:
            buf = buf[buf.size - n - RATE // 10:]
        got, rest = buf[:n], buf[n:]
        self.ready = [rest] if rest.size else []
        return np.pad(got, (0, n - got.size)) if got.size < n else got

    def close(self):
        try:
            self.stream.stop_stream()
            self.stream.close()
        except Exception:
            pass


class Sound:
    """The two sources mixed to stereo on the monotonic clock, a few seconds always kept for the
    word that starts a session, and a voice-activity verdict for the frame rules."""

    def __init__(self, log):
        import math
        import pyaudiowpatch as pyaudio
        self.log, self.sources, self.pa = log, {}, pyaudio.PyAudio()
        try:
            wasapi = self.pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            mic = self.pa.get_device_info_by_index(wasapi["defaultInputDevice"])
            self.sources["mic"] = Source(self.pa, mic, False)
        except Exception as e:
            log(f"no microphone: {e}")
        try:
            self.sources["sys"] = Source(self.pa, self.pa.get_default_wasapi_loopback(), True)
        except Exception as e:
            log(f"no computer sound: {e}")
        # Equal-power panning, as the browser's StereoPannerNode does it: each source keeps 0.938 on
        # its own side and 0.346 on the other, which is what app.py undoes before labelling a side.
        x = (1 - SOURCE_PAN) / 2 * math.pi / 2
        self.near, self.far = math.cos(x), math.sin(x)
        self.t0 = time.monotonic()
        self.made = 0                 # samples produced since t0; sample s is the sound of t0 + s/RATE
        self.ring = []                # (first sample, stereo chunk) for the last PREROLL seconds
        self.sink = None              # the session's writer, while there is one
        self.muted = False            # paused: silence is written in place of what the devices hear
        self.vad, self.vad_buf, self.speech_at = None, [], 0.0
        self.lock = threading.Lock()
        try:
            from faster_whisper.vad import get_vad_model
            self.vad = get_vad_model()
        except Exception as e:
            log(f"no voice detection: {e}")
        for s in self.sources.values():
            s.stream.start_stream()
        self.running = True
        threading.Thread(target=self.mixer, daemon=True).start()

    def time_of(self, sample):
        return self.t0 + sample / RATE

    def mixer(self):
        import numpy as np
        while self.running:
            time.sleep(0.1)
            want = int((time.monotonic() - self.t0 - LAG) * RATE) - self.made
            if want <= 0:
                continue
            zero = np.zeros(want, np.float32)
            mic = self.sources["mic"].take(want) if "mic" in self.sources else zero
            sysd = self.sources["sys"].take(want) if "sys" in self.sources else zero
            if self.muted:
                # Paused: the devices are still read, so their clocks stay together, but nothing heard
                # is kept, not even in the few seconds a new session would begin with.
                mic, sysd = zero, zero
            st = np.stack([self.near * mic + self.far * sysd, self.far * mic + self.near * sysd], axis=1)
            st = np.clip(st, -1, 1).astype(np.float32)
            with self.lock:
                self.ring.append((self.made, st))
                while self.ring and self.ring[0][0] + len(self.ring[0][1]) < self.made - PREROLL * RATE:
                    self.ring.pop(0)
                if self.sink:
                    self.sink.write(st)
            self.made += want
            self.listen(np.clip(mic + sysd, -1, 1))

    def listen(self, mono):
        """Silero over about a second at a time: speech is anything it is more than half sure of."""
        import numpy as np
        if self.vad is None:
            return
        self.vad_buf.append(mono)
        buf = np.concatenate(self.vad_buf)
        n = (buf.size // 16384) * 16384
        if not n:
            self.vad_buf = [buf]
            return
        try:
            probs = self.vad(buf[:n].astype(np.float32))
            if float(np.max(probs)) > 0.5:
                self.speech_at = self.time_of(self.made)
        except Exception as e:
            self.log(f"voice detection failed: {e}")
            self.vad = None
        self.vad_buf = [buf[n:]]

    def speaking(self, now):
        return now - self.speech_at < SPEECH_HOLD + 1.2  # the verdict arrives about a second late

    def start(self, writer):
        """Begin a session's sound with what was heard just before it. Returns the monotonic time
        of the first sample written: the session's clock starts there."""
        with self.lock:
            first = self.ring[0][0] if self.ring else self.made
            for _, chunk in self.ring:
                writer.write(chunk)
            self.sink = writer
        return self.time_of(first)

    def stop(self):
        with self.lock:
            w, self.sink = self.sink, None
        return w

    def close(self):
        self.running = False
        for s in self.sources.values():
            s.close()
        try:
            self.pa.terminate()
        except Exception:
            pass


class Ogg:
    """16 kHz stereo Opus. Ogg is written page by page, so a session cut off by a crash or a power
    cut is still readable up to its last second."""

    def __init__(self, path):
        import av
        self.c = av.open(str(path), "w", format="ogg")
        self.s = self.c.add_stream("libopus", rate=RATE, layout="stereo")
        self.s.bit_rate = 32000
        self.n = 0

    def write(self, stereo):
        import av
        f = av.AudioFrame.from_ndarray(stereo.reshape(1, -1), format="flt", layout="stereo")
        f.sample_rate, f.pts = RATE, self.n
        self.n += len(stereo)
        for p in self.s.encode(f):
            self.c.mux(p)

    def close(self):
        for p in self.s.encode(None):
            self.c.mux(p)
        self.c.close()


# ---------------------------------------------------------------------------------------------
# applications: whether their events can be trusted, measured rather than asked
# ---------------------------------------------------------------------------------------------

class Profiles:
    def __init__(self):
        try:
            self.d = json.loads(PROFILES.read_text(encoding="utf-8"))
        except Exception:
            self.d = {}
        self.dirty = False

    @staticmethod
    def version(exe):
        try:
            st = os.stat(exe)
            return f"{st.st_size}:{int(st.st_mtime)}"
        except OSError:
            return ""

    def get(self, exe):
        p = self.d.get(exe)
        v = self.version(exe)
        if not p or p.get("version") != v:  # new, or updated since it was measured: measure again
            p = self.d[exe] = {"version": v, "mode": "measuring", "seconds": 0.0, "clicks": 0, "events": 0}
            self.dirty = True
        return p

    def count(self, exe, seconds=0.0, clicks=0, events=0):
        p = self.get(exe)
        if p["mode"] != "measuring":
            return None
        p["seconds"] += seconds
        p["clicks"] += clicks
        p["events"] += events
        self.dirty = True
        if p["seconds"] >= PROBE_SECONDS and p["clicks"] >= PROBE_CLICKS:
            p["mode"] = "pixels" if p["events"] / p["clicks"] < PROBE_RATIO else "events"
            p["measured_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            return p["mode"]
        return None

    def poll(self, exe):
        """How often the screen is looked at between events while this application is in front."""
        return POLL_EVENTS if self.get(exe)["mode"] == "events" else POLL_PIXELS

    def save(self):
        if self.dirty:
            tmp = PROFILES.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.d, indent=1), encoding="utf-8")
            tmp.replace(PROFILES)
            self.dirty = False


# ---------------------------------------------------------------------------------------------
# a session
# ---------------------------------------------------------------------------------------------

class Session:
    def __init__(self, sound, started_by):
        stamp = datetime.now().astimezone()
        self.id = stamp.strftime("%Y-%m-%d_%H-%M-%S")
        self.dir = SESSIONS / self.id
        (self.dir / "frames").mkdir(parents=True, exist_ok=True)
        self.events = open(self.dir / "events.jsonl", "a", encoding="utf-8", buffering=1)  # a line survives a crash
        self.sound = sound
        self.audio = None
        if sound and sound.sources:
            self.audio = Ogg(self.dir / "audio.ogg")
            self.t0 = sound.start(self.audio)
        else:
            self.t0 = time.monotonic()
        self.started = datetime.fromtimestamp(time.time() - (time.monotonic() - self.t0)).astimezone()
        self.frames, self.last_frame_t, self.speech, self.meeting_s = 0, -10.0, 0.0, 0.0
        self.apps, self.excluded_s, self.elevated_s = {}, 0.0, 0.0
        self.info = {"id": self.id, "started": self.started.isoformat(timespec="seconds"),
                     "started_by": started_by, "version": 1,
                     "sources": {k: s.name for k, s in (sound.sources.items() if sound else [])}}
        self.write_info()

    def t(self, mono):
        return mono - self.t0

    def note(self, mono, kind, **fields):
        self.events.write(json.dumps({"t": round(self.t(mono), 2), "k": kind, **fields}, ensure_ascii=False) + "\n")

    def keep(self, img, mono):
        sec = max(0, int(self.t(mono)))
        path = self.dir / "frames" / f"f_{sec + 1:05d}.jpg"
        # 4:2:0: text on a screen is carried by brightness, not colour, and it cost a third less
        # (283 KB a frame against 429 KB on Wikipedia pages, measured 2026-11-30)
        img.save(path, quality=JPEG_QUALITY, subsampling=2)
        if sec != int(self.last_frame_t):
            self.frames += 1
        self.last_frame_t = float(sec)
        return path.name

    def write_info(self, **more):
        self.info.update(more)
        tmp = self.dir / "session.tmp"
        tmp.write_text(json.dumps(self.info, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.dir / "session.json")

    def close(self, mono, why):
        if self.sound:
            self.sound.stop()
        if self.audio:
            try:
                self.audio.close()
            except Exception:
                pass
        self.note(mono, "end", why=why)
        self.events.close()
        duration = round(self.t(mono), 1)
        meeting = self.meeting_s >= MEETING_SECONDS and self.speech >= MEETING_SPEECH
        self.write_info(ended=datetime.now().astimezone().isoformat(timespec="seconds"), duration=duration,
                        frames=self.frames, speech_seconds=round(self.speech), meeting=meeting,
                        apps={k: round(v) for k, v in sorted(self.apps.items(), key=lambda kv: -kv[1])},
                        excluded_seconds=round(self.excluded_s), elevated_seconds=round(self.elevated_s),
                        ended_by=why, finished=True)
        if duration < MIN_KEEP and self.speech < 1 and self.frames < 3:
            import shutil
            shutil.rmtree(self.dir, ignore_errors=True)
            return False
        return True


# ---------------------------------------------------------------------------------------------
# the recorder
# ---------------------------------------------------------------------------------------------

def recorder_main():
    DATA.mkdir(exist_ok=True)
    SESSIONS.mkdir(exist_ok=True)
    log_file = open(LOG, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log_file  # under pythonw there is no console to print to

    def log(msg):
        print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)

    kernel32.CreateMutexW.restype = W.HANDLE
    mutex = kernel32.CreateMutexW(None, False, MUTEX)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS: one recorder only
        log("another recorder is running; this one exits")
        return
    kernel32.CreateEventW.restype = W.HANDLE
    stop = kernel32.CreateEventW(None, True, False, STOP_EVENT)
    kernel32.ResetEvent(stop)
    pause = kernel32.CreateEventW(None, True, False, PAUSE_EVENT)  # the tray sets and resets it
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per monitor v2: real pixels
    except Exception:
        pass
    try:
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        settings = {}

    events = queue.SimpleQueue()

    def start_hooks():
        py = Path(sys.executable)
        if py.name.lower() == "pythonw.exe":
            py = py.with_name("python.exe")  # a console program with no window: its pipes just work
        p = subprocess.Popen([str(py), "-I", str(Path(__file__).resolve()), "--hooks"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log_file,
                             text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)

        def read():
            for line in p.stdout:
                try:
                    events.put(json.loads(line))
                except ValueError:
                    pass
            events.put({"t": time.monotonic(), "k": "hooks-gone"})
        threading.Thread(target=read, daemon=True).start()
        return p

    hooks = start_hooks()
    try:
        sound = Sound(log)
    except Exception as e:
        log(f"no sound at all: {e}")
        sound = None
    profiles = Profiles()
    log(f"recorder started (pid {os.getpid()}, hooks pid {hooks.pid}, "
        f"sound: {', '.join(sound.sources) if sound else 'none'})")

    session = None
    fg, fg_key, fg_checked = None, None, 0.0
    last_input = 0.0
    last_small, last_saved_small = None, None
    pending_since, pending_why, pending_prev = None, None, None
    typing_at = None
    last_look, busy, last_move_note, last_move = 0.0, 0, 0.0, None
    was_speaking, tick_at = False, time.monotonic()
    was_paused, paused_at = False, None
    saved_profiles_at = time.monotonic()

    def end_session(now, why):
        nonlocal session, last_saved_small
        if session:
            kept = session.close(now, why)
            log(f"session {session.id} ended ({why}), {session.frames} frames, "
                f"{session.speech:.0f}s speech{'' if kept else ', too small to keep'}")
            session, last_saved_small = None, None

    def begin_session(now, why):
        nonlocal session
        session = Session(sound, why)
        log(f"session {session.id} started by {why}")
        if fg:
            session.note(now, "fg", exe=fg["name"], title="" if excluded(fg, settings) else fg["title"],
                         area=fg["area"], elevated=fg["elevated"])
        request(now, "start")

    def request(now, why):
        nonlocal pending_since, pending_why
        if pending_since is None:
            pending_since, pending_why = now, why

    try:
        while kernel32.WaitForSingleObject(stop, 0) != 0:  # WAIT_OBJECT_0: the tray asked to stop
            time.sleep(TICK)
            now = time.monotonic()
            dt, tick_at = now - tick_at, now

            # Paused: nothing is seen or heard. A short pause stays inside the session (its sound is
            # silence there); one longer than the idle limit ends it, as idleness would.
            paused = kernel32.WaitForSingleObject(pause, 0) == 0
            if paused != was_paused:
                was_paused, paused_at = paused, (now if paused else None)
                if sound:
                    sound.muted = paused
                if session:
                    session.note(now, "paused" if paused else "resumed")
                if not paused:
                    last_input, last_small, fg_checked = now, None, 0.0
                    if session:
                        request(now, "resumed")
                log("paused" if paused else "resumed")
            if paused:
                while True:  # input made while paused is not this recorder's to know about
                    try:
                        e = events.get_nowait()
                    except queue.Empty:
                        break
                    if e["k"] == "hooks-gone":
                        hooks = start_hooks()
                if session and now - paused_at > IDLE_END:
                    end_session(now, "paused")
                continue

            # what is in front: looked up again when the window changes, its title once a second
            hwnd = user32.GetForegroundWindow()
            if hwnd != fg_key or now - fg_checked > 1.0:
                new = foreground()
                # A title whose words did not change is not a new state: a terminal animates a
                # spinner in its title every second, and each turn of it was a frame.
                if new and (fg is None or new["hwnd"] != fg["hwnd"] or words(new["title"]) != words(fg["title"])):
                    changed_window = fg is None or new["hwnd"] != fg["hwnd"]
                    fg = new
                    if session and not excluded(fg, settings):
                        session.note(now, "fg" if changed_window else "title", exe=fg["name"],
                                     title=fg["title"], area=fg["area"], elevated=fg["elevated"])
                        request(now, "window" if changed_window else "title")
                    elif session:
                        session.note(now, "excluded", exe=fg["name"])
                    if changed_window:
                        last_small = None
                elif new:
                    fg = new
                fg_key, fg_checked = hwnd, now
            if fg and fg["name"] in LOCK_EXE:
                end_session(now, "locked")

            # the events the hooks process handed on
            clicks, obj_events = 0, 0
            while True:
                try:
                    e = events.get_nowait()
                except queue.Empty:
                    break
                k = e["k"]
                if k == "hooks-gone":
                    log("hooks process ended; starting it again")
                    hooks = start_hooks()
                    continue
                if k == "hooks":
                    log(f"hooks installed: {e['ok']}")
                    continue
                if k == "obj":
                    if fg and e["pid"] == fg["pid"]:
                        obj_events += 1
                        if e["what"] == "value":
                            request(now, "value")
                    continue
                if k in ("click", "key", "wheel"):
                    last_input = now
                    if session is None and not (fg and fg["name"] in LOCK_EXE):
                        begin_session(now, k)
                if session is None:
                    continue
                if k == "click":
                    clicks += 1
                    session.note(e["t"], "click", x=e["x"], y=e["y"], b=e["b"])
                    request(now, "click")
                elif k == "key":
                    typing_at = now
                    if e["end"]:
                        session.note(e["t"], "key", end=e["end"])
                        request(now, e["end"])
                elif k == "wheel":
                    request(now, "scroll")  # taken once the page stops moving, not on every notch
                    pending_since = now    # each notch moves the wait on, so a long scroll is one frame
                elif k in ("popup", "scrollend"):
                    session.note(e["t"], k)
                    request(now, k)
                elif k == "title":
                    fg_checked = 0.0  # look at the title on the next step; its words decide
            if typing_at and now - typing_at > TYPING_PAUSE:
                typing_at = None
                if session:
                    session.note(now, "typed")
                    request(now, "typed")

            speaking = bool(sound and sound.speaking(now))
            if speaking:
                last_input = max(last_input, now - SPEECH_HOLD)
                if session is None:
                    begin_session(now, "speech")
            if session is None:
                continue
            if speaking != was_speaking:
                session.note(now, "speech" if speaking else "quiet")
                was_speaking = speaking
            if speaking:
                session.speech += dt
            if now - last_input > IDLE_END:
                end_session(now, "idle")
                continue

            # what this window is, and how it is to be looked at
            hidden = fg is None or excluded(fg, settings)
            if fg:
                session.apps[fg["name"] or "?"] = session.apps.get(fg["name"] or "?", 0) + dt
                if is_meeting(fg):
                    session.meeting_s += dt
                if fg["exe"] and not fg["elevated"]:
                    verdict = profiles.count(fg["exe"], seconds=dt, clicks=clicks, events=obj_events)
                    if verdict:
                        session.note(now, "profile", exe=fg["name"], mode=verdict)
                        log(f"{fg['name']}: {verdict}")
            if hidden:
                session.excluded_s += dt
                pending_since = None
                continue
            if fg["elevated"]:
                session.elevated_s += dt

            # the pointer, noted now and then: where it went is kept, it is never a reason for a frame
            cur = cursor_pos()
            if last_move is None or (now - last_move_note > MOVE_EVERY
                                     and abs(cur[0] - last_move[0]) + abs(cur[1] - last_move[1]) >= MOVE_MIN):
                session.note(now, "mv", x=cur[0], y=cur[1])
                last_move, last_move_note = cur, now  # measured from where it was last noted

            if now - saved_profiles_at > 60:
                profiles.save()
                saved_profiles_at = now

            poll = POLL_PIXELS if fg["elevated"] else profiles.poll(fg["exe"]) if fg["exe"] else POLL_PIXELS
            if speaking:
                poll = min(poll, SPEECH_POLL)
            # While a field is being typed into, or an event's own frame is on its way, the screen is
            # moving because of the person: one frame comes when it stops, none in the middle.
            waiting = pending_since is not None or typing_at is not None
            looking = pending_since is not None and typing_at is None and now - pending_since >= SETTLE_MIN
            if waiting and not looking:
                continue
            if not looking and now - last_look < poll:
                continue
            last_look = now
            img = grab(fg["area"])
            sm = small(img)
            rel = (cur[0] - fg["area"][0], cur[1] - fg["area"][1])
            need = MIN_BLOCKS_SPEECH if speaking else MIN_BLOCKS

            if looking:
                # an event happened: wait for the screen to stop moving, then keep it if it is new
                still = pending_prev is not None and changed_blocks(pending_prev, sm) < 2
                if still or now - pending_since > SETTLE_MAX:
                    if changed_blocks(last_saved_small, sm) >= 1:
                        name = session.keep(img, now)
                        session.note(now, "frame", f=name, why=pending_why)
                        last_saved_small = sm
                    pending_since, pending_prev, busy = None, None, 0
                else:
                    pending_prev = sm
                last_small = sm
                continue

            # nothing happened: did the screen change on its own (a page loaded, a dialog, a table filled)?
            moved = changed_blocks(last_small, sm, rel)
            busy = busy + 1 if moved >= need else 0
            last_small = sm
            vs_saved = changed_blocks(last_saved_small, sm, rel)
            floor = speaking and now - session.last_frame_t - session.t0 >= SPEECH_FLOOR and vs_saved >= 1
            if vs_saved >= need or floor:
                if busy >= BUSY_POLLS and now - (session.last_frame_t + session.t0) < BUSY_EVERY:
                    continue  # something is playing: one look every ten seconds is enough
                name = session.keep(img, now)
                session.note(now, "frame", f=name, why="speech" if floor and vs_saved < need else "changed")
                last_saved_small = sm
    except Exception:
        import traceback
        traceback.print_exc()
    finally:
        end_session(time.monotonic(), "stopped")
        profiles.save()
        if sound:
            sound.close()
        try:
            hooks.stdin.close()
            hooks.terminate()
        except Exception:
            pass
        log("recorder stopped")
        kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    if "--hooks" in sys.argv:
        hooks_main()
    else:
        recorder_main()
