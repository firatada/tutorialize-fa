# tutorialize-fa: download the newest version and install it for the signed-in user. People run
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; irm https://raw.githubusercontent.com/firatada/tutorialize-fa/app/tools/dist/get.ps1 | iex"
# It needs no key: the repository is public. The package is checked against the SHA-256 in its
# release notes before anything in it runs.
& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'   # the progress bar makes Invoke-WebRequest many times slower
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $repo = 'firatada/tutorialize-fa'
  $agent = 'tutorialize-fa-setup'
  $best = $null
  foreach ($r in (Invoke-RestMethod "https://api.github.com/repos/$repo/releases?per_page=50" -UserAgent $agent -UseBasicParsing)) {
    if ($r.draft -or $r.prerelease -or -not $r.tag_name.StartsWith('app-v')) { continue }
    $zip = $r.assets | Where-Object { $_.name -like '*.zip' } | Select-Object -First 1
    $sha = [regex]::Match([string]$r.body, '\b[0-9a-f]{64}\b').Value
    if (-not $zip -or -not $sha) { continue }
    $v = [version]$r.tag_name.Substring(5)
    if (-not $best -or $v -gt $best.v) { $best = @{ v = $v; zip = $zip; sha = $sha } }
  }
  if (-not $best) { throw 'No version is published yet.' }
  Write-Host "tutorialize-fa $($best.v): downloading"
  $dir = Join-Path $env:TEMP "tutorialize-fa-setup-$($best.v)"
  if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
  New-Item -ItemType Directory -Force $dir | Out-Null
  $file = Join-Path $dir $best.zip.name
  Invoke-WebRequest $best.zip.browser_download_url -OutFile $file -UseBasicParsing -UserAgent $agent
  $got = (Get-FileHash $file -Algorithm SHA256).Hash.ToLower()
  if ($got -ne $best.sha) { Remove-Item $dir -Recurse -Force; throw 'The download does not match its published hash; nothing was installed.' }
  Expand-Archive $file (Join-Path $dir 'package') -Force
  $opts = @()
  if ($env:TUTORIALIZE_FA_TEST_TARGET) {  # a test install: its own folder, nothing registered or started
    $opts = @('-Target', $env:TUTORIALIZE_FA_TEST_TARGET, '-NoRegister', '-NoStart', '-NoModels')
  }
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir 'package\install.ps1') @opts
  if ($LASTEXITCODE) { throw 'The install stopped (see the lines above).' }
  Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
}
