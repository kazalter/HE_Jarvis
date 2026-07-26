[CmdletBinding()]
param(
    [ValidateSet("tiny", "base", "small", "medium", "large-v3")]
    [string]$Model = "large-v3",
    [string]$Endpoint = "https://hf-mirror.com"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Repository = "Systran/faster-whisper-$Model"
$Target = Join-Path $ProjectRoot "data\models\whisper\faster-whisper-$Model"
New-Item -ItemType Directory -Force -Path $Target | Out-Null

Write-Host "Reading model metadata from $Endpoint..."
$TreeUrl = "$Endpoint/api/models/$Repository/tree/main"
$MetadataFile = Join-Path $env:TEMP "jarvis-whisper-model-metadata.json"
& curl.exe -L --fail --retry 5 --retry-delay 3 -o $MetadataFile $TreeUrl
if ($LASTEXITCODE -ne 0) {
    throw "Failed to read model metadata from mirror."
}
$Metadata = Get-Content -Raw -Encoding UTF8 $MetadataFile | ConvertFrom-Json
Remove-Item $MetadataFile -Force -ErrorAction SilentlyContinue
$Files = @("config.json", "preprocessor_config.json", "tokenizer.json", "vocabulary.json", "model.bin")

foreach ($File in $Files) {
    $Remote = $Metadata | Where-Object { $_.path -eq $File }
    if (-not $Remote) {
        throw "Model file is missing from mirror metadata: $File"
    }
    $Destination = Join-Path $Target $File
    if ((Test-Path $Destination) -and (Get-Item $Destination).Length -eq $Remote.size) {
        Write-Host "Already downloaded: $File"
        continue
    }
    Write-Host "Downloading $File from $Endpoint..."
    $Url = "$Endpoint/$Repository/resolve/main/$File"
    & curl.exe -L --fail --retry 5 --retry-delay 3 -C - -o $Destination $Url
    if ($LASTEXITCODE -ne 0) {
        throw "Download failed: $File"
    }
    if ((Get-Item $Destination).Length -ne $Remote.size) {
        throw "Downloaded file size is invalid: $File"
    }
}

Write-Host "Model ready: $Target"
Write-Host "Set JARVIS_WHISPER_MODEL=data/models/whisper/faster-whisper-$Model in .env."
