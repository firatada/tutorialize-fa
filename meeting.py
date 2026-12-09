"""The meeting recorder: a meeting filmed and heard from start to end, streamed into the app as it
is made, exactly as the browser recorder streamed it, but without a browser. The tray's panel
starts it; nothing else does.

  python meeting.py <settings.json>   record (a named event stops it, another pauses it)
  python meeting.py --levels <json>   only listen: the panel's meters before a recording starts

The workday recorder (capture.py) is a different thing on purpose: a workday is kept as states,
a meeting as a film (mindmap voice-to-text.md). Nothing here changes how a workday is recorded.

Where the browser needed a share picker, Windows lets a program on this computer take the screen,
the microphone and this computer's own sound directly. So the panel says what is recorded, and the
status file says what is actually arriving.

What it writes:
  the recording    a Matroska file (H.264 picture, Opus sound) sent to the app chunk by chunk, the
                   way the browser sent its WebM: POST /api/recordings/live, PUT .../chunk, POST
                   .../finish. The app transcribes it as it arrives when the panel asked for that.
  a spool copy     data/meeting/<title>.webm, the same bytes, in case the app stops taking them;
                   deleted once the app has the whole file
  status.json      data/meeting/status.json, ten times a second: state, length, what each source
                   hears, how much the app holds
"""
import ctypes
import json
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from ctypes import wintypes as W
from datetime import datetime
from fractions import Fraction
from pathlib import Path

# the tray runs this file with -I, which leaves its own folder off the import path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import address

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
HERE = address.folder("meeting sessions", "meeting")
STATUS = HERE / "status.json"
LEVELS = HERE / "levels.json"  # the meters before a recording: a file of their own, so a listener ending
# late never writes over the recording's status
LOG = HERE / "meeting.log"

MUTEX = "Local\\VoiceToText.Meeting"
STOP_EVENT = "Local\\VoiceToText.Meeting.Stop"
PAUSE_EVENT = "Local\\VoiceToText.Meeting.Pause"   # set while paused: nothing is seen or heard

RATE = 48000               # the sound kept: a meeting is listened back to, not only read by a model
LAG = 0.25                 # the sound is mixed this far behind the clock, so every device has delivered
SOURCE_PAN = 0.55          # the sides' panning (app.py, capture.py): part of the file format
FOLLOW_EVERY = 2.0         # seconds between looks at the devices Windows has selected
SOURCE_MAP = "mic:left,system:right"
AUDIO_BITRATE = 96000
FPS = 30                   # at most; a screen that does not change sends no frame (dup_frames=0)
VIDEO_BITRATE = 4_000_000  # the browser's 1.1 Mbit/s softened screen text (memory.md, open questions)
CHUNK_EVERY = 1.0          # seconds between pieces sent to the app, as MediaRecorder.start(1000) did
STATUS_EVERY = 0.05  # the meters ride on it: 20 a second reads as live, 10 read as stepping
METER_FFT = 512            # the browser's AnalyserNode.fftSize
METER_BARS = 16
METER_BINS = 128           # the first ~12 kHz, as the browser's meter reads them

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
kernel32.CreateMutexW.restype = W.HANDLE
kernel32.CreateEventW.restype = W.HANDLE
kernel32.OpenEventW.restype = W.HANDLE
kernel32.OpenProcess.restype = W.HANDLE
user32.GetWindowTextLengthW.argtypes = [W.HWND]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.IsIconic.argtypes = [W.HWND]
user32.GetWindow.argtypes = [W.HWND, W.UINT]
user32.GetWindow.restype = W.HWND
user32.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
dwmapi.DwmGetWindowAttribute.argtypes = [W.HWND, W.DWORD, ctypes.c_void_p, W.DWORD]


def log(msg):
    try:
        HERE.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# what there is to record: microphones, where Windows plays its sound, screens and windows
# ---------------------------------------------------------------------------------------------

class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class OUTPUT_DESC(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar * 32), ("rect", W.RECT), ("attached", W.BOOL), ("rotation", ctypes.c_uint),
                ("monitor", W.HMONITOR)]


def _call(obj, index, *args, argtypes=()):
    """A COM method by its place in the vtable."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[index])  # c_long: a failure is a value
    return fn(obj, *args)


def screens():
    """The outputs of the first graphics adapter, in the order ddagrab numbers them (output_idx):
    [{"idx", "rect": [l, t, r, b], "main"}]. ddagrab opens the default adapter, as this does."""
    found = []
    try:
        dxgi = ctypes.WinDLL("dxgi")
        iid = GUID(0x770aae78, 0xf26f, 0x4dba, (ctypes.c_ubyte * 8)(0xa8, 0x29, 0x25, 0x3c, 0x83, 0xd1, 0xb3, 0x87))
        factory = ctypes.c_void_p()
        if dxgi.CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) or not factory:
            return found
        adapter = ctypes.c_void_p()
        if _call(factory, 12, 0, ctypes.byref(adapter), argtypes=(ctypes.c_uint, ctypes.c_void_p)) or not adapter:
            return found
        for i in range(8):
            out = ctypes.c_void_p()
            if _call(adapter, 7, i, ctypes.byref(out), argtypes=(ctypes.c_uint, ctypes.c_void_p)) or not out:
                break
            d = OUTPUT_DESC()
            _call(out, 7, ctypes.byref(d), argtypes=(ctypes.c_void_p,))
            _call(out, 2)  # Release
            if d.attached:
                r = d.rect
                found.append({"idx": i, "rect": [r.left, r.top, r.right, r.bottom],
                              "main": r.left == 0 and r.top == 0})
        _call(adapter, 2)
        _call(factory, 2)
    except OSError as e:
        log(f"screens: {e}")
    main = next((s for s in found if s["main"]), found[0] if found else None)
    for s in found:
        if s is main:
            s["label"] = "Main screen" if len(found) > 1 else "The whole screen"
            continue
        cx, cy = (s["rect"][0] + s["rect"][2]) / 2, (s["rect"][1] + s["rect"][3]) / 2
        mx, my = (main["rect"][0] + main["rect"][2]) / 2, (main["rect"][1] + main["rect"][3]) / 2
        side = ("right" if cx > mx else "left") if abs(cx - mx) >= abs(cy - my) else ("below" if cy > my else "above")
        s["label"] = f"Screen on the {side}" if side in ("left", "right") else f"Screen {side}"
    return found


def window_rect(hwnd):
    """Where the window is drawn, without the invisible resize border Windows 10 adds round it."""
    r = W.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)):  # DWMWA_EXTENDED_FRAME_BOUNDS
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return [r.left, r.top, r.right, r.bottom]


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", W.UINT), ("flags", W.UINT), ("showCmd", W.UINT), ("ptMinPosition", W.POINT),
                ("ptMaxPosition", W.POINT), ("rcNormalPosition", W.RECT)]


# what a window is, said beside it in the Capture list, by the program that owns it; the app's own name
# is cut from the end of the title, since the kind already says it
KINDS = {
    "chrome.exe": ("Chrome window", r"\s+-\s+Google Chrome$"),
    "msedge.exe": ("Edge window", r"\s+-\s+Microsoft\W*Edge$"),
    "firefox.exe": ("Firefox window", r"\s+[-\u2014]\s+Mozilla Firefox$"),
    "brave.exe": ("Brave window", r"\s+-\s+Brave$"),
    "opera.exe": ("Opera window", r"\s+-\s+Opera$"),
    "windowsterminal.exe": ("Terminal", None),
    "cmd.exe": ("Terminal", None),
    "powershell.exe": ("Terminal", None),
    "pwsh.exe": ("Terminal", None),
    "winword.exe": ("Word document", r"\s+-\s+Word$"),
    "excel.exe": ("Excel workbook", r"\s+-\s+Excel$"),
    "powerpnt.exe": ("PowerPoint presentation", r"\s+-\s+PowerPoint$"),
    "outlook.exe": ("Outlook", r"\s+-\s+Outlook$"),
    "code.exe": ("VS Code window", r"\s+-\s+Visual Studio Code$"),
    "notepad.exe": ("Notepad", r"\s+-\s+Notepad$"),
    "ms-teams.exe": ("Teams", r"\s+\|\s+Microsoft Teams$"),
    "teams.exe": ("Teams", r"\s+\|\s+Microsoft Teams$"),
    "zoom.exe": ("Zoom", None),
}


def file_description(path):
    """The name a program gives itself (its version resource's FileDescription), or ""."""
    ver = ctypes.windll.version
    n = ver.GetFileVersionInfoSizeW(path, None)
    if not n:
        return ""
    data = ctypes.create_string_buffer(n)
    if not ver.GetFileVersionInfoW(path, 0, n, data):
        return ""
    p, size = ctypes.c_void_p(), W.UINT()
    if not ver.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(p), ctypes.byref(size)) or not size.value:
        return ""
    lang, page = ctypes.cast(p, ctypes.POINTER(ctypes.c_ushort * 2)).contents
    key = f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription"
    if not ver.VerQueryValueW(data, key, ctypes.byref(p), ctypes.byref(size)) or not size.value:
        return ""
    return ctypes.wstring_at(p.value, size.value).rstrip("\0").strip()


def window_kind(hwnd, pid, title):
    """(kind, title) for the Capture list: "Folder", "Terminal", "Chrome window"..., the title without the
    app's own name at its end."""
    import re
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value == "CabinetWClass":
        return "Folder", title
    if cls.value == "ConsoleWindowClass":
        return "Terminal", title
    path = ""
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        buf, n = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
        if ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            path = buf.value
        ctypes.windll.kernel32.CloseHandle(h)
    exe = os.path.basename(path).lower()
    if exe in KINDS:
        kind, cut = KINDS[exe]
        return kind, (re.sub(cut, "", title) or title) if cut else title
    name = (file_description(path) if path else "") or os.path.splitext(os.path.basename(path))[0] or "App"
    return name, title


def windows():
    """The windows a person would call windows: visible, titled, not a tool strip, minimised ones too
    (a minimised window is still one of "my windows"; it is restored when its filming starts).
    [{"hwnd", "title", "kind"}], in the order Windows stacks them (the one in front first)."""
    me, found = os.getpid(), []

    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: a dialog or a popup
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
            return True
        cloaked = ctypes.c_int()
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))  # DWMWA_CLOAKED
        if cloaked.value:
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if not n:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = W.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if user32.IsIconic(hwnd):  # minimised: its size is the one it comes back to
            wp = WINDOWPLACEMENT()
            wp.length = ctypes.sizeof(wp)
            user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
            rc = wp.rcNormalPosition
            l, t, r, b = rc.left, rc.top, rc.right, rc.bottom
        else:
            l, t, r, b = window_rect(hwnd)
        if pid.value == me or r - l < 120 or b - t < 80 or buf.value in ("Program Manager", "Voice to Text Recorder"):
            return True
        kind, title = window_kind(hwnd, pid.value, buf.value)
        found.append({"hwnd": int(hwnd), "title": title, "kind": kind})
        return True

    user32.EnumWindows(each, 0)
    return found


def default_ids():
    """The output and the input Windows has selected right now, as endpoint ids, or None where there is
    none. PortAudio reads the defaults once per initialisation, so a choice changed in Windows while
    it runs is seen only here (Core Audio's IMMDeviceEnumerator, on this thread, in its own apartment)."""
    import uuid
    ole = ctypes.WinDLL("ole32")

    class GUID(ctypes.Structure):
        _fields_ = [("b", ctypes.c_ubyte * 16)]

    def guid(s):
        g = GUID()
        ctypes.memmove(g.b, uuid.UUID(s).bytes_le, 16)
        return g

    def method(obj, index, *args):
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *args)(vtbl[index])

    ole.CoInitializeEx(None, 0)  # S_FALSE or RPC_E_CHANGED_MODE: this thread already has one; both do
    enum = ctypes.c_void_p()
    hr = ole.CoCreateInstance(ctypes.byref(guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 0x17,
                              ctypes.byref(guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(enum))
    if hr != 0:
        return None, None, None
    ids = []
    for flow in (0, 1):  # eRender, eCapture
        dev, got = ctypes.c_void_p(), None
        if method(enum, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                enum, flow, 0, ctypes.byref(dev)) == 0:  # GetDefaultAudioEndpoint(flow, eConsole)
            text = ctypes.c_void_p()
            if method(dev, 5, ctypes.POINTER(ctypes.c_void_p))(dev, ctypes.byref(text)) == 0:  # GetId
                got = ctypes.wstring_at(text.value)
                ole.CoTaskMemFree(text)
            method(dev, 2)(dev)  # Release
        ids.append(got)
    outs, coll = set(), ctypes.c_void_p()  # every active output: one plugged in or appearing (a Bluetooth
    if method(enum, 3, ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p))(  # hands-free one)
            enum, 0, 1, ctypes.byref(coll)) == 0:  # EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)
        n = ctypes.c_uint()
        method(coll, 3, ctypes.POINTER(ctypes.c_uint))(coll, ctypes.byref(n))
        for i in range(n.value):
            dev, text = ctypes.c_void_p(), ctypes.c_void_p()
            if method(coll, 4, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(coll, i, ctypes.byref(dev)) == 0:
                if method(dev, 5, ctypes.POINTER(ctypes.c_void_p))(dev, ctypes.byref(text)) == 0:
                    outs.add(ctypes.wstring_at(text.value))
                    ole.CoTaskMemFree(text)
                method(dev, 2)(dev)
        method(coll, 2)(coll)
    method(enum, 2)(enum)
    return ids[0], ids[1], frozenset(outs)


def paired_mic():
    """The microphone of the device Windows plays to: the input sharing its container (one physical
    device: a headset's earphone and microphone, or this computer's own speakers and microphones, which
    Windows puts in one container). The owner's rule, 2026-12-02: the playback device chosen in Windows
    decides both sources, never a headset's sound with this computer's microphone. None when that
    device has no microphone (a monitor's speakers): then Windows' selected input is used."""
    import uuid
    ole = ctypes.WinDLL("ole32")

    class GUID(ctypes.Structure):
        _fields_ = [("b", ctypes.c_ubyte * 16)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", ctypes.c_ulong)]

    def guid(s):
        g = GUID()
        ctypes.memmove(g.b, uuid.UUID(s).bytes_le, 16)
        return g

    def method(obj, index, *args):
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *args)(vtbl[index])

    name_key = PROPERTYKEY(guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)    # PKEY_Device_FriendlyName
    box_key = PROPERTYKEY(guid("8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C"), 2)      # PKEY_Device_ContainerId

    def props(dev):
        store, out = ctypes.c_void_p(), {}
        if method(dev, 4, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p))(dev, 0, ctypes.byref(store)) != 0:
            return out
        for key, kind in ((name_key, "name"), (box_key, "box")):
            pv = (ctypes.c_ubyte * 24)()  # PROPVARIANT: the type at 0, the pointer at 8
            if method(store, 5, ctypes.POINTER(PROPERTYKEY), ctypes.c_void_p)(store, ctypes.byref(key), pv) == 0:
                vt = pv[0] | pv[1] << 8
                ptr = ctypes.c_void_p.from_buffer(pv, 8).value
                if vt == 31 and ptr:      # VT_LPWSTR
                    out[kind] = ctypes.wstring_at(ptr)
                elif vt == 72 and ptr:    # VT_CLSID
                    out[kind] = bytes((ctypes.c_ubyte * 16).from_address(ptr))
                ole.PropVariantClear(pv)
        method(store, 2)(store)
        return out

    ole.CoInitializeEx(None, 0)
    enum = ctypes.c_void_p()
    if ole.CoCreateInstance(ctypes.byref(guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 0x17,
                            ctypes.byref(guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(enum)) != 0:
        return None
    try:
        out = ctypes.c_void_p()
        if method(enum, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                enum, 0, 0, ctypes.byref(out)) != 0:  # the playback device Windows has selected
            return None
        box = props(out).get("box")
        method(out, 2)(out)
        if not box:
            return None
        found, coll = [], ctypes.c_void_p()
        if method(enum, 3, ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p))(
                enum, 1, 1, ctypes.byref(coll)) != 0:  # active inputs
            return None
        n = ctypes.c_uint()
        method(coll, 3, ctypes.POINTER(ctypes.c_uint))(coll, ctypes.byref(n))
        for i in range(n.value):
            dev = ctypes.c_void_p()
            if method(coll, 4, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(coll, i, ctypes.byref(dev)) == 0:
                p = props(dev)
                method(dev, 2)(dev)
                if p.get("box") == box and p.get("name"):
                    found.append(p["name"])
        method(coll, 2)(coll)
        return found[0] if found else None
    finally:
        method(enum, 2)(enum)


def devices():
    """Everything the panel lists: microphones, where Windows plays, screens, windows."""
    import pyaudiowpatch as pyaudio
    pa = pyaudio.PyAudio()
    try:
        wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        default_in = wasapi["defaultInputDevice"]
        mics = []
        for i in range(pa.get_device_count()):
            d = pa.get_device_info_by_index(i)
            if d["hostApi"] == wasapi["index"] and d["maxInputChannels"] > 0 and not d.get("isLoopbackDevice"):
                mics.append({"name": d["name"], "default": i == default_in})
        try:
            speaker = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])["name"]
        except Exception:
            speaker = None
    finally:
        pa.terminate()
    mics.sort(key=lambda m: not m["default"])
    try:
        mic = paired_mic()
    except Exception:
        mic = None
    mic = mic or next((m["name"] for m in mics if m["default"]), None)
    return {"mics": mics, "mic": mic, "speaker": speaker, "screens": screens(), "windows": windows()}


# ---------------------------------------------------------------------------------------------
# sound: the microphone and this computer's own output, on one clock (capture.py's way, at 48 kHz)
# ---------------------------------------------------------------------------------------------

class Source:
    """One device, collected as it arrives and resampled to RATE mono."""

    def __init__(self, pa, info, kind):
        import av
        import pyaudiowpatch as pyaudio
        self.kind, self.name = kind, info["name"].replace(" [Loopback]", "")  # the device's own name, as Windows shows it
        self.rate, self.ch = int(info["defaultSampleRate"]), max(1, int(info["maxInputChannels"]))
        self.raw, self.lock, self.ready = [], threading.Lock(), []
        self.resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
        self.stream = pa.open(format=pyaudio.paFloat32, channels=self.ch, rate=self.rate, input=True,
                              input_device_index=info["index"], frames_per_buffer=self.rate // 50,
                              stream_callback=self.callback)
        self.peak, self.bands, self.heard = 0.0, [0.0] * METER_BARS, False
        self.loud_at = time.monotonic()  # when it last heard something; its silence is counted from here

    def callback(self, data, frames, timing, status):
        import pyaudiowpatch as pyaudio
        with self.lock:
            self.raw.append(data)
        return None, pyaudio.paContinue

    def drain(self):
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
        """Exactly n samples: padded with silence when the device delivered less (this computer's
        output delivers nothing at all while nothing plays), its oldest sound dropped when it is far
        ahead, which keeps two device clocks together."""
        import numpy as np
        ready = self.drain()
        buf = np.concatenate(ready) if ready else np.zeros(0, np.float32)
        if buf.size > n + RATE // 2:
            buf = buf[buf.size - n - RATE // 10:]
        got, rest = buf[:n], buf[n:]
        self.ready = [rest] if rest.size else []
        return np.pad(got, (0, n - got.size)) if got.size < n else got

    def newest(self):
        """The last METER_FFT samples the device delivered: what is being said now. The mix runs LAG
        behind the clock, and a meter drawn from it trailed the voice by a quarter of a second."""
        import numpy as np
        have, out = 0, []
        for a in reversed(self.ready):
            out.append(a)
            have += a.size
            if have >= METER_FFT:
                break
        return np.concatenate(out[::-1])[-METER_FFT:] if out else np.zeros(0, np.float32)

    def meter(self, x, now=None):
        """What the browser's meter showed: the peak of what was mixed (x, for "heard"), and 16 bars of
        the spectrum of what the device delivered last (now) on its scale."""
        import numpy as np
        if not x.size:
            return
        self.peak = float(np.max(np.abs(x)))
        if self.peak > 0.02:
            self.heard, self.loud_at = True, time.monotonic()
        tail = now if now is not None and now.size else x[-METER_FFT:]
        if tail.size < METER_FFT:
            tail = np.pad(tail, (METER_FFT - tail.size, 0))
        mag = np.abs(np.fft.rfft(tail * np.blackman(METER_FFT))) / METER_FFT
        loud = np.clip((20 * np.log10(mag + 1e-12) + 100) / 70 * 255, 0, 255)  # getByteFrequencyData's scale
        bands = []
        for i in range(METER_BARS):
            lo = int((i / METER_BARS) ** 1.6 * METER_BINS)
            hi = max(lo + 1, int(((i + 1) / METER_BARS) ** 1.6 * METER_BINS))
            bands.append(round(min(1.0, float(loud[lo:hi].max()) / 180), 2))
        self.bands = bands

    def start(self):
        self.stream.start_stream()

    def close(self):
        try:
            self.stream.stop_stream()
            self.stream.close()
        except Exception:
            pass


class Outputs:
    """This computer's sound: every output Windows has, not only the selected one, added together. A
    meeting app can play to a device of its own choosing (its own speaker setting, or a Bluetooth
    headset's hands-free device that appears only once a call opens its microphone), and what is not
    recorded cannot be warned about after the meeting (owner, 2026-12-04). The selected output comes
    first and names the source; another one is named beside it while it carries sound."""

    meter = Source.meter
    ALSO_FOR = 10  # seconds another output stays named after its last sound

    def __init__(self, pa):
        default = pa.get_default_wasapi_loopback()
        others = [d for d in pa.get_loopback_device_info_generator() if d["index"] != default["index"]]
        self.parts = [Source(pa, default, "sys")]
        for d in others:
            try:
                self.parts.append(Source(pa, d, "sys"))
            except Exception as e:  # a device that will not open for loopback is left out, not the rest
                log(f"output not recorded: {d['name']}: {e}")
        self.kind, self.name = "sys", self.parts[0].name
        self.peak, self.bands, self.heard = 0.0, [0.0] * METER_BARS, False
        self.loud_at = time.monotonic()
        self.part_loud = [0.0] * len(self.parts)

    def take(self, n):
        import numpy as np
        out = np.zeros(n, np.float32)
        for i, p in enumerate(self.parts):
            x = p.take(n)
            if x.size and float(np.max(np.abs(x))) > 0.02:
                self.part_loud[i] = time.monotonic()
            out += x
        return out

    def newest(self):
        import numpy as np
        out = np.zeros(METER_FFT, np.float32)
        for p in self.parts:
            x = p.newest()
            if x.size:
                out[METER_FFT - x.size:] += x
        return out

    @property
    def also(self):
        """The other outputs that carried sound lately: the panel names them beside the selected one."""
        now = time.monotonic()
        return [p.name for p, t in zip(self.parts[1:], self.part_loud[1:]) if t and now - t < self.ALSO_FOR]

    def start(self):
        for p in self.parts:
            p.start()

    def close(self):
        for p in self.parts:
            p.close()


class Sound:
    """The chosen sources, mixed every 100 ms on the monotonic clock. Two sources are panned apart
    the way the browser recorder panned them, so the app names each line by the side it came in on;
    one source is recorded as it is."""

    def __init__(self, mic_name, want_mic, want_system, sink=None, t0=None):
        """mic_name None takes the microphone of the playback device Windows has selected (or Windows'
        selected input when that device has none); a name keeps that one."""
        self.mic_name, self.want_mic, self.want_system = mic_name, want_mic, want_system
        self.lock = threading.Lock()  # the mixer and a device change never touch the sources at once
        self.pa, self.sources = None, {}
        self.open_sources()
        x = (1 - SOURCE_PAN) / 2 * math.pi / 2
        self.near, self.far = math.cos(x), math.sin(x)
        self.sink = sink              # called with each stereo chunk while it is not paused
        self.paused = False
        self.t0 = t0 or time.monotonic()  # the recording's clock, shared with the picture
        self.made = 0                # samples consumed on the clock, paused or not
        self.kept = 0                 # samples handed to the sink
        self.running = True
        self.thread = threading.Thread(target=self.mixer, daemon=True)
        self.thread.start()
        threading.Thread(target=self.follow, daemon=True).start()

    def open_sources(self):
        """Opens the chosen devices on a fresh PortAudio, which is when it reads Windows' choices."""
        import pyaudiowpatch as pyaudio
        old = self.sources
        self.pa, self.sources = pyaudio.PyAudio(), {}
        wasapi = self.pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        if self.want_mic:
            try:
                idx = wasapi["defaultInputDevice"]
                name = self.mic_name or paired_mic()  # the playback device's own microphone
                if name:
                    idx = next((i for i in range(self.pa.get_device_count())
                                if self.pa.get_device_info_by_index(i)["name"] == name
                                and self.pa.get_device_info_by_index(i)["hostApi"] == wasapi["index"]
                                and self.pa.get_device_info_by_index(i)["maxInputChannels"] > 0
                                and not self.pa.get_device_info_by_index(i).get("isLoopbackDevice")), idx)
                self.sources["mic"] = Source(self.pa, self.pa.get_device_info_by_index(idx), "mic")
            except Exception as e:
                log(f"no microphone: {e}")
        if self.want_system:
            try:
                self.sources["sys"] = Outputs(self.pa)
            except Exception as e:
                log(f"no computer sound: {e}")
        for k, src in self.sources.items():
            if k in old:
                src.heard, src.loud_at = old[k].heard, old[k].loud_at  # a change of device is not silence
            src.start()

    def follow(self):
        """Windows' choice is followed while it runs: when the output it plays to (and with it that
        device's microphone) or its selected input changes, the sources are opened again. The mixer fills the moment of the
        change with silence, so the recording's clock never slips."""
        try:
            seen = default_ids()
        except Exception as e:
            log(f"Windows' devices cannot be followed: {e!r}")
            return
        while self.running:
            time.sleep(FOLLOW_EVERY)
            try:
                now = default_ids()
            except Exception:
                continue
            moved = (self.want_system and (now[0] != seen[0] or now[2] != seen[2])) or \
                    (self.want_mic and not self.mic_name and now[1] != seen[1])
            seen = now
            if not moved or not self.running:
                continue
            with self.lock:
                for src in self.sources.values():
                    src.close()
                try:
                    self.pa.terminate()
                except Exception:
                    pass
                self.open_sources()
            log("Windows' sound device changed: now " + ", ".join(f"{k} {v.name}" for k, v in self.sources.items()))

    @property
    def stereo_map(self):
        return SOURCE_MAP if len(self.sources) == 2 else None

    def mixer(self):
        import numpy as np
        while self.running:
            time.sleep(0.05)
            want = int((time.monotonic() - self.t0 - LAG) * RATE) - self.made
            if want <= 0:
                continue
            zero = np.zeros(want, np.float32)
            with self.lock:
                mic = self.sources["mic"].take(want) if "mic" in self.sources else zero
                sysd = self.sources["sys"].take(want) if "sys" in self.sources else zero
                for s, x in (("mic", mic), ("sys", sysd)):
                    if s in self.sources:
                        self.sources[s].meter(x, self.sources[s].newest())
                both = len(self.sources) == 2
                only_mic = "mic" in self.sources
            self.made += want
            if self.paused or not self.sink:
                continue
            if both:
                st = np.stack([self.near * mic + self.far * sysd, self.far * mic + self.near * sysd], axis=1)
            else:
                one = mic if only_mic else sysd
                st = np.stack([one, one], axis=1)
            self.sink(np.clip(st, -1, 1).astype(np.float32))
            self.kept += want

    def levels(self):
        with self.lock:
            return {k: {"name": s.name, "also": getattr(s, "also", []), "peak": round(s.peak, 3),
                        "bands": s.bands, "heard": s.heard, "quiet": round(time.monotonic() - s.loud_at, 1)}
                    for k, s in self.sources.items()}

    def close(self):
        self.running = False
        self.thread.join(1)
        with self.lock:
            sources = list(self.sources.values())
        for s in sources:
            s.close()
        try:
            self.pa.terminate()
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------
# the file: Matroska, written as it is made, handed to the app a second at a time
# ---------------------------------------------------------------------------------------------

class Spool:
    """Where the muxer writes. No seek: Matroska is then written front to back, as a stream, which
    is what lets every piece be appended to the app's copy the moment it exists."""

    def __init__(self, path):
        self.lock, self.buf = threading.Lock(), bytearray()
        self.file = open(path, "wb")

    def write(self, data):
        data = bytes(data)
        with self.lock:
            self.buf += data
            self.file.write(data)
        return len(data)

    def take(self):
        with self.lock:
            out = bytes(self.buf)
            self.buf.clear()
            self.file.flush()
        return out

    def close(self):
        with self.lock:
            self.file.close()


def api(method, path, body=None, data=None, timeout=15):
    """One call to the app. JSON in and out; `data` sends raw bytes instead."""
    if body is not None:
        data, ctype = json.dumps(body).encode(), "application/json"
    else:
        ctype = "application/octet-stream"
    req = urllib.request.Request(address.url() + path, data=data, method=method, headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


class Recording:
    def __init__(self, cfg):
        import av
        self.cfg = cfg
        self.lock = threading.Lock()   # one writer at a time into the container
        self.sending = threading.Lock()
        self.state, self.why = "starting", None
        self.rid, self.title, self.sent, self.seq, self.broken = None, None, 0, 0, False
        self.pending = []              # pieces not yet in the app, in order
        self.paused_since, self.paused_total = None, 0.0
        self.frames = 0
        stamp = datetime.now()
        self.name = f"Meeting {stamp:%Y-%m-%d %H-%M}"
        HERE.mkdir(parents=True, exist_ok=True)
        self.spool_path = HERE / f"{self.name}.webm"
        self.spool = Spool(self.spool_path)
        self.screen = cfg.get("mode") == "screen"
        self.target = cfg.get("target") or {}
        # max_interleave_delta: a still screen sends no frames for minutes, and the muxer would hold
        # every sound packet back waiting for one; a second is the most a piece may wait
        self.out = av.open(self.spool, "w", format="matroska",
                           options={"live": "1", "cluster_time_limit": "1000", "max_interleave_delta": "1000000"})
        self.v = None
        self.grab = None
        self.t0 = time.monotonic()  # one clock for the picture and the sound
        # The picture before the sound: the sound devices set this thread's COM apartment, and the
        # graphics card's encoder then refuses to open on it
        held = self.open_picture() if self.screen else []
        self.a = self.out.add_stream("libopus", rate=RATE, layout="stereo")
        self.a.bit_rate = AUDIO_BITRATE
        # The header is written here, once the picture's encoder has said what its stream is: Matroska
        # needs H.264's parameters in the header, and the graphics card's encoder gives them only with
        # its first picture. Left to the first packet, the header was tried from the sound's thread
        # before that, failed with "Invalid data" and silenced the sound for good.
        self.out.start_encoding()
        for p in held:
            self.out.mux(p)
        self.sound = Sound(cfg.get("mic_name"), cfg.get("mic", True), cfg.get("system", True),
                           sink=self.audio, t0=self.t0)
        if not self.sound.sources:
            raise RuntimeError("Neither the microphone nor this computer's sound could be opened.")
        if self.screen:
            threading.Thread(target=self.picture, daemon=True).start()

    # -- the picture ---------------------------------------------------------------------------
    def open_picture(self):
        import av
        outs = screens()
        if self.target.get("kind") == "window":
            hwnd = int(self.target["hwnd"])
            if user32.IsIconic(hwnd):  # minimised: nothing of it is on screen to film until it is restored
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                time.sleep(0.4)  # the restore animation, so the size read below is the real one
            l, t, r, b = window_rect(hwnd)
            cx, cy = (l + r) / 2, (t + b) / 2
            out = next((s for s in outs if s["rect"][0] <= cx < s["rect"][2] and s["rect"][1] <= cy < s["rect"][3]),
                       outs[0] if outs else {"idx": 0, "rect": [0, 0, 0, 0]})
            self.crop = {"hwnd": hwnd, "origin": out["rect"][:2],
                         "size": ((r - l) // 2 * 2, (b - t) // 2 * 2)}
            idx = out["idx"]
        else:
            idx = int(self.target.get("idx", 0))
            self.crop = None
        self.grab = av.open(f"ddagrab=output_idx={idx}:framerate={FPS}:dup_frames=0,hwdownload,format=bgra",
                            format="lavfi")
        src = self.grab.streams.video[0].codec_context
        w, h = self.crop["size"] if self.crop else (src.width // 2 * 2, src.height // 2 * 2)
        # the graphics card's own encoder first (a few per cent of one core); the software one where
        # the card has none. Each is tried on a context of its own: a stream added to the file stays.
        # (h264_mf opens only after the capture has: before it, it crashes the process; `scenario` is refused)
        for codec, opts in (("h264_mf", {"hw_encoding": "1", "rate_control": "u_vbr"}),
                            ("libx264", {"preset": "veryfast", "tune": "stillimage"})):
            fmt = "nv12" if codec == "h264_mf" else "yuv420p"
            try:  # one black frame through a file of its own: opened bare, h264_mf refuses what it takes here
                import io
                trial = av.open(io.BytesIO(), "w", format="matroska")
                t = trial.add_stream(codec, rate=FPS, options=opts)
                t.width, t.height, t.pix_fmt, t.bit_rate = w, h, fmt, VIDEO_BITRATE
                t.codec_context.time_base = Fraction(1, 1000)
                blank = av.VideoFrame(w, h, fmt)
                blank.pts = 0
                for p in [*t.encode(blank), *t.encode(None)]:
                    trial.mux(p)
                trial.close()
            except Exception as e:
                log(f"encoder {codec} refused: {e}")
                continue
            v = self.out.add_stream(codec, rate=FPS, options=opts)
            v.width, v.height, v.pix_fmt = w, h, fmt
            v.codec_context.time_base = Fraction(1, 1000)
            v.bit_rate = VIDEO_BITRATE
            self.v = v
            log(f"picture: {codec} {w}x{h} from output {idx}")
            break
        if self.v is None:
            raise RuntimeError("No video encoder could be opened on this computer.")
        # the first pictures, until the encoder has produced a packet and so its parameters
        held, st = [], self.grab.streams.video[0]
        for fr in self.grab.decode(st):
            held += self.v.encode(self.convert(fr))
            if held or time.monotonic() - self.t0 > 5:
                break
        return held

    def convert(self, fr):
        """A captured picture as the encoder takes it, stamped on the recording's clock."""
        import av
        import numpy as np
        fmt = self.v.pix_fmt
        if self.crop:
            l, t, r, b = window_rect(self.crop["hwnd"])
            ox, oy = self.crop["origin"]
            cw, ch = self.crop["size"]
            img = fr.to_ndarray()
            x0, y0 = max(0, l - ox), max(0, t - oy)
            x1, y1 = min(img.shape[1], r - ox, x0 + cw), min(img.shape[0], b - oy, y0 + ch)
            canvas = np.zeros((ch, cw, 4), np.uint8)
            if x1 > x0 and y1 > y0:
                canvas[:y1 - y0, :x1 - x0] = img[y0:y1, x0:x1]
            frame = av.VideoFrame.from_ndarray(canvas, format="bgra").reformat(format=fmt)
        else:
            frame = fr.reformat(format=fmt, interpolation="FAST_BILINEAR")
        frame.pts = int((time.monotonic() - self.t0 - self.paused_total) * 1000)
        frame.time_base = Fraction(1, 1000)
        return frame

    def picture(self):
        st = self.grab.streams.video[0]
        try:
            for fr in self.grab.decode(st):
                if self.state in ("stopping", "done", "failed"):
                    break
                if self.paused_since is not None:
                    continue
                if self.crop and (not user32.IsWindow(self.crop["hwnd"]) or user32.IsIconic(self.crop["hwnd"])):
                    continue  # minimised or closed: the last picture stands
                frame = self.convert(fr)
                with self.lock:
                    if self.state in ("stopping", "done", "failed"):
                        break
                    for p in self.v.encode(frame):
                        self.out.mux(p)
                self.frames += 1
        except Exception as e:
            log(f"picture stopped: {e!r}")
            if self.state == "recording":
                self.why = "The screen could not be read any more; the sound goes on being recorded."

    # -- the sound -----------------------------------------------------------------------------
    def audio(self, stereo):
        import av
        f = av.AudioFrame.from_ndarray(stereo.reshape(1, -1), format="flt", layout="stereo")
        f.sample_rate, f.pts, f.time_base = RATE, self.sound.kept, Fraction(1, RATE)
        with self.lock:
            if self.state in ("done", "failed"):
                return
            for p in self.a.encode(f):
                self.out.mux(p)

    # -- the app -------------------------------------------------------------------------------
    def open_in_app(self):
        c = self.cfg
        both = self.sound.stereo_map
        body = {"name": self.name, "ext": "webm", "mode": "screen" if self.screen else "audio",
                "live_transcribe": bool(c.get("live_transcribe")), "language": c.get("language", "tr"),
                "model": c.get("model", "small"), "speakers": "auto" if both else (c.get("speakers") or "auto"),
                "source_map": both, "splitMic": bool(c.get("split_mic")), "splitFar": bool(c.get("split_far"))}
        for tries in range(20):
            try:
                rec = api("POST", "/api/recordings/live", body)
                self.rid, self.title = rec["id"], rec["title"]
                log(f"recording {self.rid} opened in the app")
                return
            except Exception as e:
                log(f"app not reached ({e}); trying again")
                time.sleep(1.5)
        self.broken = True
        self.why = "The app could not be reached, so this is kept on this computer only until you press Stop."

    def pump(self):
        """Every piece, in order, appended to the app's copy. A piece that cannot be delivered stays
        first in line; the spool on disk has it either way."""
        while self.state not in ("done", "failed"):
            time.sleep(CHUNK_EVERY)
            self.deliver()

    def deliver(self):
        with self.sending:  # the pump and the last round at Stop must never send the same piece twice
            self._deliver()

    def _deliver(self):
        piece = self.spool.take()
        if piece:
            self.pending.append(piece)
        if self.broken or self.rid is None:
            return
        while self.pending:
            try:
                api("PUT", f"/api/recordings/{self.rid}/chunk?seq={self.seq}", data=self.pending[0])
            except urllib.error.HTTPError as e:
                if e.code == 409:  # the app closed this recording (it restarted): it holds what it got
                    self.broken = True
                    self.why = "The app stopped taking this recording. It is still being recorded here; Stop hands it over."
                    log(f"chunk {self.seq} refused: {e}")
                return
            except Exception:
                return  # tried again on the next round
            self.sent += len(self.pending.pop(0))
            self.seq += 1

    # -- start, pause, stop --------------------------------------------------------------------
    def run(self, stop_event, pause_event):
        threading.Thread(target=self.open_in_app, daemon=True).start()
        self.state = "recording"
        threading.Thread(target=self.pump, daemon=True).start()
        last = 0.0
        while True:
            if kernel32.WaitForSingleObject(stop_event, 0) == 0:
                break
            paused = kernel32.WaitForSingleObject(pause_event, 0) == 0
            if paused and self.paused_since is None:
                self.paused_since, self.sound.paused, self.state = time.monotonic(), True, "paused"
            elif not paused and self.paused_since is not None:
                self.paused_total += time.monotonic() - self.paused_since
                self.paused_since, self.sound.paused, self.state = None, False, "recording"
            now = time.monotonic()
            if now - last >= STATUS_EVERY:
                last = now
                self.report()
            time.sleep(0.05)
        self.finish()

    def length(self):
        return self.sound.kept / RATE

    def report(self, **extra):
        write_status({"mode": "record", "state": self.state, "id": self.rid, "title": self.title or self.name,
                      "elapsed": round(self.length(), 1), "sent": self.sent, "broken": self.broken,
                      "why": self.why, "screen": self.screen, "levels": self.sound.levels(),
                      "live_transcribe": bool(self.cfg.get("live_transcribe")), **extra})

    def finish(self):
        self.state = "stopping"
        self.report()
        self.sound.close()
        time.sleep(0.2)
        with self.lock:
            try:
                for st in (self.a, self.v):
                    if st is not None:
                        for p in st.encode(None):
                            self.out.mux(p)
                self.out.close()
            except Exception as e:
                log(f"closing the file: {e!r}")
            self.state = "closing"
        # the last pieces have to reach the app before it reads the file
        for _ in range(40):
            self.deliver()
            if not self.pending or self.broken:
                break
            time.sleep(0.5)
        self.spool.close()
        handed = False
        if self.rid is not None and not self.broken and not self.pending:
            try:
                api("POST", f"/api/recordings/{self.rid}/finish", {"duration": self.length()}, timeout=120)
                handed = True
            except Exception as e:
                log(f"finish refused: {e}")
        if not handed:
            handed = self.hand_over()
        if handed:
            try:
                self.spool_path.unlink()
            except OSError:
                pass
        self.state = "done" if handed else "failed"
        self.report(why=self.why if handed else f"Kept on this computer only: {self.spool_path}")
        log(f"stopped: {self.length():.0f} s, {self.frames} frames, recording {self.rid}, handed {handed}")

    def hand_over(self):
        """The app did not get the whole file as it went: it gets the spool now, as an upload, and
        the half it holds is let go."""
        boundary = f"----vtt{int(time.time() * 1000)}"
        head, tail = [], f"\r\n--{boundary}--\r\n".encode()
        c = self.cfg
        both = self.sound.stereo_map
        fields = {"model": c.get("model", "small"), "language": c.get("language", "tr"),
                  "speakers": "auto" if both else (c.get("speakers") or "auto")}
        if both:
            fields.update(source_map=both, split_mic="1" if c.get("split_mic") else "0",
                          split_far="1" if c.get("split_far") else "0")
        for k, v in fields.items():
            head.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n")
        head.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; "
                    f"filename=\"{self.spool_path.name}\"\r\nContent-Type: video/webm\r\n\r\n")
        first = "".join(head).encode()
        size = len(first) + self.spool_path.stat().st_size + len(tail)

        def body():  # streamed: an hour of meeting is gigabytes, never read into memory at once
            yield first
            with open(self.spool_path, "rb") as f:
                while block := f.read(1 << 20):
                    yield block
            yield tail
        try:
            req = urllib.request.Request(address.url() + "/api/recordings", data=body(), method="POST",
                                         headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                                  "Content-Length": str(size)})
            with urllib.request.urlopen(req, timeout=300) as r:
                made = json.loads(r.read())
            old, self.rid = self.rid, made[0]["id"]
            if old is not None:
                try:
                    api("DELETE", f"/api/recordings/{old}")
                except Exception as e:
                    log(f"the half copy {old} stays: {e}")
            return True
        except Exception as e:
            log(f"hand over failed: {e!r}")
            return False


def write_status(info, path=STATUS):
    info.update(pid=os.getpid(), t=time.time())
    tmp = path.with_suffix(".tmp")
    try:
        HERE.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(info), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass  # a reader had it open this instant; the next write lands


def listen(cfg, stop_event):
    """The meters alone: the panel shows what each source hears before anything is recorded."""
    sound = Sound(cfg.get("mic_name"), cfg.get("mic", True), cfg.get("system", True))
    # the tray that asked for it: a listener outliving it would hold the microphone open for nothing
    parent = kernel32.OpenProcess(0x00100000, False, int(cfg["parent"])) if cfg.get("parent") else None
    try:
        while kernel32.WaitForSingleObject(stop_event, 0) != 0:
            if parent and kernel32.WaitForSingleObject(parent, 0) == 0:
                break
            write_status({"mode": "levels", "state": "listening", "levels": sound.levels()}, LEVELS)
            time.sleep(STATUS_EVERY)
    finally:
        sound.close()
        write_status({"mode": "levels", "state": "idle", "levels": {}}, LEVELS)


def main():
    HERE.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(HERE / "meeting.out", "a", encoding="utf-8", buffering=1)
    levels = sys.argv[1] == "--levels"
    cfg = json.loads(Path(sys.argv[-1]).read_text(encoding="utf-8")) if len(sys.argv) > 1 else {}
    mutex = kernel32.CreateMutexW(None, False, MUTEX + (".Levels" if levels else ""))
    if ctypes.get_last_error() == 183:
        return
    stop_name = STOP_EVENT + (".Levels" if levels else "")
    stop = kernel32.CreateEventW(None, True, False, stop_name)
    kernel32.ResetEvent(stop)
    if levels:
        listen(cfg, stop)
        return
    pause = kernel32.CreateEventW(None, True, False, PAUSE_EVENT)
    kernel32.ResetEvent(pause)
    try:
        rec = Recording(cfg)
    except Exception as e:
        log(f"could not start: {e!r}")
        for spool in HERE.glob("*.webm"):  # a spool begun before the failure holds nothing worth keeping
            if spool.stat().st_size == 0:
                spool.unlink(missing_ok=True)
        write_status({"mode": "record", "state": "failed", "why": str(e) or e.__class__.__name__})
        return
    log(f"started: {json.dumps(cfg)}")
    rec.run(stop, pause)
    kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
