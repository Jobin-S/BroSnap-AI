# BroSnap

BroSnap is a private localhost application for grouping event photos by person, reviewing the results, and exporting person-wise folders. Source photos are referenced in place and never modified.

## Requirements

- Python 3.11 or 3.12
- Node.js 20+
- An InsightFace model pack installed separately for non-commercial evaluation

InsightFace code is MIT licensed, but its supplied pretrained models are restricted to non-commercial research/evaluation. BroSnap does not download or redistribute them. Obtain permission or replace the recognition provider before commercial use.

## Setup

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev,insightface]'
cd frontend && npm install && npm run build && cd ..
```

Place the accepted `buffalo_l` model pack at `models/buffalo_l/`. It should contain the ONNX model files, not another nested `buffalo_l` directory.

## Run

```bash
.venv/bin/brosnap
```

BroSnap opens at `http://127.0.0.1:8765`. Data defaults to `./data`; override it with `BROSNAP_DATA_DIR`.

For frontend development, run the API and Vite separately:

```bash
.venv/bin/uvicorn brosnap.api:app --app-dir backend --reload --port 8765
cd frontend && npm run dev
```

## Tests

```bash
.venv/bin/pytest
cd frontend && npm run build
```
