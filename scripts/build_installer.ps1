param(
    [string]$ModelDownloadUrl = "",
    [string]$ModelDownloadSha256 = ""
)
. (Join-Path $PSScriptRoot "common.ps1")
if (-not $ModelDownloadUrl) { $ModelDownloadUrl = Get-DefaultModelDownloadUrl }
Assert-Command "npm"
$version = Get-BroSnapVersion
$required = @(
    "frontend\dist\index.html",
    "desktop\src-tauri\binaries\brosnap-backend-x86_64-pc-windows-msvc.exe",
    "build\staging\version\package.json"
)
foreach ($item in $required) { if (-not (Test-Path (Join-Path $RepoRoot $item))) { throw "Missing build input: $item" } }
Push-Location (Join-Path $RepoRoot "desktop")
try {
    $env:BROSNAP_MODEL_DOWNLOAD_URL = $ModelDownloadUrl
    $env:BROSNAP_MODEL_DOWNLOAD_SHA256 = $ModelDownloadSha256
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "Tauri dependency installation failed." }
    npm exec tauri icon -- ../resources/brosnap-icon.svg --output src-tauri/icons
    if ($LASTEXITCODE -ne 0) { throw "Tauri icon generation failed." }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Tauri NSIS build failed." }
} finally { Pop-Location }
$bundle = Get-ChildItem (Join-Path $RepoRoot "desktop\src-tauri\target\release\bundle\nsis\*-setup.exe") | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $bundle) { throw "NSIS installer output was not found." }
$releaseDir = Join-Path $RepoRoot "release\$version"
New-Item -ItemType Directory -Force $releaseDir | Out-Null
$installer = Join-Path $releaseDir "BroSnap_${version}_x64-setup.exe"
Copy-Item -Force $bundle.FullName $installer
$hash = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $([IO.Path]::GetFileName($installer))" | Set-Content "$installer.sha256" -Encoding ASCII
Write-Host "Installer: $installer"
Write-Host "SHA-256: $installer.sha256"
