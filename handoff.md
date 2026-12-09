# Handoff: Voice to Text

**Goal of the project.** A local tool that records or takes in audio and video, transcribes it on this
machine with faster-whisper, labels speakers, and turns a recording into a bilingual tutorial page. It
records from the tray in two ways: the **workday recorder** (screens as states, sound, events, packed
for a consultant who writes tutorials elsewhere) and the **meeting recorder** (a continuous film or
sound of a meeting). Flask + SQLite + vanilla JS on 127.0.0.1:8765. What is true now:
[`memory.md`](./memory.md), [`memory/meeting.md`](./memory/meeting.md),
[`memory/capture.md`](./memory/capture.md), [`memory/tutorials.md`](./memory/tutorials.md). Why:
`C:\Users\firat\mindmap\voice-to-text.md`, `screen-capture.md`, `desktop-apps.md`. The folder is the
branch `app` of the public repo `firatada/tutorialize-fa` (memory.md "How to run").

## Current focus (2026-12-02)
The meeting recorder moved out of the browser into the tray's own panel (pywebview + WebView2): own
screen/window list instead of the share picker, H.264 from the graphics card, live meters and
transcript, settings that fold once set. The browser page's recorder was removed; its
**Record Now** tab only opens the panel.

## Decision timeline
- 2026-11-29: a workday is captured as states, a meeting as a film; packages carry sessions out; the
  consultant writes the lessons on his own machine; the code ships readable (mindmap voice-to-text.md).
- 2026-11-30: tray recorder, capture.py with a hooks process, session import, packages, client installer
  built and verified (install 39 s into a scratch folder).
- 2026-11-30: every session's sound had been silent (Source.take never drained the device); fixed and
  measured (trials.md).
- 2026-11-30: tray opens idle; Pause keeps the session, Stop shows it; sessions play in the video player.
- 2026-12-01: browser recorder panel simplified; reload guard and continue-after-reload as parts.
- 2026-12-01: global CLAUDE.md gained "Read the design rules before building any UI".
- 2026-12-02: names fixed: workday recorder / meeting recorder. The meeting recorder moves into the
  tray as a custom HTML panel; one tab's sound alone is given up; the browser recorder and its reload
  recovery are removed (mindmap voice-to-text.md "Meetings are recorded from the tray").
- 2026-12-04/05: update alert (tray badge, notification, panel notice, one click installs); release
  0.1.4 published; the owner's dev folder previews alerts (`data/update-preview.txt`); the meeting
  recorder takes every active output's sound, not only the selected one (memory.md, memory/meeting.md).
- 2026-12-05: the panel window is fixed at the work area's height and see-through above the panel,
  never resized: resizing made it blink at every press (memory/meeting.md "Placement", trials.md).
- 2026-12-05: live transcript passes read at most 300 s and never write the length; the card reads
  "transcript written to X of <length>" (memory.md, trials.md).
- 2026-12-06: the panel is on top from opening until the first press outside it, then an ordinary
  window: brought forward once, the Field Agents window covered it and took its clicks
  (memory/meeting.md, trials.md).
- 2026-12-07: the app takes the next free port when another program holds 8765 (`address.py`, `data/port.txt`), one server to a data folder, Open Website starts a stopped app; saving to a WSL folder refreshes open Explorer windows (trials.md).
- 2026-12-08: the recorder died at start because the tray runs it with `-I` and `import address` failed; fixed. Check a spawned file by starting it the way the tray does (trials.md).
- 2026-12-09: `lesson_gaps` no longer reads the recording id from the lesson folder's name (every tutorial ended in error); the owner's icon is the tray icon (tile only, state dots) and the shortcut's icon (with rays), `static/logo.png`, `logo-tile.png`, `icon.ico`.

## Abandoned approaches
- Opening the tray's menu from a test script: Windows refuses the foreground without a real click
  (trials.md).
- GPU colour conversion (`scale_d3d11`), `h264_qsv`, OpenCV conversion for the meeting film
  (mindmap screen-capture.md "Filming a screen natively").
- Showing the panel by `SetWindowPos` alone (white WebView2) and `ShowInTaskbar=False` after creation
  (WebView2 aborts) (mindmap desktop-apps.md "pywebview traps").
- pywebview's `transparent=True` for the see-through panel: grey and caught clicks here (trials.md
  2026-12-05).

## Work in flight / exact next step
Nothing in flight. Release 0.1.5 is out; commits after it are local only, not pushed; they reach customers with
the next release, which waits for the owner's word. The see-through panel technique is in
mindmap desktop-apps.md "A web view that changes height". The panel is on top only until the first press outside it (2026-12-06), never for good (2026-12-03: it
stood over what was being filmed). Hiding it from recordings was tried and dropped
(drawn black, trials.md). Other open items are in memory.md "Open questions". Unanswered: whether to check and remove the 591 MB
leftover `data/meeting/Meeting 2026-12-04 22-10.webm` (never delete it unchecked).

## Rules to propose
- windows-env.md § Local dev servers: a test or scratch server takes a free port and is stopped when the check ends; never stop the process holding a port unless this session started it (other sessions' http.server on 8765 stopped the app twice). Waiting for the owner's yes.
- windows-env.md: Explorer never refreshes a window on a \\wsl.localhost folder by itself; refresh it (Shell.Application `Refresh()`).
- Open: the 591 MB `data/meeting/Meeting 2026-12-04 22-10.webm` leftover (check before deleting); `Work session` recording 101 was retried by the owner or not (it reads done).
