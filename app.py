"""Voice to Text: local transcription server (Flask + faster-whisper).

Audio files and history live under data/. Nothing leaves this machine.
"""
import ctypes
import hashlib
import io
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sqlite3
import sys
import threading
import time
import traceback
import urllib.parse
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, request, send_file
from werkzeug.exceptions import HTTPException

import address
import writers

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
# The files are kept by kind, so a person can find them without the app: a recording that has a
# picture in data/recordings/video, one that is sound only in data/recordings/audio. OLD_AUDIO is
# where they all sat until 2026-10-28; a file still lying there plays, and the startup sweep files
# it, so nothing has to be moved by hand.
RECORDINGS = DATA / "recordings"
VIDEO, SOUND = RECORDINGS / "video", RECORDINGS / "audio"
OLD_AUDIO = DATA / "audio"
MEDIA_DIRS = (VIDEO, SOUND, OLD_AUDIO)
# Scratch, not a keeper: the decoded sound of a recording that is still being made, so the
# transcriber can read any part of it without decoding the media file again. Deleted with the job.
LIVE = DATA / "live"
# A lesson is the recording turned into a page you can read instead of watching it again. The page
# and its pictures live in LESSONS; the frames, the OCR and the UNBLURRED originals live in
# LESSON_WORK, which is deliberately not inside the lesson folder: copying a lesson can then never
# carry a person's data out with it.
LESSONS = DATA / "lessons"  # where tutorials made before the folder could be chosen still live
# Where a new tutorial goes unless the person picks another folder: their own `tutorials` folder,
# where the tutorialize-fa skill writes too. Not Documents: on this kind of machine Documents is
# OneDrive's, and a tutorial said to stay on this computer would be synced out of it.
LESSONS_DEFAULT = Path.home() / "tutorials"
LESSON_WORK = DATA / "lesson-work"
# The reader's own layer - their corrections to the cards and the notes they wrote themselves - is
# kept outside the lesson folder as well, for the opposite reason: a remake empties that folder, and
# a tutorial can be built again from the recording while a person's own words cannot.
LESSON_NOTES = DATA / "lesson-notes"
LESSON_TOOLS = ROOT / "tools" / "lesson"
# What the workday recorder (capture.py, under tray.pyw) leaves: one folder per session, with its
# frames, its events and its sound. A finished one becomes a recording here; its sound moves into
# SOUND like any other, its frames stay where they are until a lesson reads them or they expire.
SESSIONS = address.folder("workday sessions", "sessions")
SESSION_CHECK = 60             # how often the folder is looked at for finished sessions
SESSION_STALE = 10 * 60        # an unfinished session nobody has written to this long: its recorder died
SESSION_FRAMES_DAYS = 7        # a session nobody turned into a lesson keeps its frames this long
DB_PATH = DATA / "history.db"
HOST = address.HOST  # the port: address.take()
# The address a person sees. Every browser sends a *.localhost name to this machine without a hosts
# file; programs (the tray, the recorder) keep calling 127.0.0.1, which Windows' own resolver needs.
PAGE_HOST = address.PAGE_HOST
MOVED_PAGE = f"""<!doctype html><meta charset="utf-8"><title>Voice to Text</title><script>
var u = new URL(location.href); u.hostname = '{PAGE_HOST}';
try {{ var p = localStorage.getItem('vtt.options'); if (p) u.searchParams.set('prefs', p); }} catch (e) {{}}
location.replace(u.href);
</script>"""

# label, when to pick it, minutes of work per hour of audio (measured on this machine), listed in the UI
MODELS = {
    "large-v3-turbo": ("Best quality", "Noisy room, accents, technical words.", 45, True, "1.6 GB"),
    "small": ("Quick draft", "One clear voice in a quiet room.", 33, True, "0.5 GB"),
    "medium": ("Medium (old)", "Kept for older recordings; Best quality is both faster and better.", 95, False, "1.5 GB"),
}
NEMO_MINUTES_PER_HOUR = 7  # the separate speaker model: measured at 9x realtime, on top of the transcription
# Dictation (POST /api/dictate): another local app sends one short utterance and waits for its text.
# Whisper reads every clip as a 30 s window, so a 3 s clip costs nearly what 15 s does and the model
# size is the whole latency: `small` answered in 2.5-5 s here, `large-v3-turbo` in 13-20 s.
DICTATE_MODEL = "small"
DICTATE_BEAM = 1          # beam 5 cost 0.5-1.3 s more per clip for the same words
DICTATE_MAX_BYTES = 25 * 1024 * 1024
DICTATE_MAX_SECONDS = 300  # an utterance, not a recording: anything longer belongs in the history
QUICK_LANGUAGES = ["tr", "en"]
ACTIVE = ("recording", "queued", "loading", "processing", "speakers")
# A recording streams itself to this server while it is being made, so a browser or a machine that
# dies mid-meeting loses nothing, and so the transcript can be written while the meeting is still on.
LIVE_RATE = 16000         # the sample rate the transcriber reads, and the one the sidecar is written in
LIVE_MIN_TAIL = 25        # seconds of new sound before a pass is worth starting
LIVE_MAX_TAIL = 60        # a line still running at the end of this much sound is written anyway
LIVE_OVERLAP = 2          # seconds kept back when a pass found no speech at all
LIVE_POLL = 2.0           # how often the transcriber looks for more sound
LIVE_EDGE = 1.0           # a line ending this close to the end of the sound may be cut mid-word
LIVE_IDLE = 180           # no chunk for this long: the recorder is gone, close the recording
LIVE_CHECK = 15           # how often that is looked for
LIVE_WINDOW = 300         # seconds of sound one pass reads at most: a transcript behind the meeting
                          # catches up in steps the card can show, not in one pass of an hour
LIVE_LENGTH_EVERY = 5     # seconds between updates of the recording's length while it arrives
# Who writes the cards. Everything else in a lesson is deterministic; this one step needs a model, and
# the person picks whose (writers.py): Codex on their ChatGPT plan, or Claude / OpenRouter on a key.
LESSON_WRITERS = writers.LESSON_WRITERS
LESSON_WRITE_TIMEOUT = 3 * 3600  # a long meeting takes the writer over an hour; it is not hung
# A lost connection is waited out, never an error (mindmap background-jobs.md): the lesson goes back
# to the queue with this stage, and the worker takes it again once the writer's host answers.
LESSON_OFFLINE = "Waiting for the internet connection"
LESSON_TURNS = 12                # turns the writer gets: it ends its turn when it feels it has
                                 # reported, which on a long meeting is long before the page exists
OCR_BATCH = 400                  # frames read before the answers are appended: a lost run costs one batch
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # the server has no console of its own, so every
                                 # console child it starts would otherwise pop a window in the user's face
# What a resumed writer is told. Its own session comes back with it, so this says only what changed.
LESSON_RESUME = ("Carry on from where you stopped: the lesson is not finished, and the run was not "
                 "cancelled. Check what is already in the lesson folder before writing anything, "
                 "keep every card that is there, and finish the rest of the procedure, the personal "
                 "data pass included. Do not stop to report progress: there is nobody here to read "
                 "it, and you will only be asked the same thing again. The app builds the page "
                 "itself afterwards.")
# What a writer is told when its text came back with its letters lost. It is not a failure of the
# lesson: the cards are there, the characters are not, and only the writer can say them again.
LESSON_FIX = ("Some of the text you wrote has lost its letters: a Turkish character came out as '?' "
              "(you wrote 'tan?mlay?p' where the word is 'tanımlayıp'). It is in: {where}. This "
              "happens when non-ASCII text is passed on a PowerShell command line, which this "
              "machine encodes in its own code page. Write those strings again, correctly, and put "
              "them there with Python: write the text into a .py file with your editor and run it, "
              "never through powershell -Command. Then carry on with the rest of the procedure.")
MANGLED = re.compile(r"\w\?\w|\?[a-zçğıöşü]")  # a '?' inside a word is a letter that did not survive
# A meeting hands out work, and that is what the reader comes back for, so the page is not finished
# until it says who has to do what - including the people who were only talked about.
LESSON_ACTIONS = ("The lesson has no `actions`. Add the top-level actions array the skill describes: "
                  "every task somebody took on or was given in this meeting, including tasks for "
                  "people who were not in it. Take them only from what was said, never invent an "
                  "owner, a task or a date, and if the meeting produced none write an empty array. "
                  "Change nothing else; the cards are finished.")
# The thing a call loses first. Nobody repeats a point they made in passing, and nothing in the
# meeting marks it, so it has to be looked for on purpose or it is gone with the recording.
LESSON_OBSERVATIONS = (
    "The lesson has no `observations`. Add the top-level observations array the skill describes: "
    "every point somebody raised that nobody took on as a task - a risk, a gap, a suggestion or a "
    "way of working - each with who said it, its kind (risk | gap | suggestion | method), the time "
    "they said it and what it was, in both languages. A clarifying question is not one; the point "
    "the asker made when the answer came back may be. Take them only from what was said, and if "
    "the meeting produced none write an empty array. Change nothing else; the cards are finished.")
# speaker_count: 0 or 1 = one person and no speaker model, anything else = run the model.
# "off" is the old name for 1, and the numbers are what older recordings were saved with: the model
# counts the people itself and cannot be told, so a number now means no more than "detect them".
SPEAKER_CHOICES = {"1": 1, "off": 1, "auto": None, **{str(n): n for n in range(2, 9)}}
SPEAKER_LETTERS = "XYZWVUTS"
# our own recorder pans the two sources apart (mic left, computer sound right), so which of them a
# line came from is read off the file instead of being guessed by a model
SOURCE_MAP = "mic:left,system:right"
SOURCE_NAMES = ("Me", "Other side")
SOURCE_PAN = 0.55         # equal-power panning, the value the recorder in static/app.js uses
# Panning turns the other source down, it does not take it away: 9 dB down is still perfectly clear
# to a model, which would put it back to separating everybody. This is how much of a source lands on
# its quiet channel, and subtracting it leaves one side alone.
SOURCE_BLEED = math.tan(math.pi / 4 * (1 - SOURCE_PAN))
LEVEL_BIN = 0.05          # seconds per level bucket
SOURCE_MARGIN_DB = 2.5    # how much louder one channel must be before it decides a line
# NVIDIA's diarizer, run as its own CPU binary (no torch, no Python): the only speaker model.
# The segment-embed-cluster chain it replaced is gone rather than kept as a fallback: a second
# pipeline that runs only when the first is missing is a second set of answers nobody is watching,
# and this one needed a speaker count the interface no longer asks for. Missing binary, missing
# labels, said out loud. The preset matters: the default one is a low-latency streaming config
# that runs SLOWER than realtime, v3-offline runs at about 9x.
NEMO_EXE = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "NeMoSpeech" / "bin" / "nemo-speech.exe"
NEMO_PRESET = "v3-offline"
AUDIO_CHUNK = 4 * 1024 * 1024  # max bytes per ranged audio response
INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}

for _dir in (VIDEO, SOUND, LIVE, LESSONS, LESSON_WORK, LESSON_NOTES):
    _dir.mkdir(parents=True, exist_ok=True)
if sys.stdout is None:  # started via pythonw: no console, log to a file instead
    sys.stdout = sys.stderr = open(DATA / "server.log", "a", encoding="utf-8", buffering=1)


def model_downloaded(name):
    """Whether the weights are already in the HuggingFace cache, so the UI only warns about a
    download that is actually going to happen."""
    hub = Path.home() / ".cache" / "huggingface" / "hub"
    return any(d.is_dir() and d.name.endswith(f"faster-whisper-{name}") for d in hub.glob("models--*"))


def language_codes():
    """Whisper's own language list (99), cached after the first call."""
    if not _languages:
        try:
            from faster_whisper.tokenizer import _LANGUAGE_CODES
            _languages.update(_LANGUAGE_CODES)
        except Exception:
            _languages.update(QUICK_LANGUAGES)
    return _languages


_languages = set()


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


@contextmanager
def db():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with db() as c:
        c.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS recordings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                original_name TEXT NOT NULL,
                file_name TEXT,
                created_at TEXT NOT NULL,
                duration REAL,
                language TEXT NOT NULL,
                detected_language TEXT,
                model TEXT NOT NULL,
                status TEXT NOT NULL,
                progress REAL NOT NULL DEFAULT 0,
                error TEXT,
                started_at TEXT,
                finished_at TEXT,
                speaker_count INTEGER,        -- 0 off, NULL auto, N exactly N speakers
                speaker_names TEXT,           -- JSON: speaker index -> display name
                job TEXT NOT NULL DEFAULT 'transcribe'
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS lessons (
                recording_id INTEGER PRIMARY KEY,
                session TEXT,           -- the writer's own session, so a broken run carries on
                pid INTEGER,            -- the writer process, to be killed if it outlives this server
                status TEXT NOT NULL,   -- queued | preparing | writing | building | done | error
                stage TEXT,             -- what is happening now, in the words the card shows
                progress REAL NOT NULL DEFAULT 0,
                error TEXT,
                writer TEXT NOT NULL,   -- which engine wrote the cards
                coverage TEXT,          -- "2520/2520": how much of the transcript a step covers
                cards INTEGER,
                created_at TEXT NOT NULL,
                finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS segments (
                recording_id INTEGER NOT NULL,
                idx INTEGER NOT NULL,
                start REAL NOT NULL,
                "end" REAL NOT NULL,
                text TEXT NOT NULL,
                original_text TEXT,  -- the model's text, set only once a person has revised the line
                speaker INTEGER,     -- speaker index from diarization, NULL when not detected
                hidden INTEGER NOT NULL DEFAULT 0,  -- out of the transcript and skipped in playback; the file keeps it
                PRIMARY KEY (recording_id, idx)
            );
        """)
        seg_cols = {r["name"] for r in c.execute("PRAGMA table_info(segments)")}
        if "original_text" not in seg_cols:
            c.execute("ALTER TABLE segments ADD COLUMN original_text TEXT")
        if "speaker" not in seg_cols:
            c.execute("ALTER TABLE segments ADD COLUMN speaker INTEGER")
        if "hidden" not in seg_cols:
            c.execute("ALTER TABLE segments ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
        les_cols = {r["name"] for r in c.execute("PRAGMA table_info(lessons)")}
        for col, decl in (("session", "TEXT"), ("pid", "INTEGER"),
                          ("blur", "INTEGER NOT NULL DEFAULT 1"),  # 0: the person turned the blur off
                          ("out_dir", "TEXT")):  # the tutorial's own folder; NULL = LESSONS/<id>
            if col not in les_cols:
                c.execute(f"ALTER TABLE lessons ADD COLUMN {col} {decl}")
        rec_cols = {r["name"] for r in c.execute("PRAGMA table_info(recordings)")}
        for col, decl in (("speaker_count", "INTEGER"), ("speaker_names", "TEXT"),
                          ("has_video", "INTEGER"), ("has_audio", "INTEGER"), ("source_map", "TEXT"),
                          ("split_mic", "INTEGER NOT NULL DEFAULT 0"),
                          ("split_far", "INTEGER NOT NULL DEFAULT 0"),
                          # live: the file is still being written by the recorder in the browser.
                          # live_transcribe: write the transcript while that is going on.
                          ("live", "INTEGER NOT NULL DEFAULT 0"),
                          ("live_transcribe", "INTEGER NOT NULL DEFAULT 0"),
                          ("incident", "TEXT"),  # what went wrong on its own: interrupted, behind
                          ("job", "TEXT NOT NULL DEFAULT 'transcribe'"),
                          # capture: 'session' for the workday recorder's sessions, NULL otherwise;
                          # session_dir: that session's folder name under data/sessions
                          ("capture", "TEXT"), ("session_dir", "TEXT")):
            if col not in rec_cols:
                c.execute(f"ALTER TABLE recordings ADD COLUMN {col} {decl}")
        # A job interrupted by a shutdown or a restart goes back in the queue with the lines it
        # already wrote; run_job resumes after the last one instead of starting over.
        c.execute("UPDATE recordings SET status='queued' WHERE status IN ('loading','processing')")
        # speaker detection runs after the transcript exists, so only that step is redone
        c.execute("UPDATE recordings SET status='queued', progress=0, job='diarize' WHERE status='speakers'")
        c.execute("DELETE FROM recordings WHERE status='uploading'")  # upload cut off mid-save
        # A lesson interrupted mid-way goes back in the queue; every stage skips the work already on
        # disk (the frames and the OCR cost minutes, the cards cost a model run), so this is cheap.
        stale = c.execute("SELECT recording_id, pid FROM lessons "
                          "WHERE status IN ('preparing','writing','building')").fetchall()
        c.execute("UPDATE lessons SET status='queued' WHERE status IN ('preparing','writing','building')")
        # A recording that was still being written when this stopped: the browser, the app or the
        # machine went down mid-meeting. Everything that reached the disk is kept, which is the whole
        # point of streaming it here while it is made. Done before the rename sweep below, so the
        # file is probed and named like any other recording from here on.
        live = c.execute("SELECT id, status, file_name, live_transcribe FROM recordings WHERE live=1").fetchall()
    # Killing this server does not kill the writer it started: on Windows the child outlives it, and
    # a second writer on the same folder would fight the first over one lesson.json. The run is over
    # as far as anyone can tell, so the orphan goes before the work is picked up again.
    for row in stale:
        if row["pid"]:
            stop_writer(row["pid"])
    salvaged = [r["id"] for r in live if close_live(r["id"], "interrupted", row=r)]
    if salvaged:
        # Rewriting a cut-off recording into a proper file reads and writes the whole of it, which on
        # a gigabyte screen recording is a minute: not something to make the app wait for at startup.
        threading.Thread(target=repair_all, args=(salvaged,), daemon=True).start()
    for stale in LIVE.glob("*.pcm"):  # decoded sound of a job that is over: nothing reads it again
        stale.unlink(missing_ok=True)
    with db() as c:
        rows = c.execute("SELECT id, title, file_name, has_video, has_audio FROM recordings WHERE file_name IS NOT NULL").fetchall()
    for r in rows:  # the file is always named after the title and filed under its kind
        name, has_video = r["file_name"], r["has_video"]
        try:
            name = rename_audio(r["id"], r["title"], name)
        except OSError:
            traceback.print_exc()
        if has_video is None or r["has_audio"] is None:  # rows older than the columns learn it once
            kinds = probe_media(media_path(name))
            update(r["id"], **kinds)
            has_video = kinds["has_video"]
        try:
            shelve_media(name, has_video)
        except OSError:
            traceback.print_exc()  # open in a player; the next start files it
    with db() as c:
        videos = c.execute("SELECT id, file_name FROM recordings WHERE has_video=1 AND file_name IS NOT NULL "
                           "AND status NOT IN ('recording','queued','loading','processing','speakers')").fetchall()
    unindexed = [r["id"] for r in videos if index_at_end(media_path(r["file_name"]))]
    if unindexed:
        threading.Thread(target=index_up_front, args=(unindexed,), daemon=True).start()
    try:
        OLD_AUDIO.rmdir()  # empty once everything is filed: two folders to look in, not three
    except OSError:
        pass


def safe_stem(title):
    stem = INVALID_FILENAME.sub("_", title).strip()[:120].rstrip(". ")
    if not stem:
        return "recording"
    return f"{stem}_" if stem.upper() in RESERVED_NAMES else stem


def setting(key, default=None):
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    with db() as c:
        if value is None:
            c.execute("DELETE FROM settings WHERE key=?", (key,))
        else:
            c.execute("INSERT INTO settings (key, value) VALUES (?,?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def lessons_folder():
    """The folder new tutorials are made in: the person's choice, else LESSONS_DEFAULT."""
    return Path(setting("lessons_folder") or LESSONS_DEFAULT)


def lesson_out(rid):
    """Where this recording's tutorial is. Each tutorial keeps the folder it was made in, so choosing
    another folder later moves nothing that already exists."""
    with db() as c:
        row = c.execute("SELECT out_dir FROM lessons WHERE recording_id=?", (rid,)).fetchone()
    return Path(row["out_dir"]) if row and row["out_dir"] else LESSONS / str(rid)


def new_lesson_dir(title):
    """A folder of its own, named after the recording, inside the chosen folder. The name is folded
    to plain letters because the writer's shell commands carry it, and a command line can lose a
    Turkish letter on its way to a process."""
    import unicodedata
    stem = unicodedata.normalize("NFKD", safe_stem(title).replace("ı", "i").replace("İ", "I"))
    stem = stem.encode("ascii", "ignore").decode().strip() or "Tutorial"
    root = lessons_folder()
    root.mkdir(parents=True, exist_ok=True)
    return root / free_name(root, stem, "")


def save_folder():
    """The folder exports and downloads are written to, or None while none has been chosen: then the
    buttons stay ordinary browser links and the file lands in the browser's own Downloads folder,
    which is what this app did before. A browser cannot be told where to put a download, so the file
    is written here instead, by the server that already has it on this very machine."""
    chosen = setting("save_folder")
    return Path(chosen) if chosen else None


def ask_for_folder(start=None, title="Choose a folder"):
    """Open Windows' own Select Folder window (folder_dialog.py) and wait for an answer. Returns the
    folder, or None when it was cancelled. It runs as its own process so a window left open can be
    killed instead of wedging the server; the request thread waits, which is why the server is
    threaded."""
    exe = Path(sys.executable)
    exe = exe.with_name("python.exe") if exe.with_name("python.exe").exists() else exe
    try:
        done = subprocess.run([str(exe), str(ROOT / "folder_dialog.py"), title, str(start or "")],
                              capture_output=True, timeout=300, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        abort(409, "The folder window was left open. Close it and try again.")
    picked = done.stdout.decode("utf-8", "replace").strip()
    return Path(picked) if picked and Path(picked).is_dir() else None


def free_name(folder, stem, ext):
    """A name nothing in the folder holds yet: the browser's own `Foo (2).md`, never an overwrite."""
    name, n = stem + ext, 2
    while (folder / name).exists():
        name, n = f"{stem} ({n}){ext}", n + 1
    return name


def require_same_origin():
    """These routes name folders on this machine, so only this app's own page may ask for them. A
    browser always says where a request came from, so anything from another site is refused; a
    client that sends no such header is not a web page and so cannot be another site's doing."""
    if request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
        abort(403, "Only the Voice to Text page itself can do this")


def media_path(file_name):
    """Where this file actually is. Its kind decides the folder, but a file the startup sweep could
    not move (a player still had it open) or one moved by hand has to keep playing, so the name is
    looked for in every folder rather than computed from the row."""
    for d in MEDIA_DIRS:
        if (d / file_name).is_file():
            return d / file_name
    return SOUND / file_name


def shelve_media(file_name, has_video):
    """Move the file into the folder its kind belongs to. Both folders are on the same volume, so it
    is a rename and costs nothing even on a gigabyte."""
    src, dst = media_path(file_name), (VIDEO if has_video else SOUND) / file_name
    if src != dst and src.is_file():
        os.replace(src, dst)
    return dst


def audio_name_for(title, ext, current=None):
    """Free file name for a title, across both kind folders (a title is unique, whichever folder it
    is filed in); the file's own current name counts as free."""
    stem, n = safe_stem(title), 2
    name = stem + ext
    while any((d / name).exists() for d in MEDIA_DIRS) and name.lower() != (current or "").lower():
        name, n = f"{stem} ({n}){ext}", n + 1
    return name


def rename_audio(rid, title, file_name):
    """Rename the audio file to match the title. Raises OSError if the file is in use."""
    new_name = audio_name_for(title, Path(file_name).suffix, file_name)
    if new_name != file_name:
        src = media_path(file_name)
        src.rename(src.with_name(new_name))  # stays in its own folder: the title says nothing about kind
        update(rid, file_name=new_name, original_name=new_name)
    return new_name


def update(rid, **fields):
    cols = ", ".join(f"{k}=?" for k in fields)
    with db() as c:
        c.execute(f"UPDATE recordings SET {cols} WHERE id=?", (*fields.values(), rid))


# One shape for a recording wherever it is read, so a card never loses half its state because the
# row came back from an action instead of from the list.
RECORDING_COLUMNS = (
    "r.*, (SELECT COUNT(*) FROM segments s WHERE s.recording_id=r.id) AS segment_count, "
    "(SELECT COUNT(*) FROM segments s WHERE s.recording_id=r.id AND s.hidden=1) AS hidden_count, "
    # how far the written transcript reaches, which is not where the transcriber has read to: a
    # pass over the last window is written only when it ends, so the card can say both
    '(SELECT MAX(s."end") FROM segments s WHERE s.recording_id=r.id) AS written, '
    "l.status AS lesson_status, l.stage AS lesson_stage, l.progress AS lesson_progress, "
    "l.coverage AS lesson_coverage, l.cards AS lesson_cards, l.error AS lesson_error, "
    "l.writer AS lesson_writer, l.out_dir AS lesson_out"
)


def get_recording(rid):
    with db() as c:
        row = c.execute(f"SELECT {RECORDING_COLUMNS} FROM recordings r "
                        "LEFT JOIN lessons l ON l.recording_id=r.id WHERE r.id=?", (rid,)).fetchone()
    if not row:
        abort(404)
    return dict(row)


def purge_files(rid, file_name):
    with db() as c:
        c.execute("DELETE FROM segments WHERE recording_id=?", (rid,))
    if file_name:
        try:
            media_path(file_name).unlink(missing_ok=True)
        except OSError:
            pass  # still open by the worker; it purges again when it notices the cancel


# ---------------------------------------------------------------- worker

_wake = threading.Event()
_cancel = {}  # recording id -> audio file name, for jobs deleted while running
_stop = set()  # recording ids the user stopped: the loop breaks, the lines written stay
_model = {"name": None, "obj": None}


def threads():
    import os
    return max(1, (os.cpu_count() or 4) - 2)


def load_model(name):
    if _model["name"] != name:
        from faster_whisper import WhisperModel
        _model["obj"] = None  # free the previous one before loading the next
        _model["obj"] = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads())
        _model["name"] = name
    return _model["obj"]


# Dictation has its own copy of the quick model, beside the worker's. Sharing the worker's model
# would put a dictation behind whatever window the job is reading (one replica runs one call at a
# time, about 20 s per window for turbo), and swapping the worker's model would cost the job a
# reload. So the worker keeps its single model and its one-job-at-a-time order, and a dictation
# runs in its own request thread against its own copy: it never queues behind a job, it only shares
# the processor with it. Dictations themselves run one at a time.
_dictate = {"obj": None}
_dictate_lock = threading.Lock()


def dictate_model():
    with _dictate_lock:
        if _dictate["obj"] is None:
            from faster_whisper import WhisperModel
            _dictate["obj"] = WhisperModel(DICTATE_MODEL, device="cpu", compute_type="int8", cpu_threads=threads())
        return _dictate["obj"]


def dictate(data, language, prompt):
    """The text of one short utterance. Nothing is written: the bytes are read from memory and dropped."""
    from faster_whisper.audio import decode_audio
    audio = decode_audio(io.BytesIO(data), sampling_rate=16000)
    if len(audio) > DICTATE_MAX_SECONDS * 16000:
        raise OverflowError
    model = dictate_model()
    with _dictate_lock:
        segments, info = model.transcribe(
            audio, language=language, beam_size=DICTATE_BEAM, initial_prompt=prompt or None,
            vad_filter=True, vad_parameters=dict(min_silence_duration_ms=500),
            condition_on_previous_text=False, without_timestamps=True,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
    return text, info.language


def channel_levels(path, bin_s=LEVEL_BIN):
    """The loudness of each channel in small buckets. None when the file is not two-channel."""
    import av
    import numpy as np
    with av.open(str(path)) as cont:
        stream = next((st for st in cont.streams if st.type == "audio"), None)
        if stream is None or (stream.codec_context.channels or 1) < 2:
            return None
        rate = 16000
        per = max(1, int(bin_s * rate))
        rs = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
        buf = np.zeros((2, 0), dtype=np.float32)
        out = []

        def flush(buf):
            whole = buf.shape[1] // per
            if whole:
                block = buf[:, :whole * per].reshape(2, whole, per)
                out.append(np.sqrt((block ** 2).mean(axis=2)))
            return buf[:, whole * per:]

        for frame in cont.decode(stream):
            for piece in rs.resample(frame):
                a = piece.to_ndarray().astype(np.float32)
                if a.shape[0] == 1:
                    a = np.repeat(a, 2, axis=0)
                buf = np.concatenate([buf, a[:2]], axis=1)
                if buf.shape[1] >= per * 64:
                    buf = flush(buf)
        flush(buf)
    return np.concatenate(out, axis=1) if out else None


def source_sides(rid, path):
    """Which source each line came from: 0 the microphone, 1 this computer. A line the two channels
    disagree about by less than the margin (both sides talking, or neither) keeps the previous one.
    Returns None when the file cannot answer, so the caller falls back to the model."""
    import numpy as np
    try:
        levels = channel_levels(path)
    except Exception:
        traceback.print_exc()
        return None
    if levels is None or not levels.size:
        return None
    with db() as c:
        segs = c.execute('SELECT idx, start, "end" FROM segments WHERE recording_id=? ORDER BY idx', (rid,)).fetchall()
    sides, previous = {}, 0
    for s in segs:
        a = int(s["start"] / LEVEL_BIN)
        b = max(a + 1, int(s["end"] / LEVEL_BIN))
        window = levels[:, a:b]
        if not window.size:
            sides[s["idx"]] = previous
            continue
        # the loud half of the line decides it: the silence inside a sentence is equal on both
        # channels and would only pull the two together
        loud = np.argsort(window.sum(axis=0))[window.shape[1] // 2:]
        left, right = window[0, loud].mean(), window[1, loud].mean()
        gap = 20 * np.log10((left + 1e-9) / (right + 1e-9))
        if gap > SOURCE_MARGIN_DB:
            previous = 0
        elif gap < -SOURCE_MARGIN_DB:
            previous = 1
        sides[s["idx"]] = previous
    return sides


def label_sides(rid, sides):
    """Two sides, no model: the microphone is one speaker and this computer is the other."""
    with db() as c:
        c.executemany("UPDATE segments SET speaker=? WHERE recording_id=? AND idx=?",
                      [(side, rid, idx) for idx, side in sides.items()])
        rec = c.execute("SELECT speaker_names FROM recordings WHERE id=?", (rid,)).fetchone()
    given = json.loads(rec["speaker_names"] or "{}") if rec else {}
    used = sorted(set(sides.values()))
    names = {str(i): chosen_name(given, i) or SOURCE_NAMES[i] for i in used}
    update(rid, speaker_names=json.dumps(names, ensure_ascii=False), speaker_count=len(used))


def label_speakers(rid, rec, path):
    """Who said each line. The two recorded sources are separated by the channel they were put on,
    which is certain; the model runs only on a side the person said holds more than one voice, which
    is the one thing a channel cannot answer. Most often that is neither side, and nothing runs."""
    # read off the channels whenever our own recorder made the file, whatever was asked for and
    # whichever model would otherwise run: a source recorded apart is known, never guessed
    sides = source_sides(rid, path) if rec["source_map"] else None
    if sides:
        split = (bool(rec["split_mic"]), bool(rec["split_far"]))
        if any(split):
            diarize_sides(rid, sides, split)
        else:
            label_sides(rid, sides)
    elif rec["speaker_count"] not in (0, 1):
        diarize(rid)


class Turn:
    """One stretch of one speaker: what the model found, in the shape the mapping below reads."""
    __slots__ = ("start", "end", "speaker")

    def __init__(self, start, end, speaker):
        self.start, self.end, self.speaker = start, end, speaker


def nemo_turns(audio, rate):
    """Hand the samples to nemo-speech as a WAV and read back the turns it writes as RTTM. It cannot
    be told how many people to find, so what it finds is what there is."""
    if not NEMO_EXE.exists():
        raise RuntimeError("The speaker model is not installed, so no labels can be found. "
                           f"Expected it at {NEMO_EXE}.")
    import wave
    import numpy as np
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        wav, rttm = Path(tmp) / "in.wav", Path(tmp) / "out.rttm"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run([str(NEMO_EXE), "diarize", str(wav), "--device", "cpu",
                        "--preset", NEMO_PRESET, "--format", "rttm", "-o", str(rttm), "--force"],
                       check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        turns = []
        for line in io.open(rttm, encoding="utf-8"):
            f = line.split()
            if f and f[0] == "SPEAKER":
                turns.append(Turn(float(f[3]), float(f[3]) + float(f[4]), f[7]))
    turns.sort(key=lambda t: t.start)
    return turns


def diarize_sides(rid, sides, split):
    """Label each recorded source on its own channel. A side holding one voice takes that source's
    own name and costs nothing; a side the person says holds more is handed to the model alone, so
    one side's voices can never be merged into the other's, and the microphone's bleed of the far
    side is discarded with the lines that do not belong to it. Indices are grouped by side, the
    microphone first, so they stay the same whoever happens to speak first."""
    from faster_whisper.audio import decode_audio
    update(rid, status="speakers", progress=0)
    with db() as c:
        rec = c.execute("SELECT file_name, speaker_names FROM recordings WHERE id=?", (rid,)).fetchone()
        segs = c.execute('SELECT idx, start, "end" FROM segments WHERE recording_id=? ORDER BY idx', (rid,)).fetchall()
    if rec is None or not segs:
        return
    rate = 16000
    import numpy as np
    left, right = (np.asarray(ch) for ch in
                   decode_audio(str(media_path(rec["file_name"])), sampling_rate=rate, split_stereo=True))
    # undo the panning, so a side handed to the model really is that side and not the whole room
    # turned down: what the microphone picked up of the far side acoustically does stay, far below
    channels = (left - SOURCE_BLEED * right, right - SOURCE_BLEED * left)
    turns, done = {}, 0
    for side in (0, 1):
        if not split[side]:
            continue
        turns[side] = nemo_turns(channels[side], rate)
        done += 1
        update(rid, progress=done / sum(split))

    order, speaker_of, talk = {}, {}, {}
    for side in (0, 1):
        previous = None
        for s in segs:
            if sides.get(s["idx"], 0) != side:
                continue
            key = 0  # a side holding one voice is one speaker, and so is one nothing was found on
            if side in turns:
                best, overlap = None, 0.0
                for t in turns[side]:
                    if t.start >= s["end"]:
                        break
                    shared = min(s["end"], t.end) - max(s["start"], t.start)
                    if shared > overlap:
                        best, overlap = t.speaker, shared
                if best is not None:
                    key = best
                elif previous is not None:
                    key = previous  # a line with no detected turn continues the current speaker
            previous = key
            order.setdefault((side, key), len(order))
            speaker_of[s["idx"]] = order[(side, key)]
            talk[(side, key)] = talk.get((side, key), 0) + (s["end"] - s["start"])

    # the voice that speaks most on a side is that source itself; anything else on it is a guest
    own = {side: order[max((k for k in order if k[0] == side), key=lambda k: talk[k])]
           for side in (0, 1) if any(k[0] == side for k in order)}
    given = json.loads(rec["speaker_names"] or "{}")  # keep names the user already gave
    names, guest = {}, 0
    for key, i in sorted(order.items(), key=lambda kv: kv[1]):
        if i == own[key[0]]:
            names[str(i)] = chosen_name(given, i) or SOURCE_NAMES[key[0]]
        else:
            names[str(i)] = chosen_name(given, i) or default_speaker_name(guest)
            guest += 1
    with db() as c:
        c.executemany("UPDATE segments SET speaker=? WHERE recording_id=? AND idx=?",
                      [(i, rid, idx) for idx, i in speaker_of.items()])
    update(rid, speaker_names=json.dumps(names, ensure_ascii=False), speaker_count=len(order))


def diarize(rid):
    """Label every transcript line with a speaker index, ordered by who speaks first. This is the
    path for a file we did not record ourselves: one signal, and the model has to find everyone in
    it. Our own recordings go through diarize_sides, which reads the sources off the channels."""
    from faster_whisper.audio import decode_audio
    update(rid, status="speakers", progress=0)
    with db() as c:
        rec = c.execute("SELECT file_name, speaker_names FROM recordings WHERE id=?", (rid,)).fetchone()
        segs = c.execute('SELECT idx, start, "end" FROM segments WHERE recording_id=? ORDER BY idx', (rid,)).fetchall()
    if rec is None or not segs:
        return
    rate = 16000
    audio = decode_audio(str(media_path(rec["file_name"])), sampling_rate=rate)
    turns = nemo_turns(audio, rate)
    order, rows, previous = {}, [], None
    for s in segs:
        best, overlap = None, 0.0
        for t in turns:
            if t.start >= s["end"]:
                break
            shared = min(s["end"], t.end) - max(s["start"], t.start)
            if shared > overlap:
                best, overlap = t.speaker, shared
        if best is None:
            speaker = previous  # a line with no detected turn continues the current speaker
        else:
            speaker = order.setdefault(best, len(order))
        previous = speaker
        rows.append((speaker, rid, s["idx"]))
    given = json.loads(rec["speaker_names"] or "{}")  # keep names the user already gave
    names = {str(i): chosen_name(given, i) or default_speaker_name(i) for i in range(len(order))}
    with db() as c:
        c.executemany("UPDATE segments SET speaker=? WHERE recording_id=? AND idx=?", rows)
    update(rid, speaker_names=json.dumps(names, ensure_ascii=False), speaker_count=len(order))


def label_single(rid):
    """One person is still a speaker: every line gets index 0 so the name is there to be edited."""
    with db() as c:
        c.execute("UPDATE segments SET speaker=0 WHERE recording_id=?", (rid,))
        rec = c.execute("SELECT speaker_names FROM recordings WHERE id=?", (rid,)).fetchone()
    names = json.loads(rec["speaker_names"] or "{}") if rec else {}
    name = names.get("0") or default_speaker_name(0)  # a name already given is kept
    update(rid, speaker_names=json.dumps({"0": name}, ensure_ascii=False))


def default_speaker_name(i):
    return SPEAKER_LETTERS[i] if i < len(SPEAKER_LETTERS) else f"Speaker {i + 1}"


def chosen_name(names, i):
    """A name the person actually typed, or nothing. The names we hand out ourselves stand for the
    slot and not for a person, so they must not follow an index that now means somebody else: a
    re-run with a different answer re-orders the indices, and "Other side" would end up on the
    person sitting next to the microphone."""
    name = names.get(str(i))
    if not name or name in SOURCE_NAMES or name in SPEAKER_LETTERS:
        return None
    return None if re.fullmatch(r"Speaker \d+", name) else name


# ------------------------------------------------- a recording that is still being made

_live = {}       # recording id -> when its last chunk arrived; the only "is more sound coming" there is
_live_seq = {}   # recording id -> the next chunk number expected, so a lost one cannot pass silently
_chunk_lock = threading.Lock()  # the server is threaded: two chunks must never interleave in a file


class GrowingFile(io.RawIOBase):
    """The file as a live stream: where the sound written so far ends it waits instead of saying EOF,
    so a single demuxer can follow a recording that is still being written. It says EOF only once
    nothing more is coming, which is what lets the container close cleanly at the end."""

    def __init__(self, path, done, wait=0.25):
        self.f = open(path, "rb")
        self.done, self.wait = done, wait

    def readable(self):
        return True

    def readinto(self, b):
        while True:
            n = self.f.readinto(b)
            if n or self.done():
                return n
            time.sleep(self.wait)

    def close(self):
        self.f.close()
        super().close()


def live_pcm(rid):
    return LIVE / f"{rid}.pcm"


def live_feeder(rid, path, ended, halt):
    """Decode the growing recording ONCE, as it arrives, into 16 kHz mono beside it. Decoding runs at
    about 180x realtime, so re-reading the media file every pass would cost more than the
    transcription it feeds by the end of a long meeting; read from the sidecar it costs nothing."""
    import av
    try:
        with open(live_pcm(rid), "wb", buffering=0) as sink:
            with av.open(GrowingFile(path, lambda: halt.is_set() or rid not in _live)) as cont:
                stream = next((st for st in cont.streams if st.type == "audio"), None)
                if stream is None:
                    return
                rs = av.AudioResampler(format="s16", layout="mono", rate=LIVE_RATE)
                told = time.monotonic()
                for frame in cont.decode(stream):
                    for piece in rs.resample(frame):
                        sink.write(piece.to_ndarray().tobytes())
                    if time.monotonic() - told > LIVE_LENGTH_EVERY:
                        told = time.monotonic()
                        live_length(rid)
                for piece in rs.resample(None):  # whatever is still inside the resampler
                    sink.write(piece.to_ndarray().tobytes())
    except Exception:
        traceback.print_exc()
    finally:
        ended.set()


def live_length(rid):
    """The recording's length as the sound arrives, never lowered, and the share transcribed scaled to
    it. Set only when a pass ended, it stood at the length that pass had started on: a pass falling
    behind the meeting took longer each time, and a 2 h 6 min meeting read 1 h 26 min for its last
    two hours of transcribing, which looked like a lost hour (owner, 2026-12-05). SQLite reads every
    right-hand side from the row as it was, so `progress` is scaled by the old length."""
    have = pcm_seconds(rid)
    if have:
        with db() as c:
            c.execute("UPDATE recordings SET progress = MIN(COALESCE(progress, 0) * COALESCE(duration, 0) / ?, 0.99), "
                      "duration = ? WHERE id=? AND COALESCE(duration, 0) < ?", (have, have, rid, have))


def pcm_seconds(rid):
    try:
        return live_pcm(rid).stat().st_size // 2 / LIVE_RATE
    except OSError:
        return 0.0


def pcm_from(rid, start, end=None):
    import numpy as np
    count = -1 if end is None else max(0, int(end * LIVE_RATE) - int(start * LIVE_RATE))
    a = np.fromfile(live_pcm(rid), dtype="<i2", count=count, offset=int(start * LIVE_RATE) * 2)
    return a.astype(np.float32) / 32768.0


def live_prompt(rid):
    """The end of what is already written, as context for the next pass. Whisper reads each pass on
    its own, so without this every pass starts mid-conversation and spells names its own way."""
    with db() as c:
        rows = c.execute("SELECT text FROM segments WHERE recording_id=? ORDER BY idx DESC LIMIT 4",
                         (rid,)).fetchall()
    text = " ".join(r["text"] for r in reversed(rows)).strip()
    return text[-400:] or None


def live_transcribe(rid, rec):
    """Transcribe while the recording is still being made, so the transcript is ready when the
    meeting ends instead of an hour later. One pass over the sound that has arrived, again and again:
    the line a pass ends on is held back, because a line that runs to the end of the sound is a line
    cut mid-word, and the next pass transcribes it with the rest of the sentence behind it."""
    path = media_path(rec["file_name"])
    ended, halt = threading.Event(), threading.Event()
    threading.Thread(target=live_feeder, args=(rid, path, ended, halt), daemon=True).start()
    model = load_model(rec["model"])
    asked = None if rec["language"] == "auto" else rec["language"]
    pinned = rec["detected_language"]  # the language the first pass heard: every later one keeps it
    with db() as c:
        written, at = c.execute('SELECT COUNT(*), COALESCE(MAX("end"), 0) FROM segments '
                                'WHERE recording_id=?', (rid,)).fetchone()
    update(rid, status="processing")
    while rid not in _cancel and rid not in _stop:
        done, real = ended.is_set(), pcm_seconds(rid)
        if done and real - at <= 0.05:
            break
        if not done and real - at < LIVE_MIN_TAIL:
            time.sleep(LIVE_POLL)
            continue
        # one pass reads at most LIVE_WINDOW: `have` is where this pass's sound ends, and `last` says
        # it is the end of a recording that has stopped
        have = min(real, at + LIVE_WINDOW)
        capped = have < real
        last = done and not capped
        segments, info = model.transcribe(
            pcm_from(rid, at, have), language=asked or pinned, beam_size=5,
            vad_filter=True, vad_parameters=dict(min_silence_duration_ms=500),
            initial_prompt=live_prompt(rid),
        )
        found = list(segments)  # one pass is one unit of work: the generator does it on being read
        if rec["language"] == "auto" and not pinned:
            pinned = info.language
            update(rid, detected_language=pinned)
        # Hold the last line back only when it runs to the end of the sound, because only then can it
        # be cut mid-word: a pass that ended in silence has nothing cut. A line that keeps running to
        # the end is let through once the window grows past LIVE_MAX_TAIL, or it would be held for
        # ever and every pass would transcribe it again.
        # A window cut at LIVE_WINDOW always holds a line running to its edge: the sound goes on, and
        # the next pass starts at that line, so it cannot be held for ever.
        tail = have - at
        hold = bool(found) and not last and at + found[-1].end > have - LIVE_EDGE and (capped or tail < LIVE_MAX_TAIL)
        keep = found[:-1] if hold else found
        with db() as c:
            for seg in keep:
                c.execute('INSERT INTO segments (recording_id, idx, start, "end", text) VALUES (?,?,?,?,?)',
                          (rid, written, seg.start + at, seg.end + at, seg.text.strip()))
                written += 1
            if hold:
                # the held line is read again, with its ending; held alone, the next pass starts where
                # it starts, or a capped window would be read again unchanged for ever
                at += keep[-1].end if keep else max(0.0, found[-1].start - 0.2)
            elif last:
                # the recording is over and this window was the last of it: whatever the pass made
                # of the final seconds is what there is, and without this the loop reads a tail that
                # yields nothing for ever
                at = have
            else:
                # The whole window has been read and nothing in it is waiting on more sound, so the
                # silence between the last line and the end is settled too. Without this the window
                # keeps its silent tail for the next pass, and a recording where nobody speaks for a
                # while is transcribed again and again from the last word anyone said.
                at = max(at + (found[-1].end if found else 0), have - LIVE_OVERLAP)
            # Never 100% from here. `at` is how far the sound has been READ, and it reaches the
            # end while the pass over the last window is still running: a bar that filled would say
            # the transcript is finished minutes before its last lines are written. Only `done` is 1.
            # The length is never the transcriber's to write: the recorder's own length at Stop, and the
            # sound as it arrives before that (live_length). Written here, it was the length a pass had
            # started on, and the last pass of 2026-12-04 put 1 h 26 min over the 2 h 6 min the recorder
            # had sent. The share is of whichever length is larger.
            c.execute("UPDATE recordings SET progress = MIN(? * 1.0 / MAX(COALESCE(duration, 0), ?), 0.99) WHERE id=?",
                      (at, max(pcm_seconds(rid), have, 0.001), rid))
        # Falling behind never stops it (owner, 2026-12-05: go on while the recording is not harmed).
        # The recorder runs in the tray's own process; the 2026-12-04 meeting was recorded whole with
        # its transcript 46 min behind.
    # the decoder is no longer wanted; `_live` is left alone, because whether the RECORDING is still
    # being written is the recorder's business and not the transcriber's: stopping the transcript
    # must never stop the recording
    halt.set()
    ended.wait(5)  # it may be mid-write, and Windows will not delete a file that is still open
    try:
        live_pcm(rid).unlink(missing_ok=True)
    except OSError:
        traceback.print_exc()  # scratch: the next start sweeps it


def close_live(rid, incident=None, row=None, duration=None):
    """No more sound is coming: the recorder said it stopped, it went quiet for too long (the browser
    or the machine died), or this server was restarted while it was being written. Whatever reached
    the disk is kept and measured here, which is the whole reason the recording is streamed in while
    it is made rather than handed over at the end."""
    _live.pop(rid, None)
    if row is None:
        with db() as c:
            row = c.execute("SELECT id, status, file_name, live_transcribe FROM recordings WHERE id=?",
                            (rid,)).fetchone()
    if row is None:
        return None
    name = row["file_name"]
    path = media_path(name) if name else None
    if not path or not path.is_file() or not path.stat().st_size:
        with db() as c:  # the recording never got as far as a single chunk: there is nothing to keep
            c.execute("DELETE FROM recordings WHERE id=?", (rid,))
        if name:
            purge_files(rid, name)
        return None
    kinds = probe_media(path)
    fields = {"live": 0, **kinds}
    measured = duration or media_duration(path) or pcm_seconds(rid)
    if measured:  # never overwrite a length that is known with one the cut-off file cannot give
        fields["duration"] = measured
    if incident:
        fields["incident"] = incident
    if row["status"] == "recording":
        # nothing was ever asked about this recording, so nothing starts on its own: it behaves like
        # a transcript stopped part-way, and Continue is how the person starts the work
        fields.update(status="stopped", finished_at=now())
    update(rid, **fields)
    # A recording being transcribed as it runs still has the decoder reading it, and Windows will not
    # move an open file: the job files it when it is done. Everything else can be filed now.
    if not row["live_transcribe"]:
        try:
            shelve_media(name, kinds["has_video"])
        except OSError:
            traceback.print_exc()  # a player has it open; the next start files it
    return name


def media_duration(path):
    import av
    try:
        with av.open(str(path)) as c:
            return c.duration / 1_000_000 if c.duration else None
    except Exception:
        return None


def repair_media(path):
    """Rewrite a recording that was cut off mid-write as a proper file. The browser's recorder never
    got to close the container, so the length is missing and a player cannot seek it; the packets
    themselves are all there, and copying them into a fresh file costs no quality."""
    import av
    src = Path(path)
    tmp = src.with_name(f"~{src.name}")
    with av.open(str(src)) as inp:
        streams = [st for st in inp.streams if st.type in ("audio", "video")]
        # by the content, not the name: the meeting recorder's .webm carries H.264, which the WebM
        # muxer the extension would pick refuses; Matroska takes it, and Chrome plays it
        fmt = "matroska" if "matroska" in inp.format.name else None
        # an MP4 gets its index at the front: a player reads it in one request instead of walking
        # the file (index_at_end)
        opts = {"movflags": "+faststart"} if "mp4" in inp.format.name else {}
        with av.open(str(tmp), "w", format=fmt, options=opts) as out:
            mapping = {st: out.add_stream_from_template(st) for st in streams}
            for packet in inp.demux(*streams):
                if packet.dts is None:
                    continue
                packet.stream = mapping[packet.stream]
                out.mux(packet)
    # the original goes only for a copy that holds all of it: a recording is not rebuilt from anything
    was, now_ = media_duration(src), media_duration(tmp)
    if was and (not now_ or now_ < was * 0.99):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"the rewritten copy of {src.name} is shorter ({now_} s against {was} s); kept the original")
    os.replace(tmp, src)


def index_at_end(path):
    """An MP4 a player cannot start from its first bytes: written in fragments (the browser's
    recorder) or with its index after the data. Chrome then reads most of the file in range requests
    before it knows the length or can show a frame, so every such video opened black for seconds and
    a page of them read hundreds of megabytes. Only the top-level boxes are read."""
    import struct
    if not path or path.suffix.lower() not in (".mp4", ".m4v", ".mov") or not path.is_file():
        return False
    try:
        with open(path, "rb") as f:
            size, pos, seen = f.seek(0, 2), 0, []
            while pos < size and len(seen) < 8:
                f.seek(pos)
                head = f.read(16)
                if len(head) < 8:
                    break
                n, kind = struct.unpack(">I4s", head[:8])
                if n == 1:
                    n = struct.unpack(">Q", head[8:16])[0]
                if n < 8:
                    break
                seen.append(kind)
                pos += n
    except OSError:
        return False
    if b"moof" in seen:
        return True
    return b"mdat" in seen and (b"moov" not in seen or seen.index(b"mdat") < seen.index(b"moov"))


def index_up_front(ids):
    """Rewrite each of these recordings' MP4 with its index at the front: a packet copy, about a
    second per 150 MB, nothing re-encoded. A file a player holds open is left for the next start."""
    for rid in ids:
        with db() as c:
            row = c.execute("SELECT file_name FROM recordings WHERE id=?", (rid,)).fetchone()
        path = media_path(row["file_name"]) if row and row["file_name"] else None
        if not index_at_end(path):
            continue
        try:
            repair_media(path)
            print(f"recording {rid}: index moved to the front of {path.name}", flush=True)
        except Exception:
            Path(path).with_name(f"~{Path(path).name}").unlink(missing_ok=True)
            traceback.print_exc()


def repair_all(ids):
    """The recordings this server found half-written, made whole again, one at a time. A row that is
    already being transcribed is left alone: the file is readable either way, and the only thing the
    rewrite adds is the length and seeking."""
    for rid in ids:
        with db() as c:
            row = c.execute("SELECT status, file_name FROM recordings WHERE id=?", (rid,)).fetchone()
        if not row or row["status"] != "stopped" or not row["file_name"]:
            continue
        path = media_path(row["file_name"])
        try:
            repair_media(path)
            update(rid, duration=media_duration(path))
        except Exception:
            traceback.print_exc()
            path.with_name(f"~{path.name}").unlink(missing_ok=True)


def live_watch():
    """A recorder that stops sending is a browser, a tab or a machine that has gone: the recording is
    closed here, so what was captured turns into an ordinary recording instead of waiting forever."""
    while True:
        time.sleep(LIVE_CHECK)
        for rid, seen in list(_live.items()):
            if time.monotonic() - seen > LIVE_IDLE:
                print(f"live: recording {rid} went quiet, closing it")
                salvage(rid)


def import_session(folder):
    """One finished workday session -> a recording, queued for its transcript like an upload. Its
    sound moves into SOUND under the recording's title; its frames and events stay in the folder."""
    info = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    sound = folder / "audio.ogg"
    if not sound.is_file() or sound.stat().st_size < 1024:
        return None  # no sound device was live: a session the app cannot transcribe or play
    started = datetime.fromisoformat(info["started"])
    title = f"{'Meeting' if info.get('meeting') else 'Work session'} {started:%Y-%m-%d %H-%M}"
    both = {"mic", "sys"} <= set(info.get("sources") or {})
    # A session always records both sources panned apart, the browser recorder's own layout, so
    # the sides are told apart the same way: you on the left, what this computer played on the right.
    source_map = SOURCE_MAP if both else None
    with db() as c:
        cur = c.execute("INSERT INTO recordings (title, original_name, created_at, language, model, "
                        "source_map, status, capture, session_dir) VALUES (?,?,?,?,?,?,'uploading','session',?)",
                        (title, sound.name, info["started"], setting("capture_language", "tr"),
                         "large-v3-turbo", source_map, folder.name))
        rid = cur.lastrowid
    file_name = audio_name_for(title, ".ogg")
    os.replace(sound, SOUND / file_name)
    update(rid, file_name=file_name, original_name=file_name, **probe_media(SOUND / file_name),
           duration=media_duration(SOUND / file_name), status="queued")
    print(f"session {folder.name} imported as recording {rid}", flush=True)
    return rid


_import_lock = threading.Lock()  # the watcher and the tray's Stop can ask at the same moment


def import_sessions():
    """Every finished session not imported yet, as the new recording ids. A session whose recorder
    died never says it finished; once nothing has been written to it for a while, it is taken as it is."""
    with _import_lock:
        return _import_sessions()


def _import_sessions():
    if not SESSIONS.is_dir():
        return []
    with db() as c:
        known = {r[0] for r in c.execute("SELECT session_dir FROM recordings WHERE session_dir IS NOT NULL")}
    added = []
    for folder in sorted(p for p in SESSIONS.iterdir() if p.is_dir() and p.name not in known):
        meta = folder / "session.json"
        if not meta.is_file():
            continue
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
            if not info.get("finished"):
                touched = max((p.stat().st_mtime for p in (folder / "events.jsonl", folder / "audio.ogg", meta)
                               if p.exists()), default=0)
                if time.time() - touched < SESSION_STALE:
                    continue  # still being recorded
            rid = import_session(folder)
            if rid is not None:
                added.append(rid)
        except Exception:
            traceback.print_exc()
    if added:
        _wake.set()
    return added


def expire_session_frames():
    """A session nobody turned into a tutorial keeps its frames a week; the events, the sound and the
    transcript stay. A tutorial's own copies live in its work folder and are not touched."""
    if not SESSIONS.is_dir():
        return
    cutoff = time.time() - SESSION_FRAMES_DAYS * 86400
    with db() as c:
        taught = {r[0] for r in c.execute("SELECT r.session_dir FROM recordings r JOIN lessons l "
                                          "ON l.recording_id=r.id WHERE r.session_dir IS NOT NULL")}
    for folder in SESSIONS.iterdir():
        frames = folder / "frames"
        if folder.name in taught or not frames.is_dir():
            continue
        try:
            if (folder / "session.json").stat().st_mtime < cutoff:
                shutil.rmtree(frames, ignore_errors=True)
                print(f"session {folder.name}: frames expired", flush=True)
        except OSError:
            pass


def session_watch():
    while True:
        try:
            import_sessions()
            expire_session_frames()
        except Exception:
            traceback.print_exc()
        time.sleep(SESSION_CHECK)


# ---------------------------------------------------------------- packages
# A company's machine does everything that needs no model; the consultant's machine writes the
# lesson. What travels between them is a package: the transcript, and for each screen the session
# reached one frame, blurred on the company's machine, with its words read again from the blurred
# frame so that no number the blur hid survives as text. No sound, no window titles, nothing else.

PACKAGES = DATA / "packages"
PACKAGE_SUFFIX = ".vtt-package.zip"
_packing = {}  # recording id -> {"status": packing|done|error, "path", "sheet", "error"}


def screen_rows(path):
    """(start, end, frame) for every screen in a screens.md."""
    rows = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"- \[(\d+:\d\d)-(\d+:\d\d)\] (\S+?):", raw)
        if m:
            rows.append(m.groups())
    return rows


def make_package(rid):
    rec = get_recording(rid)
    _packing[rid] = {"status": "packing", "stage": "getting the screens ready", "count": None}

    def say(stage, count=None):
        _packing[rid].update(stage=stage, count=count)
    try:
        work, lang = LESSON_WORK / str(rid), lesson_language(rec)
        link_session_frames(rec, work)
        if not (work / "screens.md").exists():
            read_screens(rid, rec, work, say=say)
        rows = screen_rows(work / "screens.md")
        pk = PACKAGES / f"{rid}-work"
        shutil.rmtree(pk / "img", ignore_errors=True)  # pii/ stays: its OCR is cached by each picture's hash
        (pk / "img").mkdir(parents=True, exist_ok=True)  # Windows can still be deleting the old one
        for _, _, f in rows:
            shutil.copy2(work / "frames" / f, pk / "img" / f)
        # the personal-data pass reads a lesson.json; here every screen is one card's picture
        (pk / "lesson.json").write_text(json.dumps(
            {"language": lang, "cards": [{"img": f"img/{f}"} for _, _, f in rows]}), encoding="utf-8")
        names = ",".join(v for v in json.loads(rec["speaker_names"] or "{}").values() if v)
        say("blurring personal data", count=f"{len(rows)} screens")
        done = subprocess.run([sys.executable, str(LESSON_TOOLS / "pii.py"), str(pk / "lesson.json"), str(pk),
                               "--lang", lang, *(["--names", names] if names else [])],
                              capture_output=True, text=True, timeout=LESSON_WRITE_TIMEOUT, creationflags=NO_WINDOW)
        if done.returncode:
            raise RuntimeError(f"The personal-data pass failed: {(done.stderr or done.stdout)[-300:]}")
        say("reading the blurred screens again", count=f"{len(rows)} screens")
        done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               str(LESSON_TOOLS / "ocr-dir.ps1"), "-Dir", str(pk / "img"),
                               "-Out", str(pk / "ocr.jsonl"), "-Lang", lang],
                              capture_output=True, text=True, timeout=LESSON_WRITE_TIMEOUT, creationflags=NO_WINDOW)
        if done.returncode:
            raise RuntimeError(f"Reading the blurred screens failed: {(done.stderr or done.stdout)[-300:]}")
        said = {}
        for line in (pk / "ocr.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            said[row["frame"]] = row["lines"]
        screens = [f"{len(rows)} screens, each one frame, blurred before it left the machine\n"]
        screens += [f"- [{a}-{b}] {f}: {' | '.join(said.get(f, [])) or '(no text)'}" for a, b, f in rows]
        info = session_info(rec)
        meta = {"version": 1, "title": rec["title"], "created_at": rec["created_at"], "duration": rec["duration"],
                "language": rec["language"], "detected_language": rec["detected_language"],
                "speaker_names": json.loads(rec["speaker_names"] or "{}"), "kind": lesson_kind(rec),
                "meeting": bool(info.get("meeting")), "apps": info.get("apps", {}),
                "pii": json.loads((pk / "lesson.json").read_text(encoding="utf-8")).get("pii", {}).get("mode")}
        with db() as c:
            segs = [dict(r) for r in c.execute('SELECT idx, start, "end", text, speaker, hidden FROM segments '
                                               "WHERE recording_id=? ORDER BY idx", (rid,))]
        events = []
        src = SESSIONS / (rec["session_dir"] or "") / "events.jsonl"
        if src.is_file():
            for line in src.read_text(encoding="utf-8").splitlines():
                e = json.loads(line)
                e.pop("title", None)  # a window title can name a customer; the blurred screen says what it may
                events.append(json.dumps(e, ensure_ascii=False))
        say("writing the file")
        PACKAGES.mkdir(exist_ok=True)
        target = PACKAGES / (safe_stem(rec["title"]) + PACKAGE_SUFFIX)
        import zipfile
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("package.json", json.dumps(meta, ensure_ascii=False, indent=1))
            z.writestr("segments.json", json.dumps(segs, ensure_ascii=False))
            z.writestr("screens.md", "\n".join(screens) + "\n")
            z.writestr("ocr.jsonl", (pk / "ocr.jsonl").read_text(encoding="utf-8"))
            z.writestr("events.jsonl", "\n".join(events) + "\n")
            for _, _, f in rows:
                z.write(pk / "img" / f, f"frames/{f}")
        _packing[rid] = {"status": "done", "path": str(target), "sheet": str(pk / "pii" / "pii-review.jpg"),
                         "size": target.stat().st_size, "screens": len(rows)}
        print(f"package for {rid}: {target}", flush=True)
    except Exception as e:
        traceback.print_exc()
        _packing[rid] = {"status": "error", "error": str(e) or e.__class__.__name__}


def import_package(path, name):
    """The consultant's side: a package becomes a recording whose transcript is done and whose
    screens are already read, so Tutorialize goes straight to writing the cards."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("package.json"))
        with db() as c:
            cur = c.execute("INSERT INTO recordings (title, original_name, created_at, duration, language, "
                            "detected_language, model, status, progress, speaker_names, has_video, has_audio, "
                            "capture, finished_at) VALUES (?,?,?,?,?,?,?,'done',1,?,0,0,'package',?)",
                            (meta["title"], name, meta["created_at"], meta.get("duration"), meta["language"],
                             meta.get("detected_language"), "large-v3-turbo",
                             json.dumps(meta.get("speaker_names") or {}, ensure_ascii=False), now()))
            rid = cur.lastrowid
            c.executemany('INSERT INTO segments (recording_id, idx, start, "end", text, speaker, hidden) '
                          "VALUES (?,?,?,?,?,?,?)",
                          [(rid, s["idx"], s["start"], s["end"], s["text"], s.get("speaker"), s.get("hidden", 0))
                           for s in json.loads(z.read("segments.json"))])
        work = LESSON_WORK / str(rid)
        (work / "frames").mkdir(parents=True, exist_ok=True)
        for item in z.namelist():
            if item.startswith("frames/") and item.endswith(".jpg"):
                (work / "frames" / Path(item).name).write_bytes(z.read(item))
        for item in ("package.json", "screens.md", "ocr.jsonl", "events.jsonl"):
            (work / item).write_bytes(z.read(item))
        (work / "frames.done").write_text(now(), encoding="utf-8")
    if meta.get("duration"):  # made now, so a long session's first play does not wait for it
        threading.Thread(target=silent_track, args=(rid, meta["duration"]), daemon=True).start()
    return rid


_silence_lock = threading.Lock()


def silent_track(rid, seconds):
    """A package carries no sound, but its screens and subtitles follow the player's clock: a
    silent Opus track of the recording's length gives the player that clock. Derived data, kept
    beside the package's frames and made again whenever it is missing (about 12 s an hour)."""
    import av
    import numpy as np
    path = LESSON_WORK / str(rid) / "silence.ogg"
    with _silence_lock:
        if path.is_file():
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name("~silence.ogg")
        with av.open(str(tmp), "w", format="ogg") as out:
            s = out.add_stream("libopus", rate=48000, layout="mono")
            s.bit_rate = 6000
            total, pts = int(seconds * 48000), 0
            while pts < total:
                k = min(48000, total - pts)
                f = av.AudioFrame.from_ndarray(np.zeros((1, k), np.int16), format="s16", layout="mono")
                f.sample_rate, f.pts = 48000, pts
                for pk in s.encode(f):
                    out.mux(pk)
                pts += k
            for pk in s.encode(None):
                out.mux(pk)
        os.replace(tmp, path)
    return path


def salvage(rid):
    """Close a recording nobody said goodbye for, and leave the file whole."""
    if close_live(rid, "interrupted"):
        repair_all([rid])


def job_done(rid):
    """How every run ends, whichever way it ended."""
    if rid in _stop:
        with db() as c:  # a run that failed says so: being stopped as well does not undo that
            row = c.execute("SELECT status FROM recordings WHERE id=?", (rid,)).fetchone()
        if row and row["status"] != "error":
            update(rid, status="stopped", finished_at=now())
    _stop.discard(rid)
    if rid in _cancel:
        purge_files(rid, _cancel.pop(rid))


def run_job(rec):
    rid = rec["id"]
    update(rid, status="loading", error=None, finished_at=None,
           **({} if rec["progress"] else {"progress": 0, "started_at": now()}))
    try:
        if rec["job"] == "diarize":
            label_speakers(rid, rec, str(media_path(rec["file_name"])))
            update(rid, status="done", progress=1.0, finished_at=now(), job="transcribe")
            return
        if rec["live_transcribe"] and rec["live"]:  # the recording is still being made
            live_transcribe(rid, rec)
            path = media_path(rec["file_name"])
            if rid not in _cancel and rid not in _stop:
                with db() as c:
                    said = c.execute("SELECT incident FROM recordings WHERE id=?", (rid,)).fetchone()
                # cut off, or streamed with no length and no index: either way a player cannot seek it
                if said and (said["incident"] == "interrupted" or media_duration(path) is None):
                    try:  # the recorder never closed the file: make it whole, but never at the
                        repair_media(path)  # cost of the transcript that is already written
                        update(rid, duration=media_duration(path))
                    except Exception:
                        traceback.print_exc()
                        path.with_name(f"~{path.name}").unlink(missing_ok=True)
                label_speakers(rid, rec, str(path))
            # one person is still a speaker, and naming them costs nothing even on a stopped
            # transcript; before `done`, so a card that sees the end sees the names with it
            if rec["speaker_count"] in (0, 1) and not rec["source_map"]:
                label_single(rid)
            if rid not in _cancel and rid not in _stop:
                update(rid, status="done", progress=1.0, finished_at=now())
            try:  # the decoder has let go of the file, so it can be filed by its kind now
                shelve_media(rec["file_name"], probe_media(path)["has_video"])
            except OSError:
                traceback.print_exc()
            job_done(rid)
            return
        model = load_model(rec["model"])
        lang = None if rec["language"] == "auto" else rec["language"]
        with db() as c:  # re-read: the file may have been renamed while the model loaded
            row = c.execute("SELECT file_name FROM recordings WHERE id=?", (rid,)).fetchone()
        if row is None:  # deleted before the audio was opened; the delete already purged it
            _cancel.pop(rid, None)
            return
        path = str(media_path(row["file_name"]))
        with db() as c:  # lines kept from an interrupted run: carry on after the last one
            written, resume_at = c.execute('SELECT COUNT(*), COALESCE(MAX("end"), 0) FROM segments '
                                           'WHERE recording_id=?', (rid,)).fetchone()
        if written:
            from faster_whisper.audio import decode_audio
            audio = decode_audio(path, sampling_rate=16000)
            duration = len(audio) / 16000
            if rec["language"] == "auto" and rec["detected_language"]:
                lang = rec["detected_language"]  # keep the language the first part was heard in
            source = audio[int(resume_at * 16000):]
        else:
            source, resume_at = path, 0.0
        segments, info = model.transcribe(
            source, language=lang, beam_size=5,
            vad_filter=True, vad_parameters=dict(min_silence_duration_ms=500),
        )
        if not written:
            duration = info.duration
        update(rid, status="processing", duration=duration,
               detected_language=rec["detected_language"] if written and rec["detected_language"] else info.language)
        for i, seg in enumerate(segments, start=written):
            if rid in _cancel or rid in _stop:
                break
            start, end = seg.start + resume_at, seg.end + resume_at
            with db() as c:
                c.execute('INSERT INTO segments (recording_id, idx, start, "end", text) VALUES (?,?,?,?,?)',
                          (rid, i, start, end, seg.text.strip()))
                c.execute("UPDATE recordings SET progress=? WHERE id=?",
                          (min(end / duration, 1.0) if duration else 0, rid))
        else:
            label_speakers(rid, rec, path)  # one person, or two known sources, needs no speaker model
            update(rid, status="done", progress=1.0, finished_at=now())
        if rec["speaker_count"] in (0, 1) and not rec["source_map"]:
            label_single(rid)  # no model to run, so it costs nothing even on a stopped transcript
    except Exception as e:
        traceback.print_exc()
        update(rid, status="error", error=str(e) or e.__class__.__name__, finished_at=now())
    job_done(rid)  # stopped on purpose: keep every line written, no speaker pass of its own


# ------------------------------------------------- the recording as a lesson

LESSON_PROMPT = """You are writing a lesson page from a recording that has already been transcribed.

Read this one file first and follow it - it is the whole specification (the layers of the page, the
lesson.json schema, meetings, reading a long transcript, and personal data):

    {skill}

Everything you need is in the two folders named below. Do not go looking through the rest of this
machine, and do not read the source code of the app that started you. These overrides come from
that app and win over the procedure where they differ:

- **The preparation has already run.** Do not run setup, ffmpeg, OCR, transcription or any install.
- **The transcript is `{work}\\transcript.txt`**, made by this app, with the speakers' own names.
  It is the truth: never re-transcribe, never re-time it. Read it in chunks of 500 lines.
- The screens are `{work}\\screens.md` and the 1 fps frames are in `{work}\\frames\\`.
- **Write the lesson into `{out}`**: `lesson.json` and `img\\`. Do NOT run lesson-build.py - the app
  builds the page itself afterwards, and its coverage check is what decides whether you are done.
- Run the scripts with: `{py} {tools}\\<script> ...` (keyframes.py, pii.py).
{pii}
- `source_kind` is `{kind}`. The recording's language is `{lang}`. Its title is: {title}
- Stay inside `{work}` and `{out}`. Change nothing else on this machine and do not use the network.
- **Never put non-ASCII text on a command line.** This machine's console is not UTF-8, so Turkish
  letters passed to `powershell -Command` (or to any shell) come back as `?` and the card is ruined.
  Write such text into a `.py` file with your editor and run that file instead.

**Nobody is watching this run.** It was started by a server, and your reply is read by no one. So
do not stop to report what you have done so far or to ask anything: work until `{out}\\lesson.json`
holds the finished lesson and the personal data pass has stamped it. A turn that ends before that is
simply started again with the same work to do.

When you are done, reply with one line: how many cards you wrote, and anything you could not cover.
"""


# The personal-data bullet of LESSON_PROMPT. Blurring is the default; the person can turn it off
# for one tutorial in the panel, and then the pass still runs, with --off, because its stamp is what
# says the writer is finished and the build reads the mode from it.
LESSON_PII_ON = """- **Run the personal data pass yourself**, after the last image is in `{out}\\img`:
  `{py} {tools}\\pii.py {out}\\lesson.json {work} --names "<every person named in the recording>"`
  then do layer 3 by viewing every image at full size and adding what it missed with `--add`."""
LESSON_PII_OFF = """- **The person turned blurring off for this tutorial: blur nothing.** After the last image is in
  `{out}\\img`, run `{py} {tools}\\pii.py {out}\\lesson.json {work} --off` once, which stamps the
  lesson as finished without blurring. Skip layer 3."""


LESSON_SESSION = """
**This recording is a workday session, not a video.** The recorder kept a frame only when the screen
reached a new state, so `frames\\f_NNNNN.jpg` has gaps: N - 1 is the second it was taken at, and a gap
means nothing changed. The person may have said little or nothing while working, so the screens are
as much the record as the words: **every screen in `screens.md` must fall inside some card's
`covers`, exactly as every transcript line must.** Where nobody spoke, write the step from what the
screens show and from `{work}\\events.jsonl`, one JSON line per event: `click` (screen x, y and the
button), `fg` / `title` (the window in front and its title, with `area`, the screen rectangle the
frames were cut from), `typed` (typing stopped; what was typed is never recorded), `key` (a field left
with Enter or Tab), `popup`, `scrollend`, `speech` / `quiet`. Times are seconds from the start of the
session, the same clock as the transcript and the frames.
"""


def lesson_transcript(rid):
    """The transcript in the shape the lesson build reads: one line per segment, `[hh:mm:ss] Name:
    text`. Hidden lines are left out of the file, so they are out of the lesson AND out of the
    coverage count: a line the person took out of the transcript must not demand a card."""
    with db() as c:
        rec = c.execute("SELECT speaker_names FROM recordings WHERE id=?", (rid,)).fetchone()
        segs = c.execute('SELECT start, text, speaker FROM segments WHERE recording_id=? AND hidden=0 '
                         'ORDER BY idx', (rid,)).fetchall()
    names = json.loads(rec["speaker_names"] or "{}") if rec else {}
    out = []
    for s in segs:
        who = names.get(str(s["speaker"]))
        out.append(f"[{fmt_ts(s['start'])}] {who}: {s['text']}" if who else f"[{fmt_ts(s['start'])}] {s['text']}")
    return "\n".join(out) + "\n"


def session_info(rec):
    """session.json of a workday session, or the package.json a session arrived in from elsewhere."""
    try:
        if rec["capture"] == "package":
            return json.loads((LESSON_WORK / str(rec["id"]) / "package.json").read_text(encoding="utf-8"))
        return json.loads((SESSIONS / rec["session_dir"] / "session.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def link_session_frames(rec, work):
    """The session's frames are already the pictures, one per state the screen reached, so the 1 fps
    scan of a video is skipped and they are linked in under the same names."""
    if (work / "frames.done").exists():
        return
    frames, src = work / "frames", SESSIONS / (rec["session_dir"] or "") / "frames"
    if not src.is_dir() or not any(src.glob("*.jpg")):
        raise RuntimeError("This session's pictures are gone: a session keeps them "
                           f"{SESSION_FRAMES_DAYS} days unless it is turned into a tutorial or a package.")
    frames.mkdir(parents=True, exist_ok=True)
    for p in src.glob("*.jpg"):
        if not (frames / p.name).exists():
            try:
                os.link(p, frames / p.name)
            except OSError:
                shutil.copy2(p, frames / p.name)
    (work / "frames.done").write_text(now(), encoding="utf-8")


def lesson_kind(rec):
    """What the page calls the source. Our own recorder says which it is: two sources on opposite
    channels is a call or a meeting, a picture alone is a screen recording, no picture is audio.
    A workday session always records both sources, so it says itself whether it was a meeting."""
    if "capture" in rec.keys() and rec["capture"] in ("session", "package"):
        return "meeting" if session_info(rec).get("meeting") else "screen"
    if rec["source_map"]:
        return "meeting"
    return "screen" if rec["has_video"] else "audio"


def lesson_language(rec):
    if rec["detected_language"]:
        return rec["detected_language"]
    return rec["language"] if rec["language"] != "auto" else "tr"


def update_lesson(rid, **fields):
    sets = ", ".join(f"{k}=?" for k in fields)
    with db() as c:
        c.execute(f"UPDATE lessons SET {sets} WHERE recording_id=?", (*fields.values(), rid))


def lesson_written(path):
    """Is the writer's work FINISHED? Cards alone are not the test: a run cut off half way leaves a
    file with some cards in it, and taking that for a lesson builds a page missing most of the
    recording. The personal-data stamp is the last thing the writer does, so it is the proof."""
    try:
        made = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(made.get("cards") and (made.get("pii") or {}).get("images") is not None)


def match_blur(path, work, blur):
    """A retry can ask for the other choice than the run it continues. Turning the blur off needs no
    model (pii.py --off puts the originals back), so it is done here; turning it on needs the writer's
    own look at every picture, so the stamp is dropped and the writer is sent back to the pass."""
    try:
        made = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return
    mode = (made.get("pii") or {}).get("mode")
    if mode is None or (mode == "on") == blur:
        return
    if not blur:
        subprocess.run([sys.executable, str(LESSON_TOOLS / "pii.py"), str(path), str(work), "--off"],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    else:
        made.pop("pii", None)
        path.write_text(json.dumps(made, ensure_ascii=False, indent=2), encoding="utf-8")


def stop_writer(pid):
    """Kill a writer process and everything it started (the CLI runs its own children)."""
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=30,
                       creationflags=NO_WINDOW)
    except Exception:
        traceback.print_exc()


def ocr_done(path):
    """Which frames the OCR has already read. The last line of a file a crash cut off is dropped."""
    done = set()
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            done.add(json.loads(line)["frame"])
        except Exception:
            pass
    return done


def read_screens(rid, rec, work, say=None):
    """Frames -> OCR -> screens, in chunks, so an interrupted run carries on instead of starting
    again. OCR is the long pole (1001 s on a 64-minute recording) and the vendored script rewrites
    its output from scratch, so the chunking lives here: each batch is appended to `ocr.jsonl`, and
    a run that dies loses one batch, not an afternoon."""
    frames, lang = work / "frames", lesson_language(rec)
    frames.mkdir(parents=True, exist_ok=True)
    if not (work / "frames.done").exists():
        (say or (lambda st, **k: update_lesson(rid, stage=st)))("Taking a picture of the screen, once a second")
        done = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(media_path(rec["file_name"])),
                               "-vf", "fps=1", str(frames / "f_%04d.jpg")],
                              capture_output=True, text=True, timeout=LESSON_WRITE_TIMEOUT,
                              creationflags=NO_WINDOW)
        if done.returncode:
            raise RuntimeError(f"Could not take the pictures: {(done.stderr or '')[-300:]}")
        (work / "frames.done").write_text(now(), encoding="utf-8")
    shots = sorted(frames.glob("*.jpg"))
    seen = ocr_done(work / "ocr.jsonl")
    todo = [p for p in shots if p.name not in seen]
    batch, part = work / "ocr-batch", work / "ocr-part.jsonl"
    while todo:
        shutil.rmtree(batch, ignore_errors=True)
        batch.mkdir()
        for p in todo[:OCR_BATCH]:
            try:
                os.link(p, batch / p.name)  # same volume: no copy of a frame is made
            except OSError:
                shutil.copy2(p, batch / p.name)
        if say:
            say("reading the words on the screens",
                count=f"{len(shots) - len(todo)} of {len(shots)} pictures read")
        else:
            update_lesson(rid, stage=f"Reading the words on {len(shots)} pictures "
                                     f"({len(shots) - len(todo)} read)",
                          progress=round(0.05 + 0.3 * (len(shots) - len(todo)) / max(len(shots), 1), 3))
        done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               str(LESSON_TOOLS / "ocr-dir.ps1"), "-Dir", str(batch),
                               "-Out", str(part), "-Lang", lang],
                              capture_output=True, text=True, timeout=LESSON_WRITE_TIMEOUT,
                              creationflags=NO_WINDOW)
        if done.returncode:
            raise RuntimeError(f"Reading the words failed: {(done.stderr or done.stdout)[-300:]}")
        with open(work / "ocr.jsonl", "a", encoding="utf-8") as out:
            out.write(part.read_text(encoding="utf-8"))
        todo = todo[OCR_BATCH:]
    shutil.rmtree(batch, ignore_errors=True)
    part.unlink(missing_ok=True)
    (say or (lambda st, **k: update_lesson(rid, stage=st)))("grouping them into the screens you visited")
    done = subprocess.run([sys.executable, str(LESSON_TOOLS / "screens.py"), str(work / "ocr.jsonl"),
                           str(work / "screens.md"), "--kind", lesson_kind(rec),
                           "--dropped", str(work / "dropped.txt")],
                          capture_output=True, text=True, timeout=1800, creationflags=NO_WINDOW)
    if done.returncode:
        raise RuntimeError(f"Grouping the screens failed: {(done.stderr or done.stdout)[-300:]}")


def writer_progress(work, out):
    """What the writer has to show for itself, as something two turns can be compared on. A turn that
    changed nothing has stopped working, however well it reports. The frames and the log are left out:
    one is the input, the other grows whatever happens."""
    seen = []
    for folder in (work, out):
        for path in sorted(folder.rglob("*")):
            if path.is_file() and "frames" not in path.parts and path.name != "writer.log":
                seen.append((str(path.relative_to(folder)), path.stat().st_size))
    return seen


def lesson_mangled(path):
    """Where the writer's text lost its letters, as a short list of places. Turkish is the usual
    victim: 'ı', 'ü' and 'ğ' come back as '?' when the text travelled through a command line."""
    try:
        made = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    hurt = []

    def walk(node, where):
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{where}.{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{where}[{i}]")
        elif isinstance(node, str) and "://" not in node and MANGLED.search(node):
            hurt.append(where.lstrip("."))

    walk(made, "")
    return hurt


# Which fields of a lesson a reader may correct. A path is checked against this and nothing else:
# it decides what the page is allowed to change, so it is written out rather than derived.
EDIT_PATH = re.compile(r"(title|sub|cards\.\d+\.(title|key|details|body\.\d+)"
                       r"|glossary\.\d+\.def|actions\.\d+\.(what|when)"
                       r"|observations\.\d+\.what)\.(en|tr)")
NOTE_PATH = re.compile(r"page|cards\.\d+")
DONE_PATH = re.compile(r"(?:actions|observations)\.\d{1,3}|cards\.\d{1,3}(?:\.skipped)?")


def notes_file(rid):
    return LESSON_NOTES / f"{rid}.json"


def read_notes(rid):
    """{"edits": {"<path>.<lang>": {...}}, "notes": {...}, "done": {"actions.<i>"|"observations.<i>": bool}}"""
    out = {"edits": {}, "notes": {}, "done": {}}
    try:
        out.update(json.loads(notes_file(rid).read_text(encoding="utf-8")))
    except Exception:
        pass
    return out


def write_notes(rid, data):
    """Written through a temporary file: a half-written note file would silently empty the layer."""
    path = notes_file(rid)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def no_markup(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def lesson_field(rid, path):
    """What the writer put at this path, and whether the field is plain text rather than HTML.
    A correction is stored against this value, so a card rewritten later cannot inherit it."""
    try:
        made = json.loads((lesson_out(rid) / "lesson.json").read_text(encoding="utf-8"))
    except Exception:
        return None, False
    parts = path.split(".")
    node = made
    for k in parts[:-1]:
        if isinstance(node, list):
            node = node[int(k)] if k.isdigit() and int(k) < len(node) else None
        elif isinstance(node, dict):
            node = node.get(k)
        else:
            node = None
        if node is None:
            return None, False
    lang = parts[-1]
    val = node if isinstance(node, str) else (node or {}).get(lang) if isinstance(node, dict) else None
    # the title is the only field the build escapes, so it is the only one edited as plain text
    return (val, parts[-2] == "title") if isinstance(val, str) else (None, False)


_renote = {}  # rid -> the timer waiting to build again
_building = threading.Lock()


def notes_changed(rid):
    """Build both copies of the page again, but not once per keystroke: the reader is still on the
    page, their own edit is already in front of them, and the build takes a few seconds."""
    t = _renote.pop(rid, None)
    if t:
        t.cancel()
    t = threading.Timer(2.5, build_again, (rid,))
    t.daemon = True
    _renote[rid] = t
    t.start()


def build_again(rid):
    _renote.pop(rid, None)
    with _building:  # one build at a time: two would write the same two files
        try:
            if (lesson_out(rid) / "lesson.json").exists():
                build_page(rid)
        except Exception:
            traceback.print_exc()


def build_page(rid, rec=None):
    """lesson.json plus the reader's own layer -> the page for a person and the file for a model.
    One build, one source, no model involved: it is also what an edit costs."""
    work, out = LESSON_WORK / str(rid), lesson_out(rid)
    if rec is None:
        with db() as c:
            row = c.execute("SELECT * FROM recordings WHERE id=?", (rid,)).fetchone()
        if row is None:
            raise RuntimeError("the recording is gone")
        rec = dict(row)
    speakers = json.loads(rec["speaker_names"] or "{}")
    people = ", ".join(v for v in speakers.values() if v)
    return subprocess.run(
        [sys.executable, str(LESSON_TOOLS / "lesson-build.py"), str(out / "lesson.json"),
         str(out / "transcript.txt"), str(out / "index.html"),
         "--md", str(out / "tutorial.md"), "--work", str(work),
         "--notes", str(notes_file(rid)),
         "--source", rec["original_name"] or rec["file_name"] or "",
         # the whole moment: the page shows the day and the hour, the md keeps the day
         "--recorded", rec["created_at"] or "",
         "--duration", fmt_ts(rec["duration"] or 0), "--people", people,
         # with the ids, renaming a speaker on the lesson page renames them on the
         # recording too; without them the page can only rename its own lines
         "--speakers", json.dumps(speakers, ensure_ascii=False),
         "--media", ("video" if rec["has_video"] else "audio") if rec["file_name"] else "",
         # a workday session is held to its screens as well as its words: someone working in
         # silence leaves only the screens, and none of them may be dropped on the way
         *(["--screens", str(work / "screens.md")]
           if rec.get("capture") in ("session", "package") and (work / "screens.md").exists() else [])],
        capture_output=True, text=True, timeout=1800, creationflags=NO_WINDOW,
    )


def lesson_todo(path, rec):
    """What a lesson that otherwise looks finished still needs, as the instruction for the writer's
    next turn and the line to show while it runs. None means there is nothing left to ask for."""
    hurt = lesson_mangled(path)
    if hurt:
        return LESSON_FIX.format(where=", ".join(hurt[:8])), "Writing back the letters that were lost on the way"
    if lesson_kind(rec) == "meeting":
        try:
            made = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if made.get("actions") is None:
            return LESSON_ACTIONS, "Listing who has to do what next"
        if made.get("observations") is None:
            return LESSON_OBSERVATIONS, "Catching the points nobody took on"
    gaps = lesson_gaps(path, rec)
    if gaps:
        return LESSON_GAPS.format(n=len(gaps), items="\n".join(gaps[:40])), "Adding what no card covered yet"
    return None


LESSON_GAPS = ("The coverage check refuses the lesson: {n} parts of the recording are in no card. Every "
               "transcript line and every screen listed in screens.md must fall inside some card's "
               "`covers`. Widen a card's range or add a card for each of these, and if you add a "
               "picture, run the personal data pass on it as before:\n{items}")


def lesson_gaps(path, rec):
    """What the build's coverage check would refuse, asked of the build itself, so the writer is
    sent back with the list instead of the lesson ending in an error. Only for a stamped lesson: an
    unfinished one is the writer's to finish first."""
    out = path.parent
    if not lesson_written(path):
        return []
    built = build_page(rec["id"], dict(rec))  # not int(out.name): the folder is named by the title now
    return [ln.strip().replace("UNMAPPED SCREEN", "screen").replace("UNMAPPED", "line")
            for ln in (built.stdout or "").splitlines() if ln.strip().startswith("UNMAPPED")]


def write_cards(rid, rec, work, out, writer, session=None, blur=True):
    """The one step that needs a model. Everything around it is deterministic, so this is the only
    place an engine is chosen - and the only place anything could leave the machine, which is why
    the writer is named on the card and in the panel before the work starts.

    The writer is **resumed, not started again**, whether it was interrupted or simply ended its turn:
    the CLI keeps the session, so the work it had already done (the plan, the frames it chose, the
    cards it wrote) comes back with it. A turn ends when the model decides it has something to report,
    which on an hour-long meeting happens long before the page exists, so one turn is never the job.
    It is given turns until the lesson carries its finished stamp, and stopped when a turn changes
    nothing on disk twice in a row - that, not the exit code, is what "stuck" means here.

    An API writer (Claude, OpenRouter) has no session to resume across a restart: its conversation
    lives in this process, so after an interruption it starts a new one and the prompt's own rule
    (check what is already in the lesson folder) carries the work over."""
    if writer not in LESSON_WRITERS:
        raise ValueError(f"Unknown writer {writer}")
    ready = writer_ready(writer)
    if ready:
        raise RuntimeError(ready)
    # inside the agent's own workspace, so it is read where it starts instead of being hunted for:
    # given the path alone, the first run went looking through the app's source code for it
    shutil.copy2(LESSON_TOOLS / "SKILL.md", work / "SKILL.md")
    pii = (LESSON_PII_ON if blur else LESSON_PII_OFF).format(out=out, work=work, py=sys.executable,
                                                              tools=LESSON_TOOLS)
    prompt = LESSON_PROMPT.format(
        skill=work / "SKILL.md", work=work, out=out, py=sys.executable, pii=pii,
        tools=LESSON_TOOLS, kind=lesson_kind(rec), lang=lesson_language(rec), title=rec["title"],
    )
    if rec.get("capture") in ("session", "package"):
        events = SESSIONS / (rec["session_dir"] or "") / "events.jsonl"
        if rec["capture"] == "session" and events.is_file():
            shutil.copy2(events, work / "events.jsonl")  # a package brought its own, titles left out
        prompt += LESSON_SESSION.format(work=work)
    log, deadline, stalls, code, turn = work / "writer.log", time.time() + LESSON_WRITE_TIMEOUT, 0, None, 0
    if writer != "codex":
        return write_cards_api(rid, rec, work, out, writer, prompt, log, deadline)
    codex = writers.codex_exe()
    model = setting("writer_model_codex")
    base = [codex, "exec", "--approve-for-me", "--skip-git-repo-check",
            "-C", str(work), "--add-dir", str(out), "-c", 'model_reasoning_effort="high"'] \
        + (["-m", model] if model else [])
    followup = LESSON_RESUME
    for turn in range(1, LESSON_TURNS + 1):
        if turn > 1:
            update_lesson(rid, stage=f"Choosing the steps and writing the cards "
                                     f"({LESSON_WRITERS[writer]}, pass {turn})")
        was = writer_progress(work, out)
        argv = base + (["resume", session, followup] if session else [prompt])
        with open(log, "a" if session else "w", encoding="utf-8") as f:
            child = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, text=True, creationflags=NO_WINDOW)
        update_lesson(rid, pid=child.pid)
        if not session:  # the id is printed in the first seconds; store it before anything can go wrong
            for _ in range(60):
                found = re.search(r"session id:\s*(\S+)", log.read_text(encoding="utf-8", errors="replace"))
                if found:
                    session = found[1]
                    update_lesson(rid, session=session)
                    break
                if child.poll() is not None:
                    break
                time.sleep(1)
        try:
            child.wait(timeout=max(deadline - time.time(), 1))
        except subprocess.TimeoutExpired:
            stop_writer(child.pid)
            raise
        finally:
            update_lesson(rid, pid=None)
        code = child.returncode
        if lesson_written(out / "lesson.json"):
            todo = lesson_todo(out / "lesson.json", rec)
            if todo is None:
                return
            followup, stage = todo
            update_lesson(rid, stage=stage)
        else:
            followup = LESSON_RESUME
        if code and writer_progress(work, out) == was and not writers.reachable(writers.HOSTS[writer]):
            raise writers.Offline()  # the session is stored: the next run resumes it
        if not session:  # no session means no resume: a second turn would start the whole job again
            break
        stalls = stalls + 1 if writer_progress(work, out) == was else 0
        if stalls >= 2 or time.time() >= deadline:
            break
    tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
    raise RuntimeError(f"The writer did not finish the lesson (exit {code}, {turn} passes).\n{tail}")


def write_cards_api(rid, rec, work, out, writer, prompt, log, deadline):
    """The same turns and the same gates as Codex, with the loop run here (writers.ApiWriter)."""
    key, model = setting(f"writer_key_{writer}"), setting(f"writer_model_{writer}")
    if not model:
        model = writers.default_model(writer, writers.api_models(writer, key))
        if not model:
            raise RuntimeError(f"No model is chosen for {LESSON_WRITERS[writer]}.")
    tools = "\nUse your tools (write_file, replace_in_file, run_script), not a shell."
    held = _api_agents.pop(rid, None)
    if held and held.writer == writer and held.model == model:
        # back from a lost connection: the same conversation, carrying on with the request that went
        # unanswered, or told to go on if the cut came between two turns
        agent = held
        agent.note(f"[{writer}] the connection is back; carrying on")
        pending = None if agent.messages and agent.messages[-1]["role"] in ("user", "tool") \
            else LESSON_RESUME + tools
    else:
        log.write_text(f"[{writer}] model {model}\n", encoding="utf-8")
        agent = writers.ApiWriter(writer, key, model, work, out, LESSON_TOOLS, log)
        pending = prompt + writers.API_RULES.format(py=sys.executable, tools=LESSON_TOOLS, work=work)
    stalls, turn = 0, 0
    for turn in range(1, LESSON_TURNS + 1):
        if turn > 1:
            update_lesson(rid, stage=f"Choosing the steps and writing the cards "
                                     f"({LESSON_WRITERS[writer]}, pass {turn})")
        was = writer_progress(work, out)
        try:
            agent.turn(pending, deadline)
        except writers.Offline:
            _api_agents[rid] = agent
            raise
        agent.note(f"[{writer}] tokens so far: {agent.spent['in']} in, {agent.spent['out']} out")
        if lesson_written(out / "lesson.json"):
            todo = lesson_todo(out / "lesson.json", rec)
            if todo is None:
                return
            followup, stage = todo
            update_lesson(rid, stage=stage)
        else:
            followup = LESSON_RESUME
        pending = followup + tools
        stalls = stalls + 1 if writer_progress(work, out) == was else 0
        if stalls >= 2 or time.time() >= deadline:
            break
    tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
    raise RuntimeError(f"The writer did not finish the lesson ({turn} passes).\n{tail}")


_api_agents = {}  # recording id -> an API writer's conversation, kept while its connection is gone


def writer_ready(writer):
    """None when this writer can start now, else the sentence saying what is missing and where it is
    fixed: the refusal is shown under the Start button with a way to the writer's settings."""
    if writer == "codex":
        st = writers.codex_status(fresh=True)
        if not st["installed"]:
            return "Codex is not installed. Set it up in the top bar."
        if not st["signed_in"]:
            return "Codex is not signed in to ChatGPT. Sign in from the top bar."
        return None
    if not setting(f"writer_key_{writer}"):
        return (f"No {'Anthropic' if writer == 'claude' else 'OpenRouter'} API key is set. "
                "Add it in the top bar.")
    return None


def run_lesson(les):
    """Recording -> page, in four stages, each of which skips what is already on disk."""
    rid = les["recording_id"]
    work, out = LESSON_WORK / str(rid), lesson_out(rid)
    try:
        with db() as c:
            rec = c.execute("SELECT * FROM recordings WHERE id=?", (rid,)).fetchone()
        if rec is None:  # deleted while it waited
            with db() as c:
                c.execute("DELETE FROM lessons WHERE recording_id=?", (rid,))
            return
        rec = dict(rec)
        work.mkdir(parents=True, exist_ok=True)
        (out / "img").mkdir(parents=True, exist_ok=True)
        update_lesson(rid, status="preparing", error=None, progress=0.05,
                      stage="Reading what was on screen")
        # Where the recording is, beside the frames cut from it. The frames are a scan for OCR and
        # for picking the moment; a picture that ships is cut from the recording itself, and this is
        # how keyframes.py finds it (prepare.py writes the same file, but this lane never runs it).
        media = media_path(rec["file_name"]) if rec["file_name"] else None
        if media and media.is_file() and rec["has_video"]:  # sound alone has no picture to cut from
            (work / "source.txt").write_text(str(media), encoding="utf-8")
        # A session's frames are its own; a package arrives with its frames, OCR and screens in place.
        session = rec.get("capture") in ("session", "package")
        if rec.get("capture") == "session":
            link_session_frames(rec, work)
        transcript = lesson_transcript(rid)
        (work / "transcript.txt").write_text(transcript, encoding="utf-8")
        (out / "transcript.txt").write_text(transcript, encoding="utf-8")
        if (rec["has_video"] or session) and not (work / "screens.md").exists():
            # prepare.py is not used: its job is running the transcribe lane beside this one, and
            # this app made the transcript long ago. Run in here, each step picks up where the last
            # run stopped instead of reading four thousand pictures again.
            read_screens(rid, rec, work)
        elif not rec["has_video"] and not session:
            (work / "screens.md").write_text("(sound only: this recording has no picture)\n", encoding="utf-8")
        update_lesson(rid, status="writing", progress=0.4,
                      stage=f"Choosing the steps and writing the cards ({LESSON_WRITERS[les['writer']]})")
        blur = bool(les.get("blur", 1))
        match_blur(out / "lesson.json", work, blur)
        if not lesson_written(out / "lesson.json") or lesson_todo(out / "lesson.json", rec):
            write_cards(rid, rec, work, out, les["writer"], les["session"], blur)
        update_lesson(rid, status="building", progress=0.9, stage="Building the page")
        built = build_page(rid, rec)
        if built.returncode:
            raise RuntimeError((built.stdout + built.stderr).strip()[-600:] or "the build refused the lesson")
        # "cards: 22  coverage: 2520/2520"
        said = re.search(r"cards:\s*(\d+)\s+coverage:\s*(\d+/\d+)", built.stdout or "")
        update_lesson(rid, status="done", progress=1.0, stage=None, finished_at=now(),
                      cards=int(said[1]) if said else None, coverage=said[2] if said else None)
    except writers.Offline:
        # not a failure: back in the queue, said on the card, taken again when the host answers
        update_lesson(rid, status="queued", stage=LESSON_OFFLINE, pid=None)
    except Exception as e:
        traceback.print_exc()
        update_lesson(rid, status="error", stage=None, finished_at=now(),
                      error=str(e) or e.__class__.__name__)


def worker():
    while True:
        with db() as c:
            rec = c.execute("SELECT * FROM recordings WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
        if rec is not None:
            run_job(dict(rec))
            continue
        # transcripts first, always: a lesson is never the thing somebody is waiting on
        with db() as c:
            les = c.execute("SELECT * FROM lessons WHERE status='queued' ORDER BY recording_id LIMIT 1").fetchone()
        if les is not None:
            if les["stage"] == LESSON_OFFLINE and not writers.reachable(writers.HOSTS.get(les["writer"], "")):
                _wake.wait(writers.ONLINE_CHECK_S)  # transcripts queued meanwhile still run
                _wake.clear()
                continue
            run_lesson(dict(les))
            continue
        _wake.wait()
        _wake.clear()


# ---------------------------------------------------------------- http

app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.errorhandler(HTTPException)
def http_error(e):
    return jsonify(error=e.description), e.code


def fmt_ts(sec):
    h, r = divmod(int(sec), 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


@app.get("/")
def index():
    """Serve the page with the asset links stamped by file mtime, so a stale CSS can never survive a reload."""
    if request.host.split(":")[0] != PAGE_HOST:
        # the old address (127.0.0.1, a bookmark): on to the named one, carrying the choices this
        # browser stored under the old address, since storage belongs to the address
        return Response(MOVED_PAGE, mimetype="text/html", headers={"Cache-Control": "no-store"})
    # log which browser loaded the page: the only way to tell a stale tab from a fresh one
    print(f"[page] {request.headers.get('User-Agent', '?')[:120]}", flush=True)
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    for name in ("style.css", "app.js"):
        stamp = int((ROOT / "static" / name).stat().st_mtime)
        html = html.replace(f"/static/{name}", f"/static/{name}?v={stamp}")
    return Response(html, mimetype="text/html", headers={"Cache-Control": "no-store"})


@app.get("/panel")
def recorder_panel():
    """The tray's panel (tray.pyw shows it in a window of its own): the meeting and workday
    recorders and the file drop, drawn with this page's own styles."""
    html = (ROOT / "static" / "panel.html").read_text(encoding="utf-8")
    for name in ("style.css", "panel.css", "panel.js"):
        stamp = int((ROOT / "static" / name).stat().st_mtime)
        html = html.replace(f"/static/{name}", f"/static/{name}?v={stamp}")
    return Response(html, mimetype="text/html", headers={"Cache-Control": "no-store"})


TRAY_MUTEX = "Local\\VoiceToText.Tray"
TRAY_SHOW = "Local\\VoiceToText.Tray.Show"


@app.post("/api/recorder/show")
def show_recorder():
    """The page's way to the recorder: the tray's panel opens beside the clock. The tray is started
    first when it is not running; it opens its panel by itself once it is up."""
    require_same_origin()
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenMutexW.restype = k.OpenEventW.restype = ctypes.c_void_p
    running = k.OpenMutexW(0x00100000, False, TRAY_MUTEX)  # SYNCHRONIZE
    if running:
        k.CloseHandle(ctypes.c_void_p(running))
        event = k.OpenEventW(0x0002, False, TRAY_SHOW)  # EVENT_MODIFY_STATE
        if event:
            k.SetEvent(ctypes.c_void_p(event))
            k.CloseHandle(ctypes.c_void_p(event))
            return {"shown": True}
    exe = Path(sys.executable)
    subprocess.Popen([str(exe.with_name("pythonw.exe")), str(ROOT / "tray.pyw"), "--show"], cwd=ROOT,
                     stdin=subprocess.DEVNULL, close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                     env={k2: v for k2, v in os.environ.items() if not k2.upper().startswith(("CLAUDE", "CLAUDECODE"))})
    return {"started": True}


@app.get("/api/health")
def health():
    return {"app": "voice-to-text"}


@app.get("/api/config")
def config():
    return {
        "models": [{"id": k, "label": v[0], "hint": v[1], "minutesPerHour": v[2],
                    "downloaded": model_downloaded(k), "size": v[4]}
                   for k, v in MODELS.items() if v[3]],
        "languages": sorted(language_codes()),
        "quickLanguages": QUICK_LANGUAGES,
        # the model counts the people itself and cannot be told, so offering a number would be
        # offering a control that does nothing
        "speakers": [{"id": "1", "label": "Just one person"}, {"id": "auto", "label": "Detect them"}],
        # our own two-source recordings are labelled from the channels, so the interface asks which
        # side held more than one person instead of a number; these are the names the sides carry
        "sourceNames": list(SOURCE_NAMES),
        "diarizationMinutesPerHour": NEMO_MINUTES_PER_HOUR,
    }


def probe_media(path):
    """What the file actually carries: {"has_video": 0|1, "has_audio": 0|1}. A screen recording is
    transcribed like any other file, but it has to be played back as video, not as a voice with
    nothing to see, and an .mp4 is no proof either way."""
    import av
    try:
        with av.open(str(path)) as c:
            kinds = {st.type for st in c.streams}
    except Exception:
        kinds = {"audio"}
    return {"has_video": int("video" in kinds), "has_audio": int("audio" in kinds)}


def keep_only(path, keep):
    """Rewrites the file with only its `keep` ("audio" or "video") streams, copying the packets: no
    re-encode, so it is quick and loses no quality. The transcript is already in the database, so
    dropping the sound afterwards costs nothing but the sound."""
    import av
    src = Path(path)
    tmp = src.with_name(f"~{src.name}")
    with av.open(str(src)) as inp:
        wanted = [st for st in inp.streams if st.type == keep]
        if not wanted:
            raise ValueError(f"This recording has no {keep} to keep")
        opts = {"movflags": "+faststart"} if "mp4" in inp.format.name else {}  # index_at_end
        with av.open(str(tmp), "w", options=opts) as out:
            mapping = {st: out.add_stream_from_template(st) for st in wanted}
            for packet in inp.demux(*wanted):
                if packet.dts is None:  # the flush packet at the end of a stream
                    continue
                packet.stream = mapping[packet.stream]
                out.mux(packet)
    # the original goes only for a copy that holds all of it: a recording is not rebuilt from anything
    was, now_ = media_duration(src), media_duration(tmp)
    if was and (not now_ or now_ < was * 0.99):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"the rewritten copy of {src.name} is shorter ({now_} s against {was} s); kept the original")
    os.replace(tmp, src)


def as_json(rec):
    rec = dict(rec)
    rec["speaker_names"] = json.loads(rec["speaker_names"] or "{}")
    # the lesson written for a model: a path, because that is what an agent on this machine is given
    md = (Path(rec["lesson_out"]) if rec.get("lesson_out") else LESSONS / str(rec["id"])) / "tutorial.md"
    rec["lesson_md"] = str(md) if md.exists() else None
    rec["package"] = _packing.get(rec["id"])
    return rec


@app.get("/api/recordings")
def list_recordings():
    with db() as c:
        rows = c.execute(f"SELECT {RECORDING_COLUMNS} FROM recordings r "
                         "LEFT JOIN lessons l ON l.recording_id=r.id ORDER BY r.id DESC").fetchall()
    return jsonify([as_json(r) for r in rows])


def check_options(model, language, speakers="auto"):
    if model not in MODELS or (language != "auto" and language not in language_codes()):
        abort(400, "Unknown model or language")
    if speakers not in SPEAKER_CHOICES:
        abort(400, "Unknown speaker option")
    return SPEAKER_CHOICES[speakers]


@app.post("/api/recordings")
def upload():
    model, language = request.form.get("model", "small"), request.form.get("language", "tr")
    speaker_count = check_options(model, language, request.form.get("speakers", "auto"))
    # only our own recorder sends this, and only the one layout it makes: a stereo file from
    # anywhere else is music, not two sources, and must never be read as two speakers
    source_map = SOURCE_MAP if request.form.get("source_map") == SOURCE_MAP else None
    # which side held more than one person is the one thing the channels cannot answer, so it is
    # asked while the person still remembers the room; neither side ticked means no model runs
    split = [1 if source_map and request.form.get(k) == "1" else 0 for k in ("split_mic", "split_far")]
    files = [f for f in request.files.getlist("files") if f.filename]
    if not files:
        abort(400, "No files")
    created = []
    for f in files:
        name = Path(f.filename).name
        if name.lower().endswith(PACKAGE_SUFFIX):  # a session packed on another machine, not a recording
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                f.save(Path(tmp) / "p.zip")
                try:
                    created.append(import_package(Path(tmp) / "p.zip", name))
                except (KeyError, ValueError, OSError) as e:
                    abort(400, f"This package could not be read: {e}")
            continue
        with db() as c:
            cur = c.execute("INSERT INTO recordings (title, original_name, created_at, language, model, "
                            "speaker_count, source_map, split_mic, split_far, status) "
                            "VALUES (?,?,?,?,?,?,?,?,?,'uploading')",
                            (Path(name).stem, name, now(), language, model, speaker_count, source_map, *split))
            rid = cur.lastrowid
        file_name = audio_name_for(Path(name).stem, Path(name).suffix.lower())
        f.save(SOUND / file_name)
        kinds = probe_media(SOUND / file_name)  # an .mp4 can be sound only, so the extension is not the test
        if kinds["has_video"] and index_at_end(SOUND / file_name):
            try:
                repair_media(SOUND / file_name)
            except Exception:
                traceback.print_exc()  # it still plays, only slower to start
        shelve_media(file_name, kinds["has_video"])
        update(rid, file_name=file_name, **kinds, status="queued")
        created.append(rid)
    _wake.set()
    return jsonify([as_json(get_recording(rid)) for rid in created]), 201


def dictate_option(name):
    """A dictation option from the query string, else from a header of the same name. A header
    reaches WSGI as latin-1, so UTF-8 sent raw is recovered; percent-encoding is accepted too."""
    if name in request.args:
        return request.args[name]
    value = request.headers.get(name)
    if value is None:
        return None
    try:
        value = value.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass
    return urllib.parse.unquote(value)


@app.post("/api/dictate")
def dictate_route():
    """One short utterance in, its text out; nothing is stored anywhere (see `dictate`)."""
    require_same_origin()
    started = time.perf_counter()
    language = (dictate_option("language") or "tr").strip().lower()
    if language not in language_codes() and language != "auto":
        abort(400, f"Unknown language '{language}': use a Whisper language code such as tr or en, or auto")
    prompt = (dictate_option("prompt") or "").strip()
    if (request.content_length or 0) > DICTATE_MAX_BYTES:
        abort(413, f"The audio is larger than {DICTATE_MAX_BYTES // (1024 * 1024)} MB")
    data = request.get_data(cache=False)
    if not data:
        abort(400, "No audio: send the recording as the request body")
    try:
        text, heard = dictate(data, None if language == "auto" else language, prompt)
    except OverflowError:
        abort(413, f"The audio is longer than {DICTATE_MAX_SECONDS} s; dictation is for short answers")
    except Exception as e:
        import av
        if isinstance(e, (av.error.FFmpegError, ValueError, IndexError)):
            abort(400, f"The audio could not be read (WebM/Opus or WAV expected): {e}")
        traceback.print_exc()
        abort(500, f"Transcription failed: {e or e.__class__.__name__}")
    return {"text": text, "language": heard, "ms": round((time.perf_counter() - started) * 1000)}


@app.post("/api/recordings/live")
def start_live():
    """A recording that has only just started. The row and the file exist from the first second, and
    every chunk the browser produces is appended to it, so a browser or a machine that dies mid-
    meeting loses nothing: what is on the disk is a recording. With `live_transcribe` the transcript
    is written as the sound arrives, which is why the model and the language are settled here."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    model, language = body.get("model", "small"), body.get("language", "tr")
    speaker_count = check_options(model, language, body.get("speakers", "auto"))
    name = Path(str(body.get("name") or "Recording")).name
    ext = str(body.get("ext") or "webm").lower().lstrip(".")
    if ext not in ("webm", "mp4", "m4a"):
        abort(400, "That is not a format this recorder makes")
    source_map = SOURCE_MAP if body.get("source_map") == SOURCE_MAP else None
    sides = split_choice(body) if source_map else {"split_mic": 0, "split_far": 0}
    split = (sides["split_mic"], sides["split_far"])
    live_transcribe = 1 if body.get("live_transcribe") else 0
    # the screen is filmed or it is not; the probe says so for certain once the file is closed
    screen = 1 if body.get("mode") == "screen" else 0
    stem = Path(name).stem
    with db() as c:
        rid = c.execute("INSERT INTO recordings (title, original_name, created_at, language, model, "
                        "speaker_count, source_map, split_mic, split_far, live, live_transcribe, "
                        "has_video, has_audio, status) VALUES (?,?,?,?,?,?,?,?,?,1,?,?,1,?)",
                        (stem, f"{stem}.{ext}", now(), language, model, speaker_count, source_map,
                         *split, live_transcribe, screen,
                         "queued" if live_transcribe else "recording")).lastrowid
    file_name = audio_name_for(stem, f".{ext}")
    (SOUND / file_name).touch()
    update(rid, file_name=file_name)
    _live[rid] = time.monotonic()
    if live_transcribe:
        _wake.set()
    return jsonify(as_json(get_recording(rid))), 201


@app.put("/api/recordings/<int:rid>/chunk")
def live_chunk(rid):
    """One piece of the recording, appended as it is made. `seq` is the order it was made in: out of
    order, the file would be rubbish, so the mismatch is reported instead of written."""
    require_same_origin()
    if rid not in _live:
        abort(409, "This recording is closed")
    with db() as c:
        row = c.execute("SELECT file_name FROM recordings WHERE id=? AND live=1", (rid,)).fetchone()
    if row is None or not row["file_name"]:
        _live.pop(rid, None)
        abort(409, "This recording is closed")
    seq = request.args.get("seq", type=int)
    piece = request.get_data()
    path = media_path(row["file_name"])  # read every time: a rename moves the file under us
    with _chunk_lock:
        if seq is not None and seq != _live_seq.get(rid, 0):
            abort(409, f"Out of order: chunk {seq} after {_live_seq.get(rid, 0) - 1}")
        with open(path, "ab") as f:
            f.write(piece)
        _live_seq[rid] = _live_seq.get(rid, 0) + 1
        size = path.stat().st_size
    _live[rid] = time.monotonic()
    return jsonify(bytes=size, seq=_live_seq[rid])


@app.post("/api/recordings/<int:rid>/finish")
def finish_live(rid):
    """The recorder stopped. The file is complete from here on, so it is probed and measured; what it
    is called and who is in it is still asked in the intake, unless that was settled before Start."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    _live_seq.pop(rid, None)
    name = close_live(rid, duration=body.get("duration") or None)
    # A file streamed as it was made carries no length and no index (the meeting recorder's
    # Matroska, the browser's WebM), so a player cannot seek it: rewritten whole, as a cut-off one is.
    # One being transcribed is rewritten by its job, once the decoder has let go of it.
    if name and media_duration(media_path(name)) is None:
        threading.Thread(target=repair_all, args=([rid],), daemon=True).start()
    with db() as c:
        row = c.execute("SELECT id FROM recordings WHERE id=?", (rid,)).fetchone()
    return (jsonify(as_json(get_recording(rid))) if row else jsonify(gone=True))


@app.post("/api/recordings/<int:rid>/cut")
def cut_live(rid):
    """The tab that was recording this was reloaded: it says so as soon as it is back, so the
    recording is closed and made whole now instead of after LIVE_IDLE of silence."""
    require_same_origin()
    rec = get_recording(rid)
    if not rec["live"]:
        return jsonify(as_json(rec))
    _live_seq.pop(rid, None)
    threading.Thread(target=salvage, args=(rid,), daemon=True).start()  # the repair reads the whole file
    return jsonify(status="closing"), 202


@app.post("/api/recordings/<int:rid>/claim")
def claim_live(rid):
    """The questions a dropped file is asked, answered for a recording this app made itself. The file
    is already here, so nothing is uploaded: the recording just joins the queue."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    model, language = body.get("model", "small"), body.get("language", "tr")
    speaker_count = check_options(model, language, body.get("speakers", "auto"))
    rec = get_recording(rid)
    if rec["live"]:
        abort(409, "This recording is still being made")
    # 'recording' while the file is still open, 'stopped' once it is closed and nobody has asked for
    # a transcript yet: both are a recording that is kept and has never been transcribed
    if rec["status"] not in ("recording", "stopped") or rec["segment_count"]:
        abort(409, "This recording has already been started")
    update(rid, model=model, language=language, speaker_count=speaker_count, status="queued",
           **(split_choice(body) if rec["source_map"] else {}))
    _wake.set()
    return as_json(get_recording(rid))


@app.patch("/api/recordings/<int:rid>")
def rename(rid):
    title = (request.get_json(silent=True) or {}).get("title", "").strip()
    if not title:
        abort(400, "Title is required")
    rec = get_recording(rid)
    if rec["file_name"]:
        try:
            rename_audio(rid, title, rec["file_name"])
        except OSError:
            abort(409, "The audio file is in use right now, so it could not be renamed. Try again in a few seconds.")
    update(rid, title=title)
    return as_json(get_recording(rid))


@app.post("/api/recordings/<int:rid>/strip")
def strip_media(rid):
    """Drop one half of the file: the picture, or the sound. The transcript is untouched either way."""
    drop = (request.get_json(silent=True) or {}).get("drop")
    if drop not in ("video", "audio"):
        abort(400, "Say which half to drop: video or audio")
    rec = get_recording(rid)
    if rec["status"] in ACTIVE:
        abort(409, "Already in progress")
    if not rec["file_name"]:
        abort(409, "There is no file")
    if not rec["has_video"] or not rec["has_audio"]:
        abort(409, "This recording has only one of the two already")
    try:
        keep_only(media_path(rec["file_name"]), "audio" if drop == "video" else "video")
    except OSError:
        abort(409, "The file is in use right now. Pause the player and try again.")
    except Exception as e:
        abort(500, str(e) or e.__class__.__name__)
    kinds = probe_media(media_path(rec["file_name"]))
    shelve_media(rec["file_name"], kinds["has_video"])  # the picture gone, it belongs with the sound
    update(rid, **kinds)
    return as_json(get_recording(rid))


@app.post("/api/recordings/<int:rid>/retranscribe")
def retranscribe(rid):
    body = request.get_json(silent=True) or {}
    model, language = body.get("model", "small"), body.get("language", "tr")
    speaker_count = check_options(model, language, body.get("speakers", "auto"))
    rec = get_recording(rid)
    if rec["status"] in ACTIVE:
        abort(409, "Already in progress")
    with db() as c:
        c.execute("DELETE FROM segments WHERE recording_id=?", (rid,))
    update(rid, model=model, language=language, speaker_count=speaker_count, speaker_names=None, job="transcribe",
           status="queued", progress=0, error=None, detected_language=None, started_at=None, finished_at=None,
           **(split_choice(body) if rec["source_map"] else {}))
    _wake.set()
    return as_json(get_recording(rid))


@app.post("/api/recordings/<int:rid>/stop")
def stop(rid):
    """Stop where it is and keep what was transcribed; the rest can be picked up later."""
    rec = get_recording(rid)
    if rec["status"] != "processing":
        abort(409, "There is nothing to stop right now")
    if not rec["segment_count"]:
        abort(409, "Nothing has been transcribed yet")
    _stop.add(rid)
    return as_json(rec)


@app.post("/api/recordings/<int:rid>/continue")
def continue_job(rid):
    """Pick a stopped recording up where it left off: run_job resumes after the last line."""
    rec = get_recording(rid)
    if rec["status"] != "stopped":
        abort(409, "This recording is not stopped")
    if rec["live"]:  # there is more of it coming; transcribing now would stop at this minute
        abort(409, "This recording is still being made. Continue works once it is finished.")
    update(rid, status="queued", error=None, finished_at=None)
    _wake.set()
    return as_json(get_recording(rid))


def split_choice(body):
    """Which recorded side the person says held more than one person. Neither is the common case and
    the best one: the channels answer it outright, so no model runs and nothing is guessed."""
    return {"split_mic": 1 if body.get("splitMic") else 0,
            "split_far": 1 if body.get("splitFar") else 0}


@app.post("/api/recordings/<int:rid>/detect_speakers")
def detect_speakers(rid):
    """Re-run only speaker detection, keeping the transcript and any revisions."""
    body = request.get_json(silent=True) or {}
    rec = get_recording(rid)
    if rec["status"] in ACTIVE:
        abort(409, "Already in progress")
    if not rec["segment_count"]:
        abort(409, "There is no transcript to label yet")
    if rec["source_map"]:  # the sources are read off the channels, so there is no number to pick
        update(rid, **split_choice(body), job="diarize", status="queued", progress=0, error=None)
        _wake.set()
        return as_json(get_recording(rid))
    speakers = body.get("speakers", "auto")
    if speakers not in SPEAKER_CHOICES:
        abort(400, "Unknown speaker option")
    if SPEAKER_CHOICES[speakers] in (0, 1):  # one person: label every line as that one, no job needed
        update(rid, speaker_count=SPEAKER_CHOICES[speakers])
        label_single(rid)
        return as_json(get_recording(rid))
    update(rid, speaker_count=SPEAKER_CHOICES[speakers], job="diarize", status="queued", progress=0, error=None)
    _wake.set()
    return as_json(get_recording(rid))


@app.patch("/api/recordings/<int:rid>/speakers")
def rename_speakers(rid):
    """Rename speakers; every line labelled with that speaker follows. Two speakers given the
    same name are one person, so they are merged onto the earliest of them."""
    names = (request.get_json(silent=True) or {}).get("names")
    if not isinstance(names, dict):
        abort(400, "names is required")
    rec = get_recording(rid)
    current = json.loads(rec["speaker_names"] or "{}")
    for key, value in names.items():
        if key not in current:
            abort(400, "Unknown speaker")
        value = " ".join(str(value).split())[:40]
        if not value:
            abort(400, "A speaker name cannot be empty")
        current[key] = value

    merged = []
    by_name = {}
    for key in sorted(current, key=int):  # the earliest speaker of a name is the one that survives
        by_name.setdefault(current[key].casefold(), []).append(key)
    for keys in by_name.values():
        keeper, duplicates = keys[0], keys[1:]
        if not duplicates:
            continue
        with db() as c:
            placeholders = ",".join("?" * len(duplicates))
            lines = c.execute(f"UPDATE segments SET speaker=? WHERE recording_id=? AND speaker IN ({placeholders})",
                              (int(keeper), rid, *map(int, duplicates))).rowcount
        for key in duplicates:
            del current[key]
        merged.append({"name": current[keeper], "lines": lines, "count": len(duplicates) + 1})

    update(rid, speaker_names=json.dumps(current, ensure_ascii=False))
    return {**as_json(get_recording(rid)), "merged": merged}


@app.delete("/api/recordings/<int:rid>")
def delete(rid):
    rec = get_recording(rid)
    if rec["live"]:  # it is being written this second; stopping the recorder is how it ends
        abort(409, "This is being recorded right now. Stop the recording first.")
    _stop.discard(rid)
    if rec["status"] in ("loading", "processing"):
        _cancel[rid] = rec["file_name"]
    with db() as c:
        c.execute("DELETE FROM recordings WHERE id=?", (rid,))
    purge_files(rid, rec["file_name"])
    if rec.get("session_dir"):  # its frames and events go with it, or the next sweep imports it again
        shutil.rmtree(SESSIONS / rec["session_dir"], ignore_errors=True)
    return "", 204


@app.get("/api/recordings/<int:rid>/segments")
def segments(rid):
    since = request.args.get("from", 0, type=int)
    with db() as c:
        rows = c.execute('SELECT idx, start, "end", text, original_text, speaker, hidden FROM segments '
                         'WHERE recording_id=? AND idx>=? ORDER BY idx', (rid, since)).fetchall()
    return jsonify([dict(r) for r in rows])


@app.patch("/api/recordings/<int:rid>/segments/<int:idx>")
def edit_segment(rid, idx):
    """Revise one transcript line. The model's text is kept in original_text; typing it back reverts."""
    text = ((request.get_json(silent=True) or {}).get("text") or "").strip()
    if not text:
        abort(400, "Text is required")
    where = "WHERE recording_id=? AND idx=?"
    with db() as c:
        row = c.execute(f"SELECT text, original_text FROM segments {where}", (rid, idx)).fetchone()
        if row is None:
            abort(404)
        original = row["original_text"] if row["original_text"] is not None else row["text"]
        c.execute(f"UPDATE segments SET text=?, original_text=? {where}",
                  (text, None if text == original else original, rid, idx))
        seg = c.execute(f'SELECT idx, start, "end", text, original_text, speaker, hidden FROM segments {where}',
                        (rid, idx)).fetchone()
    return dict(seg)


@app.post("/api/recordings/<int:rid>/replace")
def replace_word(rid):
    """Apply one word fix to every other line that still has the misspelling.
    Whole words only and case-sensitive, so a fix never lands inside another word."""
    body = request.get_json(silent=True) or {}
    old, new = (body.get("from") or "").strip(), (body.get("to") or "").strip()
    if not old or not new or old == new:
        abort(400, "from and to are required and must differ")
    skip = {int(i) for i in body.get("skip") or []}
    pattern = re.compile(rf"\b{re.escape(old)}\b")
    changed = []
    with db() as c:
        rows = c.execute('SELECT idx, text, original_text FROM segments WHERE recording_id=? ORDER BY idx',
                         (rid,)).fetchall()
        for r in rows:
            if r["idx"] in skip or not pattern.search(r["text"]):
                continue
            text = pattern.sub(new, r["text"])
            original = r["original_text"] if r["original_text"] is not None else r["text"]
            original = None if text == original else original
            c.execute('UPDATE segments SET text=?, original_text=? WHERE recording_id=? AND idx=?',
                      (text, original, rid, r["idx"]))
            changed.append({"idx": r["idx"], "text": text, "original_text": original,
                            "previous": {"text": r["text"], "original_text": r["original_text"]}})
    return {"changed": changed}


@app.post("/api/recordings/<int:rid>/speaker_lines")
def set_line_speakers(rid):
    """Move lines to another speaker. Takes [{idx, speaker}] and returns the previous
    speaker of every line it touched, so the same endpoint undoes itself."""
    items = (request.get_json(silent=True) or {}).get("items") or []
    rec = get_recording(rid)
    known = json.loads(rec["speaker_names"] or "{}")
    changed = []
    with db() as c:
        for item in items:
            idx, speaker = int(item["idx"]), int(item["speaker"])
            if str(speaker) not in known:
                abort(400, "Unknown speaker")
            row = c.execute("SELECT speaker FROM segments WHERE recording_id=? AND idx=?", (rid, idx)).fetchone()
            if row is None or row["speaker"] == speaker:
                continue
            c.execute("UPDATE segments SET speaker=? WHERE recording_id=? AND idx=?", (speaker, rid, idx))
            changed.append({"idx": idx, "speaker": speaker, "previous": {"speaker": row["speaker"]}})
    return {"changed": changed}


@app.post("/api/recordings/<int:rid>/hide_lines")
def hide_lines(rid):
    """Hide lines from the transcript (or bring them back). The audio is never touched."""
    items = (request.get_json(silent=True) or {}).get("items") or []
    get_recording(rid)
    changed = []
    with db() as c:
        for item in items:
            idx, hidden = int(item["idx"]), 1 if item.get("hidden", True) else 0
            row = c.execute("SELECT hidden FROM segments WHERE recording_id=? AND idx=?", (rid, idx)).fetchone()
            if row is None or row["hidden"] == hidden:
                continue
            c.execute("UPDATE segments SET hidden=? WHERE recording_id=? AND idx=?", (hidden, rid, idx))
            changed.append({"idx": idx, "hidden": hidden, "previous": {"hidden": row["hidden"]}})
    return {"changed": changed}


@app.post("/api/recordings/<int:rid>/restore")
def restore_segments(rid):
    """Undo for the bulk replace: write back the exact values the client held."""
    items = (request.get_json(silent=True) or {}).get("items") or []
    with db() as c:
        for item in items:
            c.execute('UPDATE segments SET text=?, original_text=? WHERE recording_id=? AND idx=?',
                      (item["text"], item.get("original_text"), rid, int(item["idx"])))
    return {"restored": len(items)}


@app.get("/api/recordings/<int:rid>/audio")
def audio(rid):
    rec = get_recording(rid)
    if not rec["file_name"] and rec["capture"] == "package" and rec["duration"]:
        path = silent_track(rid, rec["duration"])  # no sound came with it: play the screens in silence
    else:
        path = media_path(rec["file_name"] or "")
        if not rec["file_name"] or not path.is_file():
            abort(404)
    size = path.stat().st_size
    # Serve bounded ranges and close the file at once: a handle held open by a streaming
    # response would block renaming the file on Windows. Players ask for the next range.
    rng = request.range.range_for_length(size) if request.range else (0, size)
    if rng is None:
        return Response(status=416, headers={"Content-Range": f"bytes */{size}"})
    start, stop = rng[0], (min(rng[1], rng[0] + AUDIO_CHUNK) if request.range else size)
    with open(path, "rb") as f:
        f.seek(start)
        data = f.read(stop - start)
    headers = {"Accept-Ranges": "bytes",
               # no-store: Chrome otherwise holds a cache lock per URL, so a second tab's player never loads
               "Cache-Control": "no-store"}
    if request.range:
        headers["Content-Range"] = f"bytes {start}-{stop - 1}/{size}"
    return Response(data, 206 if request.range else 200, headers=headers,
                    mimetype=mimetypes.guess_type(path.name)[0] or "application/octet-stream")


def export_markdown(rid):
    """The transcript as the .md file, bytes and name. One text, whether it is handed to the browser
    or written into the chosen folder."""
    rec = get_recording(rid)
    with db() as c:
        segs = c.execute('SELECT start, text, speaker FROM segments WHERE recording_id=? AND hidden=0 ORDER BY idx',
                         (rid,)).fetchall()
    names = json.loads(rec["speaker_names"] or "{}")
    lang = rec["language"]
    if rec["language"] == "auto" and rec["detected_language"]:
        lang = f"Auto-detected ({rec['detected_language']})"
    lines = [
        f"# {rec['title']}", "",
        f"- **File:** {rec['original_name']}",
        f"- **Added:** {rec['created_at'][:16].replace('T', ' ')}",
        f"- **Duration:** {fmt_ts(rec['duration'] or 0)}",
        f"- **Language:** {lang}",
        f"- **Model:** {MODELS.get(rec['model'], (rec['model'],))[0]}", "",
        "## Transcript", "",
    ]
    if rec["status"] == "stopped":  # a partial transcript must say so, or it reads as the whole thing
        heard = (rec["progress"] or 0) * (rec["duration"] or 0)  # the same basis the card shows
        lines.insert(-3, f"- **Partial:** stopped at {round((rec['progress'] or 0) * 100)}%, "
                         f"the first {fmt_ts(heard)} of {fmt_ts(rec['duration'] or 0)} is transcribed.")
    if names:
        lines.insert(-3, f"- **Speakers:** {', '.join(names[k] for k in sorted(names, key=int))}")
    def who(s):
        name = names.get(str(s["speaker"]))
        return f"{fmt_ts(s['start'])} {name}" if name else fmt_ts(s["start"])
    lines += [f"**[{who(s)}]** {s['text']}  " for s in segs]
    return ("\n".join(lines) + "\n").encode("utf-8"), f"{safe_stem(rec['title'])}.md"


@app.post("/api/sessions/import")
def import_now():
    """The tray's Stop: the session it just closed becomes a recording now, not at the next sweep,
    so the page it opens already shows it."""
    require_same_origin()
    return jsonify([as_json(get_recording(rid)) for rid in import_sessions()])


@app.post("/api/recordings/<int:rid>/package")
def start_package(rid):
    """Pack a workday session for the consultant who writes its tutorial. Minutes of work (reading
    the screens, blurring them, reading them again), so it runs beside the request."""
    require_same_origin()
    rec = get_recording(rid)
    if rec["capture"] != "session":
        abort(400, "Only a workday session can be packed")
    if rec["status"] in ACTIVE:
        abort(409, "Wait until the transcript is finished")
    if _packing.get(rid, {}).get("status") == "packing":
        abort(409, "This session is being packed already")
    threading.Thread(target=make_package, args=(rid,), daemon=True).start()
    return jsonify(status="packing"), 202


@app.get("/api/recordings/<int:rid>/package")
def package_status(rid):
    return jsonify(_packing.get(rid) or {"status": None})


def frames_dir(rec):
    """Where a session's (or a package's) frames are: the session's own folder, or the tutorial's
    work folder, which keeps its links after the session's own copies expire."""
    for d in (SESSIONS / (rec["session_dir"] or "-") / "frames", LESSON_WORK / str(rec["id"]) / "frames"):
        if d.is_dir() and any(d.glob("f_*.jpg")):
            return d
    return None


@app.get("/api/recordings/<int:rid>/frames")
def list_frames(rid):
    """The screens a session kept, in order. A frame's name says its second: f_N is second N-1."""
    rec = get_recording(rid)
    if rec["capture"] not in ("session", "package"):
        abort(404)
    d = frames_dir(rec)
    return jsonify(frames=sorted(p.name for p in d.glob("f_*.jpg")) if d else [], gone=d is None)


@app.get("/api/recordings/<int:rid>/frames/<name>")
def one_frame(rid, name):
    rec = get_recording(rid)
    d = frames_dir(rec)
    if not d or not re.fullmatch(r"f_\d+\.jpg", name) or not (d / name).is_file():
        abort(404)
    resp = send_file(d / name, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "private, max-age=86400"  # a frame never changes once written
    return resp


@app.post("/api/recordings/<int:rid>/package/show")
def show_package(rid):
    require_same_origin()
    done = _packing.get(rid) or {}
    if done.get("status") != "done" or not Path(done["path"]).is_file():
        abort(404, "There is no package for this session yet")
    subprocess.Popen(f'explorer /select,"{done["path"]}"')  # one string: explorer reads its own command line
    return "", 204


@app.get("/api/recordings/<int:rid>/lesson.zip")
def lesson_zip(rid):
    """The finished tutorial as one file, to send back to whoever the recording came from. Opened
    from disk the page reads on its own; it only cannot save edits there."""
    rec = get_recording(rid)
    out = lesson_out(rid)
    if rec["lesson_status"] != "done" or not (out / "index.html").exists():
        abort(404, "There is no finished tutorial for this recording")
    import tempfile
    import zipfile
    tmp = Path(tempfile.mkdtemp()) / "t.zip"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in out.rglob("*"):
            if p.is_file():
                z.write(p, Path(safe_stem(rec["title"])) / p.relative_to(out))
    return send_file(tmp, as_attachment=True, download_name=f"{safe_stem(rec['title'])} - tutorial.zip")


@app.post("/api/recordings/<int:rid>/lesson")
def start_lesson(rid):
    """Turn a finished recording into a lesson page. The work goes in the same queue as everything
    else on this machine, behind any transcript that is still waiting."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    writer = body.get("writer") or writers.read_settings(setting)["writer"]
    if writer not in LESSON_WRITERS:
        abort(400, "Unknown writer")
    rec = get_recording(rid)
    if rec["status"] in ACTIVE:
        abort(409, "Wait until the transcript is finished")
    if not rec["segment_count"] and rec["capture"] not in ("session", "package"):  # silent work still has its screens
        abort(409, "There is no transcript to make a lesson from")
    if rec["lesson_status"] in ("queued", "preparing", "writing", "building"):
        abort(409, "A lesson for this recording is already being made")
    missing = writer_ready(writer)
    if not body.get("writer") and not setting("writer"):
        missing = "No AI is connected to write tutorials yet. Connect one in the top bar."
    if missing:  # refused here, under Start, not an hour later when the writer's turn comes
        abort(409, missing)
    # Two different asks wear one button. **After a failure it is a retry**: everything on disk is
    # kept and the writer carries on in its own session, because the usual failure is an
    # interruption and starting again would throw away the hour that was already spent. **After a
    # finished lesson it is a remake**: the cards are written from scratch, so the old ones and the
    # old session go. Either way the frames and the OCR stay — they are this machine's own reading
    # of a recording that has not changed, and they are the twenty minutes nobody wants to repeat.
    again = rec["lesson_status"] == "done"
    if again:
        out = lesson_out(rid)
        (out / "lesson.json").unlink(missing_ok=True)
        shutil.rmtree(out / "img", ignore_errors=True)
    blur = 0 if body.get("blur") is False else 1  # blurring is the default; only an explicit no turns it off
    # a retry or a remake stays in the folder it began in; a first tutorial gets one of its own
    with db() as c:
        had = c.execute("SELECT out_dir FROM lessons WHERE recording_id=?", (rid,)).fetchone()
    out_dir = had["out_dir"] if had and had["out_dir"] else (None if had else str(new_lesson_dir(rec["title"])))
    with db() as c:
        c.execute("INSERT INTO lessons (recording_id, status, writer, blur, out_dir, created_at) VALUES (?,'queued',?,?,?,?) "
                  "ON CONFLICT(recording_id) DO UPDATE SET status='queued', writer=excluded.writer, "
                  "blur=excluded.blur, error=NULL, stage=NULL, progress=0, finished_at=NULL, pid=NULL"
                  + (", session=NULL, coverage=NULL, cards=NULL" if again else ""),
                  (rid, writer, blur, out_dir, now()))
    _wake.set()
    return as_json(get_recording(rid))


@app.get("/api/recordings/<int:rid>/lesson/notes")
def get_lesson_notes(rid):
    """What the reader has changed and written. The page itself is built with this layer already
    applied; this is for anything else that wants to know."""
    get_recording(rid)
    return read_notes(rid)


@app.put("/api/recordings/<int:rid>/lesson/notes")
def put_lesson_note(rid):
    """One correction, or one note, saved on its own. A correction is stored with the text it was
    made against, so a later remake of the cards cannot pin it to a sentence it was never about;
    an empty one, or the original typed back, removes it instead of storing a blank."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    path, text = str(body.get("path") or ""), str(body.get("text") or "")
    data = read_notes(rid)
    data.setdefault("done", {})
    if body.get("kind") == "done":
        # ticking something off is not a correction: it stores no text and nothing can be lost by it
        if not DONE_PATH.fullmatch(path):
            abort(400, "That is not something that can be done")
        if body.get("done"):
            data["done"][path] = True
            # a step is either carried out or passed over: the other mark gives way here, so the
            # two can never both be true however the page that set them behaved
            twin = path[:-8] if path.endswith(".skipped") else path + ".skipped"
            if path.startswith("cards."):
                data["done"].pop(twin, None)
        else:
            data["done"].pop(path, None)
        write_notes(rid, data)
        notes_changed(rid)
        return {"path": path, "done": bool(body.get("done"))}
    if body.get("kind") == "note":
        if not NOTE_PATH.fullmatch(path):
            abort(400, "That is not a place for a note")
        text = text.strip()
        if text:
            data["notes"][path] = {"text": text, "under": str(body.get("under") or ""), "at": now()}
        else:
            data["notes"].pop(path, None)  # the only way to take a note back is to empty it
        write_notes(rid, data)
        notes_changed(rid)
        return {"text": text}
    if body.get("kind") != "edit":
        abort(400, "Unknown kind")
    if not EDIT_PATH.fullmatch(path):
        abort(400, "That is not a field of this lesson")
    was, plain = lesson_field(rid, path)
    if was is None:
        abort(409, "That field is not in this lesson any more")
    text = text.strip()
    if text and text != was:
        data["edits"][path] = {"text": text, "was": was, "at": now()}
    else:
        data["edits"].pop(path, None)
    write_notes(rid, data)
    notes_changed(rid)
    mine = data["edits"].get(path)
    return {"text": mine["text"] if mine else was, "revised": bool(mine), "plain": plain,
            "was": no_markup(was) if mine else ""}


@app.delete("/api/recordings/<int:rid>/lesson")
def delete_lesson(rid):
    """Throw the lesson away. The page can be made again from the recording, so nothing is lost that
    this machine cannot rebuild - and the working folder holds the unblurred frames, which is the
    one thing worth being rid of."""
    require_same_origin()
    rec = get_recording(rid)
    if rec["lesson_status"] in ("preparing", "writing", "building"):
        abort(409, "It is being made right now")
    out = lesson_out(rid)
    with db() as c:
        c.execute("DELETE FROM lessons WHERE recording_id=?", (rid,))
    for folder in (out, LESSON_WORK / str(rid)):
        shutil.rmtree(folder, ignore_errors=True)
    return "", 204


@app.get("/lessons/<int:rid>/")
@app.get("/lessons/<int:rid>/<path:name>")
def lesson_page(rid, name="index.html"):
    """The built page and its pictures. Served from the lesson folder only, never from the working
    folder beside it, which is where the unblurred originals stay."""
    root = lesson_out(rid).resolve()
    path = (root / name).resolve()
    if root not in path.parents and path != root:
        abort(404)
    if not path.is_file():
        abort(404)
    out = send_file(path, max_age=0)
    if path.name == "index.html":
        # the page is rebuilt on every edit and on every change to the build itself, so a reader
        # must never be handed the copy their browser kept, not even from the back/forward cache
        out.headers["Cache-Control"] = "no-store"
    return out


@app.get("/api/recordings/<int:rid>/export.md")
def export_md(rid):
    data, name = export_markdown(rid)
    return send_file(io.BytesIO(data), mimetype="text/markdown", as_attachment=True, download_name=name)


# ---------------------------------------------------------------- the save folder

@app.get("/api/settings")
def read_settings():
    folder = save_folder()
    return {"save_folder": str(folder) if folder else None,
            "folder_name": folder.name if folder else None,
            "missing": bool(folder and not folder.is_dir())}


@app.put("/api/settings/save-folder")
def set_save_folder():
    """Takes a folder typed or pasted into the page. The window below is the easy way; this is the
    way that still works when a dialog cannot open."""
    require_same_origin()
    raw = ((request.get_json(silent=True) or {}).get("path") or "").strip().strip('"')
    if not raw:
        abort(400, "Say which folder")
    folder = Path(raw)
    if not folder.is_absolute():
        abort(400, "Give the whole path, starting at the drive")
    if not folder.is_dir():
        abort(400, "There is no folder at that path")
    set_setting("save_folder", str(folder))
    return read_settings()


@app.post("/api/settings/save-folder")
def pick_save_folder():
    """Opens Windows' own folder window. The page waits for it, so it says so while it waits."""
    require_same_origin()
    folder = ask_for_folder(save_folder(), "Choose where exports are saved")
    if folder is None:
        return {"cancelled": True, **read_settings()}
    set_setting("save_folder", str(folder))
    return read_settings()


@app.post("/api/settings/save-folder/open")
def show_save_folder():
    require_same_origin()
    folder = save_folder()
    if not folder or not folder.is_dir():
        abort(409, "There is no folder to open")
    os.startfile(folder)  # noqa: S606 - the folder the person chose themselves, nothing else
    return {"opened": str(folder)}


# ------------------------------------------------------------ where tutorials are made

def lessons_folder_state():
    folder = lessons_folder()
    return {"path": str(folder), "name": folder.name, "default": not setting("lessons_folder")}


@app.get("/api/settings/lessons-folder")
def read_lessons_folder():
    return lessons_folder_state()


@app.post("/api/settings/lessons-folder")
def pick_lessons_folder():
    """Opens Windows' own folder window on the current folder. New tutorials go where it says."""
    require_same_origin()
    current = lessons_folder()
    folder = ask_for_folder(current if current.is_dir() else Path.home(), "Choose where tutorials are saved")
    if folder is None:
        return {"cancelled": True, **lessons_folder_state()}
    set_setting("lessons_folder", None if folder == LESSONS_DEFAULT else str(folder))
    return lessons_folder_state()


@app.put("/api/settings/lessons-folder")
def set_lessons_folder():
    """A folder typed or pasted into the page: the way that still works when a window cannot open."""
    require_same_origin()
    raw = ((request.get_json(silent=True) or {}).get("path") or "").strip().strip('"')
    if not raw:
        abort(400, "Say which folder")
    folder = Path(raw)
    if not folder.is_absolute():
        abort(400, "Give the whole path, starting at the drive")
    if not folder.is_dir():
        abort(400, "There is no folder at that path")
    set_setting("lessons_folder", None if folder == LESSONS_DEFAULT else str(folder))
    return lessons_folder_state()


@app.post("/api/settings/lessons-folder/open")
def show_lessons_folder():
    require_same_origin()
    folder = lessons_folder()
    folder.mkdir(parents=True, exist_ok=True)  # the default folder may not exist before the first tutorial
    os.startfile(folder)  # noqa: S606 - the folder tutorials are saved in, nothing else
    return {"opened": str(folder)}


# ------------------------------------------------------------ who writes the tutorials

def writer_state(check=None, fresh=False):
    """Everything the writer's settings show: the choice, Codex's own state, which keys are set
    (their last four characters only) and the chosen models."""
    st = writers.read_settings(setting)
    st["names"] = LESSON_WRITERS
    st["codex"] = writers.codex_status(fresh)
    if check:
        st["checked"] = check
    return st


@app.get("/api/writer")
def get_writer():
    return writer_state(fresh=bool(request.args.get("fresh")))


@app.put("/api/writer")
def put_writer():
    """Which writer, and which model for it. Saved the moment it is picked."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    writer = body.get("writer")
    if writer is not None:
        if writer not in LESSON_WRITERS:
            abort(400, "Unknown writer")
        set_setting("writer", writer)
    if "model" in body:
        target = body.get("for") or writers.read_settings(setting)["writer"]
        if target not in LESSON_WRITERS:
            abort(400, "Unknown writer")
        set_setting(f"writer_model_{target}", body["model"] or None)
    return writer_state()


@app.put("/api/writer/key")
def put_writer_key():
    """A key is tried against its provider before it is kept, so a typo is caught here and not an
    hour into a tutorial."""
    require_same_origin()
    body = request.get_json(silent=True) or {}
    writer, key = body.get("writer"), (body.get("key") or "").strip()
    if writer not in ("claude", "openrouter"):
        abort(400, "This writer takes no key")
    if not key:
        abort(400, "Paste the key first")
    try:
        said = writers.check_key(writer, key)
    except writers.WriterError as e:
        abort(400, f"The key was refused: {e}")
    set_setting(f"writer_key_{writer}", key)
    set_setting("writer", writer)
    return writer_state(said)


@app.delete("/api/writer/key/<writer>")
def delete_writer_key(writer):
    require_same_origin()
    if writer not in ("claude", "openrouter"):
        abort(400, "This writer takes no key")
    set_setting(f"writer_key_{writer}", None)
    return writer_state()


@app.get("/api/writer/models")
def get_writer_models():
    writer = request.args.get("writer", "codex")
    if writer not in LESSON_WRITERS:
        abort(400, "Unknown writer")
    key = setting(f"writer_key_{writer}")
    if writer == "claude" and not key:
        abort(409, "Add the key first: the list of models comes from it")
    try:
        models = writers.api_models(writer, key)
    except writers.WriterError as e:
        abort(502, f"The list of models could not be read: {e}")
    chosen = setting(f"writer_model_{writer}")
    return {"models": models, "chosen": chosen,
            "default": None if writer == "codex" else writers.default_model(writer, models)}


@app.post("/api/writer/codex/sign-in")
def codex_sign_in():
    require_same_origin()
    try:
        writers.codex_sign_in()
    except writers.WriterError as e:
        abort(409, str(e))
    return {"started": True}


@app.post("/api/writer/codex/install")
def codex_install():
    require_same_origin()
    try:
        writers.codex_install()
    except writers.WriterError as e:
        abort(409, f"Codex could not be installed: {e}")
    return writer_state()


@app.get("/api/writer/openrouter/connect")
def openrouter_connect():
    """Off to OpenRouter's own page, where the person approves and gets a key made for this app."""
    back = request.host_url.rstrip("/") + "/api/writer/openrouter/callback"
    return redirect(writers.openrouter_auth_url(back))


@app.get("/api/writer/openrouter/callback")
def openrouter_callback():
    """OpenRouter sends the person back here. No same-origin check: this request comes from
    openrouter.ai by design; the one-time state and the PKCE verifier are what guard it."""
    code, state = request.args.get("code"), request.args.get("state")
    if not code or not state:
        return redirect("/?writer=openrouter-cancelled")
    try:
        key = writers.openrouter_exchange(code, state)
    except writers.WriterError as e:
        return redirect("/?writer=openrouter-failed&why=" + urllib.parse.quote(str(e)[:200]))
    set_setting("writer_key_openrouter", key)
    set_setting("writer", "openrouter")
    return redirect("/?writer=openrouter-connected")


def refresh_explorer(folder):
    """F5 for the Explorer windows already showing this folder. On a WSL or other network path Windows
    never tells Explorer that a file was added (SHChangeNotify changes nothing either), so a window left
    open from an earlier save went on without the new file (owner, 2026-12-07)."""
    script = ("(New-Object -ComObject Shell.Application).Windows() | "
              "Where-Object { $_.Document.Folder.Self.Path -eq $env:VTT_FOLDER } | ForEach-Object { $_.Refresh() }")
    subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                     env={**os.environ, "VTT_FOLDER": str(folder)}, creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


@app.post("/api/recordings/<int:rid>/save")
def save_to_folder(rid):
    """Write the transcript, or a copy of the recording, into the chosen folder. The file is already
    on this machine, so a recording is copied rather than sent through the browser and back."""
    require_same_origin()
    what = (request.get_json(silent=True) or {}).get("what")
    if what not in ("md", "media"):
        abort(400, "Say what to save: md or media")
    folder = save_folder()
    if not folder:
        abort(409, "No folder has been chosen yet")
    if not folder.is_dir():
        abort(409, f"The folder is not there any more: {folder}")
    rec = get_recording(rid)
    if what == "md":
        data, name = export_markdown(rid)
        name = free_name(folder, *os.path.splitext(name))
        (folder / name).write_bytes(data)
        refresh_explorer(folder)
        return {"saved": name, "folder": str(folder), "path": str(folder / name)}
    if not rec["file_name"]:
        abort(409, "There is no file")
    src = media_path(rec["file_name"])
    if not src.is_file():
        abort(404)
    twin = folder / src.name  # the same recording saved twice is not two gigabytes of the same film
    if twin.is_file() and twin.stat().st_size == src.stat().st_size:
        return {"already": twin.name, "folder": str(folder), "path": str(twin)}
    name = free_name(folder, *os.path.splitext(src.name))
    shutil.copy2(src, folder / name)
    refresh_explorer(folder)
    return {"saved": name, "folder": str(folder), "path": str(folder / name)}


def import_existing(src, title=None, transcript_txt=None, model="small", language="tr"):
    """Add an audio file from disk to the history. With a transcript .txt in the
    '[HH:MM:SS - HH:MM:SS] text' format it is stored as done, otherwise queued."""
    src = Path(src)
    with db() as c:
        rid = c.execute("INSERT INTO recordings (title, original_name, created_at, language, model, status) "
                        "VALUES (?,?,?,?,?,'uploading')", (title or src.stem, src.name, now(), language, model)).lastrowid
    file_name = audio_name_for(title or src.stem, src.suffix.lower())
    shutil.copy2(src, SOUND / file_name)
    kinds = probe_media(SOUND / file_name)
    shelve_media(file_name, kinds["has_video"])
    if not transcript_txt:
        update(rid, file_name=file_name, **kinds, status="queued")
        return rid
    secs = lambda t: sum(int(x) * m for x, m in zip(t.split(":"), (3600, 60, 1)))
    pat = re.compile(r"^\[(\d\d:\d\d:\d\d) - (\d\d:\d\d:\d\d)\] ?(.*)$")
    rows = [m.groups() for m in map(pat.match, Path(transcript_txt).read_text(encoding="utf-8").splitlines()) if m]
    import av
    with av.open(str(media_path(file_name))) as cont:
        duration = cont.duration / 1_000_000 if cont.duration else None
    with db() as c:
        c.executemany('INSERT INTO segments (recording_id, idx, start, "end", text) VALUES (?,?,?,?,?)',
                      [(rid, i, secs(a), secs(b), t.strip()) for i, (a, b, t) in enumerate(rows)])
    update(rid, file_name=file_name, **kinds, status="done",
           progress=1.0, duration=duration, detected_language=language, finished_at=now())
    return rid


init_db()

def only_server():
    """One server to a data folder. The tray and the shortcut starting it together used to leave two,
    each with its own transcription worker."""
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    name = "Local\\VoiceToText.Server." + hashlib.sha1(str(ROOT).lower().encode()).hexdigest()[:16]
    only_server.handle = k.CreateMutexW(None, False, name)  # held until the process ends
    return k.GetLastError() != 183  # ERROR_ALREADY_EXISTS


if __name__ == "__main__":
    if not only_server():
        sys.exit(0)
    port = address.take()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=live_watch, daemon=True).start()
    threading.Thread(target=session_watch, daemon=True).start()
    threading.Thread(target=writers.codex_status, daemon=True).start()  # the top bar's label needs it at once
    threading.Thread(target=dictate_model, daemon=True).start()  # the first dictation then waits for no load
    _wake.set()
    app.run(host=HOST, port=port, threaded=True)
