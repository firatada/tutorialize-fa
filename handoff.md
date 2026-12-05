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
Nothing in flight. Commits after release 0.1.4 are local only, not pushed; they reach customers with
the next release, which waits for the owner's word. Offered, not yet answered: proposing the
see-through panel technique for mindmap desktop-apps.md. The panel is no longer always on top (2026-12-03: it stood over what was being
filmed), so its overlap with the Agent Panel is gone. Hiding it from recordings was tried and dropped
(drawn black, trials.md). Other open items are in memory.md "Open questions".
