<#
Check and install what tutorialize-fa needs on Windows (Python 3, Pillow, face detection, ffmpeg, yt-dlp, watch, OCR).
One line per item: ok | installed | missing (check mode) | needs you: <why> | optional: <why>
("optional" items do not fail the run: face detection only adds to the personal data pass).
Idempotent: a second run changes nothing. Exit code 0 when every item is usable, 1 otherwise.

  setup.ps1 -Check              report only, change nothing
  setup.ps1                     install what is missing (user-level, no admin)
  setup.ps1 -OcrLang tr         also make sure Windows OCR reads that language; installing it
                                asks for one Windows UAC prompt (a Windows capability needs admin)
#>
param([switch]$Check, [string]$OcrLang)

$script:bad = 0
function Say($item, $status) {
  Write-Output ("{0,-14} {1}" -f ($item + ':'), $status)
  if ($status -notmatch '^(ok|installed|optional)') { $script:bad++ }
}
function Refresh-Path {
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}
function Has($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Winget-Install($id) {
  if (-not (Has 'winget')) { return 'winget not found; install "App Installer" from the Microsoft Store' }
  $null = winget install --id $id -e --scope user --silent --accept-package-agreements --accept-source-agreements 2>&1
  Refresh-Path
  return $null
}

# --- Python 3 (report only) -------------------------------------------------------------
$py = $null
foreach ($c in 'python', 'py', 'python3') {
  if (-not (Has $c)) { continue }
  $v = (& $c --version 2>&1 | Out-String).Trim()
  if ($v -match '^Python 3\.') { $py = $c; Say 'python' "ok ($v)"; break }
}
if (-not $py) { Say 'python' 'needs you: Python 3 is missing; install it with: winget install --id Python.Python.3.13 -e --scope user' }

# --- Pillow (key frame contact sheets, crop and blur) ------------------------------------
function Pil-Version { (& $py -c "import PIL; print(PIL.__version__)" 2>$null | Out-String).Trim() }
if (-not $py) { Say 'pillow' 'needs you: install Python 3 first' }
else {
  $v = Pil-Version
  if ($v) { Say 'pillow' "ok ($v)" }
  elseif ($Check) { Say 'pillow' 'missing' }
  else {
    $null = & $py -m pip install --user --quiet Pillow 2>&1
    $v = Pil-Version
    if ($v) { Say 'pillow' "installed ($v, pip --user)" } else { Say 'pillow' "needs you: $py -m pip install --user Pillow failed; run it in a terminal to see why" }
  }
}

# --- face detection (optional: OpenCV and the YuNet model, for pii.py) -------------------
# Optional: without it pii.py still runs, the faces are left to the visual check (layer 3).
$faceUrl = 'https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx'
$faceSha = '8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4'
$faceFile = Join-Path $env:LOCALAPPDATA 'tutorialize-fa\face_detection_yunet_2023mar.onnx'
function Cv-Version { (& $py -c "import cv2; assert hasattr(cv2, 'FaceDetectorYN'); print(cv2.__version__)" 2>$null | Out-String).Trim() }
function Face-Model-Ok { (Test-Path $faceFile) -and (Get-FileHash $faceFile -Algorithm SHA256).Hash -eq $faceSha }
if (-not $py) { Say 'faces' 'optional: install Python 3 first (face detection off)' }
else {
  $cv = Cv-Version
  $how = 'ok'
  if (-not $Check -and -not $cv) { $null = & $py -m pip install --user --quiet opencv-python-headless 2>&1; $cv = Cv-Version; $how = 'installed' }
  if (-not $Check -and $cv -and -not (Face-Model-Ok)) {
    $null = New-Item -ItemType Directory -Force (Split-Path $faceFile)
    try { Invoke-WebRequest -UseBasicParsing $faceUrl -OutFile $faceFile } catch { }
    if (-not (Face-Model-Ok)) { Remove-Item $faceFile -ErrorAction SilentlyContinue }
    $how = 'installed'
  }
  if ($cv -and (Face-Model-Ok)) { Say 'faces' "$how (OpenCV $cv, YuNet model)" }
  elseif ($Check) { Say 'faces' 'optional: missing (face detection off; setup installs OpenCV with pip --user and a 230 KB model)' }
  elseif (-not $cv) { Say 'faces' "optional: $py -m pip install --user opencv-python-headless failed (face detection off)" }
  else { Say 'faces' "optional: the face model did not download from $faceUrl (face detection off)" }
}

# --- ffmpeg and yt-dlp (watch needs both) -----------------------------------------------
foreach ($t in @(@{ name = 'ffmpeg'; id = 'Gyan.FFmpeg' }, @{ name = 'yt-dlp'; id = 'yt-dlp.yt-dlp' })) {
  if (Has $t.name) { Say $t.name 'ok'; continue }
  if ($Check) { Say $t.name 'missing'; continue }
  $err = Winget-Install $t.id
  if ($err) { Say $t.name "needs you: $err" }
  elseif (Has $t.name) { Say $t.name "installed (winget $($t.id))" }
  else { Say $t.name "needs you: winget install --id $($t.id) -e --scope user did not put it on PATH; open a new terminal and run setup again" }
}

# --- watch plugin (download, captions, transcription) -----------------------------------
function Watch-Plugin {
  $list = claude plugin list --json 2>$null | Out-String
  try { $all = $list | ConvertFrom-Json } catch { return $null }
  return @($all | Where-Object { $_.id -like 'watch@*' })[0]
}
if (-not (Has 'claude')) {
  Say 'watch plugin' 'needs you: the claude CLI is not on PATH, so the plugin cannot be added; in Claude Code run /plugin marketplace add bradautomates/claude-video, then /plugin install watch@claude-video'
} else {
  $w = Watch-Plugin
  $how = 'ok'
  if (-not $w -and -not $Check) {
    $null = claude plugin marketplace add bradautomates/claude-video 2>&1
    $null = claude plugin install watch@claude-video --scope user 2>&1
    $w = Watch-Plugin
    $how = 'installed (active after /reload-plugins or a new session)'
  }
  if (-not $w) { Say 'watch plugin' ($(if ($Check) { 'missing' } else { 'needs you: claude plugin install watch@claude-video failed; run it in a terminal to see why' })) }
  elseif (-not $w.enabled) { Say 'watch plugin' "needs you: $($w.id) is installed but disabled; enable it with: claude plugin enable $($w.id)" }
  else {
    # the plugin's own preflight: silent and exit 0 when its binaries are present
    $ws = Join-Path $w.installPath 'skills\watch\scripts\setup.py'
    if ($py -and (Test-Path $ws)) {
      $out = (& $py $ws --check 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0 -and -not $Check) { $out = (& $py $ws 2>&1 | Out-String).Trim() }
      if ($LASTEXITCODE -eq 0) { Say 'watch plugin' "$how ($($w.id) $($w.version))" }
      else { Say 'watch plugin' "$(if ($Check) { 'missing' } else { 'needs you' }): its setup reports: $($out -replace '\s+', ' ')" }
    } else { Say 'watch plugin' "$how ($($w.id) $($w.version))" }
  }
}

# --- Windows OCR language ---------------------------------------------------------------
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
function Ocr-Has($tag) { [Windows.Media.Ocr.OcrEngine]::IsLanguageSupported([Windows.Globalization.Language]::new($tag)) }
$have = ([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }) -join ', '
if (-not $OcrLang) {
  if ($have) { Say 'ocr' "ok (installed languages: $have)" } else { Say 'ocr' 'needs you: no Windows OCR language installed; run setup.ps1 -OcrLang <tag>' }
} elseif (Ocr-Has $OcrLang) {
  Say "ocr $OcrLang" 'ok'
} elseif ($Check) {
  Say "ocr $OcrLang" "missing (installed: $have); setup.ps1 -OcrLang $OcrLang installs it after one UAC prompt"
} else {
  # Windows capability names use a region tag: Language.OCR~~~tr-TR~0.0.1.0
  $map = @{ tr = 'tr-TR'; en = 'en-US'; de = 'de-DE'; fr = 'fr-FR'; es = 'es-ES'; it = 'it-IT'; pt = 'pt-PT'; nl = 'nl-NL'
            ru = 'ru-RU'; pl = 'pl-PL'; cs = 'cs-CZ'; da = 'da-DK'; fi = 'fi-FI'; el = 'el-GR'; hu = 'hu-HU'; nb = 'nb-NO'
            sv = 'sv-SE'; ro = 'ro-RO'; sk = 'sk-SK'; sl = 'sl-SI'; hr = 'hr-HR'; ja = 'ja-JP'; ko = 'ko-KR'; zh = 'zh-CN'
            ar = 'ar-SA' }
  $full = if ($OcrLang -match '-') { $OcrLang } elseif ($map.ContainsKey($OcrLang.ToLowerInvariant())) { $map[$OcrLang.ToLowerInvariant()] } else { "$OcrLang-*" }
  $log = Join-Path $env:TEMP "tutorialize-ocr-$PID.log"
  $job = Join-Path $env:TEMP "tutorialize-ocr-$PID.ps1"
  @'
param([string]$Tag, [string]$Log)
try {
  $caps = Get-WindowsCapability -Online | Where-Object { $_.Name -like "Language.*~~~$Tag~*" }
  $ocr = @($caps | Where-Object { $_.Name -like 'Language.OCR~~~*' })[0]
  if (-not $ocr) { "no OCR capability matches $Tag" | Set-Content $Log; exit 2 }
  $lang = ($ocr.Name -split '~~~')[1] -replace '~.*$', ''
  $basic = @($caps | Where-Object { $_.Name -like "Language.Basic~~~$lang~*" })[0]
  if ($basic -and $basic.State -ne 'Installed') { $null = Add-WindowsCapability -Online -Name $basic.Name }
  $null = Add-WindowsCapability -Online -Name $ocr.Name
  "added $($ocr.Name)" | Set-Content $Log
} catch { "error: $($_.Exception.Message)" | Set-Content $Log; exit 1 }
'@ | Set-Content -Path $job -Encoding UTF8
  Write-Output "ocr $OcrLang`: installing $full; approve the Windows UAC prompt"
  try {
    Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$job`"", '-Tag', $full, '-Log', "`"$log`"")
    $msg = if (Test-Path $log) { (Get-Content $log -Raw).Trim() } else { 'no result written' }
  } catch { $msg = 'the UAC prompt was declined' }
  Remove-Item $job, $log -ErrorAction SilentlyContinue
  # a fresh process sees a newly added recogniser
  $now = powershell -NoProfile -Command "`$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]; `$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]; [Windows.Media.Ocr.OcrEngine]::IsLanguageSupported([Windows.Globalization.Language]::new('$OcrLang'))"
  if ("$now".Trim() -eq 'True') { Say "ocr $OcrLang" "installed ($msg)" }
  else { Say "ocr $OcrLang" "needs you: $msg; or add it in Settings > Time & Language > Language (optical character recognition)" }
}

exit ([int]($script:bad -gt 0))
