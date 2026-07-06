param(
    [string]$ModelDownloadUrl = "",
    [string]$ModelDownloadSha256 = ""
)
. (Join-Path $PSScriptRoot "common.ps1")
if (-not $ModelDownloadUrl) { $ModelDownloadUrl = Get-DefaultModelDownloadUrl }
if ($env:OS -ne "Windows_NT" -or $env:PROCESSOR_ARCHITECTURE -notmatch 'AMD64') { throw "BroSnap releases must be built on Windows x64." }
foreach ($command in @("python", "node", "npm", "cargo", "rustc")) { Assert-Command $command }
$nodeMajor = [int]((node --version).TrimStart('v').Split('.')[0])
if ($nodeMajor -lt 20) { throw "BroSnap packaging requires Node.js 20 or newer." }
& (Join-Path $PSScriptRoot "clean.ps1")
& (Join-Path $PSScriptRoot "build_frontend.ps1")
& (Join-Path $PSScriptRoot "build_backend.ps1")
& (Join-Path $PSScriptRoot "build_installer.ps1") -ModelDownloadUrl $ModelDownloadUrl -ModelDownloadSha256 $ModelDownloadSha256
