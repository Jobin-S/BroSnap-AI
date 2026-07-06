# Developer setup

## Windows

Install Python 3.12 and Node.js 20 or newer. Rust is needed only for Tauri development or packaging.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev,insightface]"
cd frontend
npm install
cd ..
.\scripts\dev.ps1
```

`dev.ps1` starts FastAPI on `127.0.0.1:8765` and Vite on its development port. Vite proxies `/api`
to FastAPI. Development data remains in `data\`. If `models\buffalo_l\` is missing, BroSnap will try
to download the official InsightFace model on backend startup.

## macOS/Linux

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev,insightface]'
cd frontend && npm install && cd ..
.venv/bin/uvicorn brosnap.api:app --app-dir backend --host 127.0.0.1 --port 8765 --reload
```

In a second terminal:

```bash
cd frontend && npm run dev
```

## Models

Development validates these files directly under `models/buffalo_l/`:

- `1k3d68.onnx`
- `2d106det.onnx`
- `det_10g.onnx`
- `genderage.onnx`
- `w600k_r50.onnx`

Model files are never committed. The default download URL is
`https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip`. Confirm the
applicable InsightFace model terms before use.

## Tests

```powershell
.\.venv\Scripts\python -m pytest
cd frontend
npm run build
```

The desktop production flow is different from browser development: Tauri launches the packaged
backend, receives its random loopback port, and gives the connection to React through Tauri IPC.
