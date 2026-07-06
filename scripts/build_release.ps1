param([Parameter(Mandatory=$true)][string]$ModelSource)
. (Join-Path $PSScriptRoot "common.ps1")
if ($env:OS -ne "Windows_NT" -or $env:PROCESSOR_ARCHITECTURE -notmatch 'AMD64') { throw "BroSnap releases must be built on Windows x64." }
foreach ($command in @("python", "node", "npm", "cargo", "rustc")) { Assert-Command $command }
$nodeMajor = [int]((node --version).TrimStart('v').Split('.')[0])
if ($nodeMajor -lt 20) { throw "BroSnap packaging requires Node.js 20 or newer." }
& (Join-Path $PSScriptRoot "clean.ps1")
$modelSourcePath = (Resolve-Path $ModelSource).Path
$requiredModels = @("1k3d68.onnx", "2d106det.onnx", "det_10g.onnx", "genderage.onnx", "w600k_r50.onnx")
foreach ($file in $requiredModels) { if (-not (Test-Path (Join-Path $modelSourcePath $file))) { throw "Model pack is missing $file" } }
$modelStage = Join-Path $RepoRoot "build\staging\resources\models\buffalo_l"
New-Item -ItemType Directory -Force $modelStage | Out-Null
$manifestFiles = @()
foreach ($file in $requiredModels) {
    $source = Join-Path $modelSourcePath $file
    Copy-Item -Force $source (Join-Path $modelStage $file)
    $manifestFiles += @{ name = $file; sha256 = (Get-FileHash $source -Algorithm SHA256).Hash.ToLowerInvariant() }
}
@{ model = "buffalo_l"; files = $manifestFiles } | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $modelStage "manifest.json") -Encoding UTF8
& (Join-Path $PSScriptRoot "build_frontend.ps1")
& (Join-Path $PSScriptRoot "build_backend.ps1")
& (Join-Path $PSScriptRoot "build_installer.ps1")
