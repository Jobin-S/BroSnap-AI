# BroSnap

BroSnap is a private desktop event-photo sorter. It detects and groups faces locally, supports
operator review and known-person references, and exports original photos into person folders.
Original photos are referenced in place and never modified.

## Architecture

- React, TypeScript and Vite operator interface
- Python FastAPI, SQLAlchemy, SQLite and InsightFace processing sidecar
- Tauri v2 Windows desktop shell
- PyInstaller backend executable and NSIS x64 installer
- Runtime data under `%LOCALAPPDATA%\BroSnap`

No photo, crop or embedding is uploaded to a cloud service. The packaged backend binds only to a
random `127.0.0.1` port selected at launch.

## Development

Install Python 3.12 and Node.js 20+, then:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev,insightface]"
cd frontend
npm install
cd ..
.\scripts\dev.ps1
```

Development can either download the official InsightFace `buffalo_l` model on backend startup or use
a local pack at `models\buffalo_l\`. See [Developer setup](docs/DEV_SETUP.md).

## Build the Windows installer

Run on Windows x64 with Python 3.12, Node.js 20+, Rust stable MSVC and Visual Studio C++ Build Tools:

```powershell
.\scripts\build_release.ps1
```

The installer/app downloads `buffalo_l` from the official InsightFace GitHub release on first use:
`https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip`.

Output:

```text
release\<version>\BroSnap_<version>_x64-setup.exe
release\<version>\BroSnap_<version>_x64-setup.exe.sha256
```

See [Windows packaging](docs/WINDOWS_PACKAGING.md) and [Release process](docs/RELEASE.md).

## Verification

```powershell
.\.venv\Scripts\python -m pytest
cd frontend; npm run build; cd ..
.\scripts\check_repo_clean.ps1
```

Models, databases, user projects, logs, build output and installers are intentionally excluded from Git.
