# Windows packaging

## Build-machine prerequisites

- Windows 10/11 x64
- Python 3.12 x64
- Node.js 20+
- Rust stable with `x86_64-pc-windows-msvc`
- Visual Studio 2022 C++ Build Tools and Windows SDK
- An accepted InsightFace buffalo_l model folder

End users do not need any of these tools. The NSIS setup includes the React application, Tauri shell,
Python sidecar, native Python dependencies, model pack, and offline WebView2 installer.

## Build

```powershell
.\scripts\build_release.ps1 -ModelSource "D:\Models\buffalo_l"
```

The script cleans generated output, validates and stages the external model, builds the frontend,
creates `brosnap-backend.exe`, applies the Tauri target-triple filename, builds NSIS, and generates a
SHA-256 checksum.

Final files are written to:

```text
release\<VERSION>\BroSnap_<VERSION>_x64-setup.exe
release\<VERSION>\BroSnap_<VERSION>_x64-setup.exe.sha256
```

`build\`, `release\`, `desktop\src-tauri\target`, generated icons, staged sidecars and staged models
are ignored by Git.

## Installed behavior

- Application binaries install under Program Files.
- Start Menu and Desktop shortcuts launch the Tauri application.
- Tauri starts the backend on a dynamic `127.0.0.1` port with a per-launch token.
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
