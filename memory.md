# tutorialize-fa: project memory

Operational facts that change when the code changes. The procedure itself lives in
[`skills/tutorialize-fa/SKILL.md`](./skills/tutorialize-fa/SKILL.md); the user view in [`README.md`](./README.md).

## Repo and install
- The GitHub repo is private (since 2026-11-16): the voice-to-text product it may feed is meant to be commercial.
- Install on this machine: `~/.claude/skills/tutorialize-fa` is a junction to this clone's `skills\tutorialize-fa`, so edit in the clone.
- Push only with `git -c credential.helper= -c "credential.helper=!gh auth git-credential" push`; the account in the Windows credential manager gets "Repository is disabled".
- Every push needs the maintainer's approval.

## Files
| File | What it does |
|---|---|
| `.claude-plugin/plugin.json` | Plugin manifest; `version` here is what pins users (bump it on every release) |
| `.claude-plugin/marketplace.json` | Single-plugin marketplace, `source: "./"`; carries the same `version` |
| `.claude/CLAUDE.md` | Pointer for Claude sessions working on this repo (kept out of the plugin root because `claude plugin validate` warns about a root `CLAUDE.md`) |
| `.gitattributes` | Keeps `*.sh` LF so `setup.sh` runs after a Windows checkout |
| `skills/tutorialize-fa/SKILL.md` | The procedure Claude follows |
| `scripts/setup.ps1`, `scripts/setup.sh` | Dependency check and install (below) |
| `scripts/prepare.py` | Runs the transcribe lane and the frames lane (ffmpeg -> OCR -> screens) in parallel threads; `timing.txt`, one log per lane |
| `scripts/ocr-dir.ps1` | Windows OCR over a frame folder, `-Lang <tag>`; `-Words` adds `size` and per-line word boxes `[text, x, y, w, h]` in the file's own pixels |
| `scripts/screens.py` | Groups 1 fps frames into screens and filters OCR noise; `--kind` picks the ratio |
| `scripts/keyframes.py` | Pillow: `sheet` (contact sheet), `crop` (prints `img_crop`), `blur`; `blur_boxes()` is the one blur, also used by `pii.py` |
| `scripts/pii.py` | Personal data pass over every card image of a lesson (below) |
| `scripts/pii-labels.json` | Layer 2 captions by type (EN + TR) and the birth words for layer 1 dates |
| `tests/pii-synthetic.py` | Draws fake PII and look-alike negatives with Pillow, runs `pii.py`, prints TP/FN/FP/TN; exit 0 only with no miss and no false positive. Outside the skill folder, so it does not ship in a skill copy |
| `scripts/lesson-build.py`, `lesson-template.html` | Builds the page; exit 1 on an unmapped transcript line |
| `examples/` | Invented two-step lesson with a + card between the steps, a two-range step, an empty-`covers` summary and one synthetic image; its `lesson.json` carries the `pii` stamp for that image, so the build prints `coverage: 6/6` (re-run `pii.py` on it after changing the image) |

## Setup behaviour
- One line per item: `ok`, `installed`, `missing` (check mode only), `needs you: <why>`. Exit 1 if any item is not `ok`/`installed`.
- Python 3: reported only, never installed.
- Pillow: checked with `import PIL`; installed with `<python> -m pip install --user Pillow`. `setup.sh` falls back to `brew install pillow` on macOS; on Linux it prints `sudo apt install python3-pil` (PEP 668 distributions refuse `pip --user`). The install path has not been run (Pillow was already present).
- ffmpeg and yt-dlp (the `watch` plugin needs both): Windows `winget install --id Gyan.FFmpeg` / `yt-dlp.yt-dlp`, `-e --scope user` (both are portable packages, no admin); macOS `brew install`; Linux prints the command.
- `watch` plugin: found through `claude plugin list --json` (any `watch@*` id). If absent: `claude plugin marketplace add bradautomates/claude-video`, then `claude plugin install watch@claude-video --scope user`; it is active after `/reload-plugins` or a new session. Then its own `setup.py --check` runs (silent, exit 0 when ffmpeg, ffprobe and yt-dlp are found); in install mode a failing check runs its `setup.py` with no arguments, which only scaffolds its config and prints hints on Windows and Linux.
- OCR language (`setup.ps1 -OcrLang <tag>`): checked with `OcrEngine::IsLanguageSupported` (no admin). Installing runs a temp script elevated through `Start-Process -Verb RunAs` (one UAC prompt) that finds `Language.OCR~~~<xx-YY>~*` with `Get-WindowsCapability`, adds `Language.Basic` for the same language first if it is not installed (Microsoft lists it as the OCR pack's dependency), then the OCR capability; a fresh PowerShell process re-checks. Short tags map to region tags (`tr` -> `tr-TR`, `en` -> `en-US`, ...); an unmapped short tag matches `<tag>-*`.
- `Get-WindowsCapability -Online` needs elevation even to read, so capability names cannot be confirmed in check mode; the name format is from Microsoft's Language FOD documentation.
- Without `-OcrLang`, the `ocr` line lists the installed recognisers.
- `faces` (optional; status `optional: <why>` does not fail the run): `import cv2` with `FaceDetectorYN`, installed with `pip install --user opencv-python-headless`; the YuNet model `face_detection_yunet_2023mar.onnx` (232,589 bytes, SHA-256 `8F2383E4...2552FA4`, MIT, OpenCV model zoo) downloaded from GitHub into `%LOCALAPPDATA%\tutorialize-fa\` (Windows) or `~/.cache/tutorialize-fa/`, deleted again when the hash does not match. `pii.py` looks in the same place. The download path was run once (model moved away, `setup.ps1` restored it); the pip path was not (OpenCV was present).
- This machine's OpenCV 5.0 pip build ships no Haar cascade XML files (`cv2.data` is empty), so the detector is YuNet, not `CascadeClassifier`.

## Plugin platform facts that shaped setup
- `plugin.json` supports `dependencies`, but a dependency in another marketplace installs only when that marketplace is already added and the root marketplace allowlists it (`allowCrossMarketplaceDependenciesOn`); otherwise the dependent plugin stays disabled. Declaring `watch@claude-video` would therefore disable this skill for anyone without that marketplace, including its own setup step, so it is not declared.
- There is no install-time hook: `Setup` fires only with `--init`, `--init-only` or `--maintenance`, and `SessionStart` runs every session. The skill runs setup itself as its first step instead.

## Build and page behaviour (0.3.0)
- Times: one pattern, `\d\d:\d\d(?::\d\d)?`, for transcript lines, `covers`, `t[].at` and `@time` in card text. `@time` is replaced only in the card track (body, key, details, `t`), not in `sub` or the glossary.
- Escaping: `title`, `kicker`, glossary `term`, `t` labels and `alt` are plain text (escaped); `body`, `key`, `details`, `sub`, glossary `def` are HTML. The only data the page script reads is the title, embedded as `<script type="application/json">` with `<`, `>`, `&` written as JSON `\u` escapes. Placeholders are filled in one `re.sub` pass, so a value containing `{{X}}` is never re-expanded.
- Step numbers count non-`extra` cards, in the build (badge) and in the page script (dots).
- Transcript time column: `.tl > :first-child` (link or plain `span.at`), 44 px, 64 px when any line is `hh:mm:ss` (class `hms` on `.lines`).
- `source_kind` wording: `video` keeps the 0.2 text; `meeting` says meeting/toplantı; `screen` and `audio` say recording/kayıt. An unknown value exits with an error.
- `img_crop` is documentation only; the build never crops, so an uncropped original never lands in `img/`.
- `alt` switches with the language through `data-alt-en` / `data-alt-tr`.
- Status markers for meetings: `.tag.decision`, `.tag.open`, `.tag.superseded` in the template CSS.

## Personal data pass (0.4.0)
- Run: `pii.py <lesson.json> <work>`; state in `<work>/pii/`: `originals/` (unblurred, never in the lesson folder), `ocr-cache/<sha16>-<lang>-<scale>.json`, `edits.json` (`names`, `add`, `keep` boxes), `state.json` (per image `orig`/`out` hash), `regions.json`, `report.txt`, `pii-review.jpg`.
- An image whose current hash equals the last `out` is the pass's own output, so its original is taken from `originals/`; any other file in `img/` is taken as a new original and copied there.
- OCR passes: lesson language and `en`, each at scale 2 and 3 (capped at 9000 px), four `ocr-dir.ps1 -Words` processes in parallel threads; boxes divided back by the scale. Detection runs on each pass separately and the regions are united.
- Merge: a region with at least 60 % of the smaller box inside another joins it (union box, layers listed), in layer order L1, L2, face, L3. Region numbers: automatic ones by position (top, then left), then the `--add` ones. `--keep` stores the region's box; a later region is kept when its IoU with a stored box is at least 0.5.
- Box padding: 0.35 x word height (at least 3 px). Blur: pixel blocks of half the box's shorter side (at least 8 px), then a Gaussian blur of half a block.
- Layer 2 value order: caption ending in `:` -> its own rest, then right, then below; otherwise below, then its own rest, then right only when another caption sits right above or under it (a list of caption/value rows). A value is never another caption, never one character, never ends in `:`. No colon and nothing OCR read below: the first run of dark pixels under the caption (gap over 2 x height ends it), up to the next text on the line. A caption value reaching the end of its segment is extended over dark pixels to the right (OCR dropping the last word).
- Caption match: exact after folding case, accents and `ı`, and after `rn`->`m`, `0`->`o`, `1`->`l`; or fuzzy (0.8 for 10+ letters, 0.86 below) when every word of 3 letters or fewer matches exactly and longer words are at least 0.6 similar. Captions of 3 letters or fewer must end in `:` or stand alone.
- `--names` words (3+ letters) match an OCR word exactly, at 0.8 similarity (4+ letters), or as the start of a word cut with `...`; caption words (`First`, `Last`, ...) never count as names.
- Phone numbers are accepted by digit grouping (`PHONE_GROUPS`): 10, 11 or 12 digits in the written shapes listed there, or `+`/`00` with 8 to 15 digits.
- Stamp: the `"pii": {...}` line is written as the first key of `lesson.json`, replacing an existing one-line stamp; a file with other formatting is rewritten whole with indent 2.
- Build: `lesson-build.py` exits 2 and writes nothing when an image is missing from the stamp or its hash differs; it prints a warning for `mode: off` and for `ocr: false`.

## Decisions
- `img_crop` documents and does not crop: build-time cropping would need Pillow in the build and would keep the full frame (with any personal data) in `img/`.
- `source_kind: meeting` says "meeting"/"toplantı", not "recording"/"kayıt": the more precise word for that source. `screen` and `audio` use "recording"/"kayıt".
- `screens.py` with neither `--kind` nor a ratio now uses 0.7 (was 0.8 in code, while the skill already documented 0.7).
- 0.4.0, personal data: the build **refuses** (exit 2) rather than warns, because a warning is easy to miss and the damage (a real person's data on a shared page) cannot be undone. Opting out is `pii.py --off`, which is explicit, per run, and still leaves a warning on every build.
- The proof that the pass ran is a hash per image in `lesson.json`, not a flag: a flag stays true after an image is re-cropped; a hash does not.
- Originals go to the working folder, not to a hidden folder beside the page, so copying or publishing the lesson folder can never carry them.
- OCR runs again on the final images rather than reusing the frames lane's OCR: the images are crops, and enlarged copies read small UI text far better (1x read the test form's personal number wrongly and missed most captions; 3x read most of them).
- `--names` was added beyond the brief: names without a caption (video tiles, the signed-in user, history rows) are otherwise left to layer 3 alone.
- Face detection is YuNet, optional, because it costs a 40 MB pip package and a 230 KB download; without it faces fall to layer 3.
- Layer 2 leans to blurring: a missed value is a leak, an extra blur costs a `--keep`.
- Parallelism is two lanes, not three: OCR reads the frames, so frames -> OCR -> screens is one chain; transcription is the independent job. `prepare.py` takes the transcription command after `--transcribe` because the WhisperX binary lives in the `watch` plugin's settings, not in this repo.

## Measured
- OCR language: the `tr` engine reads Turkish screens correctly and English with small l/I slips; `en-US` garbles Turkish letters. So the skill passes the recording's language.
- `tr` and `en` resolve to an engine when `en-US` and `tr` recognisers are installed; `en-GB` also resolves through `en-US`.
- 21-minute Turkish screen recording, 1254 frames, ratio 0.7, 114 screens: `screens.py` output went from 41,633 to 27,217 characters (35 % less; about 32k to 21k tokens at the 0.78 tokens per character measured on noisy Turkish OCR). Screens cut at the 600-character cap went from 24 to 10. 511 lines dropped: 391 already shown, 99 near duplicates, 21 short fragments. `--raw` reproduces the old output byte for byte.
- `ocr-dir.ps1` over 1254 frames: 100 to 320 s depending on machine load.
- `pii.py` on 22 meeting images (1280 x 638): 25 s with empty OCR cache (4 OCR passes), 10 s cached.
- OCR scale on a 1280 px form screenshot: 1x garbled most 8 px text (personal number read with a wrong digit, captions lost); 2x and 3x read most captions and values; the English recogniser reads English UI better, the Turkish one Turkish values, so both run.

## Test log
- 2026-11-16, first real meeting (98 min, 2,520 transcript lines, 5,921 frames, run on 0.2.0): frames 101 s, OCR 845 s, screens 82 s, key frame choice and crop 327 s, writing lesson.json 493 s; WhisperX large-v3-turbo on CPU int8 6,590 s (about 1 h 50 min for the 98-minute meeting; the rest of the run took about 35 min). Run in sequence, the jobs that 0.3.0 runs in parallel summed to about 7,630 s; in parallel the wall time is about 6,600 s (the transcription). Screens: ratio 0.7 gave 1,636, 0.35 gave 205 (re-run with `--kind meeting`: 205). Found the 0.3.0 fixes: `@hh:mm:ss` linking to the wrong second, the narrow plain-text time column, an apostrophe in the title breaking the page script, + cards shifting step numbers, "video" wording on a meeting, and personal data left visible in key frames.
- 2026-11-16, 0.3.0 rebuilt that lesson into a scratch copy with `source_kind: meeting`, a title holding `'`, `"`, `</script>` and Turkish letters, and a + card moved between steps 2 and 3: coverage 2520/2520; no script error; titles shown literally in both languages; numbering 1 2 + 3 ... 22; time column 64 px in the muted colour; with a test `video_id`, 3,146 time links all pointing at the right second. Checked at 1366 px and 390 px, EN and TR. The copy was deleted.
- 2026-11-16, 0.4.0 `tests/pii-synthetic.py`: 15 true positives (ID label-right and free text, TR and DE IBAN, Luhn card, TR and +44 phones, two e-mails, TR and EN addresses, label names right and below, two birth dates), 0 missed, 0 false positives, 6 true negatives (two 11-digit numbers failing the checksum, invoice number, amount `1.250.000,00`, a meeting date, a version number). Earlier rounds found: IBAN groups also taken as phones, `Ad res:` read as caption `Ad`, and Windows OCR dropping whole lines of repeated 1s (so the fixtures use `12345678950` and `4242...`).
- 2026-11-16, 0.4.0 on the 22 images of the first real meeting lesson: 147 regions from layers 1, 2 and faces (with `--names` for both participants), 35 added by layer 3 (video tile names, a meeting participant list OCR garbled, `P_<name>.jpeg` file names, a URL with the user's domain, a Windows user folder in a path, two history rows of e-mails, a postal code whose caption was scrolled off, a surname OCR skipped). False positives seen and fixed on the way: `Personal loan` read as caption `Personal No`, `Postal` as `E-posta`, a next field's caption taken as a value, `First` taken as a given name one letter away from it, a decimal amount taken as a phone, `æ` in OCR noise taken as `@`. Left as harmless: `meet.google.com` in a video window title blurred as an e-mail, an icon under `Email`. The page rebuilt with coverage 2520/2520; checked in a browser at 1366 px.
- `prepare.py` on a 4 s synthetic video in a folder named with Turkish letters: both lanes ran, wall time equal to the longer lane; a failing transcription command makes it exit 1.

## Open questions
- Open idea, decision pending: tutorialize as a "Create lesson" feature inside voice-to-text (open points: model, privacy, product vs personal use); handoff at `C:\Users\firat\apps\voice_to_text\handoff-tutorialize.md`.
- Signatures and handwriting have no detector.
- The `pii.py` path off Windows (no OCR) has not been run on macOS or Linux.
- The fallback that throws when Windows has no OCR language at all is untested (no machine without one).
- The elevated OCR install path has not been run end to end (it needs a UAC approval).
- The screen grouping still uses an ASCII-only normaliser, which ignores Turkish letters; switching it would change the screen count, so it was left alone.
