# Mapping: old memory.md → new files

Old file: `archive/memory_migration/memory_2026-11-21.md` (byte copy of `memory.md` as of 2026-11-21, 575 lines, 98672 characters; SHA-256 `0c6af6919377ff6a2e51572aceddc7db620fff666681075e9bca74bf366ccd8d`, identical to the original). Every line number is listed. A range appears only where every line in it went to the same places. `trials.md` blocks are the old text moved word for word, each with a `Source:` line. A line can feed several places: its verbatim text to `trials.md`, the fact still true rewritten in `memory.new.md`, a lesson listed in `lessons_for_mindmap.md` (same folder). "dropped" names what replaced it. No secret was found in the old file.

| Old lines | First words | Went to |
|---|---|---|
| L1 | Parent: [`CLAUDE.md`](./CLAUDE.md) — operational reference f | memory.new.md § (Parent line) |
| L2 | (blank) | blank line |
| L3-5 | ## Scope | memory.new.md § Scope (rewritten) |
| L6 | (blank) | blank line |
| L7 | ## What it is | memory.new.md § What it is (heading) |
| L8 | Drop an audio file in the browser, it is transcribed locally | memory.new.md § What it is |
| L9 | (blank) | blank line |
| L10 | **Layout:** a left sidebar holds the intake card (Upload a F | memory.new.md § What it is (layout) |
| L11 | (blank) | blank line |
| L12 | ## Run | memory.new.md § How to run (heading) |
| L13 | * **Desktop shortcut** `Voice to Text.lnk` (on the OneDrive  | `trials.md` → 2026-10-22 — The bare `.url` desktop file removed; shortcut re-run<br>memory.new.md § How to run |
| L14 | * The server keeps running in the background after the brows | memory.new.md § How to run |
| L15 | * **Two servers can be running at once.** Three `pythonw app | dropped: repeat of the fuller gotcha at old L549-562<br>`lessons_for_mindmap.md` lesson 9 |
| L16 | * The page is served by a route that **stamps `style.css` an | memory.new.md § How to run (mtime stamp) |
| L17 | * **Restart** (after a backend change): kill the `pythonw.ex | dropped: superseded by old L549-562 (find the server by port; a CommandLine filter misses a manual start)<br>memory.new.md § How to run (restart, as corrected by old L549-562) |
| L18 | * Python: `%LOCALAPPDATA%\Programs\Python\Python313\` (globa | memory.new.md § How to run |
| L19 | (blank) | blank line |
| L20-37 | ## Files | memory.new.md § Files |
| L38 | (blank) | blank line |
| L39 | ## Data model | memory.new.md § Data model (heading) |
| L40 | * `recordings`: id, title (editable, defaults to the file st | dropped: the column list is stated whole by `init_db()` in app.py; one pointer line kept<br>memory.new.md § Data model (schema pointer, created_at and language semantics) |
| L41-42 | * `lessons`: recording_id PK, status (`queued`→`preparing`→` | memory.new.md § Data model |
| L43-54 | * **The file is filed by its kind, so it can be found withou | `trials.md` → 2026-10-28 — Files filed by kind (video / audio folders), first sweep<br>memory.new.md § Data model (filed by kind) |
| L55 | * **File name follows the title.** Renaming a recording rena | memory.new.md § Data model (file name follows the title) |
| L56 | * Status flow: `uploading` → `queued` → `loading` (model loa | memory.new.md § Status flow and resume |
| L57-78 | * **A recording is in the app from its first second, not fro | `trials.md` → 2026-11-16 — Recording written into the app from its first second; verification<br>memory.new.md § Recording in the browser |
| L79-100 | * **Transcribing while the recording runs** (`live_transcrib | `trials.md` → 2026-11-16 — Transcribing while the recording runs: design and the stalls fixed<br>memory.new.md § Transcription (live transcription) |
| L101 | * **Stop and Keep.** The action row re-renders on `actionsKe | memory.new.md § Status flow and resume (Stop and Keep)<br>memory.new.md § Speaker labelling (labelNote) |
| L102 | * **`has_video` / `has_audio`** come from `probe_media()` (P | memory.new.md § Data model (has_video/has_audio) |
| L103 | * **A card with a picture wears YouTube's player** (`buildVi | memory.new.md § Player and transcript (video player) |
| L104-105 | * **`.rec.has-video .transcript` scrolls inside its own box* | memory.new.md § Player and transcript |
| L106 | * **One speaker is still a speaker.** `speaker_count` 1 runs | memory.new.md § Speaker labelling (one speaker) |
| L107-108 | * `recordings.job` is `transcribe` or `diarize`; the single  | memory.new.md § Data model |
| L109 | (blank) | blank line |
| L110 | ## Visual language | memory.new.md § Layout and visual language (heading) |
| L111 | **Afiniti Spark** (2026-09-22), from `C:\Users\firat\mindmap\de | memory.new.md § Layout and visual language (theme, fonts) |
| L112 | (blank) | blank line |
| L113-114 | * **Clay surfaces:** solid white cards, 2px soft borders, 20 | dropped: superseded: claymorphism surfaces, indigo colour, Baloo 2 type and the Comic Neue deviation were replaced by Afiniti Spark (old L111; style.css `--accent #1b4df5`, `--display` Plus Jakarta Sans) |
| L115 | * **Colour:** indigo `#4F46E5` (dark `#A5B4FC`) primary, war | dropped: superseded: claymorphism surfaces, indigo colour, Baloo 2 type and the Comic Neue deviation were replaced by Afiniti Spark (old L111; style.css `--accent #1b4df5`, `--display` Plus Jakarta Sans)<br>memory.new.md § Layout and visual language (speaker hue scale, the one part still true) |
| L116 | * **Type:** Baloo 2 for the wordmark and card titles, Plus J | dropped: superseded: claymorphism surfaces, indigo colour, Baloo 2 type and the Comic Neue deviation were replaced by Afiniti Spark (old L111; style.css `--accent #1b4df5`, `--display` Plus Jakarta Sans) |
| L117 | * **Deliberate deviation:** the skill pairs Baloo 2 with **C | dropped: superseded: claymorphism surfaces, indigo colour, Baloo 2 type and the Comic Neue deviation were replaced by Afiniti Spark (old L111; style.css `--accent #1b4df5`, `--display` Plus Jakarta Sans)<br>memory.new.md § Layout and visual language (dark mode kept) |
| L118 | * **Contrast measured on both themes:** body 16:1, secondary | `trials.md` → 2026-09 — Contrast measured on the claymorphism theme (superseded theme) |
| L119 | (blank) | blank line |
| L120 | ## Speaker detection (diarization) | memory.new.md § Speaker labelling (heading) |
| L121-131 | **A transcript watched live stayed nameless until the page w | `trials.md` → 2026-10-27 — Live transcript stayed nameless until reload; fix and verification<br>memory.new.md § Speaker labelling (labels on any exit from ACTIVE; labelNote text) |
| L132 | (blank) | blank line |
| L133-145 | **Swapping the embedding model does not fix Turkish (measure | `trials.md` → 2026-10-23 — Five speaker-embedding models measured on Turkish (chain since removed)<br>`lessons_for_mindmap.md` lesson 2 |
| L146-149 | 2026-10-23 (see below) and `data/models/` with it. It is kep | `trials.md` → 2026-10-23 — Five speaker-embedding models measured on Turkish (chain since removed) |
| L150 | (blank) | blank line |
| L151-170 | **Each side is labelled on its own channel, and most recordi | `trials.md` → 2026-10-23 to 2026-11-12 — Each side labelled on its own channel; panel lead text<br>memory.new.md § Speaker labelling |
| L171 | (blank) | blank line |
| L172-181 | **Panning attenuates, it does not separate: the pan has to b | `trials.md` → 2026-10-23 — Panning attenuates, it does not separate: measurement<br>memory.new.md § Speaker labelling (pan undone, SOURCE_BLEED)<br>memory.new.md § Recording in the browser (SOURCE_PAN duplicated) |
| L182 | (blank) | blank line |
| L183-191 | **The three-mode test file (2026-10-23).** Built from the tw | `trials.md` → 2026-10-23 — The three-mode synthetic test file and its results<br>`lessons_for_mindmap.md` lesson 3 |
| L192 | (blank) | blank line (between the two reference paragraphs that feed lesson 3) |
| L193-202 | The earlier per-channel work was verified with a built refer | `trials.md` → 2026-10-23 — Recording 34, the built 3-speaker reference<br>`lessons_for_mindmap.md` lesson 3 |
| L203 | (blank) | blank line |
| L204-205 | **NVIDIA Nemotron-3-Diarization replaced the clustering chai | `trials.md` → 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements<br>memory.new.md § Speaker labelling (Nemotron facts) |
| L206-207 | binary in `%LOCALAPPDATA%\Programs\NeMoSpeech`, the model pu | `trials.md` → 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements<br>memory.new.md § Speaker labelling (Nemotron facts)<br>memory.new.md § How to run (speaker binary and model paths) |
| L208-220 | it is in and `pyannote.audio` is still out (that one wants 2 | `trials.md` → 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements<br>memory.new.md § Speaker labelling (Nemotron facts) |
| L221-224 | * `--preset v3-offline` is **mandatory**. The default preset | `trials.md` → 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements<br>memory.new.md § Speaker labelling (Nemotron facts)<br>`lessons_for_mindmap.md` lesson 1 |
| L225-232 | * **It cannot be told how many people to find**, so the aske | `trials.md` → 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements<br>memory.new.md § Speaker labelling (Nemotron facts) |
| L233-235 | * The three recordings used as reference material (18, 24, 2 | `trials.md` → 2026-10-23 — Nemotron-3-Diarization replaced the clustering chain; measurements<br>memory.new.md § Speaker labelling (Nemotron facts)<br>`lessons_for_mindmap.md` lesson 3 |
| L236 | (blank) | blank line |
| L237 | faster-whisper cannot tell who is speaking, so this is a sec | memory.new.md § Speaker labelling |
| L238 | (blank) | blank line |
| L239 | **The number of speakers matters more than any other setting | `trials.md` → 2026 — Clustering chain: speaker count against threshold (chain since removed)<br>memory.new.md § Speaker labelling (fixed speaker pair) |
| L240 | (blank) | blank line |
| L241-242 | ## Transcription settings | memory.new.md § Transcription |
| L243 | (blank) | blank line |
| L244 | ## API | memory.new.md § API (heading) |
| L245 | `GET /api/health` · `GET /api/config` · `GET /api/recordings | dropped: the route list is stated whole by the decorators in app.py (it also lacked /stop, /continue, /strip); one pointer line kept<br>memory.new.md § API (pointer, error shape, newest-first list, ranges) |
| L246 | (blank) | blank line |
| L247-262 | ## Lessons (2026-11-16) | memory.new.md § Tutorials (lessons) |
| L263-269 | * **The frames are a scan; the picture is cut from the recor | `trials.md` → 2026-11-16 — Tutorial pictures cut from the recording, not the 1 fps frame; measured on recording 48<br>memory.new.md § Tutorials (lessons) (frames)<br>`lessons_for_mindmap.md` lesson 5 |
| L270-273 | without it, or without the recording, the crop falls back to | `trials.md` → 2026-11-16 — Tutorial pictures cut from the recording, not the 1 fps frame; measured on recording 48<br>`lessons_for_mindmap.md` lesson 5 |
| L274-276 | * **A lesson built before that gets `keyframes.py recut <les | `trials.md` → 2026-11-16 — Older lessons re-cut (23 and 48)<br>memory.new.md § Tutorials (lessons) (recut command) |
| L277-279 | * **ffmpeg's `select` filter does not stop the decode.** `se | memory.new.md § Gotchas (ffmpeg select)<br>`lessons_for_mindmap.md` lesson 4 |
| L280-282 | * **The transcript is this app's, never made twice.** `lesso | `trials.md` → 2026-11-16 — Reusing the app's transcript instead of WhisperX<br>memory.new.md § Tutorials (lessons) (transcript) |
| L283-285 | the coverage count**: a line the person removed must not dem | `trials.md` → 2026-11-16 — Reusing the app's transcript instead of WhisperX |
| L286-290 | * **Nothing already done is done twice** (2026-11-17). A tut | memory.new.md § Tutorials (lessons) (stages resume) |
| L291-296 | * **The OCR resumes frame by frame.** It is the long pole (1 | `trials.md` → 2026-11-17 — OCR resumes frame by frame; interruption test<br>memory.new.md § Tutorials (lessons) (OCR resume) |
| L297-298 | is what the card's line shows. Verified by interrupting a ru | `trials.md` → 2026-11-17 — OCR resumes frame by frame; interruption test |
| L299-301 | * **The writer resumes its own session, it does not start ag | `trials.md` → 2026-11-17 — Writer resumes its own session; proof on a 71-minute meeting<br>memory.new.md § Tutorials (lessons) (writer session)<br>`lessons_for_mindmap.md` lesson 6 |
| L302-304 | the cards it wrote come back with it. Proved on a real inter | `trials.md` → 2026-11-17 — Writer resumes its own session; proof on a 71-minute meeting<br>`lessons_for_mindmap.md` lesson 6 |
| L305-310 | * **The same lesson is built twice: a page for a person, `tu | `trials.md` → 2026-11-17 — tutorial.md for a model; size on recording 48<br>memory.new.md § Tutorials (lessons) (tutorial.md) |
| L311-312 | shaped `@mm:ss Name: ...` is replaced by a pointer to `trans | `trials.md` → 2026-11-17 — tutorial.md for a model; size on recording 48 |
| L313-319 | * **A picture is given to a model three ways: path, descript | memory.new.md § Tutorials (lessons) |
| L320-334 | * **The tutorial is the reader's to change, and their layer  | memory.new.md § Tutorials (lessons)<br>`lessons_for_mindmap.md` lesson 15 |
| L335-340 | * **What may be edited is a list, not a rule.** `EDIT_PATH`  | memory.new.md § Tutorials (lessons) |
| L341 | * **An edit costs a build, not a model.** Saving schedules ` | `trials.md` → 2026-11-17 — Edit costs a build; timing on recording 48<br>memory.new.md § Tutorials (lessons) (build_page 2.5 s) |
| L342-344 | time, which rewrites `index.html` **and** `tutorial.md`: 7.5 | `trials.md` → 2026-11-17 — Edit costs a build; timing on recording 48 |
| L345-347 | * **The page edits only where it can save.** The recording i | memory.new.md § Tutorials (lessons) |
| L348-350 | * **The hint hangs over the line above, so it says its piece | `trials.md` → 2026-11-17 — Lesson-page edit hint; measured on lesson 48<br>memory.new.md § Tutorials (lessons) |
| L351-353 | quiet, for as long as the field is open. Measured on card 2  | `trials.md` → 2026-11-17 — Lesson-page edit hint; measured on lesson 48 |
| L354-356 | * **The card hands the path, not the page.** `as_json` adds  | memory.new.md § Tutorials (lessons) |
| L357-363 | * **A meeting page says who has to do what.** `lesson.json`  | `trials.md` → 2026-11-17 — Meeting actions; first pass on recording 48<br>memory.new.md § Tutorials (lessons) |
| L364 | means it was looked for. Recording 48: 17 actions in one pas | `trials.md` → 2026-11-17 — Meeting actions; first pass on recording 48 |
| L365-369 | * **One turn is never the job.** `codex exec` ends its turn  | `trials.md` → 2026-11-17 — One turn is never the job; recording 48 run<br>memory.new.md § Tutorials (lessons) (LESSON_TURNS)<br>`lessons_for_mindmap.md` lesson 6 |
| L370-371 | lesson folder, twice in a row — never on the exit code. The  | `trials.md` → 2026-11-17 — One turn is never the job; recording 48 run<br>`lessons_for_mindmap.md` lesson 6 |
| L372-374 | * **Non-ASCII text dies on a PowerShell command line.** The  | `trials.md` → 2026-11-17 — Turkish letters mangled through `powershell -Command`; repair on 48<br>memory.new.md § Tutorials (lessons) (mangled gate)<br>memory.new.md § Gotchas (powershell -Command)<br>`lessons_for_mindmap.md` lesson 7 |
| L375-377 | forbids it (write the text into a `.py` file and run that),  | `trials.md` → 2026-11-17 — Turkish letters mangled through `powershell -Command`; repair on 48<br>memory.new.md § Tutorials (lessons) (mangled gate)<br>`lessons_for_mindmap.md` lesson 7 |
| L378 | Proved on 48: 12 mangled fields, repaired in one turn, cards | `trials.md` → 2026-11-17 — Turkish letters mangled through `powershell -Command`; repair on 48<br>`lessons_for_mindmap.md` lesson 7 |
| L379-397 | * **A half-written `lesson.json` is not a lesson.** `lesson_ | memory.new.md § Tutorials (lessons) |
| L398-403 | * **Driving the Codex CLI headlessly** (`write_cards`): `cod | `trials.md` → 2026-11-16 — Driving the Codex CLI headlessly: traps found<br>memory.new.md § Tutorials (lessons) (writer command)<br>memory.new.md § Gotchas (codex exec)<br>`lessons_for_mindmap.md` lesson 6 |
| L404-406 | own source code**, so `SKILL.md` is copied into the working  | `trials.md` → 2026-11-16 — Driving the Codex CLI headlessly: traps found<br>memory.new.md § Tutorials (lessons) (writer command)<br>`lessons_for_mindmap.md` lesson 6 |
| L407-425 | * **The wait is the feature's other half** (2026-11-16, afte | `trials.md` → 2026-11-16 — The Tutorialize wait, after the first press looked like nothing happened<br>memory.new.md § Tutorials (lessons) (while it runs) |
| L426-432 | * **Verified 2026-11-16** on recording 23 (a 20-second scree | `trials.md` → 2026-11-16 — First tutorial verified on recording 23 |
| L433-435 | * **What it costs, measured here.** A **64-minute** screen r | `trials.md` → 2026-11-16 — Tutorial cost measured on a 64-minute recording |
| L436-439 | recording. **OCR is the long pole**, and it is local. The pa | `trials.md` → 2026-11-16 — Tutorial cost measured on a 64-minute recording<br>memory.new.md § Tutorials (lessons) (estimate) |
| L440 | (blank) | blank line |
| L441-442 | ## UI behavior | memory.new.md § Intake and panels (remembered choices) |
| L443-448 | * **The sidebar scrolls inside itself** (`max-height: calc(1 | `trials.md` → 2026-11 — Sticky sidebar left Start Recording unreachable<br>memory.new.md § Layout and visual language (sidebar scrolls inside)<br>`lessons_for_mindmap.md` lesson 12 |
| L449 | * **The sidebar is a fixed 17rem grid track, so everything i | memory.new.md § Layout and visual language (sidebar min-width); Player and transcript (clock fallback) |
| L450 | * **Record Now** is the second way into the queue, in the sa | `trials.md` → 2026-09-26 to 2026-10-27 — Record Now: the capture panel and how it got its shape<br>memory.new.md § Recording in the browser<br>memory.new.md § Open questions (never tested by ear) |
| L451-476 | * **The pane says what becomes of the recording while it run | memory.new.md § Recording in the browser |
| L477-478 | * Polls every 2 s while any job is active, every 15 s otherw | memory.new.md § Intake and panels (polling, time left) |
| L479 | * Transcript is collapsed to ~19rem with a fade and "Show Fu | memory.new.md § Player and transcript |
| L480 | * **Every button carries a tooltip** saying what pressing it | memory.new.md § Intake and panels (tooltips) |
| L481 | * The per-line hide button is **always on the row** at `opac | memory.new.md § Editing a transcript (hide button) |
| L482 | * **Mobile.** Under 560 px (or any coarse pointer) the top-b | memory.new.md § Layout and visual language (mobile) |
| L483-484 | * **One row, one shape.** Every control on the page is 36 px | memory.new.md § Layout and visual language (one shape) |
| L485 | * **The player is ours, not the browser's.** `<audio>` is ke | `trials.md` → 2026-10 — Player bar material passes (black metal, brushed grey, Liquid Glass)<br>memory.new.md § Layout and visual language (player bar material); Gotchas (Chrome 153) |
| L486-490 | * **Line steppers.** `\|◀` and `▶\|` sit right of play/pause a | memory.new.md § Player and transcript |
| L491 | * The player row carries its own **speed** button (a menu of | memory.new.md § Player and transcript (speed menu, focusSelected)<br>dropped: part superseded: the Chrome-panel bar colours #f1f3f4/#3b3b3b gave way to the Liquid Glass bar (old L485; style.css `.player`) |
| L492 | * **One resting line, and a sticky shield of its own.** `--b | `trials.md` → 2026-10 — Sticky header shield: verification and wrong turns<br>memory.new.md § Layout and visual language<br>`lessons_for_mindmap.md` lesson 13 |
| L493 | * **The page's vertical padding is on `.layout`, not on `mai | memory.new.md § Layout and visual language |
| L494-495 | * `*, *::before, *::after { box-sizing: border-box }`. The s | `trials.md` → 2026-10 — box-sizing and scrollbar-gutter fixes, measured<br>memory.new.md § Layout and visual language |
| L496 | * **A card with a picture puts the search row and the toolba | memory.new.md § Player and transcript (video card layout) |
| L497-504 | * **Saved files can go to a folder of your own** (2026-10-28 | memory.new.md § Intake and panels (save folder) |
| L505-513 | menu with Windows' own folder window (`ask_for_folder`, in a | memory.new.md § Intake and panels (save folder)<br>`lessons_for_mindmap.md` lesson 10 |
| L514-516 | **The typed field carries no example path.** It said `D:\Tra | `trials.md` → 2026-10-28 — Save-folder field placeholder removed<br>memory.new.md § Intake and panels (save folder)<br>`lessons_for_mindmap.md` lesson 14 |
| L517-518 | browser's own habit, and a recording already there under the | memory.new.md § Intake and panels (save folder) |
| L519-521 | it names the file and the folder and carries **Open folder** | memory.new.md § Intake and panels (save folder)<br>`lessons_for_mindmap.md` lesson 11 |
| L522 | * **Export .md and Copy Text both ask when the speakers are  | memory.new.md § Editing a transcript (confirmUnnamed) |
| L523 | * **The expand control lives in the toolbar**, right after t | memory.new.md § Player and transcript (collapse) |
| L524 | * Card layout under the player: **the transcript search is i | memory.new.md § Player and transcript (search row, toolbar) |
| L525 | * Speaker chips sit in the frozen header. Clicking one renam | memory.new.md § Editing a transcript (speakers) |
| L526 | * **The intake panel asks everything before the work starts. | memory.new.md § Intake and panels |
| L527 | * **Command palette (Ctrl/Cmd + K, or the top-bar button).** | memory.new.md § Player and transcript (palette, search) |
| L528 | * The in-card search box wears the same shape as the top-bar | memory.new.md § Player and transcript (palette, search)<br>dropped: part superseded: the clay shadow and 2px edge gave way to Spark's one border family (old L491) |
| L529 | * The search box filters nothing: it highlights every match  | memory.new.md § Player and transcript (palette, search) |
| L530 | * **A hidden line is cut from the playback too** (2026-10-22 | `trials.md` → 2026-10-22 — Hidden lines cut from playback; verification on recording 28<br>memory.new.md § Player and transcript (hidden lines cut) |
| L531-532 | * **The "N hidden" button steps through them** (`stepHidden` | memory.new.md § Editing a transcript |
| L533 | * **The transcript follows playback.** On `timeupdate` the s | memory.new.md § Player and transcript (follow playback) |
| L534-536 | * **The speaker menu asks what to move before where to.** A  | memory.new.md § Editing a transcript |
| L537 | * **The two sources are recorded on opposite channels, so wh | `trials.md` → 2026-10-22 — Two sources on opposite channels; first routing and verification<br>memory.new.md § Recording in the browser (panning); Speaker labelling (channel reading)<br>dropped: part superseded: the routing by speaker count (two -> label_sides, three or more -> diarize mine=) was replaced by the split_mic/split_far tick boxes (old L151-170; app.py label_speakers) |
| L538 | * **Hiding lines, never deleting them.** `segments.hidden` t | memory.new.md § Editing a transcript (hiding)<br>dropped: part superseded: 'trash button (visible on hover)' replaced by the always-visible button (old L481) |
| L539-542 | * **One fix, applied everywhere.** When a line edit swaps ex | memory.new.md § Editing a transcript |
| L543-546 | * The Detect Speakers and Re-transcribe panels sit **between | memory.new.md § Intake and panels |
| L547 | (blank) | blank line |
| L548 | ## Gotchas | memory.new.md § Gotchas (heading) |
| L549-562 | * **Two servers can hold port 8765 at once, and the old one  | `trials.md` → 2026-10-23 and 2026-11-16 — Two servers on port 8765<br>memory.new.md § Gotchas (two servers); How to run (restart)<br>`lessons_for_mindmap.md` lesson 9 |
| L563 | * **A restart mid-transcription is safe, but the server does | `trials.md` → 2026-09-18 — Restart mid-transcription verified on a 62-minute upload<br>memory.new.md § Gotchas (restart safe) |
| L564 | * **Before restarting the server for a test, check that no o | memory.new.md § How to run (before restarting) |
| L565-568 | * **Chrome holds a per-URL cache lock on media**: with two t | memory.new.md § Gotchas |
| L569-574 | * Under `pythonw`, `sys.stdout` is `None`; `app.py` redirect | memory.new.md § Gotchas<br>`lessons_for_mindmap.md` lesson 8 |
| L575 | * The first recording (`los-hakanpekiner2`, 62 min meeting)  | `trials.md` → 2026-09 — First recording imported from Downloads<br>dropped: history only; import_existing() itself is listed in memory.new.md § Files |
