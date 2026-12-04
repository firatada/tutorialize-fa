---
name: tutorialize-fa
description: Turn a recording (YouTube or local video, meeting recording, screen recording, audio) into a left-to-right, bilingual (EN/TR), illustrated tutorial page in which nothing said is dropped. Use when asked to turn a video, meeting or recording into a tutorial, lesson, training document or "eğitim dokümanı".
---

# tutorialize-fa

**Completeness first, layering second.** Everything the source says lands somewhere on the page.
Only the main card text may condense; the detail lives one click away, never nowhere.

## Layers of the page
- **Steps:** the sequence a learner follows, short text, one key screenshot each.
- **Details:** per step, what is worth knowing beyond the card, in a few sentences. It is read last, under everything else, so it is a summary and never a retelling: the verbatim lines already ship beside it. Keep a `<details class="source-excerpts">` block of the step's quoted lines in the same field; the build lifts it out and shows it under the picture, headed **What was said** / **İlgili konuşmalar**, with a button that plays the recording from there. What is left in the field is the prose, and that is what has to be short.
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
          decision | open point | refuted | observation | none)
    write the lesson from the ledger, never from a summary of the call
read the filtered OCR lines (screens.md)
choose the steps in learning order, not in the order things were said
for each step:
    keyframes.py sheet -> view the contact sheet, pick the frame, view it at full size
    keyframes.py crop when only part of the frame matters (the crop goes into img/)
    write title, body, details (EN + TR), alt text and the time ranges it covers
put everything left over into + cards
personal data pass (below), after the last image is in img/ and before any build:
    pii.py <lesson.json> <work> --names "<every person named in the recording>"
    layer 3: view every image in img/ at full size, asking only
             "is there personal data here that layers 1 and 2 missed?"
    for each miss: pii.py <lesson.json> <work> --add <img>:<x>,<y>,<w>,<h>:<type>; view it again
    view the review sheet <work>/pii/pii-review.jpg
build the page (it refuses images the pass did not write)
while the build reports unmapped transcript lines:
    assign them to a step or a + card, rebuild
serve the folder, check the page in a browser in both languages; delete the screenshots
report: page path, coverage, what was condensed and where it went, what was blurred
        (image, type, layer, from <work>/pii/report.txt) and the review sheet's path
when the user says "keep this one" or "also blur that":
    pii.py <lesson.json> <work> --keep <img>#<n>  or  --add <img>:<x>,<y>,<w>,<h>:<type>
    rebuild the page
```
The OCR language must be the recording's: a Turkish recogniser reads English with only small
l/I slips, an English one garbles Turkish letters.

### Meetings
- **Learning order.** A call wanders; the page does not. Order the steps the way a newcomer
  would learn the subject, and place a point said late in the step it belongs to (its time range
  joins that step's `covers`).
- **Status markers.** Every decision, open point and refuted item in the ledger keeps its
  marker on the card, in the body or key text, in both languages:
  `<span class="tag decision">Decision</span>` / `Karar`,
  `<span class="tag open">Open</span>` / `Açık`,
  `<span class="tag refuted">Refuted</span>` / `Çürütülmüş` (wrap the old text in `<s>`).
- **A refuted point says how.** A struck line with no reason reads as a mistake of ours, so every
  refuted marker is followed by `<span class="why" data-at="hh:mm:ss">…</span>`: one or two
  sentences naming who contradicted it and what they said instead, with the time they said it.
  Both languages. The page hides it behind the marker and opens it on a click.
- **Opinions** carry the speaker's name, never "Author's view":
  `<span class="view">Ayşe's view</span>`, kicker `{"en": "View: Ayşe", "tr": "Görüş: Ayşe"}`.
- **Observations.** The first thing a call loses. Somebody says what a design will cost, where a
  step is missing, how they would do it, and nobody writes it down: nothing in the meeting marks
  it, nobody repeats it, and it is gone with the recording. So it is looked for on purpose, in the
  `observations` array, and never left as a sentence inside a card. One row per point raised that
  **nobody took on as a task**: `who` (who said it), `kind` (`risk` | `gap` | `suggestion` |
  `method`), `at` (when they said it) and `what` in both languages. The test against the actions
  array is the owner: an action has somebody who has to do it, an observation has only somebody who
  said it. A clarifying question is not an observation; what the asker concluded when the answer
  came back may be. Take them only from what was said, and write `[]` when there were none, so it
  is clear they were looked for.
- **Actions.** A meeting hands out work, and that is what the reader comes back for. List every
  task somebody took on or was given, in the top-level `actions` array, including tasks for people
  who were **not** in the meeting ("Hakan will send the process", "ask the design team to check the
  screen"): whoever has to act is an owner, present or not. Take them only from what was said: never
  invent an owner, a task or a date, and when nobody was named leave `who` out rather than guess. A
  task that was offered and refused is not an action. If the meeting produced none, write `[]`, so
  it is clear it was looked for.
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
Personal data is blurred **by default**, everyone's, the user's own included, in every image the
page shows. `scripts/pii.py` finds it in layers:
- **Layer 1, patterns** (OCR word boxes): Turkish ID numbers with their checksum, IBANs of any
  country (mod 97), payment cards (Luhn), phone numbers (Turkish and `+<country>` formats, judged
  by how the digits are grouped), e-mail addresses (also any OCR word with `@` inside), street
  addresses (`Mah.`, `Cad.`, `Sokak`, `Street`, ... or two weaker markers such as `No:` and `Daire`)
  and dates next to a birth label. A number OCR split into several words still matches.
- **Layer 2, labels**: the value beside or under a caption from `scripts/pii-labels.json` (EN and
  TR, editable): ID, phone, e-mail, address, birth date and place, and names (`Ad Soyad`, `First
  name`, `Anne Adı`, ...). Names without a caption are caught by `--names`: pass every person named
  in the recording or on screen, the meeting's participants included.
- **Faces**: OpenCV's YuNet detector, when setup installed it.
- **Layer 3, visual, mandatory and separate**: view every image in `img/` at full size and ask only
  "is there personal data here that layers 1 and 2 missed?" Look for small text OCR could not read
  (names in video tiles and window titles, file names, URLs, user folders in paths), signatures,
  faces the detector missed, and any other window or tab that shows. Add a rectangle for each with
  `--add`, then view the image again.

`pii.py` keeps the originals in `<work>/pii/originals/` and writes only blurred files into `img/`,
so an unblurred image never stays in the lesson folder. It records each result's hash in the `pii`
line of `lesson.json`, and the build refuses to run when an image differs from what the pass
wrote: re-crop or replace an image and the pass must run again. Every run writes the review sheet
`<work>/pii/pii-review.jpg` (left: each region numbered with its type and layer; right: the image
as in `img/`) and `<work>/pii/report.txt`. Both stay in the working folder, never in the lesson
output. The user turns the pass off only explicitly, for one run: `pii.py ... --off`; the build
then warns every time until the pass runs again. Cropping away a part of the frame the step does
not need is still the first choice; blurring covers what must stay in the picture.

## Output
`~/tutorials/<slug>/`: `index.html`, `lesson.json`, `transcript.txt`, `img/`.
Never a temporary or scratch folder: a reboot can clear it.
The working folder (`<work>`: frames, OCR, and `pii/` with the unblurred originals and the review
sheet) sits outside the lesson folder, never inside it.

## lesson.json
- `pii`: written by `pii.py`, never by hand: `mode` (`on` or `off`), whether OCR and face
  detection ran, the time, and each image's hash. The build checks it.
- `source_kind`: `video` (default), `meeting`, `screen` or `audio`. The page's own wording follows
  it ("Words used in the video / meeting / recording", "Videoda / Toplantıda / Kayıtta geçen
  kelimeler").
- `video_id`: a YouTube id; with it, times link to that moment of the video.
- `cards[]`: `kicker`, `title`, `body[]` and optional `key`, `details`, `img`, `alt`, `img_crop`,
  `t[]`, `extra` (`true` for a + card). Steps are numbered among steps only, so a + card can sit
  between two steps.
- `actions[]` (meetings; optional elsewhere): who has to do what next. `who` is the person's name as
  plain text (leave it out when nobody was named), `present` is `false` when that person was not in
  the meeting (default `true`), `what` is `{"en", "tr"}` HTML, and `when` (`{"en", "tr"}`, e.g.
  "by Friday" / "Cumaya kadar") and `at` (the `mm:ss` the task was said) are optional. The page shows
  them after the steps, one block per person, the absent after the present; `@mm:ss` in `what` links
  like anywhere else.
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
  face detection, ffmpeg, yt-dlp and the `watch` plugin, installs what is missing at user level,
  prints one line per item (`ok`, `installed`, `missing`, `needs you: <why>`, `optional: <why>`),
  exits 1 if anything other than an optional item is still missing. Face detection is optional:
  OpenCV (`pip --user opencv-python-headless`) and the 230 KB YuNet model, checked by its SHA-256,
  kept in `%LOCALAPPDATA%\tutorialize-fa\` or `~/.cache/tutorialize-fa/`.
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
  `ocr-dir.ps1 -Dir <frames> -Out <ocr.jsonl> -Lang <tag> [-Words]`; without an installed `-Lang`
  it falls back to the user profile languages, and fails if Windows has no OCR language at all.
  `-Words` adds `size` and, per line, each word's box `[text, x, y, w, h]` in the image file's own
  pixels; `lines` stays a list of strings, so `screens.py` reads both forms.
- `scripts/screens.py`: groups frames into distinct screens and filters noisy OCR lines.
  `python screens.py <ocr.jsonl> <out.md> [--kind video|screen|meeting] [ratio] [--dropped <file>] [--raw]`
  `--kind video` or `screen` (default) uses ratio 0.7; `--kind meeting` uses 0.35, because a call
  keeps changing text the talk does not (captions, a clock, video tiles): on a 98-minute call 0.7
  gave 1,636 screens and 0.35 gave 205. An explicit ratio overrides `--kind`. `--dropped` lists
  every cut line with its reason; `--raw` turns the filter off.
- `scripts/pii.py` (Pillow; Windows OCR; OpenCV optional): the personal data pass over every
  image the lesson shows.
  `python pii.py <lesson.json> <work> [--names "A B,C D"] [--add <img>:<x>,<y>,<w>,<h>[:<type>] ...]
  [--keep <img>#<n> ...] [--reset-edits] [--off] [--sheet <out.jpg>] [--no-faces] [--lang <tag>]
  [--scales 2,3]`. OCR runs at 2x and 3x, in the lesson's language and in English, and is cached
  by file hash, so a re-run with a new `--keep` or `--add` takes seconds. `--names`, `--add` and
  `--keep` are remembered in `<work>/pii/edits.json`. Prints one line per region (`id, type,
  layer, box, blurred|kept, masked text`); ids look like `04-customer.jpg#3`.
- `scripts/pii-labels.json`: the layer 2 captions by type, and the words that make a date a birth
  date. Add a language or a caption here, not in the code.
- `scripts/keyframes.py` (Pillow): key frame helpers.
  `sheet <frames> <out.jpg> <from>-<to> [--n 12] [--screens screens.md]`, or
  `--lesson lesson.json --step N`, or `--at <t>,<t>`: a contact sheet of candidate frames, each
  labelled with its time and file name (with `--screens`, the screen changes in that range).
  `crop <in> <out> x,y,w,h`: prints the `img_crop` value. The box is in the frame's pixels, but
  the pixels written come from the recording itself, not from the frame: the 1 fps frames are a
  cheap scan for OCR and for picking the moment, and their JPEG smears small text.
  `recut <lesson.json> <work>`: cuts every picture of a lesson again from the recording, into the
  boxes `img_crop` already records. For a lesson cut before this; run `pii.py` straight after.
  `blur <in> <out> x,y,w,h [...]`: pixelates and blurs each box, the same blur as `pii.py`; for
  images outside a lesson, since the build accepts only images `pii.py` wrote.
- `scripts/lesson-build.py` + `lesson-template.html`: page from `lesson.json`; exits 1 on any
  unmapped line, and 2 (no page written) when an image has not been through `pii.py`.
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

## Known gaps (v0.4)
- OCR runs on Windows only; elsewhere the skill works from the transcript and the frames, and the
  personal data pass has only face detection and the visual check (the build warns).
- Windows OCR misreads or skips small text: on 1280 px meeting frames it skipped short values
  (a three-letter surname), garbled e-mail domains and video tile names, and in a test it dropped whole lines of
  repeated 1s. Layer 3 exists for this; the pass reduces the looking, it does not replace it.
- No detector for signatures or handwriting; layer 3 only.
- Layer 2 leans towards blurring: a caption-like word can blur a harmless value next to it. The
  review sheet shows each region, and `--keep` brings it back.
- OCR runs one frame at a time in one process; it is the longest part of the frames lane.
- The page languages are English and Turkish.
