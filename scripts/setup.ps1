[CmdletBinding()]
param(
    [ValidateSet("3.11", "3.12")]
    [string]$PythonVersion = "3.12",
    [string]$IndexUrl = "https://pypi.tuna.tsinghua.edu.cn/simple"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Windows Python Launcher (py.exe) was not found. Install Python 3.11 or 3.12 first."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating a local Python $PythonVersion virtual environment..."
    & py "-$PythonVersion" -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create the virtual environment. Verify that Python $PythonVersion is installed."
    }
}

Write-Host "Installing Jarvis and test dependencies from $IndexUrl..."
& .\.venv\Scripts\python.exe -m pip install --upgrade pip --index-url $IndexUrl
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]" --index-url $IndexUrl
if ($LASTEXITCODE -ne 0) { throw "Failed to install project dependencies." }

Write-Host "Setup complete. Run .\scripts\run.ps1 to start Jarvis."
