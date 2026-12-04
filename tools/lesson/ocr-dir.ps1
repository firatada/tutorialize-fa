param([string]$Dir, [string]$Out, [string]$Lang, [switch]$Words)
# OCR every .jpg in $Dir with the built-in Windows OCR; one JSON line per frame to $Out:
#   {"frame": "f_0001.jpg", "lines": ["text", ...]}
# -Lang <tag> (e.g. tr, en-US) picks the recogniser; pass the recording's language.
# Without -Lang, or when that language is not installed, the user profile languages are used.
# -Words adds "size": [width, height] and, per line, "words": [[text, x, y, w, h], ...]. The boxes
# are in pixels of the image file as decoded (the same scale as "size"), never rescaled.
# "lines" stays a list of strings either way, so screens.py reads both forms.
$ErrorActionPreference = 'Stop'
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(); $task.Result }

$engine = $null
if ($Lang) {
  $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($Lang))
  if (-not $engine) { Write-Warning "OCR language '$Lang' is not installed; using the user profile languages. Install it with: setup.ps1 -OcrLang $Lang" }
}
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) {
  $have = ([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }) -join ', '
  throw "No Windows OCR engine available (requested: '$Lang'; installed: '$have'). Run setup.ps1 -OcrLang <tag> to install one."
}
Write-Host "OCR language: $($engine.RecognizerLanguage.LanguageTag)"

$w = New-Object System.IO.StreamWriter($Out, $false, (New-Object System.Text.UTF8Encoding($false)))
foreach ($f in Get-ChildItem $Dir -Filter *.jpg | Sort-Object Name) {
  $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
  $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
  $lines = @($res.Lines | ForEach-Object { $_.Text })
  $row = [ordered]@{ frame = $f.Name; lines = $lines }
  if ($Words) {
    $row.size = @($dec.PixelWidth, $dec.PixelHeight)
    $row.words = @($res.Lines | ForEach-Object {
      , @($_.Words | ForEach-Object { $r = $_.BoundingRect; , @($_.Text, [int]$r.X, [int]$r.Y, [int][math]::Ceiling($r.Width), [int][math]::Ceiling($r.Height)) })
    })
  }
  $w.WriteLine(($row | ConvertTo-Json -Compress -Depth 5))
  $stream.Dispose()
}
$w.Close()
