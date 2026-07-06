. (Join-Path $PSScriptRoot "common.ps1")
Assert-Command "npm"
Write-VersionPackage
Push-Location (Join-Path $RepoRoot "frontend")
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
} finally { Pop-Location }
