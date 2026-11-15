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
transcript = source captions if any, else local Whisper (large-v3-turbo)
if source is a meeting:
    if the user's own instructions define a meeting procedure: follow it
    else: build a ledger first, one row per exchange
          (time range, speaker, what was said, decision or question)
    write the lesson from the ledger, never from a summary of the call
frames = 1 per second; OCR each; group consecutive frames whose OCR text matches;
    keep the last frame of each group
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

## Output
`~/tutorials/<slug>/`: `index.html`, `lesson.json`, `transcript.txt`, `img/`.
Never a temporary or scratch folder: a reboot can clear it.

## Files
- `scripts/ocr-dir.ps1` (Windows only): built-in Windows OCR over a frame folder, in the OCR languages installed in Windows.
  `ocr-dir.ps1 -Dir <frames> -Out <ocr.jsonl>`
- `scripts/screens.py`: groups frames into distinct screens.
  `python screens.py <ocr.jsonl> <out.md> [ratio]` (0.7 worked on a 21-minute screen video)
- `scripts/lesson-build.py` + `lesson-template.html`: page from `lesson.json`; exits 1 on any unmapped line.
  `python lesson-build.py <lesson.json> <transcript.txt> <index.html>`
  Transcript lines are `[mm:ss] text`. In card text, `@mm:ss` becomes a link to that moment
  when `lesson.json` has a YouTube `video_id`; without one, times show as plain text.
- `examples/`: a small worked `lesson.json` with its `transcript.txt`, showing every field.
- Download and captions come from the `watch` plugin (`/watch`, add `--no-whisper` when only frames are needed).
- Frames: `ffmpeg -i video.mp4 -vf fps=1 frames/f_%04d.jpg` (f_N is second N-1).

## Known gaps (v0.1)
- OCR text is token-heavy; noisy lines are not filtered yet.
- OCR runs on Windows only, and reads only the languages whose Windows OCR pack is installed.
