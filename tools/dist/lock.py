"""Write requirements-client.txt: the packages a client machine installs, every one at the version
installed and tested on this machine, each with the SHA-256 of its Windows x64 / Python 3.13 wheel.

  python tools/dist/lock.py

pip resolves the set without downloading a wheel (--dry-run --report reads PyPI's metadata only),
constrained to `pip freeze` of this machine, so the client gets what was tested here and not
whatever is newest the day it installs. install.ps1 then refuses any file whose hash differs.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Wheels built here for the few packages PyPI has only as source (proxy_tools, which pywebview needs):
# shipped inside the package (build.py), pinned like every other file.
WHEELS = Path(__file__).resolve().parent / "wheels"
# What the client runs: the recorder, the tray, the server and transcription, the packing step
# (OCR runs through Windows itself; the face blur needs OpenCV). No speaker model, no Codex, no
# ffmpeg: a client never writes a lesson and never cuts a video.
TOP = ["faster-whisper", "flask", "pystray", "PyAudioWPatch", "pillow", "numpy", "opencv-python-headless",
       "pywebview"]  # the recorder panel: without it a client has the tray menu and no meeting recorder


def installed(name):
    import importlib.metadata as m
    return m.version(name)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "req.in").write_text("\n".join(f"{n}=={installed(n)}" for n in TOP) + "\n", encoding="utf-8")
        freeze = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout
        (tmp / "c.txt").write_text("\n".join(l for l in freeze.splitlines() if "==" in l) + "\n", encoding="utf-8")
        subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed",
                        "--only-binary=:all:", "--python-version", "3.13", "--platform", "win_amd64",
                        "--target", str(tmp / "none"), "--report", str(tmp / "r.json"),
                        "--find-links", str(WHEELS),
                        "-r", str(tmp / "req.in"), "-c", str(tmp / "c.txt"), "--quiet"], check=True)
        report = json.loads((tmp / "r.json").read_text(encoding="utf-8"))
    lines = ["# The client install: every package at the version tested on the build machine, each with the",
             "# hash of its Windows x64 / Python 3.13 wheel. install.ps1 refuses any file whose hash differs.",
             "# Made by tools/dist/lock.py; run it again after changing what the client needs."]
    for i in sorted(report["install"], key=lambda i: i["metadata"]["name"].lower()):
        m, h = i["metadata"], i["download_info"]["archive_info"]["hashes"]["sha256"]
        lines.append(f"{m['name']}=={m['version']} --hash=sha256:{h}")
    (ROOT / "requirements-client.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines) - 3} packages pinned in requirements-client.txt")


if __name__ == "__main__":
    main()
