---
name: tutorialize-fa
description: Turn a recording (YouTube or local video, meeting recording, screen recording, audio) into a left-to-right, bilingual (EN/TR), illustrated tutorial page in which nothing said is dropped. Use when asked to turn a video, meeting or recording into a tutorial, lesson, training document or "eğitim dokümanı".
---

# tutorialize-fa

**Completeness first, layering second.** Everything the source says lands somewhere on the page.
Only the main card text may condense; the detail lives one click away, never nowhere.

## Layers of the page
- **Steps:** the sequence a learner follows, short text, one key screenshot each.
- **Details:** per step, everything said in that step's time ranges, each line time-stamped.
- **+ cards:** what fits no step (habits, tools around it, asides).
- **Opinions** are labelled "Author's view", apart from facts.
- **Full transcript:** collapsed at the bottom, in the source language, with the coverage line.

## Procedure
```
run setup in check mode (Windows: setup.ps1 -Check; macOS/Linux: setup.sh --check)
if any line is not "ok":
    tell the user what is missing, then run setup without the check flag to install it
    (on Windows, say that a UAC prompt may appear)
    show every "needs you" line to the user; stop if Python or ffmpeg is still missing
transcript = source captions if any, else local Whisper (large-v3-turbo)
if source is a meeting:
    if the user's own instructions define a meeting procedure: follow it
    else: build a ledger first, one row per exchange
          (time range, speaker, what was said, decision or question)
    write the lesson from the ledger, never from a summary of the call
frames = 1 per second
if on Windows:
    setup.ps1 -OcrLang <recording's language>    (installs that OCR language if absent)
    OCR each frame with ocr-dir.ps1 -Lang <recording's language>
    group consecutive frames whose OCR text matches; keep the last frame of each group;
    screens.py drops repeated and noisy OCR lines
read the whole transcript and the filtered OCR lines
choose the steps; for each: view its key frame at full size, write title, body,
    details (EN + TR) and the time ranges it covers
put everything left over into + cards
build the page
while the build reports unmapped transcript lines:
    assign them to a step or a + card, rebuild
check the page in a browser in both languages; delete the screenshots
report: page path, coverage, what was condensed and where it went
```
The OCR language must be the recording's: a Turkish recogniser reads English with only small
l/I slips, an English one garbles Turkish letters.

## Output
`~/tutorials/<slug>/`: `index.html`, `lesson.json`, `transcript.txt`, `img/`.
Never a temporary or scratch folder: a reboot can clear it.

## Files
Run the `.ps1` scripts as `powershell -NoProfile -ExecutionPolicy Bypass -File <script> ...`.
- `scripts/setup.ps1` (Windows) / `scripts/setup.sh` (macOS, Linux): checks Python 3, ffmpeg, yt-dlp
  and the `watch` plugin, installs what is missing at user level, prints one line per item
  (`ok`, `installed`, `missing`, `needs you: <why>`), exits 1 if anything is still missing.
  `setup.ps1 [-Check] [-OcrLang <tag>]`, `setup.sh [--check]`. `-OcrLang` installs that Windows
  OCR language through one UAC prompt (e.g. `tr`, `en`, `de`, or a full tag such as `pt-BR`).
- `scripts/ocr-dir.ps1` (Windows only): built-in Windows OCR over a frame folder.
  `ocr-dir.ps1 -Dir <frames> -Out <ocr.jsonl> -Lang <tag>`; without an installed `-Lang` it
  falls back to the user profile languages, and fails if Windows has no OCR language at all.
- `scripts/screens.py`: groups frames into distinct screens and filters noisy OCR lines.
  `python screens.py <ocr.jsonl> <out.md> [ratio] [--dropped <file>] [--raw]`
  (0.7 worked on a 21-minute screen video). `--dropped` lists every cut line with its reason;
  `--raw` turns the filter off.
- `scripts/lesson-build.py` + `lesson-template.html`: page from `lesson.json`; exits 1 on any unmapped line.
  `python lesson-build.py <lesson.json> <transcript.txt> <index.html>`
  Transcript lines are `[mm:ss] text`. In card text, `@mm:ss` becomes a link to that moment
  when `lesson.json` has a YouTube `video_id`; without one, times show as plain text.
- `examples/`: a small worked `lesson.json` with its `transcript.txt`, showing every field.
- Download and captions come from the `watch` plugin (`/watch`, add `--no-whisper` when only frames are needed).
- Frames: `ffmpeg -i video.mp4 -vf fps=1 frames/f_%04d.jpg` (f_N is second N-1).

## Known gaps (v0.2)
- OCR runs on Windows only; elsewhere the skill works from the transcript and the frames.
