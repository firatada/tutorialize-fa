"""Publish a new version, which every installed copy is then offered by its tray (updater.py).

  python tools/dist/release.py [patch|minor|major] [--notes "what changed"]

1. stops if a tracked file has uncommitted changes: a release is exactly a commit
2. raises VERSION (patch by default) and builds the package (build.py)
3. commits VERSION, tags it app-v<version>, pushes the branch and the tag
4. creates the GitHub release with the package attached and its SHA-256 in the notes

It pushes, so it runs only when the owner says to publish ("yayınla").
"""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "firatada/tutorialize-fa"
BRANCH = "app"
PREFIX = "app-v"


def run(*args, capture=False):
    r = subprocess.run(args, cwd=ROOT, check=True, text=True, capture_output=capture)
    return r.stdout.strip() if capture else None


def main():
    part = next((a for a in sys.argv[1:] if a in ("patch", "minor", "major")), "patch")
    notes = sys.argv[sys.argv.index("--notes") + 1] if "--notes" in sys.argv else ""
    if run("git", "status", "--porcelain", "--untracked-files=no", capture=True):
        sys.exit("Uncommitted changes in tracked files: commit them first, a release is exactly a commit.")
    if run("git", "rev-parse", "--abbrev-ref", "HEAD", capture=True) != BRANCH:
        sys.exit(f"Not on the {BRANCH} branch.")
    major, minor, patch = (int(x) for x in (ROOT / "VERSION").read_text(encoding="utf-8").strip().split("."))
    major, minor, patch = {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0),
                           "patch": (major, minor, patch + 1)}[part]
    version = f"{major}.{minor}.{patch}"
    (ROOT / "VERSION").write_text(version, encoding="ascii")
    run(sys.executable, str(ROOT / "tools" / "dist" / "build.py"))
    package = ROOT / "dist" / f"VoiceToText-{version}.zip"
    with zipfile.ZipFile(package) as z:
        if "update-from.txt" not in z.namelist():
            sys.exit("The package has no update-from.txt: installed copies could not update from it.")
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    run("git", "add", "VERSION")
    run("git", "commit", "-q", "-m", f"Release {version}")
    run("git", "tag", f"{PREFIX}{version}")
    run("git", "push", "-q", "origin", BRANCH, f"{PREFIX}{version}")
    body = f"{notes}\n\nsha256 {digest}".strip()
    run("gh", "release", "create", f"{PREFIX}{version}", str(package), "--repo", REPO,
        "--title", f"Voice to Text {version}", "--notes", body, "--target", BRANCH, "--latest=false")
    print(f"published {version}: {package.name}  sha256 {digest}")
    tell_tray()


def tell_tray():
    """This machine's tray looks for the new release now, not in up to 6 hours: the owner previews
    what customers are shown (updater.PREVIEW)."""
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenEventW.restype = ctypes.c_void_p
    h = k.OpenEventW(0x0002, False, "Local\\VoiceToText.Tray.CheckUpdates")
    if h:
        k.SetEvent(ctypes.c_void_p(h))
        k.CloseHandle(ctypes.c_void_p(h))


if __name__ == "__main__":
    main()
