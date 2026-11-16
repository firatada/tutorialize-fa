# tutorialize-fa: project memory

Operational facts that change when the code changes. The procedure itself lives in
[`skills/tutorialize-fa/SKILL.md`](./skills/tutorialize-fa/SKILL.md); the user view in [`README.md`](./README.md).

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
| `scripts/ocr-dir.ps1` | Windows OCR over a frame folder, `-Lang <tag>` |
| `scripts/screens.py` | Groups 1 fps frames into screens and filters OCR noise; `--kind` picks the ratio |
| `scripts/keyframes.py` | Pillow: `sheet` (contact sheet), `crop` (prints `img_crop`), `blur` (pixelate + blur boxes) |
| `scripts/lesson-build.py`, `lesson-template.html` | Builds the page; exit 1 on an unmapped transcript line |
| `examples/` | Invented two-step lesson with a + card between the steps, a two-range step, an empty-`covers` summary and one synthetic image; the build prints `coverage: 6/6` |

## Setup behaviour
- One line per item: `ok`, `installed`, `missing` (check mode only), `needs you: <why>`. Exit 1 if any item is not `ok`/`installed`.
- Python 3: reported only, never installed.
- Pillow: checked with `import PIL`; installed with `<python> -m pip install --user Pillow`. `setup.sh` falls back to `brew install pillow` on macOS; on Linux it prints `sudo apt install python3-pil` (PEP 668 distributions refuse `pip --user`). The install path has not been run (Pillow was already present).
- ffmpeg and yt-dlp (the `watch` plugin needs both): Windows `winget install --id Gyan.FFmpeg` / `yt-dlp.yt-dlp`, `-e --scope user` (both are portable packages, no admin); macOS `brew install`; Linux prints the command.
- `watch` plugin: found through `claude plugin list --json` (any `watch@*` id). If absent: `claude plugin marketplace add bradautomates/claude-video`, then `claude plugin install watch@claude-video --scope user`; it is active after `/reload-plugins` or a new session. Then its own `setup.py --check` runs (silent, exit 0 when ffmpeg, ffprobe and yt-dlp are found); in install mode a failing check runs its `setup.py` with no arguments, which only scaffolds its config and prints hints on Windows and Linux.
- OCR language (`setup.ps1 -OcrLang <tag>`): checked with `OcrEngine::IsLanguageSupported` (no admin). Installing runs a temp script elevated through `Start-Process -Verb RunAs` (one UAC prompt) that finds `Language.OCR~~~<xx-YY>~*` with `Get-WindowsCapability`, adds `Language.Basic` for the same language first if it is not installed (Microsoft lists it as the OCR pack's dependency), then the OCR capability; a fresh PowerShell process re-checks. Short tags map to region tags (`tr` -> `tr-TR`, `en` -> `en-US`, ...); an unmapped short tag matches `<tag>-*`.
- `Get-WindowsCapability -Online` needs elevation even to read, so capability names cannot be confirmed in check mode; the name format is from Microsoft's Language FOD documentation.
- Without `-OcrLang`, the `ocr` line lists the installed recognisers.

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

## Decisions
- `img_crop` documents and does not crop: build-time cropping would need Pillow in the build and would keep the full frame (with any personal data) in `img/`.
- `source_kind: meeting` says "meeting"/"toplantı", not "recording"/"kayıt": the more precise word for that source. `screen` and `audio` use "recording"/"kayıt".
- `screens.py` with neither `--kind` nor a ratio now uses 0.7 (was 0.8 in code, while the skill already documented 0.7).
- Parallelism is two lanes, not three: OCR reads the frames, so frames -> OCR -> screens is one chain; transcription is the independent job. `prepare.py` takes the transcription command after `--transcribe` because the WhisperX binary lives in the `watch` plugin's settings, not in this repo.

## Measured
- OCR language: the `tr` engine reads Turkish screens correctly and English with small l/I slips; `en-US` garbles Turkish letters. So the skill passes the recording's language.
- `tr` and `en` resolve to an engine when `en-US` and `tr` recognisers are installed; `en-GB` also resolves through `en-US`.
- 21-minute Turkish screen recording, 1254 frames, ratio 0.7, 114 screens: `screens.py` output went from 41,633 to 27,217 characters (35 % less; about 32k to 21k tokens at the 0.78 tokens per character measured on noisy Turkish OCR). Screens cut at the 600-character cap went from 24 to 10. 511 lines dropped: 391 already shown, 99 near duplicates, 21 short fragments. `--raw` reproduces the old output byte for byte.
- `ocr-dir.ps1` over 1254 frames: 100 to 320 s depending on machine load.

## Test log
- 2026-11-16, first real meeting (98 min, 2,520 transcript lines, 5,921 frames, run on 0.2.0): frames 101 s, OCR 845 s, screens 82 s, key frame choice and crop 327 s, writing lesson.json 493 s; WhisperX large-v3-turbo on CPU int8 6,590 s. Run in sequence, the jobs that 0.3.0 runs in parallel summed to about 7,630 s; in parallel the wall time is about 6,600 s (the transcription). Screens: ratio 0.7 gave 1,636, 0.35 gave 205 (re-run with `--kind meeting`: 205). Found the 0.3.0 fixes: `@hh:mm:ss` linking to the wrong second, the narrow plain-text time column, an apostrophe in the title breaking the page script, + cards shifting step numbers, "video" wording on a meeting, and personal data left visible in key frames.
- 2026-11-16, 0.3.0 rebuilt that lesson into a scratch copy with `source_kind: meeting`, a title holding `'`, `"`, `</script>` and Turkish letters, and a + card moved between steps 2 and 3: coverage 2520/2520; no script error; titles shown literally in both languages; numbering 1 2 + 3 ... 22; time column 64 px in the muted colour; with a test `video_id`, 3,146 time links all pointing at the right second. Checked at 1366 px and 390 px, EN and TR. The copy was deleted.
- `prepare.py` on a 4 s synthetic video in a folder named with Turkish letters: both lanes ran, wall time equal to the longer lane; a failing transcription command makes it exit 1.

## Open questions
- Personal data in key frames is found by the agent looking; nothing detects it automatically.
- The fallback that throws when Windows has no OCR language at all is untested (no machine without one).
- The elevated OCR install path has not been run end to end (it needs a UAC approval).
- The screen grouping still uses an ASCII-only normaliser, which ignores Turkish letters; switching it would change the screen count, so it was left alone.
