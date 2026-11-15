# tutorialize-fa

A [Claude Code](https://code.claude.com) skill that turns a recording (a YouTube or local video, a meeting recording, a screen recording, an audio file) into a tutorial page you read from left to right, in English and Turkish, with a screenshot for each step.

- Nothing said in the recording is dropped: every transcript line lands in a step, a side card or the full transcript at the bottom, and the build fails if one does not.
- This is an independent project and is not affiliated with or endorsed by Anthropic.

## What you get

**Steps, left to right**
- The sequence a learner follows, one card per step, each with short text and one key screenshot.
- Arrow keys, the Back and Next buttons, or the numbered dots move between steps.

**Details, one click away**
- Under each step, everything said in that step's part of the recording, line by line, each with its time.
- Only the main card text is condensed; the detail is always one click away.

**Side cards**
- What fits no step (habits, tools around the topic, asides) goes on a card marked `+`.
- Opinions are labelled *Author's view*, apart from the facts.

**Two languages**
- An EN / TR switch at the top changes every card, title and label. The choice is remembered.

**Full transcript and coverage**
- The full transcript sits collapsed at the bottom, in the recording's own language, with a line that says how many transcript lines a step covers.
- Times link to that moment in the video when the source is on YouTube.

## Requirements

- [Claude Code](https://code.claude.com)
- Python 3 and [ffmpeg](https://ffmpeg.org), both on `PATH`
- The `watch` plugin from [github.com/bradautomates/claude-video](https://github.com/bradautomates/claude-video), for download, captions and transcription
- Windows 10 or 11 for on-screen text recognition: `ocr-dir.ps1` uses the OCR built into Windows (`Windows.Media.Ocr`). It reads the languages whose Windows OCR pack is installed. On other systems the skill still works from the transcript and the frames, without OCR.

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

## Files

| File | Role |
|---|---|
| `skills/tutorialize-fa/SKILL.md` | The procedure Claude follows |
| `skills/tutorialize-fa/scripts/lesson-build.py` | Builds the page from `lesson.json` and the transcript; exits with 1 if any transcript line is not covered |
| `skills/tutorialize-fa/scripts/lesson-template.html` | The page's look and behaviour |
| `skills/tutorialize-fa/scripts/screens.py` | Groups one frame per second into distinct screens by their OCR text |
| `skills/tutorialize-fa/scripts/ocr-dir.ps1` | Windows OCR over a folder of frames |
| `skills/tutorialize-fa/examples/` | A small invented lesson with its transcript, showing every field |
| `.claude-plugin/` | The plugin and marketplace manifests |

To try the build on the example:

```
python skills/tutorialize-fa/scripts/lesson-build.py skills/tutorialize-fa/examples/lesson.json skills/tutorialize-fa/examples/transcript.txt example.html
```

It prints `coverage: 6/6` and exits with 0.

## Known gaps

- OCR text is token heavy; noisy lines are not filtered yet.
- OCR runs on Windows only.
- The page languages are English and Turkish; other pairs need edits to the template and the skill.

## License

[MIT](./LICENSE)
