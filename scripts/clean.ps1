param([switch]$IncludeRelease)
. (Join-Path $PSScriptRoot "common.ps1")

$paths = @("build", "frontend\dist", "desktop\src-tauri\target")
if ($IncludeRelease) { $paths += "release" }
foreach ($relative in $paths) {
    $path = Join-Path $RepoRoot $relative
    if (Test-Path $path) { Remove-Item -Recurse -Force $path }
}
Get-ChildItem (Join-Path $RepoRoot "desktop\src-tauri\binaries") -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne ".gitkeep" } | Remove-Item -Force
Get-ChildItem (Join-Path $RepoRoot "desktop\src-tauri\icons") -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne ".gitkeep" } | Remove-Item -Recurse -Force
Write-Host "Cleaned generated BroSnap build outputs."
