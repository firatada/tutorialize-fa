"""Who writes a tutorial's cards, and how each kind of writer is driven.

Everything else in a tutorial runs on this machine and gives the same result every time; choosing
the steps and writing the cards needs a model, and the person picks whose. There are two families
(mindmap voice-to-text.md, "Who writes the cards is the user's own account"):

- **an agent with a folder**: Codex, on the person's own ChatGPT plan. The CLI reads the working
  folder and runs its own loop; app.py drives it.
- **an API with a prompt**: Claude on an Anthropic API key, or any model on an OpenRouter key. The
  model only answers; the loop that reads files, runs the two helper scripts and looks at pictures
  is written here (`ApiWriter`), confined to the lesson's two folders.

Keys are stored in this machine's database and never sent back to the page whole. Nothing here runs
until a tutorial is asked for, or the person opens the writer's settings.
"""

import base64
import hashlib
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# The names a person sees: on the progress line ("Choosing the steps ... (Claude, on your API key)")
# and in the settings.
LESSON_WRITERS = {
    "codex": "Codex, on your ChatGPT plan",
    "claude": "Claude, on your Anthropic API key",
    "openrouter": "OpenRouter, on your OpenRouter key",
}
DEFAULT_WRITER = "codex"

ANTHROPIC = "https://api.anthropic.com/v1"
OPENROUTER = "https://openrouter.ai/api/v1"
# Picked when the person has not chosen: the strongest affordable model that reads pictures and
# calls tools. Only used if the provider's own list still carries it.
PREFERRED = {"claude": ["claude-sonnet-5-5", "claude-opus-5-5"],
             "openrouter": ["anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5"]}

# The helper scripts the writer may run (from tools/lesson). The build is the app's own job and its
# coverage check is the gate, so lesson-build.py is not on the list.
SCRIPTS = ("keyframes.py", "pii.py")


# ------------------------------------------------------------------ settings

def read_settings(setting):
    """The writer choice as the page shows it; keys only as their last four characters."""
    writer = setting("writer") or DEFAULT_WRITER
    if writer not in LESSON_WRITERS:
        writer = DEFAULT_WRITER
    # chosen: the person picked one themselves. Until then the top bar asks them to connect one.
    return {"writer": writer, "chosen": bool(setting("writer")),
            "models": {w: setting(f"writer_model_{w}") for w in LESSON_WRITERS},
            "keys": {w: mask(setting(f"writer_key_{w}")) for w in ("claude", "openrouter")}}


def mask(key):
    return f"…{key[-4:]}" if key else None


# ------------------------------------------------------------------ the connection

# Where each writer's model lives: a failed turn is told apart from a lost connection by whether
# this host answers at all (mindmap background-jobs.md, "A lost connection is waited out").
HOSTS = {"codex": "chatgpt.com", "claude": "api.anthropic.com", "openrouter": "openrouter.ai"}
ONLINE_CHECK_S = 10  # how often a tutorial waiting for the connection looks again


class Offline(Exception):
    """The writer's host cannot be reached: the tutorial waits for the connection, it has not failed."""


def reachable(host, timeout=5):
    try:
        socket.create_connection((host, 443), timeout=timeout).close()
        return True
    except OSError:  # no route, no DNS, refused: all the same here
        return False


# ------------------------------------------------------------------ http

def http(method, url, key=None, body=None, provider=None, timeout=60):
    """One JSON request. Raises WriterError with the provider's own message on a refusal."""
    headers = {"Content-Type": "application/json", "User-Agent": "tutorialize-fa"}
    if provider == "claude" and key:
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif key:
        headers["Authorization"] = f"Bearer {key}"
    if provider == "openrouter":
        headers["X-Title"] = "tutorialize-fa"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            said = json.loads(text)
            said = said.get("error", said)
            said = said.get("message", said) if isinstance(said, dict) else said
        except ValueError:
            said = text[:300]
        raise WriterError(str(said), status=e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise WriterError(f"Could not reach {urllib.parse.urlparse(url).netloc}: {getattr(e, 'reason', e)}",
                          status=0) from None


class WriterError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ codex

def codex_exe():
    return shutil.which("codex") or shutil.which("codex.cmd")


_codex_seen = {"at": 0.0, "st": None}
CODEX_STATUS_TTL = 300  # seconds a reading stays good for the top bar


def codex_status(fresh=False):
    """Installed? Signed in with ChatGPT? Read from the CLI itself, never guessed.

    Asking the CLI starts node and takes about a second (several on a cold start), and the top bar's
    label waits for it, so a reading is kept for CODEX_STATUS_TTL and warmed when the server starts.
    `fresh` reads it again: the writer's panel, the sign-in wait and Start always do."""
    if not fresh and _codex_seen["st"] and time.time() - _codex_seen["at"] < CODEX_STATUS_TTL:
        return _codex_seen["st"]
    st = _codex_status()
    _codex_seen.update(at=time.time(), st=st)
    return st


def _codex_status():
    exe = codex_exe()
    if not exe:
        return {"installed": False, "signed_in": False, "npm": bool(shutil.which("npm"))}
    try:
        done = subprocess.run([exe, "login", "status"], capture_output=True, text=True, timeout=30,
                              creationflags=NO_WINDOW)
        said = (done.stdout + done.stderr).strip()
    except Exception as e:  # a CLI that will not even answer is as good as missing
        said = str(e)
    signed = "logged in" in said.lower() and "not logged in" not in said.lower()
    return {"installed": True, "signed_in": signed, "how": said.splitlines()[0] if said else ""}


def codex_models():
    """The models Codex itself lists, from its own cache, best first."""
    try:
        cache = json.loads((Path.home() / ".codex" / "models_cache.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    out = [m for m in cache.get("models", []) if m.get("visibility") == "list"]
    out.sort(key=lambda m: m.get("priority", 99))
    return [{"id": m["slug"], "name": m.get("display_name") or m["slug"], "note": m.get("description", "")}
            for m in out]


def codex_sign_in():
    """Opens ChatGPT's own sign-in page in the browser; the CLI finishes it by itself."""
    exe = codex_exe()
    if not exe:
        raise WriterError("Codex is not installed.")
    subprocess.Popen([exe, "login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)


def codex_install():
    """Installs the CLI with npm, for this user. Returns the tail of what npm said."""
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise WriterError("npm is not installed, so Codex cannot be installed from here.")
    done = subprocess.run([npm, "install", "-g", "@openai/codex"], capture_output=True, text=True,
                          timeout=600, creationflags=NO_WINDOW)
    if done.returncode:
        raise WriterError((done.stderr or done.stdout).strip()[-400:] or "npm failed")
    return (done.stdout or "").strip()[-200:]


# ------------------------------------------------------------------ key checks and model lists

def check_key(writer, key):
    """Does this key work? Returns a short description of the account, or raises WriterError."""
    if writer == "claude":
        http("GET", f"{ANTHROPIC}/models?limit=1", key, provider="claude", timeout=20)
        return "The key works."
    if writer == "openrouter":
        got = http("GET", f"{OPENROUTER}/key", key, provider="openrouter", timeout=20).get("data", {})
        left = got.get("limit_remaining")
        return "The key works." + (f" {left:.2f} USD of credit left on it." if isinstance(left, (int, float)) else "")
    raise WriterError("This writer takes no key.")


def api_models(writer, key):
    """Models this key can use that read pictures and call tools, the ones a tutorial needs."""
    if writer == "claude":
        got = http("GET", f"{ANTHROPIC}/models?limit=100", key, provider="claude", timeout=30)
        return [{"id": m["id"], "name": m.get("display_name") or m["id"], "note": ""} for m in got.get("data", [])]
    if writer == "openrouter":
        got = http("GET", f"{OPENROUTER}/models", None, provider="openrouter", timeout=30)
        out = []
        for m in got.get("data", []):
            arch = m.get("architecture") or {}
            if "tools" not in (m.get("supported_parameters") or []):
                continue
            if "image" not in (arch.get("input_modalities") or []):
                continue
            price = m.get("pricing") or {}
            try:
                note = (f"${float(price.get('prompt', 0)) * 1e6:.2f} in, "
                        f"${float(price.get('completion', 0)) * 1e6:.2f} out per million tokens")
            except (TypeError, ValueError):
                note = ""
            out.append({"id": m["id"], "name": m.get("name") or m["id"], "note": note})
        return out
    return codex_models()


def default_model(writer, models):
    ids = [m["id"] for m in models]
    for want in PREFERRED.get(writer, []):
        if want in ids:
            return want
    return ids[0] if ids else None


# ------------------------------------------------------------------ OpenRouter's one-click connect

_pkce = {}  # state -> verifier, for the one sign-in in flight


def openrouter_auth_url(callback):
    """OpenRouter's own page, where the person approves; it sends them back with a code (PKCE)."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    _pkce.clear()
    _pkce[state] = verifier
    sep = "&" if "?" in callback else "?"
    back = f"{callback}{sep}state={state}"
    return ("https://openrouter.ai/auth?" + urllib.parse.urlencode(
        {"callback_url": back, "code_challenge": challenge, "code_challenge_method": "S256"}))


def openrouter_exchange(code, state):
    verifier = _pkce.pop(state, None)
    if not verifier:
        raise WriterError("This sign-in was not started here, or it was already used. Start it again.")
    got = http("POST", f"{OPENROUTER}/auth/keys", None, provider="openrouter",
               body={"code": code, "code_verifier": verifier, "code_challenge_method": "S256"})
    key = got.get("key")
    if not key:
        raise WriterError("OpenRouter sent no key back.")
    return key


# ------------------------------------------------------------------ the loop for API writers

API_RULES = """
**How you work in this run.** You are not in a shell. You act only through the tools you are given:
`list_dir`, `read_file` (500 lines at most per call), `write_file`, `replace_in_file`, `run_script`
(keyframes.py or pii.py, with their arguments as a list) and `view_image`. Where the procedure says to
run `{py} {tools}\\<script> ...`, call `run_script` with that script and the same arguments. Where it
says to view an image, call `view_image`. Paths may be absolute or relative to `{work}`. Write
lesson.json with `write_file` in one piece, then change it with `replace_in_file`. Text you write is
saved as UTF-8 exactly as you give it, Turkish letters included.
"""

TOOLS = [
    ("list_dir", "List the files and folders in a folder of the work or lesson folder.",
     {"path": {"type": "string", "description": "Folder path"}}, ["path"]),
    ("read_file", "Read a text file, numbered lines, at most 500 lines per call.",
     {"path": {"type": "string"}, "offset": {"type": "integer", "description": "First line, from 1"},
      "limit": {"type": "integer", "description": "How many lines, at most 500"}}, ["path"]),
    ("write_file", "Create or overwrite a text file (UTF-8).",
     {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
    ("replace_in_file", "Replace one exact piece of text in a file with another. The old text must occur once.",
     {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, ["path", "old", "new"]),
    ("run_script", "Run keyframes.py or pii.py with the given arguments; returns what it printed.",
     {"script": {"type": "string", "enum": list(SCRIPTS)},
      "args": {"type": "array", "items": {"type": "string"}}}, ["script", "args"]),
    ("view_image", "Look at an image file (a frame, a crop, a contact sheet, a review sheet).",
     {"path": {"type": "string"}}, ["path"]),
]

ROOM = 700_000      # characters of conversation before old tool output is dropped
KEEP_RECENT = 16    # messages at the end that are never trimmed
MAX_STEPS = 300     # tool calls in one turn before it is ended and started again


class ApiWriter:
    """One conversation with a model, kept across the turns of one tutorial."""

    def __init__(self, writer, key, model, work, out, tools_dir, log):
        self.writer, self.key, self.model = writer, key, model
        self.work, self.out, self.tools_dir = Path(work), Path(out), Path(tools_dir)
        self.log = Path(log)
        self.system = None
        self.messages = []
        self.spent = {"in": 0, "out": 0}

    # -------- the file tools, confined to the two folders

    def where(self, path):
        p = Path(path)
        p = (p if p.is_absolute() else self.work / p).resolve()
        for root in (self.work.resolve(), self.out.resolve()):
            if p == root or root in p.parents:
                return p
        raise PermissionError(f"{path} is outside the work and lesson folders")

    def call(self, name, args):
        """Runs one tool. Returns (text, image_bytes or None)."""
        try:
            if name == "list_dir":
                p = self.where(args.get("path", "."))
                rows = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name))
                shown = [f"{x.name}/" if x.is_dir() else f"{x.name}  ({x.stat().st_size} bytes)" for x in rows[:400]]
                more = f"\n… and {len(rows) - 400} more" if len(rows) > 400 else ""
                return "\n".join(shown) + more or "(empty)", None
            if name == "read_file":
                p = self.where(args["path"])
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                start = max(int(args.get("offset") or 1), 1)
                count = min(max(int(args.get("limit") or 500), 1), 500)
                part = lines[start - 1:start - 1 + count]
                body = "\n".join(f"{start + i}\t{ln}" for i, ln in enumerate(part))
                return f"{body}\n[lines {start}-{start + len(part) - 1} of {len(lines)}]", None
            if name == "write_file":
                p = self.where(args["path"])
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(args["content"], encoding="utf-8")
                return f"Wrote {p.name} ({len(args['content'])} characters).", None
            if name == "replace_in_file":
                p = self.where(args["path"])
                text = p.read_text(encoding="utf-8")
                n = text.count(args["old"])
                if n != 1:
                    return f"Not changed: the old text occurs {n} times; it must occur exactly once.", None
                p.write_text(text.replace(args["old"], args["new"]), encoding="utf-8")
                return "Replaced.", None
            if name == "run_script":
                script = args.get("script")
                if script not in SCRIPTS:
                    return f"Only {', '.join(SCRIPTS)} may be run.", None
                argv = [sys.executable, str(self.tools_dir / script)] + [str(a) for a in args.get("args", [])]
                done = subprocess.run(argv, cwd=self.work, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=1800, creationflags=NO_WINDOW)
                said = (done.stdout + ("\n" + done.stderr if done.stderr else "")).strip()
                return f"exit {done.returncode}\n{said[-8000:]}", None
            if name == "view_image":
                from PIL import Image
                p = self.where(args["path"])
                im = Image.open(p).convert("RGB")
                im.thumbnail((1568, 1568))  # the size both providers read pictures at
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=88)
                return f"{p.name}, shown at {im.width}x{im.height}.", buf.getvalue()
            return f"No tool named {name}.", None
        except Exception as e:  # the model reads the failure and corrects itself
            return f"Error: {e}", None

    # -------- one turn

    def note(self, line):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(line.rstrip() + "\n")

    def turn(self, text, deadline):
        """Gives the model `text` and lets it work until it stops calling tools. Returns its last words."""
        if self.system is None:
            self.system, text = text, "Start now."
        if text is not None:  # None: carry on with the request the lost connection left unanswered
            self.add_user_text(text)
        said = ""
        for _ in range(MAX_STEPS):
            if time.time() > deadline:
                raise TimeoutError("The writer ran past its time limit.")
            self.shrink()
            said, calls = self.ask()
            if said:
                self.note(f"[{self.writer}] {said[:600]}")
            if not calls:
                return said
            results = []
            for cid, name, args in calls:
                self.note(f"[{self.writer}] {name} {json.dumps(args, ensure_ascii=False)[:300]}")
                results.append((cid, name, *self.call(name, args)))
            self.add_results(results)
        return said

    # -------- providers

    def ask(self):
        for attempt in range(6):
            try:
                return self.ask_anthropic() if self.writer == "claude" else self.ask_openrouter()
            except WriterError as e:
                if e.status == 0 and not reachable(HOSTS[self.writer]):
                    self.note(f"[{self.writer}] the connection is gone; waiting for it: {e}")
                    raise Offline() from None
                if e.status in (0, 408, 409, 429, 500, 502, 503, 504, 529) and attempt < 5:
                    self.note(f"[{self.writer}] waiting after: {e}")
                    time.sleep(min(60, 5 * 2 ** attempt))
                    continue
                raise

    def tool_specs(self):
        if self.writer == "claude":
            return [{"name": n, "description": d,
                     "input_schema": {"type": "object", "properties": p, "required": r}} for n, d, p, r in TOOLS]
        return [{"type": "function", "function": {"name": n, "description": d,
                 "parameters": {"type": "object", "properties": p, "required": r}}} for n, d, p, r in TOOLS]

    def add_user_text(self, text):
        if self.writer == "claude":
            self.messages.append({"role": "user", "content": [{"type": "text", "text": text}]})
        else:
            self.messages.append({"role": "user", "content": text})

    def add_results(self, results):
        if self.writer == "claude":
            blocks = []
            for cid, _name, text, image in results:
                content = [{"type": "text", "text": text}]
                if image:
                    content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                                "data": base64.b64encode(image).decode()}})
                blocks.append({"type": "tool_result", "tool_use_id": cid, "content": content})
            self.messages.append({"role": "user", "content": blocks})
            return
        pictures = []
        for cid, _name, text, image in results:
            self.messages.append({"role": "tool", "tool_call_id": cid, "content": text})
            if image:
                pictures += [{"type": "text", "text": text},
                             {"type": "image_url",
                              "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image).decode()}}]
        if pictures:  # a tool message carries text only, so the picture follows as the person's message
            self.messages.append({"role": "user", "content": pictures})

    def ask_anthropic(self):
        # Mark the newest message for the prompt cache: each request then pays full price only for
        # what was added since the last one, which on a long tutorial is most of the cost.
        for m in self.messages:
            for b in m["content"] if isinstance(m["content"], list) else []:
                b.pop("cache_control", None)
        last = self.messages[-1]["content"][-1]
        last["cache_control"] = {"type": "ephemeral"}
        got = http("POST", f"{ANTHROPIC}/messages", self.key, provider="claude", timeout=600, body={
            "model": self.model, "max_tokens": 32000,
            "system": [{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            "tools": self.tool_specs(), "messages": self.messages})
        use = got.get("usage", {})
        self.spent["in"] += use.get("input_tokens", 0) + use.get("cache_read_input_tokens", 0) \
            + use.get("cache_creation_input_tokens", 0)
        self.spent["out"] += use.get("output_tokens", 0)
        content = got.get("content", [])
        self.messages.append({"role": "assistant", "content": content})
        text = "\n".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
        calls = [(b["id"], b["name"], b.get("input") or {}) for b in content if b.get("type") == "tool_use"]
        return text, calls

    def ask_openrouter(self):
        got = http("POST", f"{OPENROUTER}/chat/completions", self.key, provider="openrouter", timeout=600, body={
            "model": self.model, "max_tokens": 16000,
            "messages": [{"role": "system", "content": self.system}] + self.messages,
            "tools": self.tool_specs()})
        if got.get("error"):
            raise WriterError(str(got["error"].get("message", got["error"])), status=got["error"].get("code"))
        use = got.get("usage", {})
        self.spent["in"] += use.get("prompt_tokens", 0)
        self.spent["out"] += use.get("completion_tokens", 0)
        msg = (got.get("choices") or [{}])[0].get("message", {})
        keep = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            keep["tool_calls"] = msg["tool_calls"]
        self.messages.append(keep)
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            calls.append((c["id"], c["function"]["name"], args))
        return (msg.get("content") or "").strip(), calls

    # -------- keeping the conversation inside the model's window

    def shrink(self):
        """Old file reads and pictures are dropped once the conversation grows past ROOM characters:
        the work they fed is on disk, and the model can read a file again if it needs it."""
        if len(json.dumps(self.messages)) < ROOM:
            return
        stub = "[dropped to keep the conversation short; read the file again if you need it]"
        for m in self.messages[:-KEEP_RECENT]:
            if self.writer == "claude" and m["role"] == "user" and isinstance(m["content"], list):
                for b in m["content"]:
                    if b.get("type") == "tool_result" and len(json.dumps(b["content"])) > 400:
                        b["content"] = [{"type": "text", "text": stub}]
            elif m["role"] == "tool" and len(m["content"]) > 400:
                m["content"] = stub
            elif m["role"] == "user" and isinstance(m["content"], list):
                m["content"] = stub
        self.note(f"[{self.writer}] old tool output dropped to keep the conversation short")
