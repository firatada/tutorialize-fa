<#
Removes the Voice to Text workday recorder for the signed-in user.

  powershell -NoProfile -ExecutionPolicy Bypass -File uninstall.ps1 [-Target <folder>]

Stops the recorder, removes the start-at-sign-in value, the desktop and Start menu shortcuts, the program and its
Python. The recordings, transcripts and tutorials in <Target>\app\data are left where they are:
they are the person's own, and deleting them is a separate decision (delete that folder by hand).
#>
param([string]$Target = (Join-Path $env:LOCALAPPDATA 'VoiceToText'))
$ErrorActionPreference = 'Stop'
# The tray first, or it restarts the recorder it finds stopped; then the recorder closes its session.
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
Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'VoiceToTextRecorder' -ErrorAction SilentlyContinue
foreach ($folder in 'Programs', 'Desktop') {
  foreach ($n in 'tutorialize-fa.lnk', 'Voice to Text.lnk') {
    Remove-Item (Join-Path ([Environment]::GetFolderPath($folder)) $n) -ErrorAction SilentlyContinue
  }
}
foreach ($d in 'python', 'downloads') { Remove-Item (Join-Path $Target $d) -Recurse -Force -ErrorAction SilentlyContinue }
$app = Join-Path $Target 'app'
if (Test-Path $app) { Get-ChildItem $app | Where-Object { $_.Name -ne 'data' } | Remove-Item -Recurse -Force }
Write-Host "removed; the recordings are still in $(Join-Path $app 'data')"
