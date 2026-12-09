# tutorialize-fa (the app)

Records a meeting or a work session on your own computer, transcribes it there, and turns it into an illustrated step-by-step tutorial page. Recordings and transcripts stay on your computer.

## Install

Paste this into Claude Code and press Enter:

```
Install tutorialize-fa on this computer. Run this PowerShell command and wait for it to finish:

powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; irm https://raw.githubusercontent.com/firatada/tutorialize-fa/app/tools/dist/get.ps1 | iex"

It downloads the newest version, checks it, and installs it for my user only. It also downloads about 2 GB of speech models, so it takes several minutes. When it is done, tell me to look for the orange camera icon next to the clock (it may be under the ^ arrow) and to click it.
```

That is the whole install. A shortcut called **tutorialize-fa** is placed on the desktop and in the Start menu, and the recorder starts by itself every time you sign in.

## Update

The app checks for a newer version every few hours. When one is ready, a blue dot appears on the icon. Open the panel and choose the update notice.

## Remove

Run `uninstall.ps1` from the install folder (`%LOCALAPPDATA%\VoiceToText`). Your recordings stay in `app\data` until you delete that folder.
