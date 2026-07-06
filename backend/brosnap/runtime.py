from __future__ import annotations

import logging
import os
import shutil
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

EXPECTED_MODEL_FILES = (
    "1k3d68.onnx",
    "2d106det.onnx",
    "det_10g.onnx",
    "genderage.onnx",
    "w600k_r50.onnx",
)


def windows_app_data() -> Path:
    root = os.getenv("LOCALAPPDATA")
    if root:
        return Path(root) / "BroSnap"
    return Path.home() / "AppData" / "Local" / "BroSnap"


def default_data_dir(packaged: bool) -> Path:
    if packaged and sys.platform == "win32":
        return windows_app_data()
    return Path("data")


def prepare_runtime_dirs(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name in ("projects", "known_people", "logs", "cache", "temp", "models", "backups", "reports", "settings"):
        (root / name).mkdir(parents=True, exist_ok=True)


def model_missing_files(model_dir: Path) -> list[str]:
    return [name for name in EXPECTED_MODEL_FILES if not (model_dir / name).is_file()]


def provision_model(runtime_model_dir: Path, bundled_model_dir: Path | None) -> dict:
    missing = model_missing_files(runtime_model_dir)
    if not missing:
        return {"ready": True, "copied": False, "missing": []}
    if not bundled_model_dir or model_missing_files(bundled_model_dir):
        return {"ready": False, "copied": False, "missing": missing}

    staging = runtime_model_dir.with_name(f"{runtime_model_dir.name}.installing")
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(bundled_model_dir, staging)
    if model_missing_files(staging):
        shutil.rmtree(staging, ignore_errors=True)
        return {"ready": False, "copied": False, "missing": missing}
    if runtime_model_dir.exists():
        shutil.rmtree(runtime_model_dir)
    staging.replace(runtime_model_dir)
    return {"ready": True, "copied": True, "missing": []}


def configure_logging(log_dir: Path, packaged: bool) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if any(getattr(handler, "_brosnap_handler", False) for handler in root.handlers):
        return
    handler = RotatingFileHandler(log_dir / "brosnap.log", maxBytes=2_000_000, backupCount=4, encoding="utf-8")
    handler._brosnap_handler = True  # type: ignore[attr-defined]
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO if packaged else logging.DEBUG)
