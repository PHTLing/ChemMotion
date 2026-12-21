$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($binary in 'ffmpeg','ffprobe') {
    if (-not (Get-Command $binary -ErrorAction SilentlyContinue)) {
        throw "Install FFmpeg with ffprobe and reopen PowerShell before setup."
    }
}
if (-not (Test-Path '.venv/Scripts/python.exe')) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) {throw 'Install Python 3.12 with the Python launcher.'}
}
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) {throw 'Dependency installation failed.'}
New-Item -ItemType Directory -Path models -Force | Out-Null
if (-not ((Test-Path 'models/en_US-lessac-medium.onnx') -and (Test-Path 'models/en_US-lessac-medium.onnx.json'))) {
    & $python -m piper_tts.download_voices --download-dir models en_US-lessac-medium
    if ($LASTEXITCODE) {throw 'Voice download failed.'}
}
& $python -m pytest -q
if ($LASTEXITCODE) {throw 'Tests failed.'}
& $python practice.py
if ($LASTEXITCODE) {throw 'Video demo failed.'}
