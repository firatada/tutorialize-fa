"""Make the package a company's IT department installs from.

  python tools/dist/build.py             dist/VoiceToText-<VERSION>.zip, a few MB: the program and the
                                         installer; everything else is fetched by hash on first install
  python tools/dist/build.py --offline   dist/VoiceToText-<date>-offline.zip: the same, plus Python,
                                         every package, the face model and the speech models, for a
                                         network that cannot reach the internet (about 2.5 GB)

The code goes as plain Python run by Python's own signed interpreter: nothing is compiled or
obfuscated (mindmap voice-to-text.md, "The code ships readable"). Prints the SHA-256 of the zip,
which goes to IT beside the link.
"""
import hashlib
import os
import re
import shutil
import urllib.request
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DIST = ROOT / "dist"
APP_FILES = ["app.py", "folder_dialog.py", "capture.py", "meeting.py", "highlight.py", "writers.py",
             "updater.py", "tray.pyw", "launcher.pyw", "requirements.txt", "VERSION"]
APP_DIRS = ["static", "tools/lesson"]
SKIP = {"__pycache__", ".pytest_cache", "brand"}  # static/brand: logo drafts, none in use


def update_key():
    """The read-only key updater.py uses, from the project's .env (UPDATE_KEY=...), never from the repo."""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("UPDATE_KEY="):
                return line.split("=", 1)[1].strip() or None
    return None

README = """# Voice to Text workday recorder: notes for IT

**What it is.** A recorder that runs for the signed-in user. While it runs (a red dot in the
notification area; one click pauses it) it keeps one picture of the screen each time the screen
reaches a new state, the sound of the microphone and of the computer, and the events that say what
happened (clicks, window changes, that typing stopped). It never records what was typed. Each
working session is transcribed on this computer. Nothing is sent anywhere, and its web interface
listens on 127.0.0.1 only (the browser shows it as `tutorialize.localhost`, a name every browser
sends to this computer).

**Updates.** Every 6 hours the tray asks `api.github.com` whether a newer version is published, with
a read-only key that reaches only that one repository (`update-key.txt` in the install folder). It
sends nothing about the computer or its recordings. When there is one, the tray says so and the
person chooses **Update** in its menu; the new package is checked against its published SHA-256 and
installed by this same installer. Delete `update-key.txt` and it never looks.

**What leaves the computer, and only when the person does it.** "Pack for Tutorial" on a session
writes one file: the transcript, and one picture per screen with personal data blurred, its text
read again from the blurred picture. No sound and no window titles. The person sends that file to
the consultant through a channel you approve.

**Install** (no administrator rights; per user):

    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1

`install.cmd` runs the same. Options: `-Offline <folder>` (no internet; use the offline package),
`-Mirror <url>`, `-NoModels`, `-NoStart`. Uninstall with `uninstall.ps1`; recordings are kept.

**Package hash:** `{sha}` (SHA-256 of `{name}`).

**Where it goes**

| What | Where |
|---|---|
| Program | `%LOCALAPPDATA%\\VoiceToText\\app` |
| Python 3.13 (python.org, signed by the Python Software Foundation) | `%LOCALAPPDATA%\\VoiceToText\\python` |
| Recordings, transcripts, tutorials | `%LOCALAPPDATA%\\VoiceToText\\app\\data` |
| Speech models | `%USERPROFILE%\\.cache\\huggingface\\hub` |
| Face model for the blur | `%LOCALAPPDATA%\\tutorialize-fa` |
| Start at sign-in | `HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`, value `VoiceToTextRecorder` |
| Desktop and Start menu shortcut | `tutorialize-fa` |

**Hosts the installer reaches:** `www.python.org`, `pypi.org`, `files.pythonhosted.org`,
`huggingface.co` and its file CDN, `github.com` (face model). Every file is checked against a SHA-256
pinned in this package; a mismatch stops the install. Afterwards only the update check:
`api.github.com` and `objects.githubusercontent.com`.

**Endpoint protection.** The recorder behaves the way monitoring software does: it installs
low-level keyboard and mouse hooks (to know that a click or a key happened, never which key), takes
screenshots, and starts at sign-in. Expect your EDR to flag it unless allowed. Allow by path:
`%LOCALAPPDATA%\\VoiceToText\\python\\python.exe`, `pythonw.exe`, and the scripts
`capture.py`, `tray.pyw`, `app.py` under `%LOCALAPPDATA%\\VoiceToText\\app`.

**Windows OCR.** Packing reads the screens with Windows' own OCR. Turkish must be installed as an
OCR language (the installer reports what is present); an administrator adds it with
`Add-WindowsCapability -Online -Name "Language.OCR~~~tr-TR~0.0.1.0"`.
"""


def add_tree(z, src, arc):
    for p in sorted(src.rglob("*")):
        if p.is_file() and not (set(p.relative_to(src).parts) & SKIP):
            z.write(p, f"{arc}/{p.relative_to(src).as_posix()}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    offline = "--offline" in sys.argv
    DIST.mkdir(exist_ok=True)
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    name = f"VoiceToText-{version}{'-offline' if offline else ''}.zip"
    target = DIST / name
    key = update_key()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        if key:
            z.writestr("update-key.txt", key)
        else:
            print("no UPDATE_KEY in .env: this package will never look for updates")
        for f in APP_FILES:
            z.write(ROOT / f, f"app/{f}")
        for d in APP_DIRS:
            add_tree(z, ROOT / d, f"app/{d}")
        for f in ("install.ps1", "uninstall.ps1"):
            z.write(HERE / f, f)
        z.write(ROOT / "requirements-client.txt", "requirements-client.txt")
        for w in sorted((HERE / "wheels").glob("*.whl")):  # PyPI has these only as source (lock.py)
            z.write(w, f"wheels/{w.name}")
        z.writestr("install.cmd", '@powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*\r\n')
        if offline:
            stage = DIST / "offline-stage"
            shutil.rmtree(stage, ignore_errors=True)
            (stage / "wheels").mkdir(parents=True)
            subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--require-hashes",
                            "--only-binary=:all:", "--python-version", "3.13", "--platform", "win_amd64",
                            "--find-links", str(HERE / "wheels"),
                            "-r", str(ROOT / "requirements-client.txt"), "-d", str(stage / "wheels")], check=True)
            add_tree(z, stage / "wheels", "offline/wheels")
            # Python, pip and the face model, at the very files and hashes install.ps1 pins
            pins = dict(re.findall(r"^\$(\w+) = '([^']+)'", (HERE / "install.ps1").read_text(encoding="utf-8"), re.M))
            ver = pins["PY_VER"]
            for name_, url, sha, sub in (
                    (f"python-{ver}-embed-amd64.zip", f"https://www.python.org/ftp/python/{ver}/python-{ver}-embed-amd64.zip",
                     pins["PY_SHA"], "python"),
                    (pins["PIP_WHL"], pins["PIP_URL"], pins["PIP_SHA"], "python")):
                dst = stage / sub / name_
                dst.parent.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(url, dst)
                if sha256(dst) != sha:
                    sys.exit(f"{name_}: hash differs from install.ps1; not packed")
                z.write(dst, f"offline/{sub}/{name_}")
            face = Path(os.environ["LOCALAPPDATA"]) / "tutorialize-fa" / "face_detection_yunet_2023mar.onnx"
            if face.exists() and sha256(face) == pins["FACE_SHA"]:
                z.write(face, f"offline/models/{face.name}")
            hub = Path.home() / ".cache" / "huggingface" / "hub"
            for repo in ("models--mobiuslabsgmbh--faster-whisper-large-v3-turbo", "models--Systran--faster-whisper-small"):
                if (hub / repo).is_dir():
                    add_tree(z, hub / repo, f"offline/models/hub/{repo}")
                else:
                    print(f"offline: {repo} is not in this machine's cache; the client downloads it on first use")
            shutil.rmtree(stage, ignore_errors=True)
    digest = sha256(target)
    readme = README.replace("{sha}", digest).replace("{name}", name)
    (DIST / f"{target.stem}-README-IT.md").write_text(readme, encoding="utf-8")
    print(f"{target}  {target.stat().st_size / 1e6:.1f} MB")
    print(f"sha256 {digest}")
    print(f"IT notes: {DIST / (target.stem + '-README-IT.md')}")


if __name__ == "__main__":
    main()
