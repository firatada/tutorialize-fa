<#
Installs the Voice to Text workday recorder for the signed-in user. No administrator rights.

  powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
      [-Offline <folder>]   take every file from that folder instead of the internet
      [-Mirror <url>]       take every file from that one address (python/, wheels/, models/)
      [-NoModels]           skip the speech models (about 2.1 GB); they download on first use
      [-NoStart]            install, but do not start the recorder now
      [-NoRegister]         no start-at-sign-in value and no Start menu entry (IT deploys its own)
      [-Target <folder>]    default %LOCALAPPDATA%\VoiceToText

Every file it fetches is checked against the SHA-256 pinned in this package (this script and
requirements-client.txt); a file that does not match stops the install before it is used.
What it writes: <Target>\app (the program), <Target>\python (Python from python.org, signed by the
Python Software Foundation), the speech models under %USERPROFILE%\.cache\huggingface, the face
model under %LOCALAPPDATA%\tutorialize-fa, one value under HKCU\...\Run (start at sign-in) and a
tutorialize-fa shortcut on the desktop and in the Start menu. Recordings stay in <Target>\app\data and never leave the machine on their own.
#>
param([string]$Offline = '', [string]$Mirror = '', [switch]$NoModels, [switch]$NoStart, [switch]$NoRegister,
      [string]$Target = (Join-Path $env:LOCALAPPDATA 'VoiceToText'))
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # the progress bar makes Invoke-WebRequest many times slower
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$proxy = [System.Net.WebRequest]::GetSystemWebProxy()
$proxy.Credentials = [System.Net.CredentialCache]::DefaultNetworkCredentials

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$PY_VER = '3.13.15'
$PY_ZIP = "python-$PY_VER-embed-amd64.zip"
$PY_URL = "https://www.python.org/ftp/python/$PY_VER/$PY_ZIP"
$PY_SHA = 'd1f04d990aee1253d8569e8e5104e30fa9f5fa830899f14843448872d936a2cf'
$PIP_WHL = 'pip-26.2.1-py3-none-any.whl'
$PIP_URL = 'https://files.pythonhosted.org/packages/f3/6e/1736e5b4ae2b778ef2f81c47d797de9f891d4d8acb047a24ca37a60294dd/pip-26.2.1-py3-none-any.whl'
$PIP_SHA = '71138adf1f4ca900cdb7d289c21b7494329f2332b6d85f0e1c42108c0384ed3e'
$FACE = 'face_detection_yunet_2023mar.onnx'
$FACE_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/$FACE"
$FACE_SHA = '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'
$MODELS = @('large-v3-turbo', 'small')   # transcription, and the quick model the app keeps for dictation

function Say($what, $msg) { Write-Host ('{0,-10} {1}' -f $what, $msg) }

function Get-Pinned($name, $url, $sha, $sub) {
  # One file, from the offline folder, the mirror or its own address, and only if its hash matches.
  $dst = Join-Path $cache $name
  $ok = (Test-Path $dst) -and ((Get-FileHash $dst -Algorithm SHA256).Hash -eq $sha.ToUpper())
  if (-not $ok) {
    if ($Offline) { Copy-Item (Join-Path (Join-Path $Offline $sub) $name) $dst -Force }
    else {
      $from = $url
      if ($Mirror) { $from = "$($Mirror.TrimEnd('/'))/$sub/$name" }
      $p = $proxy.GetProxy([Uri]$from)
      if ($p.AbsoluteUri -ne ([Uri]$from).AbsoluteUri) {
        Invoke-WebRequest $from -OutFile $dst -UseBasicParsing -Proxy $p.AbsoluteUri -ProxyUseDefaultCredentials
      } else {
        Invoke-WebRequest $from -OutFile $dst -UseBasicParsing
      }
    }
  }
  $h = (Get-FileHash $dst -Algorithm SHA256).Hash
  if ($h -ne $sha.ToUpper()) {
    Remove-Item $dst -Force
    throw "$name does not match the hash pinned in this package (got $h). Nothing was installed from it."
  }
  return $dst
}

# --- 0. a recorder already running is stopped first, so its files can be replaced -------------
$cache = Join-Path $Target 'downloads'
New-Item -ItemType Directory -Force $cache | Out-Null
# The tray first: it restarts a recorder it finds gone, so with the tray still alive a stopped recorder
# comes back within seconds. Then the recorder is asked to close its session, and only what is left is ended.
function Stop-Ours($pattern) {
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Target) -and $_.Name -like 'python*' -and $_.CommandLine -match $pattern } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
}
# Asked to quit first, so it takes its icon out of the notification area (a killed tray leaves a dead
# icon there until the mouse passes over it); whatever is left after 10 s is ended.
try { $null = [System.Threading.EventWaitHandle]::OpenExisting('Local\VoiceToText.Tray.Quit').Set() } catch { }
for ($i = 0; $i -lt 20; $i++) {
  if (-not (Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Target) -and $_.CommandLine -match 'tray\.pyw' })) { break }
  Start-Sleep -Milliseconds 500
}
Stop-Ours 'tray\.pyw'
try { $null = [System.Threading.EventWaitHandle]::OpenExisting('Local\VoiceToText.Capture.Stop').Set() } catch { }
for ($i = 0; $i -lt 30; $i++) {
  if (-not (Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Target) -and $_.CommandLine -match 'capture\.py' })) { break }
  Start-Sleep -Milliseconds 500
}
Stop-Ours '.'

# --- 1. the program ----------------------------------------------------------------------------
$app = Join-Path $Target 'app'
New-Item -ItemType Directory -Force $app | Out-Null
Get-ChildItem (Join-Path $here 'app') | ForEach-Object {
  if ($_.Name -ne 'data') { Copy-Item $_.FullName $app -Recurse -Force }   # data is the person's: never overwritten
}
Say 'program' $app
# the public repository updater.py looks in for new versions; none in the package, no looking
Remove-Item (Join-Path $Target 'update-key.txt') -ErrorAction SilentlyContinue   # 0.1.1-0.1.2: a key GitHub revoked
$updFrom = Join-Path $here 'update-from.txt'
if (Test-Path $updFrom) { Copy-Item $updFrom (Join-Path $Target 'update-from.txt') -Force; Say 'updates' 'looked for every 6 hours, installed when the person chooses Update' }

# --- 2. Python, signed by the Python Software Foundation ---------------------------------------
$py = Join-Path $Target 'python'
$pyexe = Join-Path $py 'python.exe'
$have = ''
if (Test-Path $pyexe) { $have = (& $pyexe -c 'import platform; print(platform.python_version())') }
if ($have -ne $PY_VER) {
  $zip = Get-Pinned $PY_ZIP $PY_URL $PY_SHA 'python'
  if (Test-Path $py) { Remove-Item $py -Recurse -Force }
  Expand-Archive $zip $py -Force
  # The embeddable Python ignores site-packages until its ._pth file says otherwise.
  $pth = Get-ChildItem $py -Filter 'python*._pth' | Select-Object -First 1
  (Get-Content $pth.FullName) -replace '^#\s*import site', 'import site' | Set-Content $pth.FullName -Encoding ascii
}
# Nor does it put a script's own folder on the path: without this line tray.pyw cannot import
# updater.py, nor app.py writers.py. Checked on every run, so an update mends an older install too.
$pth = Get-ChildItem $py -Filter 'python*._pth' | Select-Object -First 1
if (-not ((Get-Content $pth.FullName) -contains '..\app')) { Add-Content $pth.FullName '..\app' -Encoding ascii }
$sig = (Get-AuthenticodeSignature $pyexe).Status
Say 'python' "$PY_VER ($sig signature)"

# --- 3. pip, then every package at the version and hash this package pins ----------------------
$pipw = Get-Pinned $PIP_WHL $PIP_URL $PIP_SHA 'python'
# Run from the wheel itself. Not as "<wheel>\pip": pip refuses to replace itself when the program
# it was started as is named pip, which on Windows is exactly that.
& $pyexe -c "import sys; sys.path.insert(0, r'$pipw'); from pip._internal.cli.main import main; sys.exit(main(['install', '--quiet', '--no-index', '--no-warn-script-location', r'$pipw']))"
if ($LASTEXITCODE) { throw 'pip could not be installed' }
$req = Join-Path $here 'requirements-client.txt'
$pipArgs = @('-m', 'pip', 'install', '--quiet', '--no-warn-script-location', '--require-hashes',
             '--only-binary=:all:', '-r', $req)
# the few wheels PyPI has only as source come in this package, pinned like the rest
$ownWheels = Join-Path $here 'wheels'
if (Test-Path $ownWheels) { $pipArgs += @('--find-links', $ownWheels) }
if ($Offline) { $pipArgs += @('--no-index', '--find-links', (Join-Path $Offline 'wheels')) }
elseif ($Mirror) { $pipArgs += @('--no-index', '--find-links', "$($Mirror.TrimEnd('/'))/wheels/") }
else {
  $p = $proxy.GetProxy([Uri]'https://pypi.org/')
  if ($p.AbsoluteUri -ne 'https://pypi.org/') { $pipArgs += @('--proxy', $p.AbsoluteUri) }
}
& $pyexe @pipArgs
if ($LASTEXITCODE) { throw 'The packages could not be installed (see the lines above). Nothing was started.' }
Say 'packages' "$((Get-Content $req | Where-Object { $_ -match '==' }).Count) installed, every hash checked"

# --- 4. the face model the personal-data blur uses ----------------------------------------------
$faceDir = Join-Path $env:LOCALAPPDATA 'tutorialize-fa'
New-Item -ItemType Directory -Force $faceDir | Out-Null
try {
  $f = Get-Pinned $FACE $FACE_URL $FACE_SHA 'models'
  Copy-Item $f (Join-Path $faceDir $FACE) -Force
  Say 'faces' 'model installed'
} catch { Say 'faces' "not installed ($($_.Exception.Message)); packing still blurs text, not faces" }

# --- 5. the speech models -----------------------------------------------------------------------
if (-not $NoModels) {
  $hub = Join-Path $env:USERPROFILE '.cache\huggingface\hub'
  if ($Offline -and (Test-Path (Join-Path $Offline 'models\hub'))) {
    New-Item -ItemType Directory -Force $hub | Out-Null
    Copy-Item (Join-Path $Offline 'models\hub\*') $hub -Recurse -Force
    Say 'models' 'copied from the offline folder'
  } else {
    $p = $proxy.GetProxy([Uri]'https://huggingface.co/')
    if ($p.AbsoluteUri -ne 'https://huggingface.co/') { $env:HTTPS_PROXY = $p.AbsoluteUri }
    foreach ($m in $MODELS) {
      & $pyexe -c "from faster_whisper.utils import download_model; download_model('$m')"
      if ($LASTEXITCODE) { throw "The speech model $m could not be downloaded." }
    }
    Say 'models' ($MODELS -join ', ')
  }
}

# --- 6. Windows OCR: reported, not installed (adding a language needs an administrator) ---------
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$langs = ([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }) -join ', '
Say 'ocr' "languages: $langs"
if ($langs -notmatch 'tr') { Say 'ocr' 'Turkish is missing: IT adds it with Add-WindowsCapability -Online -Name "Language.OCR~~~tr-TR~0.0.1.0"' }

# --- 7. start at sign-in, a Start menu entry, and start now -------------------------------------
$pyw = Join-Path $py 'pythonw.exe'
$tray = Join-Path $app 'tray.pyw'
if (-not $NoRegister) {
Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'VoiceToTextRecorder' -Value "`"$pyw`" `"$tray`""
# the app's own shortcut, on the desktop and in the Start menu; the old name's are taken away
foreach ($folder in 'Programs', 'Desktop') {
  $dir = [Environment]::GetFolderPath($folder)
  Remove-Item (Join-Path $dir 'Voice to Text.lnk') -ErrorAction SilentlyContinue
  $sh = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $dir 'tutorialize-fa.lnk'))
  $sh.TargetPath = $pyw
  $sh.Arguments = "`"$(Join-Path $app 'launcher.pyw')`""
  $sh.WorkingDirectory = $app
  $sh.IconLocation = (Join-Path $app 'static\icon.ico')
  $sh.Save()
}
Say 'startup' 'starts at sign-in; desktop and Start menu: tutorialize-fa'
}
if (-not $NoStart) {
  Start-Process -FilePath $pyw -ArgumentList "`"$tray`"" -WorkingDirectory $app
  Say 'started' 'the red dot in the notification area is the recorder'
}
Say 'done' "installed in $Target"
