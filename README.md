<h1 align=center><img src=https://raw.githubusercontent.com/firatada/tutorialize-fa/app/static/logo-readme.png width=420 alt=tutorialize-fa></h1>

Turns a meeting or a work session into an illustrated, step-by-step tutorial page, in English and Turkish. It runs on your own computer.

## Install

Paste this into Claude Code and press Enter:

```
Install tutorialize-fa on this computer. Run this PowerShell command, wait for it to finish, then tell me how to open the app:

powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; irm https://raw.githubusercontent.com/firatada/tutorialize-fa/app/tools/dist/get.ps1 | iex"
```

That is all you need. Windows 10 or 11. It downloads about 2 GB of speech models, so it takes several minutes. A **tutorialize-fa** shortcut appears on the desktop and in the Start menu, and the orange camera icon appears next to the clock (it may sit under the ^ arrow).

## What it does

- **Record a meeting** from the icon next to the clock: your microphone, the sound your computer plays, and optionally the screen. Or drop in an audio or video file.
- **Transcribes it on your computer** and tells the speakers apart. Every transcript is kept in a history and exports as a `.md` file.
- **Turns a recording into a tutorial page** you read from left to right: one card per step with a screenshot, in English and Turkish. Nothing said is dropped, and personal data in the screenshots is blurred.
- **Stays private.** Recordings and transcripts never leave your computer. Only the step that writes the tutorial uses an AI: Codex on your ChatGPT plan, or Claude or OpenRouter with your own key.

## Update and remove

When a newer version is ready, a blue dot appears on the icon; open the panel and choose the update notice. To remove the app, run `uninstall.ps1` from `%LOCALAPPDATA%\VoiceToText`. Your recordings stay in `app\data` until you delete that folder.

---

## The skill behind it

A [Claude Code](https://code.claude.com) skill that turns a recording (a YouTube or local video, a meeting recording, a screen recording, an audio file) into a tutorial page you read from left to right, in English and Turkish, with a screenshot for each step.

- Nothing said in the recording is dropped: every transcript line lands in a step, a side card or the full transcript at the bottom, and the build fails if one does not.
- This is an independent project and is not affiliated with or endorsed by Anthropic.

### What you get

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

**Screenshots without personal data, by default**
- Every screenshot on the page is blurred where it shows personal data, everyone's, yours included, before the page is built.
- Found automatically: Turkish ID numbers, IBANs and card numbers (each with its checksum, so random numbers are left alone), phone numbers, e-mail addresses, street addresses, dates of birth, the value next to a caption such as *Name*, *Telefon* or *Address*, the names of the people in the recording, and faces.
- Then Claude looks at every screenshot for anything that slipped through (names in video tiles, file names, signatures) and blurs that too.
- A review sheet shows each blurred spot before and after, with what it was and how it was found. Say *keep this one* or *also blur that* and it is redone in seconds. The unblurred originals stay in the working folder, never next to the page.
- The page will not build from a screenshot that skipped this step. You can turn it off for a run, but only by asking.

**Two languages**
- An EN / TR switch at the top changes every card, title and label. The choice is remembered.

**Full transcript and coverage**
- The full transcript sits collapsed at the bottom, in the recording's own language, with a line that says how many transcript lines a step covers.
- Times link to that moment in the video when the source is on YouTube. Recordings longer than an hour use `hh:mm:ss`.

### Requirements

Installing the plugin is the only manual step. The first time the skill runs, it checks what it needs and installs what is missing, at user level:

- Python 3 (reported with its install command if missing; the skill does not install it)
- [Pillow](https://python-pillow.org), for the screenshot contact sheets, cropping and blurring (installed with `pip --user`)
- Optional: [OpenCV](https://opencv.org) and its small YuNet face model, so faces are found automatically (installed with `pip --user` and a 230 KB download; without them, faces are left to Claude's look at each screenshot)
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

### Install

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

### Usage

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

### Files

| File | Role |
|---|---|
| `skills/tutorialize-fa/SKILL.md` | The procedure Claude follows |
| `skills/tutorialize-fa/scripts/lesson-build.py` | Builds the page from `lesson.json` and the transcript; exits with 1 if any transcript line is not covered |
| `skills/tutorialize-fa/scripts/lesson-template.html` | The page's look and behaviour |
| `skills/tutorialize-fa/scripts/setup.ps1`, `setup.sh` | Check and install the dependencies (Windows; macOS and Linux) |
| `skills/tutorialize-fa/scripts/prepare.py` | Runs transcription and the frames, OCR and screens chain at the same time, and logs how long each took |
| `skills/tutorialize-fa/scripts/screens.py` | Groups one frame per second into distinct screens by their OCR text and drops repeated or noisy OCR lines; `--kind meeting` suits calls |
| `skills/tutorialize-fa/scripts/pii.py` | Finds and blurs personal data in the lesson's screenshots, writes the review sheet, and records the result for the build |
| `skills/tutorialize-fa/scripts/pii-labels.json` | The captions (English and Turkish) whose values are blurred; add your own |
| `skills/tutorialize-fa/scripts/keyframes.py` | Contact sheet of candidate frames for a step or time range, crop, and blur |
| `skills/tutorialize-fa/scripts/ocr-dir.ps1` | Windows OCR over a folder of frames, in the recording's language |
| `skills/tutorialize-fa/examples/` | A small invented lesson with its transcript and image, showing every field |
| `tests/pii-synthetic.py` | Re-runnable test of the personal data step on invented images (Windows) |
| `.claude-plugin/` | The plugin and marketplace manifests |

To try the build on the example:

```
python skills/tutorialize-fa/scripts/lesson-build.py skills/tutorialize-fa/examples/lesson.json skills/tutorialize-fa/examples/transcript.txt example.html
```

It prints `coverage: 6/6` and exits with 0.

To test the personal data step on invented data (Windows):

```
python tests/pii-synthetic.py
```

It draws fake ID, IBAN, card, phone, e-mail, address and name values plus look-alike numbers that must stay readable, and prints every hit and miss.

### Known gaps

- OCR runs on Windows only.
- Finding personal data reads on-screen text with Windows OCR, which misses or misreads small text; Claude's look at each screenshot covers that, but it can still miss something, so look at the review sheet before you share a page. Signatures are found only by looking.
- Off Windows there is no OCR, so only face detection and Claude's look protect the screenshots.
- The page languages are English and Turkish; other pairs need edits to the template and the skill.

### License

[MIT](./LICENSE)
