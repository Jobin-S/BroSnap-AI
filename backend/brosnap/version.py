from __future__ import annotations

import os
import sys
from pathlib import Path


def _version_candidates() -> list[Path]:
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "VERSION")
    candidates.extend([
        Path(__file__).resolve().parents[2] / "VERSION",
        Path.cwd() / "VERSION",
    ])
    return candidates


def app_version() -> str:
    configured = os.getenv("BROSNAP_VERSION")
    if configured:
        return configured.strip()
    for candidate in _version_candidates():
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8").strip()
    return "0.0.0-dev"


APP_VERSION = app_version()
