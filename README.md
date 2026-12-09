<h1 align="center"><img src="https://raw.githubusercontent.com/firatada/tutorialize-fa/app/static/logo-readme.png" width="420" alt="tutorialize-fa"></h1>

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
