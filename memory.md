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
| `scripts/ocr-dir.ps1` | Windows OCR over a frame folder, `-Lang <tag>` |
| `scripts/screens.py` | Groups 1 fps frames into screens and filters OCR noise |
| `scripts/lesson-build.py`, `lesson-template.html` | Builds the page; exit 1 on an unmapped transcript line |
| `examples/` | Invented two-step lesson; the build prints `coverage: 6/6` |

## Setup behaviour
- One line per item: `ok`, `installed`, `missing` (check mode only), `needs you: <why>`. Exit 1 if any item is not `ok`/`installed`.
- Python 3: reported only, never installed.
- ffmpeg and yt-dlp (the `watch` plugin needs both): Windows `winget install --id Gyan.FFmpeg` / `yt-dlp.yt-dlp`, `-e --scope user` (both are portable packages, no admin); macOS `brew install`; Linux prints the command.
- `watch` plugin: found through `claude plugin list --json` (any `watch@*` id). If absent: `claude plugin marketplace add bradautomates/claude-video`, then `claude plugin install watch@claude-video --scope user`; it is active after `/reload-plugins` or a new session. Then its own `setup.py --check` runs (silent, exit 0 when ffmpeg, ffprobe and yt-dlp are found); in install mode a failing check runs its `setup.py` with no arguments, which only scaffolds its config and prints hints on Windows and Linux.
- OCR language (`setup.ps1 -OcrLang <tag>`): checked with `OcrEngine::IsLanguageSupported` (no admin). Installing runs a temp script elevated through `Start-Process -Verb RunAs` (one UAC prompt) that finds `Language.OCR~~~<xx-YY>~*` with `Get-WindowsCapability`, adds `Language.Basic` for the same language first if it is not installed (Microsoft lists it as the OCR pack's dependency), then the OCR capability; a fresh PowerShell process re-checks. Short tags map to region tags (`tr` -> `tr-TR`, `en` -> `en-US`, ...); an unmapped short tag matches `<tag>-*`.
- `Get-WindowsCapability -Online` needs elevation even to read, so capability names cannot be confirmed in check mode; the name format is from Microsoft's Language FOD documentation.
- Without `-OcrLang`, the `ocr` line lists the installed recognisers.

## Plugin platform facts that shaped setup
- `plugin.json` supports `dependencies`, but a dependency in another marketplace installs only when that marketplace is already added and the root marketplace allowlists it (`allowCrossMarketplaceDependenciesOn`); otherwise the dependent plugin stays disabled. Declaring `watch@claude-video` would therefore disable this skill for anyone without that marketplace, including its own setup step, so it is not declared.
- There is no install-time hook: `Setup` fires only with `--init`, `--init-only` or `--maintenance`, and `SessionStart` runs every session. The skill runs setup itself as its first step instead.

## Measured
- OCR language: the `tr` engine reads Turkish screens correctly and English with small l/I slips; `en-US` garbles Turkish letters. So the skill passes the recording's language.
- `tr` and `en` resolve to an engine when `en-US` and `tr` recognisers are installed; `en-GB` also resolves through `en-US`.
- 21-minute Turkish screen recording, 1254 frames, ratio 0.7, 114 screens: `screens.py` output went from 41,633 to 27,217 characters (35 % less; about 32k to 21k tokens at the 0.78 tokens per character measured on noisy Turkish OCR). Screens cut at the 600-character cap went from 24 to 10. 511 lines dropped: 391 already shown, 99 near duplicates, 21 short fragments. `--raw` reproduces the old output byte for byte.
- `ocr-dir.ps1` over 1254 frames: 100 to 320 s depending on machine load.

## Open questions
- The fallback that throws when Windows has no OCR language at all is untested (no machine without one).
- The elevated OCR install path has not been run end to end (it needs a UAC approval).
- The screen grouping still uses an ASCII-only normaliser, which ignores Turkish letters; switching it would change the screen count, so it was left alone.
