#!/bin/sh
# Check and install what tutorialize-fa needs on macOS and Linux. One line per item:
#   ok | installed | missing (check mode) | needs you: <why> | optional: <why> (does not fail the run)
# Idempotent: a second run changes nothing. Exit code 0 when every item is usable, 1 otherwise.
#   setup.sh --check   report only, change nothing
#   setup.sh           install what is missing (Homebrew on macOS; Linux prints the command)
# On-screen text recognition (OCR) uses Windows OCR and is skipped here.

CHECK=0
[ "$1" = "--check" ] && CHECK=1
BAD=0
OS=$(uname -s)

say() {
  printf '%-14s %s\n' "$1:" "$2"
  case "$2" in ok*|installed*|optional*) ;; *) BAD=1 ;; esac
}
has() { command -v "$1" >/dev/null 2>&1; }

# Python 3 (report only)
PY=""
for c in python3 python; do
  if has "$c" && "$c" --version 2>&1 | grep -q '^Python 3\.'; then PY=$c; break; fi
done
if [ -n "$PY" ]; then
  say python "ok ($($PY --version 2>&1))"
elif [ "$OS" = Darwin ]; then
  say python "needs you: Python 3 is missing; install it with: brew install python"
else
  say python "needs you: Python 3 is missing; install it with your package manager, e.g. sudo apt install python3"
fi

# Pillow (key frame contact sheets, crop and blur)
pil() { "$PY" -c 'import PIL; print(PIL.__version__)' 2>/dev/null; }
if [ -z "$PY" ]; then
  say pillow "needs you: install Python 3 first"
elif V=$(pil) && [ -n "$V" ]; then
  say pillow "ok ($V)"
elif [ $CHECK = 1 ]; then
  say pillow missing
else
  "$PY" -m pip install --user --quiet Pillow >/dev/null 2>&1
  if [ "$OS" = Darwin ] && ! pil >/dev/null && has brew; then brew install pillow >/dev/null 2>&1; fi
  if V=$(pil) && [ -n "$V" ]; then say pillow "installed ($V)"
  elif [ "$OS" = Darwin ]; then say pillow "needs you: brew install pillow (or: $PY -m pip install --user Pillow)"
  else say pillow "needs you: sudo apt install python3-pil (or: $PY -m pip install --user Pillow)"; fi
fi

# face detection (optional: OpenCV and the YuNet model, for pii.py; without it faces are left to the
# visual check)
FACE_URL=https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
FACE_SHA=8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
FACE_FILE="$HOME/.cache/tutorialize-fa/face_detection_yunet_2023mar.onnx"
cv() { "$PY" -c "import cv2; assert hasattr(cv2, 'FaceDetectorYN'); print(cv2.__version__)" 2>/dev/null; }
model_ok() {
  [ -f "$FACE_FILE" ] || return 1
  S=$( (shasum -a 256 "$FACE_FILE" 2>/dev/null || sha256sum "$FACE_FILE") | cut -d' ' -f1)
  [ "$S" = "$FACE_SHA" ]
}
if [ -z "$PY" ]; then
  say faces "optional: install Python 3 first (face detection off)"
else
  CV=$(cv); HOW=ok
  if [ -z "$CV" ] && [ $CHECK = 0 ]; then "$PY" -m pip install --user --quiet opencv-python-headless >/dev/null 2>&1; CV=$(cv); HOW=installed; fi
  if [ -n "$CV" ] && ! model_ok && [ $CHECK = 0 ]; then
    mkdir -p "$(dirname "$FACE_FILE")"
    curl -fsSL "$FACE_URL" -o "$FACE_FILE" 2>/dev/null
    model_ok || rm -f "$FACE_FILE"
    HOW=installed
  fi
  if [ -n "$CV" ] && model_ok; then say faces "$HOW (OpenCV $CV, YuNet model)"
  elif [ $CHECK = 1 ]; then say faces "optional: missing (face detection off; setup installs OpenCV with pip --user and a 230 KB model)"
  elif [ -z "$CV" ]; then say faces "optional: $PY -m pip install --user opencv-python-headless failed (face detection off)"
  else say faces "optional: the face model did not download from $FACE_URL (face detection off)"; fi
fi

# ffmpeg and yt-dlp (the watch plugin needs both)
for tool in ffmpeg yt-dlp; do
  if has "$tool"; then say "$tool" ok; continue; fi
  if [ $CHECK = 1 ]; then say "$tool" missing; continue; fi
  if [ "$OS" = Darwin ]; then
    if ! has brew; then say "$tool" "needs you: Homebrew is missing; install it from https://brew.sh, then run setup again"; continue; fi
    brew install "$tool" >/dev/null 2>&1
    if has "$tool"; then say "$tool" "installed (brew)"; else say "$tool" "needs you: brew install $tool failed; run it in a terminal to see why"; fi
  elif [ "$tool" = ffmpeg ]; then
    say "$tool" "needs you: sudo apt install ffmpeg (or your distribution's package manager)"
  else
    say "$tool" "needs you: pipx install \"yt-dlp[default,curl-cffi]\" && pipx ensurepath"
  fi
done

# watch plugin (download, captions, transcription)
watch_plugin() {
  claude plugin list --json 2>/dev/null | "${PY:-python3}" -c '
import json, sys
try: items = json.load(sys.stdin)
except Exception: sys.exit(1)
for p in items:
    if p.get("id", "").startswith("watch@"):
        print(p["id"], p.get("version", ""), "enabled" if p.get("enabled") else "disabled", p.get("installPath", ""), sep="\t")
        break
' 2>/dev/null
}
if ! has claude; then
  say "watch plugin" "needs you: the claude CLI is not on PATH; in Claude Code run /plugin marketplace add bradautomates/claude-video, then /plugin install watch@claude-video"
else
  W=$(watch_plugin)
  HOW=ok
  if [ -z "$W" ] && [ $CHECK = 0 ]; then
    claude plugin marketplace add bradautomates/claude-video >/dev/null 2>&1
    claude plugin install watch@claude-video --scope user >/dev/null 2>&1
    W=$(watch_plugin)
    HOW="installed (active after /reload-plugins or a new session)"
  fi
  if [ -z "$W" ]; then
    if [ $CHECK = 1 ]; then say "watch plugin" missing; else say "watch plugin" "needs you: claude plugin install watch@claude-video failed; run it in a terminal to see why"; fi
  else
    ID=$(printf '%s' "$W" | cut -f1); VER=$(printf '%s' "$W" | cut -f2)
    STATE=$(printf '%s' "$W" | cut -f3); DIR=$(printf '%s' "$W" | cut -f4)
    WS="$DIR/skills/watch/scripts/setup.py"
    if [ "$STATE" != enabled ]; then
      say "watch plugin" "needs you: $ID is installed but disabled; enable it with: claude plugin enable $ID"
    elif [ -n "$PY" ] && [ -f "$WS" ]; then
      # the plugin's own preflight: silent and exit 0 when its binaries are present
      OUT=$("$PY" "$WS" --check 2>&1); RC=$?
      if [ $RC != 0 ] && [ $CHECK = 0 ]; then OUT=$("$PY" "$WS" 2>&1); RC=$?; fi
      if [ $RC = 0 ]; then say "watch plugin" "$HOW ($ID $VER)"
      elif [ $CHECK = 1 ]; then say "watch plugin" "missing: its setup reports: $(echo $OUT)"
      else say "watch plugin" "needs you: its setup reports: $(echo $OUT)"; fi
    else
      say "watch plugin" "$HOW ($ID $VER)"
    fi
  fi
fi

say ocr "ok (skipped: Windows OCR only; the skill works from the transcript and the frames)"
exit $BAD
