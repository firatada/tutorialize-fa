# Lessons for the mindmap (proposed, not written)

Lessons from the old Voice to Text `memory.md` that outlive the project. None has been written to `C:\Users\firat\mindmap`; each names a suggested target. Every target was read first, and lessons it already holds were skipped (listed at the end). Source line numbers refer to `memory_2026-11-21.md` in this folder; the full measurements are in the project's `trials.md`. No client content is quoted.

1. **`nemo-speech diarize` needs `--preset v3-offline`.** The default preset is a low-latency streaming config at about 0.8x realtime; `v3-offline` runs at about 9x. The separate `--offline` flag is full attention, capped at about 6 minutes of audio (5000 encoder frames), and refuses longer files.
   Target: `speech-to-text.md` § Speaker labels need a second model; Whisper cannot do it. Source: L221-224.

2. **On a segment-embed-cluster chain, swapping the speaker-embedding model does not fix Turkish.** Five embedding models (28 MB to 114 MB) measured through the same chain gave no usable ranking: two put every line of a two-person call on one speaker, two candidates reversed which side dominated on another call, and the largest was slower than realtime and among the worst. Size is not the lever; the failure looked like missed speech, not confused speakers.
   Target: `speech-to-text.md` § Speaker labels need a second model (beside the chain it replaced). Source: L133-145.

3. **A speaker model is scored only against a built reference, never against stored labels.** Stored labels are what an earlier model said, and a stretch picked from them as "one speaker" turned out to hold two people. Build the reference instead: synthetic voices (two SAPI voices plus resampled copies give four identities) or known single-speaker stretches, laid out in fixed turns and panned with the recorder's own gains, uploaded with the real source map, so every mode has exact ground truth. Silent or pitch-shifted sources make Whisper write no lines, which ruins the reference.
   Target: `speech-to-text.md` § A source you recorded yourself is not something to guess. Source: L183-202, L233-235.

4. **ffmpeg's `select=between(t,a,b)` does not stop the decode.** It passes no frame after `b` but keeps decoding to the end of the file, so one crop of a long recording took minutes; `-t` on the input is what ends it.
   Target: `meeting-transcripts.md` § Reading the screens of a recorded call. Source: L277-279.

5. **Take the crop box from the 1 fps frame and the pixels from the recording.** ffmpeg writes a whole 1920x1080 screen into a JPEG of about 58 KB, which smears small text before anything is cropped. Decode that one frame again from the source (the last frame at or before second N-1 of `f_N.jpg`, which is what the fps filter showed) and save at quality 95 without chroma subsampling. The sharper pixels also gave OCR cleaner personal-data boxes (whole names instead of fragments, and ID numbers the blurry frame hid).
   Target: `meeting-transcripts.md` § Reading the screens of a recorded call. Source: L263-273.

6. **Driving the Codex CLI headlessly.** `-s workspace-write` alone still reports `sandbox: read-only` and every write is blocked; `--approve-for-me` is what lets it write. Close stdin or it waits on "Reading additional input from stdin…". Given only a path to a procedure it went hunting through the host app's source, so copy the procedure into the working folder and say to look nowhere else. `codex exec` ends its turn, exit code 0, the moment it has something to report, long before a large job is done: store the session id it prints, loop with `codex exec … resume <id>` and a short "carry on, nobody reads your reply" prompt, and stop on no progress (no file changed, twice in a row), never on the exit code. The app, not the agent, runs the final gate, so the agent cannot declare itself finished.
   Target: `claude-code.md`, new section `Driving the Codex CLI headlessly`, after § Falling back to another provider when the usage limit hits. Source: L299-304, L365-371, L398-406.

7. **Non-ASCII text on a `powershell -Command` line arrives as `?`.** The letters are already lost when the process starts, so `-Encoding UTF8` cannot help. Write the text into a file (a `.py` or `.ps1`) and run that; a `?` inside a word (`\w\?\w`) is a cheap detector for text that went through it.
   Target: `windows-env.md` § Shell traps. Source: L372-378.

8. **A server run under `pythonw` has no console: each console child pops a window, and `sys.stdout` is `None`.** Pass `creationflags=subprocess.CREATE_NO_WINDOW` on every `subprocess` call to a console program (ffmpeg, powershell, other Python scripts, `taskkill`), except one whose window is the point, and redirect stdout/stderr to a log file before anything prints.
   Target: `desktop-apps.md` § Start, stop, one copy. Source: L569-574.

9. **Two Python web servers can bind the same port on Windows, and the oldest one answers.** A restart that fails to kill the old process leaves it serving old code beside the new one; static files are read per request, so the symptom looks like a browser cache. Worse, the loser of the bind race does not die if a worker thread was started before `app.run()`: Flask exits on the port error but the thread keeps polling the queue with stale code. Find the owner by port (`Get-NetTCPConnection -LocalPort <p> -State Listen`), kill every id, confirm the port is free, start one, then count the processes. A `pythonw app.py` started by hand has only `app.py` on its command line, so a filter on the project path misses it.
   Target: `windows-env.md`, new section `Two servers on one port`, after § Shell traps. Source: L15, L549-562.

10. **A folder picker from Windows PowerShell: use `OpenFileDialog`, not `FolderBrowserDialog`.** Windows PowerShell runs on .NET Framework, whose folder dialog is a cramped tree that shows no files. An `OpenFileDialog` with `ValidateNames` and `CheckFileExists` off and `FileName = 'Save in this folder'` is the ordinary Explorer window; take the folder off whatever comes back (`is_dir()` or its parent). Own it by an invisible topmost form or it opens behind the browser and the page looks frozen, run it in its own process so a window left open can be killed, and keep a typed-path field for when no dialog can open.
    Target: `desktop-apps.md`, new section `Picking a folder from a local web app`. Source: L505-513.

11. **A loopback server must refuse cross-site requests on routes that write files.** Any page open in the same browser can reach `127.0.0.1`, so a route that writes or opens files checks `Sec-Fetch-Site` and accepts only `same-origin` or `none`.
    Target: `security.md`, new section `A local server is reachable from every page in the browser`. Source: L519-521.

12. **A sticky column taller than the window must scroll inside itself.** A `position: sticky` sidebar taller than the viewport keeps its bottom off screen for ever: the page scrolls past it and nothing brings the lower part back (the primary button sat far below the fold). Give it `max-height: calc(100vh - <stick top> - <gap>); overflow-y: auto`, and reset both where the layout collapses to one column.
    Target: `design.md` § A record's own actions ride in its frozen header (the sticky rules). Source: L443-448.

13. **Two Chrome paint traps under a sticky header.** Chrome ignores `background-attachment: fixed` on a composited (sticky) element, so a shield meant to match a viewport-fixed page glow reads as a lighter band: keep the page ground flat. And a `::before` at `z-index: -1` paints over its root's background, squaring rounded corners. A sticky header's own shadow can also tint the band under it by 1/255, which only a pixel sample (not the eye) proves; `clip-path` on header and top bar removes it.
    Target: `web-build-typescript.md`, new section `Sticky elements: Chrome paint traps`. Source: L492.

14. **A placeholder in a settings field is an instruction, never an example value.** An example path in the field read as a default already in force and named a folder that did not exist.
    Target: `design-forms.md` § A text field looks like part of the page, not like the browser's. Source: L514-516.

15. **A reader's edits to generated content live outside the output and are stored against the text they were made against.** When a page is generated by a model and can be remade, keep the reader's corrections and notes in a separate file the generator cannot reach, store each correction with the original string it replaced (read by the server from the source, never sent by the page, whose copy has been decorated), and show it only where that original is still the generated text. After a remake, list what no longer fits in a collapsed "from an earlier version" section instead of pinning it to a sentence it was never about, and leave it out of any copy made for a model, where an orphan would read as fact.
    Target: `inline-editing.md`, new section `Edits that survive a regeneration`. Source: L320-334.

## Skipped: already in the mindmap
- Chrome per-URL media cache lock, bounded ranges instead of `send_file`, hidden tabs defer media, a missing source stops the capture, mono file as proof, streaming chunks to disk and the three ways a recording ends: `browser-media.md`.
- Chrome 153 cannot hide the native audio ⋮ menu: `audio-player.md`.
- Live transcription (decode once, hold back the last line, give the machine back): `speech-to-text.md` § Transcribing while the recording is still being made.
- Channel-based labelling, panning undone, Nemotron as a binary, the chain removed rather than kept, largest-overlap mapping, speaker count on a clustering chain: `speech-to-text.md`.
- Resume inside a step, a child process outlives its parent, stop keeps what is done, time left from the watched rate, one worker one queue: `background-jobs.md`.
- `aria-disabled` instead of `disabled`, `min-width: 0` in grid/flex, `box-sizing`, `scrollbar-gutter`: `design.md`.
- Locale-aware case conversion: the global `CLAUDE.md` § F and `design-forms.md`.
- Writing a state into the card instead of waiting for it: `ui-verification.md`; the player tooltip: `tooltip.md`; the changing second line: `waiting.md`.
