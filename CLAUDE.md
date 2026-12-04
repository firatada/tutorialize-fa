# Voice to Text

Local audio-to-transcript tool: drop audio in the browser or record a meeting from the tray's recorder panel (microphone and/or what this computer is playing, optionally the screen), faster-whisper transcribes it on this machine, speakers are labelled locally, every transcript is kept in a history and exports as `.md`. Flask + SQLite + vanilla JS, `127.0.0.1:8765` only.

**Docs first, code second, for ALL work:** read these before any change AND before answering any question about how something works or should work. The code is only the implementation of those rules.

- `C:\Users\firat\mindmap\voice-to-text.md` — the outside view: why the work is local, the hosting cost analysis, the two-tier product shape and the open questions.
- [`memory.md`](./memory.md) — what is true now: how to run and restart, files, data model, behaviour, settings, gotchas, open questions.
- [`memory/tutorials.md`](./memory/tutorials.md) — the Tutorialize side of what is true now, split out of `memory.md` when it passed its budget: the writer and its gates, frames and OCR, the personal-data pass, the build, the card's shape and the reader's layer.
- [`memory/meeting.md`](./memory/meeting.md) — the meeting recorder and the tray's recorder panel: the panel and its two tabs, `meeting.py` (sources, picture, encoder, the streamed file), how a meeting reaches the app.
- [`trials.md`](./trials.md) — how it got here: attempts, measurements and verifications moved out of memory.md, each block with its source lines.
- [`design-system/voice-to-text/MASTER.md`](./design-system/voice-to-text/MASTER.md) — the earlier educational-platform pass (claymorphism, indigo); superseded by the **Afiniti Spark** theme, see `memory.md`.
- `C:\Users\firat\mindmap\design_themes\spark_theme\spark_theme.md` — the theme the interface now wears (blue→cyan gradient, gold accent, colour-matched glow, crisp 1 px lines).
- `C:\Users\firat\mindmap\design.md` — cross-project UI rules the interface follows.
- `C:\Users\firat\mindmap\inline-editing.md` — the rules every in-place editor here follows (title, speaker chip, transcript line).
- `C:\Users\firat\mindmap\video-player.md` — the rules the screen-recording player follows (YouTube's shape, subtitles, dropping half a recording).
- `C:\Users\firat\mindmap\jarvis.md` — local speech-to-text reasoning (why local, model choice for Turkish).
- `C:\Users\firat\mindmap\windows-env.md` — Python install location and Windows traps on this machine.

Run: the `tutorialize-fa` desktop shortcut (starts the server in the background if needed, then opens the browser).
