# Windows packaging

## Build-machine prerequisites

- Windows 10/11 x64
- Python 3.12 x64
- Node.js 20+
- Rust stable with `x86_64-pc-windows-msvc`
- Visual Studio 2022 C++ Build Tools and Windows SDK

End users do not need any of these tools. The NSIS setup includes the React application, Tauri shell,
Python sidecar, native Python dependencies, and offline WebView2 installer. The model is downloaded
from the official InsightFace GitHub release on first install/launch.

## Build

```powershell
.\scripts\build_release.ps1
```

The script cleans generated output, builds the frontend, creates `brosnap-backend.exe`, applies the
Tauri target-triple filename, builds NSIS, and generates a SHA-256 checksum.

For testing a mirror or temporary model URL:

```powershell
.\scripts\build_release.ps1 -ModelDownloadUrl "https://example.com/buffalo_l.zip"
```

Final files are written to:

```text
release\<VERSION>\BroSnap_<VERSION>_x64-setup.exe
release\<VERSION>\BroSnap_<VERSION>_x64-setup.exe.sha256
```

`build\`, `release\`, `desktop\src-tauri\target`, generated icons and staged sidecars are ignored by
Git.

## GitHub Actions

The `Windows installer` workflow builds the same installer on `windows-latest` for manual runs and
version tags like `v0.1.0`. Tag builds upload the setup executable and checksum to a GitHub Release.

## Installed behavior

- Application binaries install for the current user.
- Start Menu and Desktop shortcuts launch the Tauri application.
- Tauri starts the backend on a dynamic `127.0.0.1` port with a per-launch token.
- The backend downloads and validates `buffalo_l.zip` from
  `https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip` if the runtime
  model is missing.
- Tauri sends a shutdown message to the backend when the application closes.
- User data is never written beside the application binaries.

## Runtime storage

```text
%LOCALAPPDATA%\BroSnap\
  brosnap.db
  projects\
  known_people\
  models\buffalo_l\
  logs\
  cache\
  temp\
  reports\
  settings\
  backups\
```

Original event photos remain in their selected folders. Only exports copy originals.

## Current limitation

The generated installer is unsigned until a Windows Authenticode certificate is configured. Unsigned
installers may trigger Microsoft SmartScreen warnings. Build and clean-VM validation must be performed
on Windows x64.
