# Trials: how Voice to Text got here

Attempts, measurements, verifications and dated narratives, moved word for word out of the old `memory.md` on 2026-11-21. Each block names its source lines in `archive/memory_migration/memory_2026-11-21.md`. What is true now is in [`memory.md`](./memory.md).

## 2026-10-22 — The bare `.url` desktop file removed; shortcut re-run
Source: old memory.md L13

* **Desktop shortcut** `Voice to Text.lnk` (on the OneDrive Desktop) → `pythonw.exe launcher.pyw`. The launcher checks `GET /api/health`; if the server is not up it starts `pythonw app.py` detached and waits, then opens `http://127.0.0.1:8765` in the default browser. No console windows. A second desktop file, `Voice to Text.url` (the bare address), was deleted on 2026-10-22: opened on a cold machine it only showed a connection error, because nothing in it starts the server. The shortcut was re-run end to end the same day and `/api/health` answered.

## 2026-10-28 — Files filed by kind (video / audio folders), first sweep
Source: old memory.md L43-54

* **The file is filed by its kind, so it can be found without the app** (2026-10-28): a recording with a
  picture goes to `data/recordings/video`, one with sound alone to `data/recordings/audio`. Which folder is
  decided by `probe_media`, never by the extension (an `.mp4` is often sound only). `media_path(file_name)`
  is the single way the server finds a file: it looks in the video folder, the sound folder and the old flat
  `data/audio` in that order, so a file a player held open during the move, or one moved by hand, still plays.
  `shelve_media(file_name, has_video)` puts it where it belongs; it is called after every probe, so an upload
  lands in the sound folder and moves if the probe finds a picture, **Remove Video** moves the file down to
  the sound folder, and the startup sweep files every older recording (the 11 that existed were moved on the
  first start, and the empty `data/audio` is removed once it is). Both folders are on the same volume, so
  every move is a rename and costs nothing on a gigabyte file. The database still stores a bare `file_name`
  with no folder in it: the row says what the file is (`has_video`), and where it is follows from that, so a
  stale path can never be written down.

## 2026-11-16 — Recording written into the app from its first second; verification
Source: old memory.md L57-78

* **A recording is in the app from its first second, not from Stop** (2026-11-16). `recording` is a
  status of its own: the row and the file exist before any sound does, and every chunk
  `MediaRecorder` produces is appended to that file (`PUT /chunk?seq=N`, one at a time, the sequence
  number refused if it is out of order). `live=1` means the file is still being written. So a
  browser, a tab or a machine that dies mid-meeting leaves a **recording** behind instead of
  nothing, which is the whole point: before this, the blob lived in the tab until Stop and a crash
  took the lot. The chunks also stay in the tab, so a stream that breaks costs nothing — Stop then
  uploads the whole blob the way it always did, and the partial row is deleted because the blob
  contains it. Three ways a recording is closed, all through `close_live()`: the recorder says it
  stopped (`POST /finish`), it goes quiet for `LIVE_IDLE` 180 s (`live_watch`, every 15 s — the
  browser-crash case), or this server starts and finds `live=1` rows (its own crash case). A closed
  recording is probed, measured, filed by kind, and if nothing was ever asked about it it becomes
  **`stopped` with no lines**, which already means "a recording that is kept and not transcribed":
  the card offers Continue. A recording closed by anything but Stop carries `incident='interrupted'`
  and is **rewritten packet-for-packet** (`repair_media`, in a thread at startup so nothing waits
  for a gigabyte), because the browser never closed the container: the length is missing and a
  player cannot seek it. An empty file means nothing was recorded, and the row is deleted.
  **Verified 2026-11-16** on both paths: in the browser (a recording whose microphone was a stand-in
  stream playing an older recording) Stop went `finish` → `claim` with **no upload at all** — the
  file never leaves the disk it is already on — and a recording abandoned mid-way came back as
  `stopped`, interrupted, playable, with Continue on it. With the chunk route made to fail by hand,
  the pane went red, Stop handed the whole blob over the old way and the partial row was deleted.

## 2026-11-16 — Transcribing while the recording runs: design and the stalls fixed
Source: old memory.md L79-100

* **Transcribing while the recording runs** (`live_transcribe=1`, `live_transcribe()`): the row is
  queued at Start, so the transcript is ready when the meeting ends instead of 45 minutes later.
  One decoder thread follows the growing file **once** (`GrowingFile`: at the end of what has
  arrived it waits instead of reporting EOF, so `av` treats it as a live stream) and writes 16 kHz
  mono into `data/live/<id>.pcm`; the transcriber reads slices of that by byte offset. Re-reading
  the media file every pass was the obvious shape and is the wrong one: decoding runs at 180x
  realtime, so by the end of a long meeting one pass would cost more than the transcription it
  feeds. Each pass transcribes everything that has arrived since the last written line (at least
  `LIVE_MIN_TAIL` 25 s of it), with the end of the transcript as `initial_prompt`, and **holds back
  its last line** when that line runs to within a second of the end of the sound, because a line cut
  at the end of the audio is a line cut mid-word; the next pass transcribes it with the rest of its
  sentence behind it. Two rules stop that stalling: a line still running at `LIVE_MAX_TAIL` 60 s is
  written anyway, and when nothing is held back the window jumps to the end (minus a 2 s overlap)
  instead of to the last spoken word — **without that, a recording where nobody speaks for a while
  is transcribed again and again from the last word anyone said**, which is what made the first
  version fall behind. When the recording is over the window goes to the end outright, or the loop
  reads a tail that yields nothing for ever (it hung exactly like that). Falling more than
  `LIVE_BEHIND` 180 s behind twice over sets `incident='behind'` and stops like a person pressing
  Stop: a computer that cannot keep up is a computer the meeting needs more than the transcript
  does. **Stop and Keep stops the transcript, never the recording** — the chunks keep arriving, and
  `_live` (the recorder's business) is deliberately not touched by the transcriber, which has its own
  `halt` event. Speaker labelling is unchanged and still runs at the end, over the finished file.

## 2026-09 — Contrast measured on the claymorphism theme (superseded theme)
Source: old memory.md L118

* **Contrast measured on both themes:** body 16:1, secondary 8.2:1, timestamps 6.0:1, indigo links 6.2:1 (light); 5.5:1 for the faintest text on dark.

## 2026-10-27 — Live transcript stayed nameless until reload; fix and verification
Source: old memory.md L121-131

**A transcript watched live stayed nameless until the page was reloaded** (fixed 2026-10-27). The
speaker pass writes a label on every line at the very end, so the lines an open card already holds
are all `speaker: null`; `updateCard` reset the transcript only when the status left `speakers`, and
`label_sides()` never enters that status because two known sides need no model. A mic+system call
watched from start to finish therefore ended with every line unlabelled, reading as one person
talking, and `labelNote` then claimed the names "were not detected". The reset now fires on any exit
from `ACTIVE`, which covers `label_sides`, `label_single` and the model paths alike. While the lines
are still arriving `labelNote` says `No names yet: who spoke is worked out once the last line is
transcribed.`, because a nameless transcript otherwise reads as a monologue rather than as not yet
labelled. Verified on a 60 s mic+system clip: nameless with the note during the run, 26/26 lines
named `Me` / `Other side` the moment it finished, no reload.

## 2026-10-23 — Five speaker-embedding models measured on Turkish (chain since removed)
Source: old memory.md L133-149

**Swapping the embedding model does not fix Turkish (measured 2026-10-23).** Five embedding models
were run over the same recordings through the real code path, everything else held fixed
(pyannote-segmentation-3.0, FastClustering threshold 0.8, the asked-for speaker count forced):
`campplus_zh_en` (current, 28 MB, 7.6x realtime), `3dspeaker campplus_en_voxceleb` (30 MB, 6.9x),
`3dspeaker eres2netv2_zh` (71 MB, 1.6x), `nemo_en_titanet_large` (101 MB, 3.4x),
`wespeaker_en_voxceleb_resnet293_LM` (114 MB, **0.7x — slower than realtime, unusable**). On
recording 25 (23 min, two people, 2 asked for) the current model, titanet and resnet293 put all 545
lines on one speaker; only the two VoxCeleb/eres2netv2 ones split it (78/22 and 77/23). On recording
24 the two candidates **reversed which side dominates** (99/1 against 75/25), so no ranking is
possible: there is no ground truth to score against. The bigger model was the worst, so size is not
the lever. The remaining untried parts of the chain are **segmentation** (`min_duration_on` 0.3 /
`min_duration_off` 0.5, `app.py:243`) and the clustering threshold; the failure looks like missed
speech, not confused speakers. None of this is live any more: the whole chain was removed on
2026-10-23 (see below) and `data/models/` with it. It is kept here as the record of what was tried,
so nobody pays for the same five runs again. Nothing could be ranked anyway until a stretch is
hand-labelled as reference, which is why the channel split matters: it is the only labelling here
that is certain.

## 2026-10-23 to 2026-11-12 — Each side labelled on its own channel; panel lead text
Source: old memory.md L151-170

**Each side is labelled on its own channel, and most recordings need no model at all
(2026-10-23).** `label_speakers()` reads the sides off the channels whenever the file carries a
`source_map`, whatever else was asked. What is left is one question the channels cannot answer: did
a side hold more than one person? The panel leads with the finding itself, naming both channels ("Two channels were
recorded: your microphone on one, what this computer played on the other. Every line is named from the side it
came in on, so no model runs."), and the boxes read as exceptions, unticked and muted until they are ticked;
two empty boxes with no such lead-in read as work left undone. It said "Everyone is labelled from the
channels" until 2026-11-12: a result with no evidence behind it, which left the reader unable to see why
nothing more was needed. **It does not claim a head count.** Two channels mean two sides were recorded, not
that two people spoke: a far side that stayed silent gets no `Other side` line at all, and this lead is
written before anything has been measured. That is asked as two tick boxes (`split_mic`, `split_far`, both
default 0 and both unticked, the whole label switching each one) in the intake form, the Detect Speakers panel and the Re-transcribe panel, and it is the
**only** thing that makes a model run. Neither ticked (the usual 1:1 call) goes to `label_sides()`:
`Me` and `Other side` straight from the channels, no model, seconds. A ticked side goes to
`diarize_sides()`, which runs the model on **that channel alone** and maps its turns only to that
side's lines, so one side's voices can never be merged into the other's. Indices are grouped by
side, microphone first; within a side the voice that speaks longest takes the source's own name and
the rest get the default letters. `chosen_name()`, used by both `label_sides()` and `diarize_sides()`, keeps a name the person typed and **drops the ones
we handed out**, because a re-run with a different answer re-orders the indices and "Other side"
would otherwise land on somebody sitting at the microphone.

## 2026-10-23 — Panning attenuates, it does not separate: measurement
Source: old memory.md L172-181

**Panning attenuates, it does not separate: the pan has to be undone (2026-10-23).** Handing the raw
right channel to the model was not giving it the far side, it was giving it the whole room with the
near side 9 dB down, which a diarizer hears perfectly well. Measured: on the four-voice test file the
left-channel and right-channel runs returned **identical** turns, three clusters over four voices,
with a near voice and a far voice merged. `diarize_sides()` now subtracts the pan
(`SOURCE_BLEED = tan(pi/4 * (1 - SOURCE_PAN))` = 0.3689 for pan 0.55, so `left - 0.3689 * right`),
which cancels the other source exactly; what the microphone picked up of the far side acoustically
survives, far below. After it, the near run returns two clusters and the far run two, each the right
ones. `SOURCE_PAN` is duplicated in `app.py` and `static/app.js`: it is part of the file format, like
`SOURCE_MAP`, and changing one without the other silently breaks the separation.

## 2026-10-23 — The three-mode synthetic test file and its results
Source: old memory.md L183-191

**The three-mode test file (2026-10-23).** Built from the two Windows SAPI voices (David, Zira) plus
a crude resample of each (x0.85 and x1.15) to get four identities, laid out 12 s per turn, near
A-C-B-D-A-C, panned with the recorder's gains: `scratchpad/.../sides/sides.wav`, builder
`build_sides.py`. Uploaded with the real `source_map` it gives exact ground truth for all three
modes. Results: neither side ticked -> 2 speakers, 12/12 lines on the right side; near ticked ->
3 speakers (`Me`, `X`, `Other side`), 12/12; both ticked -> 4 speakers (`Me`, `X`, `Other side`,
`Y`), 12/12. A mono file of the same voices with no `source_map` still goes through `diarize()` and
found its 2 speakers, so the fallback path is intact. Note the model calls David and
David-pitch-shifted **one** person, which is a fair answer and not a bug.

## 2026-10-23 — Recording 34, the built 3-speaker reference
Source: old memory.md L193-202

The earlier per-channel work was verified with a built reference, **recording 34** (`TEST reference - 3 speakers, panned, synthetic`,
60 s): three dense single-speaker stretches from three different calls, panned with the recorder's
own gains (-8.7 dB bleed measured), laid out me 0-15 left, A 15-30 right, me 30-45 left, B 45-60
right, uploaded with the real `source_map` and 3 speakers. Result: **every one of the 17 lines that
sits inside one stretch is right** (mine 0, A 1, B 2 — the two far-side people separated), and the
only two that differ are the lines that physically straddle a switch and contain both voices. The
builder is `scratchpad/.../panned3b.wav` and can be rebuilt from the three source stretches
(recording 24 at 240 s, 18 at 435 s, 25 at 660 s, 15 s each, peak-normalised to 0.6). This file is
the reference every future diarization candidate should be scored against; a first attempt failed
only because its sources were silent or pitch-shifted and Whisper wrote no lines for them.

## 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements
Source: old memory.md L204-235

**NVIDIA Nemotron-3-Diarization replaced the clustering chain (2026-10-23).** Run as
`nemo-speech diarize` from NeMo-Speech.cpp 0.2.0, NVIDIA's own C++ runtime: a prebuilt Windows CPU
binary in `%LOCALAPPDATA%\Programs\NeMoSpeech`, the model pulled on first use (102 MiB GGUF,
SHA-256 checked) into `%LOCALAPPDATA%\NeMoSpeech\models`. **No torch and no Python**, which is why
it is in and `pyannote.audio` is still out (that one wants 254 MB of wheels, 96 packages, a
HuggingFace account and accepted terms). `app.py` holds `NEMO_EXE` and `NEMO_PRESET`; `nemo_turns()`
writes the samples as a WAV, runs the binary and reads its RTTM back as `Turn` objects, which is
what the line mapping reads.

**The old chain was removed rather than kept as a fallback (2026-10-23).** `sherpa-onnx`, both
`.onnx` files, `load_diarizer()` and the `countsSpeakers` branch are gone, and the package is
uninstalled. A second pipeline that runs only when the first is missing is a second set of answers
nobody is watching, and that one needs a speaker count the interface no longer asks for. A missing
binary now raises **"The speaker model is not installed, so no labels can be found"** with the path
it looked at, which the worker turns into the recording's error, instead of quietly labelling worse.
`speakers` in `/api/config` is now a fixed two-item list and `diarizationMinutesPerHour` is always
7.
* `--preset v3-offline` is **mandatory**. The default preset is a low-latency streaming config that
  runs at **0.8x realtime** (610 s for an 8-minute recording); `v3-offline` runs at **9x** (54 s for
  the same file, 162 s for 23 minutes). The `--offline` flag is a third thing: full attention,
  capped at ~6 minutes of audio (5000 encoder frames), and it refuses longer files.
* **It cannot be told how many people to find**, so the asked-for count is no longer an instruction,
  only an expectation; on this path `speaker_count` is updated to what was actually found. Its own
  ceiling is 8 speakers, which is also the UI's.
* Measured against the old chain: recording 24 (8 min, two people) **2 speakers, 138/37 lines, 34
  switches** where the old chain gave 99/1; recording 25 (23 min, two people) **2 speakers, 354/191
  lines, 136 switches** where the old chain put all 545 lines on one speaker. The alternation is the
  believable one (short acknowledgements against long explanations). On the reference it found the
  **two** people who are really there, and gave the same voice the same index in two places.
* The three recordings used as reference material (18, 24, 25) are all the **same two people**,
  confirmed by listening 2026-10-23. A 15 s stretch picked as "single speaker" from the stored
  labels contains both of them, so stored labels must never be used as ground truth.

## 2026 — Clustering chain: speaker count against threshold (chain since removed)
Source: old memory.md L239

**The number of speakers matters more than any other setting — on the clustering chain only.** Measured on the first 5 minutes of the City's meeting: auto clustering at the library default threshold 0.5 produced 23 speakers and at 0.9 still 9, while a fixed count of 3 gave a believable 84% / 14% / 2% split. Auto therefore ran at threshold 0.8. **None of it is live:** that chain is gone, Nemotron cannot be told a count, and our own recordings are not asked for one at all, so the panel offers `Just one person` / `Detect them` and nothing else. Kept as the reason a clustering chain is not the shape to reach for.

## 2026-11-16 — Tutorial pictures cut from the recording, not the 1 fps frame; measured on recording 48
Source: old memory.md L263-273

* **The frames are a scan; the picture is cut from the recording.** ffmpeg's 1 fps frames exist so
  OCR and a person can find the moment, and ffmpeg writes a whole 1920x1080 screen into about 58 KB
  of JPEG, which smears small text before anything is cropped. So `keyframes.py crop` takes the box
  from the frame and the **pixels from the recording**: it decodes that one frame again (the last
  frame at or before second N-1 of `f_N.jpg`, which is what the fps filter was showing) and saves at
  quality 95 with no chroma subsampling, as does `pii.py` when it writes the blurred copy.
  `prepare.py` leaves the recording's path in `<work>/source.txt` so the later steps can find it;
  without it, or without the recording, the crop falls back to the frame and says so. Measured on
  recording 48: the same crop went from 62 KB to 124 KB and from unreadable labels to sharp ones,
  and the better pixels also gave OCR cleaner personal-data boxes (7 ragged name fragments became
  3 whole names, and 2 ID numbers nobody had caught were found).

## 2026-11-16 — Older lessons re-cut (23 and 48)
Source: old memory.md L274-276

* **A lesson built before that gets `keyframes.py recut <lesson.json> <work>`**, which cuts every
  picture again into the box its `img_crop` already records, then `pii.py` (what recut writes is
  unblurred, and the build takes only what `pii.py` wrote), then the build. Done for 23 and 48.

## 2026-11-16 — Reusing the app's transcript instead of WhisperX
Source: old memory.md L280-285

* **The transcript is this app's, never made twice.** `lesson_transcript()` writes
  `[hh:mm:ss] Name: text`, the shape `lesson-build.py` reads, with the speakers' own names and the
  revised text. **Hidden lines are left out of the file, so they are out of the lesson AND out of
  the coverage count**: a line the person removed must not demand a card. WhisperX on the same
  98-minute meeting took 6,590 s; reusing what is already in `segments` is the single biggest saving
  in the whole feature.

## 2026-11-17 — OCR resumes frame by frame; interruption test
Source: old memory.md L291-298

  * **The OCR resumes frame by frame.** It is the long pole (1001 s on a 64-minute recording) and
    the vendored `ocr-dir.ps1` rewrites its output from scratch, so `read_screens()` drives the
    three steps itself instead of `prepare.py`: ffmpeg once (marked by `frames.done`), then the
    frames **not yet in `ocr.jsonl`** in batches of `OCR_BATCH` 400, hardlinked into a scratch
    folder and appended as each batch returns. A run that dies loses one batch, about two minutes.
    It also gives the only honest number in the whole feature — frames read of frames taken — which
    is what the card's line shows. Verified by interrupting a run at 14 of 20 frames: the next run
    read the 6 that were missing and wrote no duplicate.

## 2026-11-17 — Writer resumes its own session; proof on a 71-minute meeting
Source: old memory.md L299-304

  * **The writer resumes its own session, it does not start again.** `codex exec` prints a session
    id; it is stored in `lessons.session` within the first seconds, and a later run calls
    `codex exec … resume <id>` with a short "carry on" prompt, so the plan, the frames it chose and
    the cards it wrote come back with it. Proved on a real interrupted run of a 71-minute meeting:
    the resumed writer reported *"Existing transcript, frames and OCR reused; no re-transcription
    required"* and carried on at the key-frame stage.

## 2026-11-17 — tutorial.md for a model; size on recording 48
Source: old memory.md L305-312

  * **The same lesson is built twice: a page for a person, `tutorial.md` for a model.** One build,
    one source (`lesson.json`), no extra model call: `lesson-build.py ... --md <out.md> --work <dir>`.
    The model's copy is one language (`--md-lang`, English by default), front matter (source, date,
    people, duration, coverage), then **Decided / Open / Superseded / Actions / Glossary first** and
    the steps after, because an agent needs the conclusions before the narrative and must not build
    on an open point. The verbatim exchanges the cards quote are cut — a run of five or more lines
    shaped `@mm:ss Name: ...` is replaced by a pointer to `transcript.txt`, which took recording 48
    from 118 KB to 30 KB.

## 2026-11-17 — Edit costs a build; timing on recording 48
Source: old memory.md L341-344

  * **An edit costs a build, not a model.** Saving schedules `build_page()` 2.5 s later, one at a
    time, which rewrites `index.html` **and** `tutorial.md`: 7.5 s on recording 48, OCR of the
    pictures included. So the model's copy is never stale, and the reader never waits - their own
    edit is already in front of them, because the page applies it in the DOM as it sends it.

## 2026-11-17 — Lesson-page edit hint; measured on lesson 48
Source: old memory.md L348-353

  * **The hint hangs over the line above, so it says its piece and goes.** In a 440 px card there is
    no free space beside a field, so "Enter saves · Esc cancels" sits above it and covers the title.
    It is an instruction, not a control: it fades out after 3 s, while **Restore original** stays,
    quiet, for as long as the field is open. Measured on card 2 of lesson 48: the text's left edge
    and the next block's top are unchanged when the editor opens; the inline box reads 1 px higher
    only because the font box (27 px) overflows the 26 px line box.

## 2026-11-21 — Lesson-page edit hint moved beside the field
Source: this session (replaces the 2026-11-17 hint above)

* **Why:** the hint above the field covered the line above it, against `inline-editing.md` ("The hint sits on the line, never under it"; the hint gives way first, the field keeps the width).
* **Change** (`tools/lesson/lesson-template.html`): `.ew` is a flex row; `fit()` measures the words with a canvas and gives the hint only the room they leave; the 3 s fade was dropped (nothing is covered any more); **Restore original** shrinks to `↺` when the room is short; the empty error always shows.
* **Wrong turns:** (1) a `min-width` on the field fed the card's min-content and the 440 px card grew to 605 px while typing; replaced by a `max-width` on the hint plus `contain:inline-size` on `.ew`. (2) `getComputedStyle().font` carries the line height, which skewed the canvas measure; the font is built from style, weight, size and family. (3) a block editor inside the inline `.revised` span (it has padding) opened an empty line above it (+26 px); the host turns `display:block` while it holds the editor. (4) the full **Restore original** label wrapped a revised title onto two lines (+26 px); hence the `↺` fallback.
* **Verified** headless (Playwright) on a synthetic lesson built from fake text and served from a temp folder on port 8799, the save API mocked, nothing sent to port 8765: header subtitle, card title, revised card title, body paragraph and glossary definition, each at rest, editing, typing, cancelled and saved, plus the empty error. Card size and every child's top were identical in all states; hint top = field top; the hint shows in the header (733 px) and hides in 440 px cards and the 330 px glossary box. Screenshots looked at, then deleted with the temp folder.

## 2026-11-17 — Meeting actions; first pass on recording 48
Source: old memory.md L357-364

  * **A meeting page says who has to do what.** `lesson.json` carries a top-level `actions[]`
    (`who`, `present`, `what` {en,tr}, optional `when` and `at`), and the build renders it between
    the steps and the glossary: one block per person, **the people who were in the meeting first,
    then the people only talked about**, those marked with a "not in the meeting" badge. An action
    with nobody named keeps `who` out and is shown under "Owner not named" without that badge. For
    a `meeting` recording the list is part of being finished (`lesson_todo()`), so an older lesson
    gains it on a retry, in one turn, without the cards being touched; `[]` is a valid answer and
    means it was looked for. Recording 48: 17 actions in one pass.

## 2026-11-17 — One turn is never the job; recording 48 run
Source: old memory.md L365-371

  * **One turn is never the job.** `codex exec` ends its turn the moment the model has something to
    report, which on an hour-long meeting is long before the page exists: on recording 48 it wrote a
    four-line ledger in 2.5 minutes (65 k tokens), said *"The lesson page is not finished"* and
    exited **0**. `write_cards()` now gives it up to `LESSON_TURNS` (12) turns, resuming the same
    session each time, and stops on **no progress** — a turn that changes no file in the work or
    lesson folder, twice in a row — never on the exit code. The resumed prompt says outright that
    nobody reads its reply, which is what made turn 2 finish the whole lesson in 8 minutes.

## 2026-11-17 — Turkish letters mangled through `powershell -Command`; repair on 48
Source: old memory.md L372-378

  * **Non-ASCII text dies on a PowerShell command line.** The same run wrote its card labels through
    `powershell -Command`, and every Turkish letter arrived as `?` ("tan?mlay?p"); `-Encoding UTF8`
    does not help, because the text is already mangled when it reaches the process. The prompt now
    forbids it (write the text into a `.py` file and run that), and `lesson_mangled()` is a gate like
    the coverage check: a `?` inside a word (`\w\?\w|\?[a-zçğıöşü]`, URLs excluded) means the lesson
    is not finished, and the writer gets a turn that repairs the strings without touching the cards.
    Proved on 48: 12 mangled fields, repaired in one turn, cards and coverage unchanged.

## 2026-11-16 — Driving the Codex CLI headlessly: traps found
Source: old memory.md L398-406

* **Driving the Codex CLI headlessly** (`write_cards`): `codex exec --approve-for-me
  --skip-git-repo-check -C <work> --add-dir <lesson> -c model_reasoning_effort="high" <prompt>`,
  with stdin closed. Traps found on the way: **`-s workspace-write` alone did not work** — the run
  still reported `sandbox: read-only` and every write was "blocked by policy"; `--approve-for-me` is
  what makes it write. Without stdin closed it prints "Reading additional input from stdin…" and
  waits. And **given only a path to the procedure, the agent went hunting for it through the app's
  own source code**, so `SKILL.md` is copied into the working folder and the prompt says to look
  nowhere else. The prompt also forbids running the build: the app runs it, because the coverage
  check is the gate and a writer must not be able to declare itself finished.

## 2026-11-16 — The Tutorialize wait, after the first press looked like nothing happened
Source: old memory.md L407-425

* **The wait is the feature's other half** (2026-11-16, after the first press looked like nothing
  happened). The button is called **Tutorialize**, and the thing it makes is a **tutorial**
  everywhere the reader sees it; `lesson` survives only in the code and the API. While it runs:
  * **The button reports in its own place** — the icon becomes a spinner, the label reads
    `Tutorializing…`, and it is **`aria-disabled`, never `disabled`**: a disabled button swallows the
    press and screen readers skip it, so pressing this one scrolls to the progress line and flashes
    it. Start does the same: spinner, `Starting…`, then it takes the eye to that line.
  * **The work is reported in the card's own progress slot**, the same bar and line a transcript
    uses, because that is where this card has always said what it is doing. Its first version put
    the only sign of life in a sentence under a 400 px player, where nobody looked.
  * **No percentage.** The four stages are markers, not measured work, so the bar is indeterminate
    and the fixed line names the work with its size instead
    (`Tutorial: reading the screens of a 1:11:36 recording…`, `…writing the cards from 3405 lines…`).
  * **A changing second line, only while the pointer is on the card.** `waiting.md` runs it beside
    the fixed one every 3.5 s, real steps first; but it also says the changing line runs only while
    the wait is the card's only business — here the transcript beside it is still being read, so
    pointing at the card is how the reader asks for it. The fixed line alone carries `role="status"`.
  * **Nothing is said twice:** the note under the transcript stays empty while the progress slot is
    speaking, and carries only the finished or failed sentence.

## 2026-11-16 — First tutorial verified on recording 23
Source: old memory.md L426-432

* **Verified 2026-11-16** on recording 23 (a 20-second screen recording): 3 min 42 s end to end,
  2 cards, coverage 2/2, the personal-data pass ran (`mode: on`, OCR and faces), the page opened at
  `/lessons/23/` in both languages with the step card, its screenshot and the `+` card's "Author's
  view" kept apart from the facts. The frames lane alone: 1 s frames, 3 s OCR, 0 s screens. The wait
  was then looked at **in every state** — at rest, queued, working (live, on a 71-minute recording),
  failed and finished — the last two by writing the state into the card and re-rendering rather than
  waiting half an hour for them, which is the method `ui-verification.md` now carries.

## 2026-11-16 — Tutorial cost measured on a 64-minute recording
Source: old memory.md L433-439

* **What it costs, measured here.** A **64-minute** screen recording took **18.5 minutes** to read
  (65 s frames, 1001 s OCR, 42 s grouping) while the server and a writer run were competing for the
  machine; the same lane on an idle machine was measured upstream at about 10 s per minute of
  recording. **OCR is the long pole**, and it is local. The panel estimates
  `0.25 × minutes` for the screens plus half as much again for the writer, which came out at 17
  against the measured 18.5. A lesson for an hour-long meeting is therefore about half an hour of
  this computer's time, and the panel says so before anything starts.

## 2026-11 — Sticky sidebar left Start Recording unreachable
Source: old memory.md L443-448

* **The sidebar scrolls inside itself** (`max-height: calc(100vh - var(--stick-top) - 1rem);
  overflow-y: auto`). It is `position: sticky`, and a sticky column taller than the window keeps its
  bottom off the screen **for ever**: the page scrolls past it, it stays pinned, and nothing brings
  the lower part back. With the live-transcription rows open, Start Recording sat at y=1544 in a
  953 px window — the primary button, unreachable. The one-column breakpoint resets both properties,
  because there the page scrolls it.

## 2026-09-26 to 2026-10-27 — Record Now: the capture panel and how it got its shape
Source: old memory.md L450

* **Record Now** is the second way into the queue, in the same sidebar card behind a two-tab switch where **Record Now comes first and is the tab the page opens on** (recording is what the app is opened for; uploading a file is the second case) (`#intake-tabs`, `layoutIntakeCard()` keeps exactly one of dropzone / record pane / intake on screen). **Audio only** or **Screen + audio** (remembered in `prefs.capture`), and the sound sources **Microphone** and **Computer sound**, independent toggles that both start **on every time and are deliberately not remembered**, and **the last one on cannot be switched off** (it stays pressed and disabled, with the reason in its tooltip): an empty choice is refused at the switch instead of being reported after Start: a recording that silently missed the room, or the machine, because of a switch flipped last week cannot be redone. Mic is `getUserMedia`; computer sound only ever arrives through `getDisplayMedia` + the picker's "Also share system audio", so audio mode still asks for video and stops the video track as soon as it has the audio (Chrome will not open the picker for audio alone). Two sources are mixed through an `AudioContext` because `MediaRecorder` takes one audio track. **A missing source stops the recording before it starts** (2026-10-10, after a 64-minute WhatsApp call came back with only the microphone on it, proved by the file being **mono**: a mixed stream would be stereo, because the `AudioContext` destination is two-channel). When Computer sound was asked for and the display stream carries no audio track, nothing is recorded; the panel blinks one short line (`No computer sound. The other side of a call would be missing.`, `.alarm-note`: red on red with a border and a real pulse. The first attempt looked dead because it reused the row animation, which only moves a background a text line does not have, and `.option-hint.required` is declared later and won the colour) and **the alert is itself the button**: pressing it reopens the share picker (`Press to pick again`), with the how-to on a quiet second line, which replaces the standing hint instead of repeating it, and the way out is **Continue with my microphone only** (named for what it gives up, not for what it does). **The standing hint has three states and two of them are red** (`.option-hint.miss-sound`): with both sources on it only says what to pick in the picker; with the microphone alone it says the other side of a meeting or call will NOT be recorded; with computer sound alone it says your own voice will NOT be. Half a recording is the failure this panel exists to prevent, so the missing half is named in red before Start rather than explained afterwards, and the old line about only the sound being kept was dropped because the choice above it already said that. **The panel lists every input on this machine** (`listSources`, `enumerateDevices`, the Windows duplicate `communications` id dropped, names need one granted permission, re-listed on `devicechange`): each microphone and camera with its state, plus two rows the browser can never enumerate, `Computer sound` and `Screen or tab`, both `not tested` until the picker has been rehearsed. Every row says a state in the same voice; the `test it` imperative that used to sit in the Computer sound row was the only instruction in a column of states, and read as the one thing to press. **Check all** (`checkSources`, in a one-button `.seg` box so the sweep wears the same control as the picks above it) opens every **microphone** in turn, paints its level in the row while it listens, and separates two things the first version confused: a device that **cannot be opened** (`NOT ALLOWED` / `IN USE` / `CANNOT OPEN`, red and blinking) from a device that opens and hears nothing (`quiet`, in the same green as `hears you`, because both mean the device works). A silent room is not a broken microphone — the first version alarmed on all three microphones at an empty desk. Cameras are listed but never opened (`not used`): the recorder captures the screen, so probing one would ask for a permission nothing needs. Each microphone is listened to for up to 2.5 s (it stops early the moment it hears something), long enough to say a word into it. **Everything the check says is printed directly under its button** (`capture.sourceNote`, kept apart from the panel-wide `capture.note`, which renders below Start Recording and is too far from the rows to be read): before the press, what the press will do and that computer sound has its own row; during it, which microphone is open right now, because the one thing the person has to do lasts 2.5 s and a sentence found afterwards is a sentence found too late; after it, what was found and what to do about it, naming the chosen microphone when a broken one is not it. **The `Computer sound` row is itself a button: a rehearsal** (`testSystemSound`) that opens the picker, keeps what comes back for 4 s, meters it and throws it away, recording nothing. It is the only way to learn BEFORE a long call whether that pick carries sound: no audio track -> `NO SOUND` with the instruction, sound but silence -> `quiet`, sound -> `hears you`. **`Screen or tab` runs that same rehearsal**, because one `getDisplayMedia` call hands over the picture and its sound together: the row reports which surface came back (`whole screen` / `a window` / `a tab`, from the video track's `displaySurface`), so one opening of the picker answers both rows. Until 2026-10-23 it was an inert `div` reading `in the picker`, which stated a fact nobody could act on and looked broken beside four rows that answer when clicked. Row labels are short because the sidebar is 272 px wide; the full device name and the meaning of the state live in the row's tooltip, and the summary line under the button says whether anything failed. Clicking a microphone row makes it the one recorded (`capture.micId` -> `deviceId: {exact}`), so a wrong Windows default device is no longer silently used, **and listens to that one row at once** (`checkOneMic`, the sweep's body for a single device): which source to use and whether it works are one question, and the whole sweep is not the price of answering it for one. The `Camera` row stays unclickable on purpose: nothing records from it, so opening it would ask for a permission the app never needs. **Every source gets a live equaliser** (`paintLevels` on a `requestAnimationFrame` loop, one `AnalyserNode` per source on the same context that does the mixing): 16 bars from `getByteFrequencyData`, buckets widening towards the top end, rising instantly and falling 22% a frame, with an 8% floor so a quiet source still reads as a strip. Its job is not measurement but the answer to "is it recording me". The `heard` flag still comes from the time-domain peak, and a source that has heard nothing for 12 s blinks, because a track can be present and silent. **The same level also lights the rows in the list** (2026-10-27): while a recording runs, every row carrying it is marked `recording` (`data-meter="mic"` / `"system"`, set in `sourceList`), its `.source-level` bar follows the live track from the same `paintLevels` pass, the icon turns green above 0.02, and after 12 s with nothing on it the row turns red and the state reads `NO SOUND` (the word the rehearsal already uses). `Screen or tab` says `filming` and pulses on its own, because a picture carries no level to follow and the track ending already stops the recording. Without this the rows kept their last check result all through the recording, so a working source and a dead one looked identical until the meeting was over. The movement is driven by the track, never by a timer: a blink that runs whatever the microphone does would say "working" while nothing is coming in. A source that stayed silent for the whole recording is named in a toast on stop, and a system track that ends mid-recording says so at once. Stopping (our button, or the browser's own "Stop sharing" bar) hands the blob to `openIntake()` as a `File` named `Recording <date> <hh-mm>.<ext>`, so a recording asks the same questions and joins the same queue as a dropped file, never passing through the Downloads folder. `MediaRecorder` output carries no duration, so the pane's own timer is passed to the intake (`openIntake(files, known)`). Chrome here records `audio/mp4` (`.m4a`) and falls back to webm/opus. Verified end to end on 2026-09-26 with a synthetic mic stream: record -> intake -> upload -> the job started; the test recording was deleted afterwards. **Real microphone and real system audio were not tested by ear.** Adapted from `C:\Users\firat\apps\screenrec\web` (see its `screen_record_handoff.md` for the capture traps).

## 2026-10 — Player bar material passes (black metal, brushed grey, Liquid Glass)
Source: old memory.md L485

* **The player is ours, not the browser's.** `<audio>` is kept for playback only (`display: none`, no `controls`): Chrome's native controls carry a ⋮ menu that repeats speed and download, and since **Chrome 153 no pseudo-element can hide it** (`CSS.supports('selector(audio::-webkit-media-controls-overflow-button)')` is false). The bar is play/pause, a seek range, `0:00 / 1:01:52`, mute, speed and download, wired in `wireTransport()`; the bar is **Apple Liquid Glass** (built with the `ui-ux-pro-max` skill's spec). What separates it from plain glassmorphism, and what each piece is: **lensing** — `::after` is a 1.5 px masked ring (`mask-composite: exclude`) that brightens the rim while the core stays clear; **adaptive translucency** — the tint comes from the content behind (`blur(20px) saturate(190%) brightness(1.06)`), not a fixed white; **fluid morphing** — capsule radius throughout and a `cubic-bezier(.22,1,.36,1)` spring, buttons scale to .94 on press, the seek thumb swells to 1.25; **content on its own layer** — the ink never sits inside the material. The material is **Liquid Glass proper again**: adaptive translucency (`blur(20px) saturate(190%) brightness(1.08)`) so the colour comes from what the bar covers, a masked 1.5 px lens ring, and a **flat field**: one even tint plus an even brand wash under the glass. The two corner blobs and the inner vignette were dropped — across a bar this wide they read as the left and right ends being different colours. Navy ink, and `--radius-card` (14 px) instead of the capsule so it matches every other control. The black-metal and brushed-grey passes are gone.

## 2026-10 — Sticky header shield: verification and wrong turns
Source: old memory.md L492

* **One resting line, and a sticky shield of its own.** `--bar-h` (measured from the bar at runtime, rounded up) + `--stick-gap: 12px` = `--stick-top`: the sidebar and each card's frozen header rest there, 12 px under the bar. `.rec-shield` is a **separate sticky element placed just before the header**: it pins 13 px above the header's line, spans the card's full width (same negative inline margin as the header), takes no room in the flow (negative bottom margin), paints flat `var(--bg)` at `z-index: 3` — over the rows, under the header's `4` — and so hides the two places the rows would show while pinned: the gap under the bar and the notches beside the rounded corners. **The page ground is flat** (`--page-glow: none`): Chrome ignores `background-attachment: fixed` on a composited (sticky) element, so a shield could never reproduce a viewport-fixed glow and read as a lighter band. The header is `clip-path: inset(0 0 -40px 0 round 14px 14px 0 0)` and the top bar `clip-path: inset(0)`: their shadows bled a 1/255 tint onto the band (measured with Pillow, invisible to the eye but the only way to prove "same colour"). Verified the user's way: click *Show Full Transcript*, scroll in wheel-sized steps, sample every 4th column of the band and the notch pixels against the page colour — 0 mismatches — and magnify both corners. Wrong turns, all removed: a fixed page-coloured strip (`.stick-mask`, grey band against the white card); corner cut-outs on the header (left the gap open); a per-frame `clip-path` on the card (lagged a frame, juddered); a `::before` on the header at `z-index: -1` (negative-z children paint **over** the root's background, squaring the corners 14 px down). `.card` must not have `overflow: clip`, or the shield is cut off at the card's edge. **The header draws the card's side lines itself** (`inset ±1px 0 0 var(--glass-edge)`, in BOTH states): the card's outline is an inset shadow, the header spans the card's full width and its own background covered that outline, so the card's left edge visibly broke and stepped where the header began.

## 2026-10 — box-sizing and scrollbar-gutter fixes, measured
Source: old memory.md L494-495

* `*, *::before, *::after { box-sizing: border-box }`. The sheet never set it, so a `<button>` was border-box (UA default) while the `<a>` Export .md was content-box: the same `min-height: 36px` made it **47.6 px** beside 36 px buttons, and `<span>`/`<div>` controls (status chip, search shell) came out 38 px. One rule fixed all of them; the page is 24 px narrower now because the same widths no longer add padding on top.
* `html { scrollbar-gutter: stable }`: expanding or collapsing a transcript makes the page's scrollbar appear and disappear, and without the reserved gutter the whole layout jumped sideways by its width each time. Measured: the card's left edge and the bar's right edge stay identical across collapse → expand → collapse.

## 2026-10-28 — Save-folder field placeholder removed
Source: old memory.md L514-516

  **The typed field carries no example path.** It said `D:\Transcripts`, which read as a default already in
  force and named a folder that did not exist; a placeholder in a settings field has to be an instruction,
  never a value. Nothing is overwritten: a second export is `Foo (2).md`, the

## 2026-10-22 — Hidden lines cut from playback; verification on recording 28
Source: old memory.md L530

* **A hidden line is cut from the playback too** (2026-10-22). `cutRanges(c)` merges the hidden segments into ranges (two less than `CUT_JOIN` = 0.4 s apart become one, so a breath between two hidden lines is not played), cached on the card and dropped by `applyHidden` and by `fetchSegments`. `skipCuts(c)` runs on `timeupdate` and `seeked`: landing inside a range seeks to its end, which cannot chase itself because the new time is the range's end, not inside it. **Pressing play on a hidden line is honoured** (`c.cutPass`, set in `playFrom`, cleared as soon as the position leaves that line), or reviewing what you hid would be impossible. The removed stretches are painted on both bars (`paintCuts`, `.wave-cuts` hatched over the waveform, `.yt-cuts` hatched dark on the red rail, min 0.4% wide so a one-second cut is still visible): an unexplained jump reads as a broken player. **The clock still counts the whole file** — the bar is a map of the recording, and remapping it would make the transcript's own timestamps lie. Nothing is written to the file, so it costs nothing and showing the line again brings the sound back. Verified 2026-10-22 on recording 28 (58 s, two hidden lines): seeking into either range landed on its end (27.90, 50.49), playing from 26.9 s came out at 28.73 s, pressing play on the hidden line stayed inside it (45.36), and hiding a third line put a third band on the bar at once.

## 2026-10-22 — Two sources on opposite channels; first routing and verification
Source: old memory.md L537

* **The two sources are recorded on opposite channels, so who spoke is read, not guessed** (2026-10-22). When both the microphone and the computer's sound are on, each goes through a `StereoPannerNode` (`SOURCE_PAN = .55`, equal power, about 9 dB apart) instead of being summed on top of the other; the file is still one stereo file and still natural to listen to. The client sends `source_map=mic:left,system:right` with the upload and the server stores it in `recordings.source_map` — **only that exact value is accepted**, because a stereo file from anywhere else is music, not two sources. `channel_levels()` (PyAV, 50 ms RMS buckets per channel) and `source_sides()` then decide each transcript line by the loud half of its buckets: more than `SOURCE_MARGIN_DB` (2.5 dB) to the left is the microphone, to the right is the machine, and anything between (both talking, or neither) keeps the previous line's side. `label_speakers()` routes it: one or two people -> `label_sides()` writes speakers 0/1 named **Me** and **Other side** and no model runs at all; three or more, or auto -> `diarize(..., mine=…)`, which keeps index 0 for the microphone's lines, asks the clusterer for one cluster fewer and numbers the rest from 1, so my own voice can never be merged with somebody else's. Verified 2026-10-22: Chrome's own recorder keeps the separation through `MediaRecorder` (9.3 dB measured on the decoded blob, not downmixed); synthetic turns with 10 % bleed, 4x level differences and one overlapping turn were all labelled correctly; and a real 14 s transcript panned half left, half right came back **Me** for the lines before the switch and **Other side** after it. The test recording was deleted afterwards.

## 2026-10-23 and 2026-11-16 — Two servers on port 8765
Source: old memory.md L549-562

* **Two servers can hold port 8765 at once, and the old one answers.** `app.py` is started as
  `pythonw app.py`, so its command line says nothing about this project: a kill filtered on
  `voice_to_text` matches nothing, the new process binds the port beside the old one, and the old
  code keeps serving. Cost an afternoon of testing against the previous build on 2026-10-23. Find
  the process by the port, not by the command line:
  `(Get-NetTCPConnection -LocalPort 8765 -State Listen).OwningProcess`, kill every id it returns,
  check the port is free, then start one. **Fell into it again on 2026-11-16, and the second symptom
  is worse than the first:** the loser of the bind race does not die. Its Flask raises on the port
  and exits, but `worker()` was started before `app.run()` and keeps running, so a second worker
  polls the same database and takes jobs with **stale code** — a job ran with the previous build
  while the new build answered every request. Count the processes after starting one
  (`Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | ? { $_.CommandLine -match 'pythonw\.exe"? app\.py' }`),
  and note that `-like '*voice_to_text\app.py*'` matches nothing: the command line is bare `app.py`,
  the project is only in the working directory.

## 2026-09-18 — Restart mid-transcription verified on a 62-minute upload
Source: old memory.md L563

* **A restart mid-transcription is safe, but the server does not start by itself after a reboot.** Open the desktop shortcut and the queued job resumes after its last written line. Verified 2026-09-18 on a real 62-minute upload that was interrupted three times: lines stayed contiguous, no timestamp went backwards, nothing was duplicated at the seams.

## 2026-09 — First recording imported from Downloads
Source: old memory.md L575

* The first recording (`los-hakanpekiner2`, 62 min meeting) was imported from `Downloads` with its earlier `small` transcript via `import_existing()`; the original files in Downloads were left in place.

## 2026-11-23 — Dictation endpoint: model, beam and latency measured
Source: this session (POST /api/dictate for the claude-plus Field Agents reply window)

* Clips: Turkish cut from recording 23 (the owner's own screen test) at 3, 8 and 15 s; English spoken by SAPI Zira at 3.3, 7.6 and 14.5 s; each sent as WAV and as a piped WebM/Opus with no index (like MediaRecorder's). Machine: i7-1255U (12 threads), int8, `cpu_threads` 10, other programs holding the CPU at about 56 % during the later runs, so the numbers moved by up to 2x between runs.
* **Model, first run (quietest), in-process, beam 1:** `small` 2.5-3.6 s (tr3 2453, tr8 2971, tr15 3603, en3 3105, en8 3421, en15 3780 ms); beam 5 added 0.2-1.3 s for the same words. `large-v3-turbo` 12.6-15.6 s at beam 1 and 14.7-19.9 s at beam 5, with only slightly better words (it got "Supabase" and "hevesi" unprompted). Load: small 3.4 s, turbo 5.6 s.
* **Why a 3 s clip costs nearly what 15 s does:** Whisper's encoder always reads a 30 s window, and it dominates; decoding the WebM took 50-130 ms. `chunk_length=10` or `16` did not shorten anything. `cpu_threads` 4 was slowest (6-7 s), 8 and 10 equal.
* `base` answered in 1.3-2.2 s but wrote Turkish badly ("Selamün şuan hamcesime hem ekranı"), so rejected. VAD off saved nothing and once dropped half of a 15 s Turkish clip, so VAD stays on.
* **Chosen:** `small`, beam 1, VAD on, `condition_on_previous_text=False`, `without_timestamps=True`, its own model copy beside the worker's, loaded at startup.
* **Through the endpoint** (median of 3, round trip, busy machine): tr3 4993, tr8 5249, tr15 5803, en3 4084, en8 4330, en15 5577 ms. **With a turbo job running beside it** (simulated in a separate process): 6.9-9.6 s; sharing the worker's model instead would add a wait of up to one window (about 20 s for turbo).
* The prompt works: `Supabase, Vercel, edge function` turned "supabase ... VersaL logs" into "Supabase ... Vercel logs"; a UTF-8 prompt in a header (`hevesi, kirletmeden, Şube`) turned "evesi" into "hevesi".
* Verified nothing stored: `recordings`/`segments` counts (14 / 13726) and the file list under `data/` identical before and after the test run. `tests/test_dictate.py` all passed.

## 2026-11-30 — The workday recorder, first runs
Source: the session that built `capture.py`, `tray.pyw`, packages and the client install.

* **Parts, measured on this machine:** a GDI grab of the 1920x1040 work area 44 ms (median of 10); the
  1/8 greyscale copy 3.7 ms; the block comparison 0.5 ms. JPEG of a full terminal: q85 4:4:4 331 KB,
  q90 4:4:4 393 KB, q75 4:2:0 223 KB. On the 23 Wikipedia frames of the test session: q85 4:4:4 429 KB,
  q85 4:2:0 283 KB, q80 4:2:0 254 KB, q75 4:2:0 231 KB, PNG 1078 KB. Kept: q85 4:2:0.
* **Voice activity:** Silero (faster-whisper's copy) over 1.024 s windows judged 53 of 58 seconds of a
  real meeting as speech; silence and faint noise as none.
* **First live run (60 s, the terminal in front):** hooks installed 10/10; the session's sound was
  59.96 s against 60.2 s of session (the clock holds within `LAG`); 21 frames, 7.4 MB. Found: Claude
  Code's spinning title made a frame a second (fixed: words of the title, not its characters); the
  pointer was noted on 1-5 px drift (fixed: measured from where it was last noted); `events.jsonl`
  was buffered and empty mid-session (fixed: line-buffered). The pointer is not in the frame.
* **Scripted browsing session (34 s, four Wikipedia pages through the address bar, two wheel notches
  each):** 23 frames, every page change, Enter and typing pause caught. Frames were also taken while the
  page scrolled (fixed: the wheel requests one settled frame; no look while typing or while a frame is
  pending). After Ctrl+W another Chrome window came to the front and three frames of it were taken:
  deleted by hand before the tutorial, since they were the owner's own browsing.
* **Tutorial from the silent session (recording 63):** 20 frames -> 9 screens, 5 cards, no transcript
  lines, screens 9/9 covered, written by Codex in one run.
* **Package of it:** 3.4 MB (9 blurred screens, transcript, screen text read again from the blurred
  frames, events without titles). Imported as recording 64; its first tutorial run failed in the build
  (`KeyError: 'glossary'`, the writer left the glossary out); the build now reads a missing glossary as
  empty, and the retry built 4 cards, screens 9/9.
* **Client install** into a scratch folder, `-NoModels -NoStart -NoRegister`: 39 s; Python 3.13.15
  embeddable with a valid Python Software Foundation signature; 35 packages, every hash checked; the face
  model from GitHub matched its pin; OCR languages en-US, tr. The installed recorder ran with the
  embeddable Python (hooks 10/10, mic and loopback). First attempt failed: pip refused to install
  itself when started as `<wheel>\pip`.
* **Lock:** PyAV 18.1.0, installed here, turned out yanked (double free with custom channel layouts);
  upgraded to 18.1.1 before pinning.
* **Every session's sound was silent until the fix of 2026-11-30 04:30.** `Source.take` asked whether
  its queue held anything before draining the device into it, and the queue starts empty, so nothing
  was ever drained and every sample written was padding. The clock check (59.96 s of sound against
  60.2 s of session) passed because silence has the right length. Found by measuring the level of a
  session's sound file: 0.0 everywhere. After the fix, through the real mixer: the microphone's floor
  8e-5 on the left with 3e-5 bleeding right (the 0.37 the panning predicts), and a quiet 660 Hz tone
  played on this computer 0.020 on the right only (0.0199 expected). Recordings 63 and 65 were made
  before it and have silent sound.
* **Pause, tested by events:** a key sent while paused was not recorded; no frame or event between
  `paused` (11.8 s) and `resumed` (20.2 s); the session carried on afterwards.
* **First real working morning (2026-11-30, 10:58-12:29, Chrome and the terminal):** 1 h 36 min,
  1286 frames, 314 MB of frames (244 KB each, about 800 frames and 196 MB an hour), 2811 s judged
  speech, transcribed into 66 lines. The pause at 12:29 ended the session at 12:34 as designed, but the
  tray still showed "paused" until the owner clicked it at 13:17; that is why the tray now stops by itself
  after the same five minutes and says so.
* **A tray menu cannot be opened by a program for testing:** posting pystray's notify message with
  WM_LBUTTONUP (even after a lone Alt and `AllowSetForegroundWindow(-1)`) shows no `#32768` menu window,
  because Windows grants the foreground only to a real click on the icon. The left-click menu was checked
  by its owner, not by a screenshot.
* **Packing the first real session (recording 67, 1286 frames -> 314 screens):** the first attempt failed
  after the OCR, in `pii.py`'s review sheet (one JPEG taller than 65535 px). Split into pages, the
  pass blurred 1683 regions on 314 screens. A re-pack then failed with WinError 183: the old `img` folder
  was removed with `rmtree` and created again at once while Windows was still deleting it
  (`exist_ok=True` now). Re-packing keeps `pii/`, whose OCR is cached by picture hash, so only the
  blurring and the second reading run again.
* **The pointer in a frame:** the 13:20 session's first frame shows the arrow over a Chrome page;
  a GDI grab over the terminal minutes later showed none. Windows draws the pointer in software over
  some windows, and GDI then captures it.

## 2026-12-01: the wrong microphone recorded (source: memory.md, microphone rows)
- With the Jabra headset selected in Windows, recordings came from the laptop's Intel "Microphone Array".
  Chrome lists first the microphone it last used for this site, and the panel took the first in the list;
  `getUserMedia({audio:true})` also opened the Intel one. Fixed by defaulting to Chrome's `default` entry
  (the Windows selection); measured: the opened track's label became "Varsayılan - Headset Microphone (Jabra EVOLVE 20 MS)".

## 2026-12-02: the meeting recorder in Python (source: meeting.py, this session)
- **Screen capture paths tried.** PyAV lavfi `ddagrab` + `hwdownload,format=bgra` works (30 fps, ~9 % of a core).
  `scale_d3d11` on the GPU failed ("Could not create the texture"); `h264_qsv` refused ddagrab frames;
  nvenc and amf are absent on this machine; the ffmpeg CLI QSV path works but clients get no CLI.
  OpenCV colour conversion was slower than swscale. Kept: CPU `reformat` to nv12 (`FAST_BILINEAR`, ~60 % of a core, the main cost).
- **h264_mf (Windows Media Foundation, the graphics card's encoder).** Opened before ddagrab it crashes
  the process (0xC0000005). `scenario=display_remoting` is refused. A bare `CodecContext.create` trial
  returns "Invalid argument" even when the real stream would open; the trial now encodes one black frame
  through a throwaway in-memory Matroska file. Opened after the sound devices it refused too (they set the
  thread's COM apartment), so the picture opens first. The header must be written after the encoder's
  first packet (H.264 parameters come only then): left to the first sound packet on the mixer thread it
  failed with "Invalid data" and silenced the sound. Recording 89 shows that failure (sound lost, 0 s).
- **Measured (recording 91, 20 s, 1920x1080, h264_mf, Opus 96 kbit/s):** 57 % of one core, 8.5 MB
  (~3.4 Mbit/s), 590 frames; libx264 veryfast before it (recordings 86, 87) cost more CPU.
- **A streamed Matroska has no length or index:** `media_duration` is None and a player cannot seek, so
  `finish` now rewrites it whole (`repair_all`) and `repair_media` writes Matroska when the source is
  Matroska (the WebM muxer refuses H.264).


## 2026-12-02: the browser recorder as it stood when it was removed
The browser page's own recorder was removed when the meeting recorder moved into the tray panel (`memory/meeting.md`). This is `memory/recording.md` as it was that day, kept for the reasoning behind its checks, meters and reload recovery.

The browser recorder in the left panel: modes and sources, the source list and its checks, the live
recording streamed into the app, its meters, the reload guard and continue-after-reload. Split out of
`memory.md` on 2026-12-01 when that file passed its budget. Same rules as `memory.md`: one fact, one
line, one place; a change rewrites the line it replaces.

- A recording exists in the app from its first second: `POST /api/recordings/live` creates the row and file with status `recording`, `live=1`; every `MediaRecorder` chunk is appended in order (`PUT .../chunk?seq=N`, one at a time, 409 out of order or closed). The chunks also stay in the tab: if the chunk route fails, Stop uploads the whole blob the old way and deletes the partial row.
- Three ways a recording closes, all through `close_live()`: `POST .../finish` (the recorder stopped), no chunk for `LIVE_IDLE` 180 s (`live_watch`, checked every `LIVE_CHECK` 15 s), or startup finding `live=1` rows. A closed recording is probed, measured and filed by kind; with nothing asked it becomes `stopped` with no lines (the card offers Continue). Closed by anything but Stop → `incident='interrupted'` and `repair_media` rewrites it packet-for-packet in a thread (the browser never closed the container, so length is missing and it cannot be seeked). An empty file → the row is deleted.
- Stopping uploads nothing: the intake opens on a name and Start calls `/claim` (`startClaim`). Cancel there keeps the recording as `stopped` with no lines. With live transcription on, Stop goes straight to the card.
- While the tab is recording, a reload from the keyboard (F5, Ctrl+R, Ctrl+Shift+R, Ctrl+F5) is caught and gets the app's own modal (`askModal`: **Reload while recording?**, what stops, what is saved, that **Continue Recording** carries on as the next part; **Keep Recording** / **Reload**; Escape, backdrop and close button cancel). There is no `beforeunload` guard (2026-12-01, the owner's call: no Chrome "Leave site?" box ever), so a reload from the toolbar or a closed tab goes without asking; a closed tab is not warned and not recoverable in the page. What reached the disk stays, and the server closes the row as `interrupted`.
- A reload that goes ahead anyway is recovered in one click. While recording, the tab keeps the recording's id, title, part and settings (sources, real-time box, the microphone picked (`micId`, restored while still plugged in) and the transcript's language, quality and speaker ticks (`capture.choice`)) in `sessionStorage` (`vtt-recording`, written by `rememberRecording`, removed by `finishCapture`; `pagehide` adds `endedAt`). It survives a reload, not a closed tab. On load `findCutRecording` finds it, calls `POST /api/recordings/<id>/cut` (the server salvages it now: `interrupted`, repaired, instead of after `LIVE_IDLE`), puts the cut recording's settings back in the panel, opens the app's modal **Your recording was interrupted** (what stopped, at what length, that it is saved; **Not Now** / **Continue Recording**, whose click opens the microphone), and shows a note (`.cut-note`: what stopped, at what length, that it is saved) with **Continue Recording** in Start's place and, under it, **Start New Recording** (`startNewRecording`: back to the defaults, sources, choices and the microphone Windows has selected, then Start at once); no clock shows while the cut waits for an answer. Continue starts the next part with those settings, named `<title> (part N)` (`capture.partName`, `capture.part`). A click is unavoidable: the browser opens the microphone and the share picker only for a person.
- Delete is refused (409) while the file is still being written, and the trash is not offered then.
- **Record Now** is the first intake tab and the one the page opens on (`#intake-tabs`, `layoutIntakeCard()` keeps exactly one of dropzone / record pane / intake on screen); **Upload a File** is the second.
- Capture mode **Audio only** / **Screen + audio** and the sources **Microphone** / **Computer sound** are chosen per recording: they open as `CAPTURE_DEFAULTS` (**Screen + audio**, both sources on: the owner's call 2026-12-01, Audio only is picked on purpose, never left over), go back to them when a recording ends (`finishCapture`), and none is remembered (`prefs.capture` is deleted). The last source on cannot be switched off (pressed, disabled, reason in its tooltip).
- Start names the kind it starts: **Record Screen** or **Record Audio** (the share picker looks the same for both, so the button is the last place the difference shows); in Audio only with both sources the hint under **Sound from** says the picker is asked for its sound only and the picture is not recorded.
- Mic is `getUserMedia`; computer sound only arrives via `getDisplayMedia` + "Also share system audio", so audio mode still asks for video and stops the video track. Two sources go through one `AudioContext` (MediaRecorder takes one audio track).
- With both sources on, each goes through a `StereoPannerNode` (`SOURCE_PAN = .55`, equal power, about 9 dB apart) and the upload carries `source_map=mic:left,system:right`. `SOURCE_PAN` is duplicated in `app.py` and `static/app.js` and is part of the file format: change both or neither.
- A missing source stops the recording before it starts: Computer sound asked for and no audio track → nothing recorded, a red pulsing `.alarm-note` (`No computer sound. The other side of a call would be missing.`) that is itself the button (`Press to pick again`, reopens the picker), how-to on a quiet second line, and the way out **Continue with my microphone only**.
- The standing hint (`.option-hint.miss-sound`) has three states, two red: both on → what to pick in the picker; mic alone → the other side will NOT be recorded; computer sound alone → your own voice will NOT be.
- The source list (`listSources`, `enumerateDevices`, Windows `communications` duplicate dropped, the Windows-selected microphone shown once (Chrome's `default` entry under the device's own name; its same-`groupId` twin dropped), re-listed on `devicechange`) shows each microphone and camera with its state, plus `Computer sound` and `Screen or tab` rows (`click to test` until rehearsed). Row labels are short (272 px sidebar); full name and meaning in the tooltip.
- **Test sources** (`checkSources`, a plain `.btn`; while it runs it reads `Say something…` with the spinner and is `aria-disabled`; while recording it is `.off`, grey face and line with no hover, and a press says `Stop the recording to test the sources.`) listens to each microphone up to 2.5 s (stops early on sound): cannot open → `NOT ALLOWED` / `IN USE` / `CANNOT OPEN` (red, blinking); opens but silent → `quiet` (green, like `hears you`). A row waiting for a test says `click to test`; the microphone being listened to says `say something…`, the Computer sound row `play a sound…` while its rehearsal listens. Rows are white with a line round them (on grey they read as switched off). Cameras are listed `not used` (`.flat`), never opened, and not clickable. While recording, every row the recording does not use is `.flat` and says `not used`, so no row offers a test it cannot run. What a test found is printed under its button (`capture.sourceNote`), and nothing is there before a test has run; the panel-wide `capture.note` sits under the Start button.
- Clicking a microphone row records from that one (`capture.micId` → `deviceId: {exact}`) and checks it at once (`checkOneMic`). Until a row is clicked, it records from Chrome's `default` entry, the microphone Windows has selected; never the first in the list, which is the one Chrome last used for this site.
- The `Computer sound` row is a rehearsal (`testSystemSound`): opens the picker, meters 4 s, records nothing; no audio track → `NO SOUND`, silent → `quiet`, sound → `hears you`. `Screen or tab` runs the same rehearsal and reports `whole screen` / `a window` / `a tab` from `displaySurface`.
- The computer-sound row is named after where Windows plays its sound (`capture.speaker`: Chrome's `default` audiooutput label without its "Varsayılan - " prefix, e.g. **Headset Earphone (Jabra EVOLVE 20 MS)**), as a microphone row is named after its microphone; its tooltip starts "Computer sound:". It records everything Windows plays (the share picker's system audio), not one device.
- While recording, the **Screen or tab** row says what the picker shared (`capture.shared`: screen, window or tab, from `displaySurface` at Start): `filming <it>` in a screen recording, `<it>, sound only` in Audio only (shared for its sound; the picture is dropped, the tooltip says nothing on the screen is recorded), `not used` when nothing was shared.
- While a recording runs, its proof of saving (`.rec-saved`, `Kept in the app as it goes · <size>`) and the per-source level rows (`liveMeters()`) sit on **that recording's card**, in the row of **Show Full Transcript**, pushed to its right end on one line: the saved size, then each source's name and a short 5.5 rem strip; a silent source's warning takes its strip's place (`c.liveSlot` in `.rec-toolbar`, placed by `placeLiveMeters` from `renderRecord` and `updateCard`); the sidebar shows them only when the app could not be reached and there is no card. Its status chip then reads **Real-time transcribing** (`processing` while `live` and `live_transcribe`), otherwise **Transcribing**.
- An empty speaker bar is `display: none` (`.speakers:empty`): an empty flex item still takes the row gap and pushed **Show Full Transcript** 12 px off the search box's left edge.
- A level row wraps its `nothing heard yet` warning onto a line of its own (`flex-wrap`): beside the name and the bars the row was about 287 px in a sidebar about 240 px wide, and pushed the sidebar sideways into a horizontal scrollbar.
- Live levels: `paintLevels` on a `requestAnimationFrame` loop, one `AnalyserNode` per source on the mixing context, 16 frequency bars (rise instantly, fall 22 % a frame, 8 % floor). `heard` comes from the time-domain peak; 12 s of nothing → blink. While recording, each row carrying a source is marked `recording` (`data-meter="mic"`/`"system"`), its `.source-level` follows the track, the icon turns green above 0.02, and 12 s silent turns it red with `NO SOUND`; `Screen or tab` says `filming`. A source silent for the whole recording is named in a toast on stop; a system track ending mid-recording says so at once.
- Recorded files are named `Recording <date> <hh-mm>.<ext>`; Chrome here records `audio/mp4` (`.m4a`), falling back to webm/opus. The pane's own timer is the duration (`MediaRecorder` output carries none).
- Start sits in one frame (`.record-kit`) with the single choice made together with it: **Start real-time transcribing** (`liveBox()`, `prefs.liveTranscribe`, **ticked by default**; unticking it is remembered), hidden while recording. Ticked, `liveRows()` shows Language, Quality and the speaker question (`sidesPick` before Start asks with no paragraph in front of it and no note under it) above the frame, which default instead of blocking Start; while recording it shows one `Transcribing` line instead. The `While Recording` caption and its explanations were removed (2026-12-01). The line under Start counts what has been kept (`.rec-saved`, once a second).
- While recording, the panel's **Stop** button turns a spinner after its label (stop square first: what pressing does; spinner: that it is running), beside the red dot and the clock.
- The card's states: `Recording` chip and "written into the app as it goes"; while recorded and transcribed at once, how far behind the transcript is instead of an ETA; `incidentNote()` for `interrupted` and `behind`. **Stop and Keep** reads **Stop Transcribing** while the recording runs. The status chip carries `chipHint(rec)` in the shared tooltip (`ownTooltip`, `tabIndex 0` so a tap or the keyboard opens it too), saying what that stage is doing; for a recording transcribed as it was made the line under the bar says `transcript written to <time>`, and once the sound has all been read it says the last stretch is still being written, because a pass is written only when it ends and the percentage can stand still for minutes. Nothing is lost while it does. That line is marked live while it stands still (`.progress-text.working`, `stillWriting(rec)`): `--err` red, a dot before it and a 1 s `work-pulse` to opacity .5, steady under `prefers-reduced-motion`. Same idiom as the recorder's `.rec-dot`.

## 2026-12-03: hiding the panel from recordings (dropped)
- Tried: `SetWindowDisplayAffinity(panel, WDA_EXCLUDEFROMCAPTURE 0x11)` on the window's thread; `GetWindowDisplayAffinity` read back 0x11 (Windows 10 19045).
- Result: the panel was not removed from the picture but drawn **black**, both in a GDI screenshot and in a frame taken through `ddagrab` (Desktop Duplication), the meeting recorder's own capture. A black box over the film hides as much as the panel does and draws more attention, so it was taken out the same day.

## 2026-12-04 — Update from the repository, end to end on a scratch install
* Release `app-v0.1.1` (1.2 MB) published by `tools/dist/release.py`. A scratch install of it (`install.ps1 -NoModels -NoStart -NoRegister`) took 45 s. Its `VERSION` set back to 0.1.0, `updater.check()` found 0.1.1, `install()` downloaded it (the file host followed without the key), the SHA-256 matched, its installer ran over the scratch install; `VERSION` read 0.1.1, `finished()` gave `('0.1.1', True)`, `check()` then None. The key reads `tutorialize-fa` and is refused on `mindcopy`. Not seen: the tray's notification and menu item (a script cannot open the tray menu).

## 2026-12-04: a read-only key in a secret gist (dropped)
- Tried: the one-line installer as a secret gist holding the fine-grained read-only key, so only people with the link could install from the then-private repo.
- Result: GitHub revoked the key within seconds of the gist being created (mail "GitHub Personal Access Token found in gist"); the next API call answered 401. Secret gists are scanned like public ones. The gist was deleted, the key dropped from `.env`, and the owner made the repo public so nothing needs a key.
- Verified 2026-12-04: a 0.1.2 scratch install from the package (79 s with pywebview) opened its own server and the panel loaded `/panel` from it; before the `..\app` line in `._pth` its tray died on `import updater`.

## 2026-12-05: the panel blinked at every press (fixed by a see-through window)
- Cause: `Panel.fit` resized the window to the page with `SetWindowPos` on every height change (and every frame of an animation, through the ResizeObserver); the window stands on the taskbar, so its top edge moved and WebView2 drew one frame of the old picture shifted.
- Tried: pywebview `transparent=True` on a frameless test window: the empty part showed grey and `WindowFromPoint` above the box returned the test window (clicks caught).
- Tried: WinForms `TransparencyKey` = `BackColor` = (1, 2, 3) and WebView2 `DefaultBackgroundColor` transparent, set through `form.Invoke`: the empty part showed the desktop, but in the real panel clicks there were still caught by WebView2's child window.
- Kept: the colour key plus `WS_EX_TRANSPARENT` switched every 40 ms by the pointer's position against the highest drawn point the page reports (`Api.solid`). Measured: Change, Audio only, Screen + audio, Done each recorded 9 to 11 frames over 0.5 s with one window rectangle (1548, 12, 1908, 1028) throughout; a click 100 px from the window's top landed on the window under it, one inside the panel on the panel.
- Trap: `BrowserView.instances` has no form for the window for a moment after `FindWindowW` finds it; wait for it.
## 2026-12-05: a 2 h 6 min meeting read 1 h 26 min while its transcript was written
- Recording 102 (2026-12-04 22:10, screen + audio, live transcript, large-v3-turbo): the file and the transcript are whole (7597 s; 3005 lines from 1.4 s to 7579.9 s, no gap over 2 min). Finished at 01:41, 1 h 24 min after the recording stopped (00:17).
- From the page's polls in `data/server.log`: the transcript was 0.9 min behind at 22:12, 10.8 at 22:28, 22.7 at 22:51, 45.9 at 23:37; each pass read the whole backlog, so each took longer than the last (about 0.4x realtime beside the screen recording). `duration` was written only at the end of a pass, as the length that pass started on: 86.5 min from 23:37 until the last pass ended at 01:40.
- Fixed: `live_length()` from the decoder every 5 s, and passes of at most `LIVE_WINDOW` 300 s. Checked on a copy of the app (its own database) with 7 min of that meeting and the small model: 300 s windows gave 118 lines from 0.0 to 420.1 s, no overlap, no gap over 20 s, the line across the 300 s cut whole; the old code gave 120 lines, no gap. With 120 s windows one 30 s stretch (201 to 230 s) came out empty, so the window stays at 300 s. The length update on yesterday's numbers: 5160 s at 0.99 became 7597 s at 0.67.
- Then (owner): the length is known to the second, so why estimate it, and why still 1 h 26 min after Stop? The recorder sent 7597 s at Stop (`meeting.log`: "stopped: 7597 s"), and the card's length took it; what read 1 h 26 min after Stop was "99% · transcript written to 1:26:30" (`written` is the transcript's end, stuck while one pass ran 2 h), and the last pass at 01:40 wrote its stale length over the recorder's. Now a pass never writes the length, and the line reads "transcript written to 1:26:30 of 2:06:37".
## 2026-12-06: the panel would not come forward and clicks on it went to the window behind
- Seen: the panel drawn, but the Field Agents window (a tall column at the right edge) above it in the z-order; a pointer swept over the panel found another window at every point, and `pass_clicks` had `WS_EX_TRANSPARENT` off there, so the see-through was not the cause. Brought forward once at show (TopMost on, then off), any window that raised itself afterwards covered it.
- Kept: TopMost from show until the first press outside the drawn part (`Panel.set_top`). Measured with a real click on the tray icon: on top; Field Agents raised with `SetWindowPos(HWND_TOP)` stayed under it; a press elsewhere left it an ordinary window.
- Dropped: reading `GetAsyncKeyState` with `& 0x8001`. The low bit (pressed since the last call) is shared with every caller, and the click that opened the panel dropped TopMost at once; only `0x8000` (down now) is read.
## 2026-12-06: release 0.1.5 published, the owner's tray said nothing
- `release.py` woke the tray (`CheckUpdates`) right after creating the release; that one look found nothing and the next was 6 h away. Run by hand minutes later, `updater.check()` found 0.1.5: GitHub's list of releases had not caught up yet. Now looks every 20 s for 5 min after the word. Checked by hiding the release (`update-preview-seen.txt` 0.1.5), waking the tray, then showing it 6 s later: "update 0.1.5 available" 14 s after, without another wake.
## 2026-12-07: Open Website showed "Error response 404"
- Port 8765 was held by other sessions' test servers (`python -m http.server 8765`): one at 00:25 force-stopped the app to take the port and was left running, another was started at 17:45. `Open Website` opened the browser without asking whether the app was there.
- Kept: `address.py` (next free port), one server to a data folder, and Open Website starting the app first. Measured: with a dummy server on 8765 the app took 8766 and the panel followed; a second `app.py` exited; with the app stopped, a real click showed "Opening…", started it and opened the page in 2.5 s.
- Dropped: stopping whatever holds the port (it may be someone's own program); `win.load_url` to move the panel (pywebview's "loaded" mark did not come back, every later call hung 20 s: `location.replace` instead).
- Seen once, not reproduced: a real click on Open Website 14 s after a tray start, with the app just stopped, did nothing.
## 2026-12-07: "Saved … to meetings" but the file was not in the folder
- The files were on disk ((2) to (6)); the Explorer window on `\\wsl.localhost\…\meetings` still listed the two older ones, though **Open folder** brought it forward. `Refresh()` showed all seven. `SHChangeNotify(UPDATEDIR)` changed nothing.
- Kept: after a save, `refresh_explorer` refreshes the windows on that folder. Checked on a throwaway WSL folder: 0 files listed before, 1 after.
## 2026-12-08: the meeting recorder stayed on "Starting…"
- The tray runs `meeting.py` with `python -I`, which leaves the script's folder off the import path, so `import address` (added 2026-12-07) ended the process at once. The 12-07 checks imported `meeting` from the project folder and never pressed Record. Fixed with `sys.path.insert` before the import; recording 104 started. A change to a file the tray spawns is checked by starting it the way the tray does.
## 2026-12-09: a tutorial ended in error at the coverage check, every time
- `lesson_gaps` read the recording's id from the lesson folder's name (`int(out.name)`); since the folder is named by the title (recordings 101 and 104) that raised "invalid literal for int()" after the writer had finished, so the cards were written and the tutorial never built. Now `rec["id"]`. Retried 104: done in under a minute, the written cards were kept.
## 2026-12-09: the owner's icon
- The PNG came with half-transparent red specks round the shape; kept the 4 solid pieces (tile, 3 rays) and rebuilt the edge. Tray: the icon with a state dot (the old drawn tile is gone). Shortcut: `static/icon.ico` (16 to 256 px), the .lnk's icon cache refreshed with `ie4uinit -show`. The logo sits in `static/`, not `static/brand/`, because the package skips `brand`.
## 2026-12-09: the new logo
- Wordmark made transparent by flood-filling the white ground from the border (the camera's white body is enclosed, so it stays). Dark mode puts it on a white pill (navy letters). Tray menu: a native menu draws text only, so the first item is owner-drawn (`MFT_OWNERDRAW`, WM_MEASUREITEM and WM_DRAWITEM answered by the Icon's message handlers); pystray does not register the menu's owner window, so `_create_window` is overridden to. Checked with a real right click on the tray icon: bar centred above "Open the recorder panel".
- Corrected the same day: the owner meant the logo bar on top of the recorder panel, not in the tray's right-click menu; the owner-drawn menu bar was removed (`tray.pyw` back to before it).
- The panel opened with its first control ringed (the close button, once it moved to the top): the window gives focus to the first control. `panel.js` blurs a button that gets focus when no Tab and no press caused it (`focusin`, 600 ms after a press). Seen gone in the opened panel.

## 2026-12-10: the panel stopped taking clicks
- After hours of running the panel was drawn, topmost and not click-through, yet `WindowFromPoint` gave the window under it (Chrome) and real clicks went there. `RedrawWindow`, setting the colour key again and a 1 px resize did not cure it; a tray restart did. Killing WebView2's GPU process did not reproduce it. Cause unknown.
- Workaround, dropped the same day: the tray noticed clicks falling through and restarted itself (`9d78739`).
- Fix kept (`e35d88a`): no colour key and no click-through switching; the same tall window cut to what the page draws with `SetWindowRgn`. Real clicks on the tabs and buttons landed, the point 100 px above the panel belonged to Chrome, and the panel reopened in 0.3 s. A list opened above the panel and a run of hours are not yet seen.
- Found while testing: on a slow start the page took "no pywebview after 1.5 s" for a browser tab and wiped the panel; it now looks for `window.chrome.webview`.
- A test that clicks fixed screen points started a real workday recording (stopped and deleted); a click script checks what is under the point and what the button now reads before it presses.
