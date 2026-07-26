$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Project virtual environment not found. Run .\scripts\setup.ps1 first."
}

$Mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"
Write-Host "Installing CUDA 12 runtime libraries from the Tsinghua PyPI mirror..."
& $Python -m pip install -r requirements-gpu.txt --index-url $Mirror
if ($LASTEXITCODE -ne 0) {
    throw "Failed to install CUDA runtime libraries."
}

Write-Host "GPU runtime setup complete. Set JARVIS_WHISPER_DEVICE=cuda in .env."
