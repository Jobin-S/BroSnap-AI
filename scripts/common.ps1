$ErrorActionPreference = "Stop"
$script:RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

function Get-BroSnapVersion {
    $version = (Get-Content (Join-Path $script:RepoRoot "VERSION") -Raw).Trim()
    if ($version -notmatch '^\d+\.\d+\.\d+([-.][0-9A-Za-z.-]+)?$') { throw "VERSION must contain a valid semantic version." }
    return $version
}

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) { throw "Required command '$Name' was not found." }
}

function Get-DefaultModelDownloadUrl {
    return "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
}

function Write-VersionPackage {
    $version = Get-BroSnapVersion
    $directory = Join-Path $script:RepoRoot "build\staging\version"
    New-Item -ItemType Directory -Force $directory | Out-Null
    @{ name = "brosnap-version"; version = $version; private = $true } | ConvertTo-Json | Set-Content (Join-Path $directory "package.json") -Encoding UTF8
}
