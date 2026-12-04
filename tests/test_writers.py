"""The API writer's loop (writers.ApiWriter), without the app.

Offline (always): a scripted model calls every tool once; checks the files it writes, the picture it
is shown, and that a path outside the two folders is refused.
Live (only with ANTHROPIC_API_KEY and/or OPENROUTER_API_KEY in the environment): a real model reads a
note, looks at a picture and writes a small JSON file through the tools. Costs a cent or two.

    python -X utf8 tests/test_writers.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import writers  # noqa: E402

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools" / "lesson"


def folders():
    root = Path(tempfile.mkdtemp(prefix="vtt-writer-"))
    work, out = root / "work", root / "out"
    work.mkdir()
    out.mkdir()
    (work / "notes.txt").write_text("Bugün iki ekran açıldı.\nThe second line.\n", encoding="utf-8")
    from PIL import Image
    Image.new("RGB", (400, 300), (220, 30, 40)).save(work / "frame.jpg")
    return root, work, out


def offline():
    root, work, out = folders()
    script = [
        [("a", "list_dir", {"path": "."})],
        [("b", "read_file", {"path": "notes.txt", "limit": 1})],
        [("c", "view_image", {"path": str(work / "frame.jpg")})],
        [("d", "write_file", {"path": str(out / "lesson.json"), "content": '{"t": "ılık"}'})],
        [("e", "replace_in_file", {"path": str(out / "lesson.json"), "old": "ılık", "new": "sıcak"})],
        [("f", "read_file", {"path": "C:/Windows/win.ini"})],
        [("g", "run_script", {"script": "lesson-build.py", "args": []})],
        [],
    ]
    seen = []
    w = writers.ApiWriter("claude", "k", "m", work, out, TOOLS_DIR, root / "writer.log")

    def fake():
        calls = script.pop(0)
        if seen is not None and w.messages and isinstance(w.messages[-1]["content"], list):
            seen.append(w.messages[-1]["content"])
        w.messages.append({"role": "assistant", "content": [{"type": "text", "text": "ok"}]})
        return ("done" if not calls else ""), calls

    w.ask_anthropic = fake
    said = w.turn("system text", time.time() + 60)
    results = {b["tool_use_id"]: b["content"] for block in seen for b in block if b.get("type") == "tool_result"}
    assert said == "done", said
    assert "notes.txt" in results["a"][0]["text"], results["a"]
    assert results["b"][0]["text"].startswith("1\tBugün iki ekran açıldı."), results["b"]
    assert results["c"][1]["type"] == "image", results["c"]
    assert json.loads((out / "lesson.json").read_text(encoding="utf-8")) == {"t": "sıcak"}
    assert "outside the work and lesson folders" in results["f"][0]["text"], results["f"]
    assert "Only keyframes.py, pii.py" in results["g"][0]["text"], results["g"]
    print("offline: every tool behaves")


def live(writer, key):
    root, work, out = folders()
    models = writers.api_models(writer, key)
    model = writers.default_model(writer, models)
    print(f"live {writer}: {len(models)} models, using {model}; key check: {writers.check_key(writer, key)}")
    w = writers.ApiWriter(writer, key, model, work, out, TOOLS_DIR, root / "writer.log")
    task = (f"Read {work / 'notes.txt'}, look at {work / 'frame.jpg'}, then write {out / 'answer.json'} "
            'as {"first_line": <the first line of the note, exactly>, "colour": <the picture\'s colour in '
            "one English word>}. Use only your tools. Reply with one word when done.")
    t = time.time()
    w.turn(task, time.time() + 300)
    got = json.loads((out / "answer.json").read_text(encoding="utf-8"))
    assert got["first_line"] == "Bugün iki ekran açıldı.", got
    assert "red" in got["colour"].lower(), got
    print(f"live {writer}: {got} in {time.time() - t:.1f} s, tokens {w.spent}")


if __name__ == "__main__":
    offline()
    for name, env in (("claude", "ANTHROPIC_API_KEY"), ("openrouter", "OPENROUTER_API_KEY")):
        if os.environ.get(env):
            live(name, os.environ[env])
