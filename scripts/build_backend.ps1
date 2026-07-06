. (Join-Path $PSScriptRoot "common.ps1")
if ($env:OS -ne "Windows_NT" -or $env:PROCESSOR_ARCHITECTURE -notmatch 'AMD64') { throw "The first BroSnap release must be built on Windows x64." }
Assert-Command "python"
$pythonVersion = python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($pythonVersion.Trim() -ne "3.12") { throw "Backend packaging requires Python 3.12 x64." }
$venv = Join-Path $RepoRoot "build\backend-venv"
$python = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $python)) { python -m venv $venv }
& $python -m pip install --upgrade pip
& $python -m pip install "${RepoRoot}[insightface]" "pyinstaller>=6.10,<7"
if ($LASTEXITCODE -ne 0) { throw "Backend build dependencies failed to install." }
$dist = Join-Path $RepoRoot "build\backend\dist"
$work = Join-Path $RepoRoot "build\backend\work"
& $python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work (Join-Path $RepoRoot "backend\backend.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller backend build failed." }
$source = Join-Path $dist "brosnap-backend.exe"
if (-not (Test-Path $source)) { throw "PyInstaller did not produce brosnap-backend.exe." }
$destination = Join-Path $RepoRoot "desktop\src-tauri\binaries\brosnap-backend-x86_64-pc-windows-msvc.exe"
Copy-Item -Force $source $destination
Write-Host "Sidecar staged at $destination"
