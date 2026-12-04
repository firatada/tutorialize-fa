"""Endpoint test for POST /api/dictate against the running server (127.0.0.1:8765).

    python tests/test_dictate.py [--tr-from <recording id>] [--runs N]

Clips are made in a temporary folder and deleted afterwards: English is spoken by Windows' SAPI voice,
Turkish is cut from a recording already in the history (default: id 23, the owner's own screen test).
Each clip is sent as WAV and as a streamed WebM/Opus with no index, like MediaRecorder's output.
Checks the words that come back, the prompt, the error answers, that nothing was added to the
history or to data/, and prints the latency of the 3, 8 and 15 s clips.
"""
import argparse, json, shutil, sqlite3, statistics, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:8765/api/dictate"
EN = {"en3": "Yes, please merge the pull request now.",
      "en8": "Yes, please merge the pull request, then deploy the Supabase edge function to production and check the Vercel logs.",
      "en15": "Yes, please merge the pull request, then deploy the Supabase edge function to production. After that, check the "
              "Vercel logs for runtime errors on the checkout page, and send me a short summary of anything that failed."}
TR = {"tr3": (1.2, 4.2), "tr8": (10.9, 18.9), "tr15": (1.2, 16.2)}  # seconds inside the source recording
EXPECT = {"tr3": ["sesimi"], "tr8": ["kirletmeden", "öğrenemeyecek"], "tr15": ["sesimi", "kirletmeden"],
          "en3": ["merge", "pull request"], "en8": ["pull request", "production"], "en15": ["checkout", "summary"]}
failures = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        failures.append(what)


def post(body, query=None, headers=None):
    url = URL + ("?" + urllib.parse.urlencode(query) if query else "")
    req = urllib.request.Request(url, data=body, method="POST", headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def make_clips(d, tr_from):
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 16, 1); ")
    for k, text in EN.items():
        ps += f"$s.SetOutputToWaveFile('{d / (k + '.wav')}', $f); $s.Speak('{text}'); "
    ps += "$s.SetOutputToNull()"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    with sqlite3.connect(ROOT / "data" / "history.db") as c:
        name = c.execute("SELECT file_name FROM recordings WHERE id=?", (tr_from,)).fetchone()[0]
    src = next(p for p in (ROOT / "data" / s / name for s in ("recordings/video", "recordings/audio", "audio")) if p.is_file())
    for k, (a, b) in TR.items():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(a), "-t", str(b - a), "-i", str(src),
                        "-vn", "-ac", "1", "-ar", "16000", str(d / (k + ".wav"))], check=True)
    for k in list(EN) + list(TR):  # piped out, so the WebM has no index or duration, as a browser's has
        with open(d / (k + ".webm"), "wb") as out:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(d / (k + ".wav")), "-c:a", "libopus",
                            "-b:a", "32k", "-f", "webm", "-"], stdout=out, check=True)


def snapshot():
    with sqlite3.connect(ROOT / "data" / "history.db") as c:
        counts = tuple(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("recordings", "segments"))
    skip = {"server.log", "history.db", "history.db-wal", "history.db-shm", "history.db-journal"}
    files = {str(p.relative_to(ROOT / "data")) for p in (ROOT / "data").rglob("*") if p.is_file() and p.name not in skip}
    return counts, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tr-from", type=int, default=23)
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()
    d = Path(tempfile.mkdtemp(prefix="vtt-dictate-"))
    try:
        make_clips(d, args.tr_from)
        before = snapshot()

        print("words, WAV and WebM:")
        for k in list(TR) + list(EN):
            for ext in ("wav", "webm"):
                status, r = post((d / f"{k}.{ext}").read_bytes(), {"language": k[:2]})
                text = r.get("text", "").lower()
                check(status == 200 and r.get("language") == k[:2] and all(w in text for w in EXPECT[k]),
                      f"{k}.{ext} {status} {r.get('ms')} ms: {r.get('text') or r}")

        print("prompt:")
        body = (d / "en8.webm").read_bytes()
        _, plain = post(body, {"language": "en"})
        _, primed = post(body, {"language": "en", "prompt": "Supabase, Vercel, edge function"})
        print(f"  without: {plain['text']}\n  with:    {primed['text']}")
        check("Supabase" in primed["text"] and "Vercel" in primed["text"], "the prompt's spelling is used")
        status, r = post((d / "tr8.webm").read_bytes(), None,
                         {"language": "tr", "prompt": "hevesi, kirletmeden, Şube".encode().decode("latin-1")})
        check(status == 200 and r["language"] == "tr" and r["text"], f"options as headers, UTF-8 prompt: {r.get('text')}")
        status, r = post((d / "tr8.webm").read_bytes())
        check(status == 200 and r["language"] == "tr", "language defaults to tr")

        print("errors:")
        for what, body, q, code in [("empty body", b"", None, 400), ("not audio", b"hello, not audio" * 50, None, 400),
                                    ("unknown language", (d / "en3.wav").read_bytes(), {"language": "xx"}, 400)]:
            status, r = post(body, q)
            check(status == code and "error" in r, f"{what} -> {status} {r.get('error')}")

        print("latency (median of %d, WebM):" % args.runs)
        for k in ("tr3", "tr8", "tr15", "en3", "en8", "en15"):
            body, walls, server = (d / f"{k}.webm").read_bytes(), [], []
            for _ in range(args.runs):
                t = time.perf_counter()
                _, r = post(body, {"language": k[:2]})
                walls.append((time.perf_counter() - t) * 1000)
                server.append(r["ms"])
            print(f"  {k:5s} round trip {statistics.median(walls):5.0f} ms  server {statistics.median(server):5.0f} ms  "
                  f"(min {min(walls):.0f}, max {max(walls):.0f})")

        after = snapshot()
        check(after[0] == before[0], f"no recording or segment added {before[0]} -> {after[0]}")
        check(after[1] == before[1], "no file added under data/" + (f": {sorted(after[1] - before[1])}" if after[1] != before[1] else ""))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("FAILED: %d" % len(failures) if failures else "all passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
