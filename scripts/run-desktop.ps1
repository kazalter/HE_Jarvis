$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Project virtual environment not found. Run .\scripts\setup.ps1 first."
}

& $Python -m jarvis.desktop.app
if ($LASTEXITCODE -ne 0) {
    throw "Jarvis desktop exited with code $LASTEXITCODE."
}
