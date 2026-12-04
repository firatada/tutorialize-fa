"""Updates from the public repository: the tray asks, a person clicks, install.ps1 does the rest.

A release is a GitHub release on REPO whose tag starts with TAG_PREFIX ("app-v0.2.0"). It carries the
package tools/dist/build.py makes (VoiceToText-<version>.zip), and the zip's SHA-256 in its notes;
tools/dist/release.py publishes both. The repository is public, so no key is needed (a key put in a
package was revoked by GitHub the moment it appeared on GitHub). The installer leaves
<install>\\update-from.txt naming the repository; without it (this development folder, or IT deleted
it) nothing is ever checked, and the program reaches nothing after installation. The development folder
only previews (PREVIEW, below).

The update itself is the installer of the new version run over the old one: it closes the tray, the
recorder and the server, copies the program over (data is never touched), brings the packages to
the versions it pins and starts the tray again. One way in, whether it is the first install or the
tenth update.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent   # <install>\app
INSTALL = ROOT.parent                     # <install>
TAG_PREFIX = "app-v"
API = "https://api.github.com"
AGENT = "voice-to-text-updater"


def current():
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def version_key(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


# The development folder is never updated (git brings its code, and release.py raises its VERSION), so
# it can only preview what an installed copy is shown: with PREVIEW naming the repository (the owner's
# machine), a release newer than SEEN is announced exactly as to a customer, and choosing Update only
# moves SEEN on. Both files are under data/, so they never leave this machine.
PREVIEW = ROOT / "data" / "update-preview.txt"
SEEN = ROOT / "data" / "update-preview-seen.txt"


def installed(target=INSTALL):
    """Whether target is an installed copy (its own Python beside the app), not a development folder."""
    return (Path(target) / "python" / "pythonw.exe").is_file()


def previewing(target=INSTALL):
    return Path(target) == INSTALL and not installed(target)


def _read(path):
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def source(target=INSTALL):
    """The repository updates come from, or None: then updates are off."""
    return _read(PREVIEW if previewing(target) else Path(target) / "update-from.txt")


def seen(version):
    """The development folder's preview: the person chose Update on this version."""
    SEEN.write_text(version, encoding="utf-8")


def _open(url, accept="application/vnd.github+json", timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url, headers={
        "Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": AGENT}), timeout=timeout)


def check(target=INSTALL):
    """The newest release above the installed version, as {"version", "asset", "name", "sha256"}, or
    None when there is none, or updates are off."""
    repo = source(target)
    if not repo:
        return None
    with _open(f"{API}/repos/{repo}/releases?per_page=50") as r:
        releases = json.load(r)
    best = None
    for rel in releases:
        tag = rel.get("tag_name") or ""
        if rel.get("draft") or rel.get("prerelease") or not tag.startswith(TAG_PREFIX):
            continue
        zips = [a for a in rel.get("assets", []) if a["name"].endswith(".zip")]
        sha = re.search(r"\b[0-9a-f]{64}\b", rel.get("body") or "")
        if not zips or not sha:
            continue
        found = {"version": tag[len(TAG_PREFIX):], "asset": zips[0]["browser_download_url"], "name": zips[0]["name"],
                 "sha256": sha.group(0)}
        if best is None or version_key(found["version"]) > version_key(best["version"]):
            best = found
    have = (_read(SEEN) or current()) if previewing(target) else current()
    if best and version_key(best["version"]) > version_key(have):
        return best
    return None


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def install(found, target=INSTALL, start=True, register=True):
    """Download the release, check its hash, unpack it and start its installer over this install.
    Returns once the installer has started; the installer then closes this tray. A file that does
    not match its hash is deleted and nothing is run."""
    target = Path(target)
    if not installed(target):  # a development folder: its parent is no install
        raise RuntimeError("this is not an installed copy, so nothing was changed")
    downloads = target / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    part = downloads / (found["name"] + ".part")
    with _open(found["asset"], accept="application/octet-stream", timeout=120) as r, \
            open(part, "wb") as f:
        shutil.copyfileobj(r, f)
    got = _sha256(part)
    if got != found["sha256"]:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"the downloaded package does not match its published hash ({got[:12]}…); nothing was installed")
    package = downloads / found["name"]
    os.replace(part, package)
    unpacked = downloads / f"update-{found['version']}"
    shutil.rmtree(unpacked, ignore_errors=True)
    with zipfile.ZipFile(package) as z:
        z.extractall(unpacked)
    (downloads / "updated-to.txt").write_text(found["version"], encoding="utf-8")
    # The installer stops on any error; whatever happens, the tray is started again afterwards, so a
    # failed update never leaves the person without the recorder.
    t = str(target).replace("'", "''")
    script = str(unpacked / "install.ps1").replace("'", "''")
    no_start = (" -NoStart" if not start else "") + (" -NoRegister" if not register else "")  # a test install
    restart = "" if not start else (
        f"if (-not (Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -and "
        f"$_.CommandLine.Contains('{t}') -and $_.CommandLine -match 'tray\\.pyw' }})) {{ "
        f"Start-Process -FilePath '{t}\\python\\pythonw.exe' -ArgumentList '\"{t}\\app\\tray.pyw\"' "
        f"-WorkingDirectory '{t}\\app' }}")
    command = (f"try {{ & '{script}' -NoModels -Target '{t}'{no_start} }}\r\n"
               f"catch {{ Write-Output ('update failed: ' + $_.Exception.Message) }}\r\n{restart}\r\n")
    # a file, not -Command, and named relative to its folder: a command line loses every non-ASCII
    # letter (a user folder like Gökhan); Windows PowerShell reads a script as UTF-8 only with the BOM
    runner = downloads / "run-update.ps1"
    runner.write_text(command, encoding="utf-8-sig")
    log = open(downloads / "update.log", "a", encoding="utf-8")
    log.write(f"\n--- update to {found['version']}\n")
    log.flush()
    return subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", runner.name],
        cwd=downloads, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True,
        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def finished(target=INSTALL):
    """After a restart: (version asked for, whether it is now installed), once; None otherwise."""
    marker = Path(target) / "downloads" / "updated-to.txt"
    try:
        wanted = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    marker.unlink(missing_ok=True)
    return wanted, current() == wanted
