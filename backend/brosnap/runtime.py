from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from hashlib import sha256
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_MODEL_DOWNLOAD_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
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


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_model_zip(zip_path: Path, staging: Path) -> None:
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(staging)
    nested = staging / "buffalo_l"
    source = nested if nested.is_dir() else staging
    if source != staging:
        flat = staging.with_name(f"{staging.name}.flat")
        if flat.exists():
            shutil.rmtree(flat)
        flat.mkdir(parents=True)
        for file in EXPECTED_MODEL_FILES:
            candidate = source / file
            if candidate.is_file():
                shutil.copy2(candidate, flat / file)
        shutil.rmtree(staging)
        flat.replace(staging)


def _download_model_archive(download_url: str, expected_sha256: str | None) -> Path:
    temp_dir = Path(tempfile.mkdtemp(prefix="brosnap-model-"))
    archive_path = temp_dir / "buffalo_l.zip"
    try:
        with urllib.request.urlopen(download_url, timeout=30) as response, archive_path.open("wb") as output:  # noqa: S310 - configured official HTTPS/file URL.
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        if expected_sha256:
            actual = _file_sha256(archive_path)
            if actual.lower() != expected_sha256.lower():
                raise RuntimeError("Downloaded model checksum did not match the expected SHA-256.")
        return archive_path
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def provision_model(
    runtime_model_dir: Path,
    bundled_model_dir: Path | None,
    download_url: str | None = DEFAULT_MODEL_DOWNLOAD_URL,
    expected_sha256: str | None = None,
) -> dict:
    missing = model_missing_files(runtime_model_dir)
    if not missing:
        return {"ready": True, "copied": False, "downloaded": False, "missing": [], "source": "existing"}

    staging = runtime_model_dir.with_name(f"{runtime_model_dir.name}.installing")
    if staging.exists():
        shutil.rmtree(staging)

    try:
        source = None
        if bundled_model_dir and not model_missing_files(bundled_model_dir):
            shutil.copytree(bundled_model_dir, staging)
            source = "bundled"
        elif download_url:
            archive_path = _download_model_archive(download_url, expected_sha256)
            staging.mkdir(parents=True, exist_ok=True)
            _extract_model_zip(archive_path, staging)
            shutil.rmtree(archive_path.parent, ignore_errors=True)
            source = "download"
        else:
            return {"ready": False, "copied": False, "downloaded": False, "missing": missing, "source": None}

        if model_missing_files(staging):
            shutil.rmtree(staging, ignore_errors=True)
            return {"ready": False, "copied": False, "downloaded": False, "missing": missing, "source": source}
        if runtime_model_dir.exists():
            shutil.rmtree(runtime_model_dir)
        staging.replace(runtime_model_dir)
        return {
            "ready": True,
            "copied": source == "bundled",
            "downloaded": source == "download",
            "missing": [],
            "source": source,
        }
    except Exception as error:
        shutil.rmtree(staging, ignore_errors=True)
        return {
            "ready": False,
            "copied": False,
            "downloaded": False,
            "missing": missing,
            "source": "download" if download_url else None,
            "error": str(error),
        }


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
