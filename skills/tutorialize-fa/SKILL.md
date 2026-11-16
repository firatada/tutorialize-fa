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
- **+ cards:** what fits no step (habits, tools around it, asides, a summary).
- **Opinions** are labelled apart from facts: "Author's view" for a single narrator; in a meeting,
  the speaker's name ("Ayşe's view"), since several people speak.
- **Full transcript:** collapsed at the bottom, in the source language, with the coverage line.

## Procedure
```
run setup in check mode (Windows: setup.ps1 -Check; macOS/Linux: setup.sh --check)
if any line is not "ok":
    tell the user what is missing, then run setup without the check flag to install it
    (on Windows, say that a UAC prompt may appear)
    show every "needs you" line to the user; stop if Python or ffmpeg is still missing
kind = video | meeting | screen | audio                      (source_kind in lesson.json)
on Windows: setup.ps1 -OcrLang <recording's language>        (before the lanes start)
start both lanes at once, in the background (prepare.py runs them together):
    transcribe lane: source captions if any, else local Whisper (large-v3-turbo)
    frames lane (not for audio): frames at 1 fps -> OCR (Windows) -> screens.py --kind <kind>
wait for both; the wall time is about the longer lane, not the sum
read the transcript in chunks (below); for a meeting, build the ledger while reading:
    if the user's own instructions define a meeting procedure: follow it, it wins over these rules
    else: one ledger row per exchange (time range, speaker, what was said,
          decision | open point | superseded | none)
    write the lesson from the ledger, never from a summary of the call
read the filtered OCR lines (screens.md)
choose the steps in learning order, not in the order things were said
for each step:
    keyframes.py sheet -> view the contact sheet, pick the frame, view it at full size
    keyframes.py crop when only part of the frame matters
    check the chosen image for personal data; blur or crop every instance (below)
    write title, body, details (EN + TR), alt text and the time ranges it covers
put everything left over into + cards
build the page
while the build reports unmapped transcript lines:
    assign them to a step or a + card, rebuild
serve the folder, check the page in a browser in both languages; delete the screenshots
report: page path, coverage, what was condensed and where it went, what was blurred
```
The OCR language must be the recording's: a Turkish recogniser reads English with only small
l/I slips, an English one garbles Turkish letters.

### Meetings
- **Learning order.** A call wanders; the page does not. Order the steps the way a newcomer
  would learn the subject, and place a point said late in the step it belongs to (its time range
  joins that step's `covers`).
- **Status markers.** Every decision, open point and superseded item in the ledger keeps its
  marker on the card, in the body or key text, in both languages:
  `<span class="tag decision">Decision</span>` / `Karar`,
  `<span class="tag open">Open</span>` / `Açık`,
  `<span class="tag superseded">Superseded</span>` / `Geçersiz` (wrap the old text in `<s>`).
- **Opinions** carry the speaker's name, never "Author's view":
  `<span class="view">Ayşe's view</span>`, kicker `{"en": "View: Ayşe", "tr": "Görüş: Ayşe"}`.
- A meeting procedure defined in the user's own instructions still wins over these rules.

### Reading a long transcript
- Read it with the Read tool in chunks of **500 lines** (`offset`, `limit`), never as one read: a
  98-minute call is 2,500 lines and a single read truncates.
- After each chunk, before reading the next, write what it held into the ledger (or a scratch
  plan for a non-meeting source) together with the last time stamp reached, e.g.
  `chunk 3: lines 1001-1500, 00:41:18-01:02:40, rows 87-131`. The ledger's time ranges then show
  which part of the transcript is not yet planned.
- Map every ledger row to a card before writing `lesson.json`; a gap between consecutive ranges is
  a gap in coverage. The build's coverage check is the final proof, not a substitute for this.

### Personal data in key frames
Before the page is built, view every chosen frame at full size and look for ID or personal
numbers, addresses, phone numbers, e-mail addresses, account numbers and IBANs, card numbers,
dates of birth and signatures, in the app on screen and in any other window or tab that shows.
Crop it out where the step does not need that part of the screen, otherwise blur it with
`keyframes.py blur` on the copy in `img/`. Never leave the unblurred file in `img/`. Call faces in
video tiles to the user's attention instead of deciding for them. The report lists each blurred
image and what was hidden ("04-customer.jpg: personal number, phone, e-mail, address").

## Output
`~/tutorials/<slug>/`: `index.html`, `lesson.json`, `transcript.txt`, `img/`.
Never a temporary or scratch folder: a reboot can clear it.

## lesson.json
- `source_kind`: `video` (default), `meeting`, `screen` or `audio`. The page's own wording follows
  it ("Words used in the video / meeting / recording", "Videoda / Toplantıda / Kayıtta geçen
  kelimeler").
- `video_id`: a YouTube id; with it, times link to that moment of the video.
- `cards[]`: `kicker`, `title`, `body[]` and optional `key`, `details`, `img`, `alt`, `img_crop`,
  `t[]`, `extra` (`true` for a + card). Steps are numbered among steps only, so a + card can sit
  between two steps.
- `covers`: a list of `"from-to"` ranges; it may hold several ranges (a point said later that
  belongs here) or be empty (a summary card that adds no transcript lines).
- `alt`: `{"en", "tr"}` or one string; the page switches it with the language.
- `img_crop`: `{"frame": "f_0722.jpg", "box": [x, y, w, h]}`, printed by `keyframes.py crop`. It is
  a record of where the image came from; the build does not crop. Cropping and blurring happen
  before the build, so the file in `img/` is already final and no uncropped original ships.
- Plain-text fields (`title`, `kicker`, glossary `term`, `t` labels, `alt`) are escaped by the build;
  `body`, `key`, `details`, `sub` and glossary `def` are HTML. Any character, `'`, `"` or
  `</script>` included, is safe in every field.
- Times are `mm:ss` or `hh:mm:ss` everywhere: transcript lines (`[mm:ss] text` or
  `[hh:mm:ss] text`), `covers`, `t[].at`, and `@mm:ss` / `@hh:mm:ss` in card text.

## Files
Run the `.ps1` scripts as `powershell -NoProfile -ExecutionPolicy Bypass -File <script> ...`.
- `scripts/setup.ps1` (Windows) / `scripts/setup.sh` (macOS, Linux): checks Python 3, Pillow,
  ffmpeg, yt-dlp and the `watch` plugin, installs what is missing at user level, prints one line
  per item (`ok`, `installed`, `missing`, `needs you: <why>`), exits 1 if anything is still missing.
  `setup.ps1 [-Check] [-OcrLang <tag>]`, `setup.sh [--check]`. `-OcrLang` installs that Windows
  OCR language through one UAC prompt (e.g. `tr`, `en`, `de`, or a full tag such as `pt-BR`).
- `scripts/prepare.py`: runs the transcribe lane and the frames lane at the same time and writes
  `timing.txt`.
  `python prepare.py <video> <work> --lang <tag> --kind <kind> [--no-ocr] [--transcribe <command ...>]`
  Everything after `--transcribe` is the transcription command, run as given; for local WhisperX
  through `watch`: `--transcribe <whisperx> <work>/audio.wav --model large-v3-turbo --language <tag>
  --device cpu --compute_type int8 --output_format json --output_dir <work>/wx` (extract the audio
  first with `ffmpeg -i <video> -vn -ac 1 -ar 16000 <work>/audio.wav`; `<whisperx>` is
  `WATCH_WHISPERX_BIN` in the watch plugin's settings). Run it in the background and keep working.
- `scripts/ocr-dir.ps1` (Windows only): built-in Windows OCR over a frame folder.
  `ocr-dir.ps1 -Dir <frames> -Out <ocr.jsonl> -Lang <tag>`; without an installed `-Lang` it
  falls back to the user profile languages, and fails if Windows has no OCR language at all.
- `scripts/screens.py`: groups frames into distinct screens and filters noisy OCR lines.
  `python screens.py <ocr.jsonl> <out.md> [--kind video|screen|meeting] [ratio] [--dropped <file>] [--raw]`
  `--kind video` or `screen` (default) uses ratio 0.7; `--kind meeting` uses 0.35, because a call
  keeps changing text the talk does not (captions, a clock, video tiles): on a 98-minute call 0.7
  gave 1,636 screens and 0.35 gave 205. An explicit ratio overrides `--kind`. `--dropped` lists
  every cut line with its reason; `--raw` turns the filter off.
- `scripts/keyframes.py` (Pillow): key frame helpers.
  `sheet <frames> <out.jpg> <from>-<to> [--n 12] [--screens screens.md]`, or
  `--lesson lesson.json --step N`, or `--at <t>,<t>`: a contact sheet of candidate frames, each
  labelled with its time and file name (with `--screens`, the screen changes in that range).
  `crop <in> <out> x,y,w,h`: prints the `img_crop` value.
  `blur <in> <out> x,y,w,h [...]`: pixelates and blurs each box; prints one line per box for the report.
- `scripts/lesson-build.py` + `lesson-template.html`: page from `lesson.json`; exits 1 on any unmapped line.
  `python lesson-build.py <lesson.json> <transcript.txt> <index.html>`
- `examples/`: a small worked `lesson.json` with its `transcript.txt` and image, showing every
  field, a + card between steps, a step with two ranges and a card with none.
- Download and captions come from the `watch` plugin (`/watch`, add `--no-whisper` when only frames are needed).
- Frames: `ffmpeg -i video.mp4 -vf fps=1 frames/f_%04d.jpg` (f_N is second N-1); `prepare.py` runs it.

## Windows traps
- **Preview server:** start it with PowerShell, not the Bash tool, which fails on UNC paths and on
  paths with non-ASCII letters:
  `Start-Process python -ArgumentList '-m','http.server','<port>','--bind','127.0.0.1','--directory','<folder>' -WindowStyle Hidden`.
  Use a free port, and stop that process when the check is done.
- **Non-ASCII paths in .ps1 files:** Windows PowerShell 5.1 reads a BOM-less UTF-8 `.ps1` as ANSI,
  so a path such as `C:\…\İş` written literally inside a generated script breaks. Pass such paths as
  arguments (`-File x.ps1 -Dir <path>`), or find them by wildcard
  (`Get-ChildItem <parent> -Filter '*standup*.mp4'`); `prepare.py` passes every path as an argument.

## Known gaps (v0.3)
- OCR runs on Windows only; elsewhere the skill works from the transcript and the frames.
- OCR runs one frame at a time in one process; it is the longest part of the frames lane.
- The page languages are English and Turkish.
