# tutorialize-fa

A [Claude Code](https://code.claude.com) skill that turns a recording (a YouTube or local video, a meeting recording, a screen recording, an audio file) into a tutorial page you read from left to right, in English and Turkish, with a screenshot for each step.

- Nothing said in the recording is dropped: every transcript line lands in a step, a side card or the full transcript at the bottom, and the build fails if one does not.
- This is an independent project and is not affiliated with or endorsed by Anthropic.

## What you get

**Steps, left to right**
- The sequence a learner follows, one card per step, each with short text and one key screenshot.
- Steps follow the order you would learn the subject in, not the order things were said.
- Arrow keys, the Back and Next buttons, or the numbered dots move between steps.

**Details, one click away**
- Under each step, everything said in that step's part of the recording, line by line, each with its time.
- Only the main card text is condensed; the detail is always one click away.

**Side cards**
- What fits no step (habits, tools around the topic, asides, a summary) goes on a card marked `+`. A side card can sit between steps without changing their numbers.
- Opinions are labelled apart from the facts: *Author's view* for a single narrator, the speaker's name in a meeting.

**Meetings**
- Decisions, open points and superseded items keep a visible marker on their card.
- The page's own wording says *meeting* or *recording* instead of *video* when the source is one.

**Screenshots without personal data**
- Before the page is built, each chosen screenshot is checked for ID numbers, addresses, phone numbers, e-mail addresses and account numbers, which are cropped out or blurred. The final report lists what was blurred.

**Two languages**
- An EN / TR switch at the top changes every card, title and label. The choice is remembered.

**Full transcript and coverage**
- The full transcript sits collapsed at the bottom, in the recording's own language, with a line that says how many transcript lines a step covers.
- Times link to that moment in the video when the source is on YouTube. Recordings longer than an hour use `hh:mm:ss`.

## Requirements

Installing the plugin is the only manual step. The first time the skill runs, it checks what it needs and installs what is missing, at user level:

- Python 3 (reported with its install command if missing; the skill does not install it)
- [Pillow](https://python-pillow.org), for the screenshot contact sheets, cropping and blurring (installed with `pip --user`)
- [ffmpeg](https://ffmpeg.org) and [yt-dlp](https://github.com/yt-dlp/yt-dlp) (winget on Windows, Homebrew on macOS; on Linux it prints the package command)
- The `watch` plugin from [github.com/bradautomates/claude-video](https://github.com/bradautomates/claude-video), for download, captions and transcription
- On Windows, the OCR language of the recording, for on-screen text. Adding a Windows OCR language needs administrator rights, so **Windows shows one UAC prompt** the first time a recording in a new language is processed. On other systems the skill works from the transcript and the frames, without OCR.

To run the check yourself (it changes nothing):

```
powershell -NoProfile -ExecutionPolicy Bypass -File skills/tutorialize-fa/scripts/setup.ps1 -Check
```

```
sh skills/tutorialize-fa/scripts/setup.sh --check
```

Each item prints `ok`, `installed`, `missing` or `needs you: <why>`.

## Install

The easiest way is to ask Claude Code:

```
Install the tutorialize-fa plugin from github.com/firatada/tutorialize-fa.
```

As a plugin, inside a Claude Code session:

```
/plugin marketplace add firatada/tutorialize-fa
```

```
/plugin install tutorialize-fa@tutorialize-fa
```

By hand instead: copy the `skills/tutorialize-fa` folder of this repository into `~/.claude/skills/`, so that `~/.claude/skills/tutorialize-fa/SKILL.md` exists.

```
git clone https://github.com/firatada/tutorialize-fa
```

Restart any Claude Code session that is already open, since skills are loaded when a session starts.

## Usage

Installed as a plugin:

```
/tutorialize-fa:tutorialize-fa <YouTube URL or path to a recording>
```

Copied by hand into `~/.claude/skills/`:

```
/tutorialize-fa <YouTube URL or path to a recording>
```

You can also ask in plain words, for example *turn this video into a tutorial*.

The page is written to `~/tutorials/<slug>/`: `index.html`, `lesson.json`, `transcript.txt` and an `img/` folder with the screenshots.

Transcription and the screenshot work (frames and on-screen text) run at the same time, so a long recording takes about as long as the slower of the two rather than both added together. On a CPU, local transcription is the slow part: a 98-minute meeting took about 110 minutes.

## Files

| File | Role |
|---|---|
| `skills/tutorialize-fa/SKILL.md` | The procedure Claude follows |
| `skills/tutorialize-fa/scripts/lesson-build.py` | Builds the page from `lesson.json` and the transcript; exits with 1 if any transcript line is not covered |
| `skills/tutorialize-fa/scripts/lesson-template.html` | The page's look and behaviour |
| `skills/tutorialize-fa/scripts/setup.ps1`, `setup.sh` | Check and install the dependencies (Windows; macOS and Linux) |
| `skills/tutorialize-fa/scripts/prepare.py` | Runs transcription and the frames, OCR and screens chain at the same time, and logs how long each took |
| `skills/tutorialize-fa/scripts/screens.py` | Groups one frame per second into distinct screens by their OCR text and drops repeated or noisy OCR lines; `--kind meeting` suits calls |
| `skills/tutorialize-fa/scripts/keyframes.py` | Contact sheet of candidate frames for a step or time range, crop, and blur for personal data |
| `skills/tutorialize-fa/scripts/ocr-dir.ps1` | Windows OCR over a folder of frames, in the recording's language |
| `skills/tutorialize-fa/examples/` | A small invented lesson with its transcript and image, showing every field |
| `.claude-plugin/` | The plugin and marketplace manifests |

To try the build on the example:

```
python skills/tutorialize-fa/scripts/lesson-build.py skills/tutorialize-fa/examples/lesson.json skills/tutorialize-fa/examples/transcript.txt example.html
```

It prints `coverage: 6/6` and exits with 0.

## Known gaps

- OCR runs on Windows only.
- Spotting personal data in screenshots is done by Claude looking at each image; it can miss something, so look at the screenshots before you share a page.
- The page languages are English and Turkish; other pairs need edits to the template and the skill.

## License

[MIT](./LICENSE)
