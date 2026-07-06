. (Join-Path $PSScriptRoot "common.ps1")
Assert-Command "python"; Assert-Command "npm"
$env:BROSNAP_PACKAGED = "false"
$env:BROSNAP_DATA_DIR = Join-Path $RepoRoot "data"
$env:BROSNAP_MODEL_DIR = Join-Path $RepoRoot "models"
$backend = Start-Process python -ArgumentList @("-m", "uvicorn", "brosnap.api:app", "--app-dir", (Join-Path $RepoRoot "backend"), "--host", "127.0.0.1", "--port", "8765", "--reload") -PassThru
try {
    Push-Location (Join-Path $RepoRoot "frontend")
    npm run dev
} finally {
    Pop-Location
    if (-not $backend.HasExited) { Stop-Process -Id $backend.Id }
}
