from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np

from .config import settings


@dataclass
class DetectedFace:
    bbox: tuple[int, int, int, int]
    confidence: float
    embedding: np.ndarray
    landmarks: np.ndarray | None = None
    yaw: float | None = None


class RecognitionProvider(ABC):
    @abstractmethod
    def ready(self) -> bool: ...

    @abstractmethod
    def metadata(self) -> dict: ...

    @abstractmethod
    def detect_and_embed(self, image: np.ndarray, det_size: int = 640) -> list[DetectedFace]: ...


class InsightFaceProvider(RecognitionProvider):
    """Evaluation-only provider. Models are never downloaded or redistributed by BroSnap."""

    def __init__(self) -> None:
        self._app = None
        self._error: str | None = None
        model_path = settings.model_dir / settings.face_model
        if not model_path.exists():
            self._error = f"Model pack not found at {model_path}"
            return
        try:
            from insightface.app import FaceAnalysis

            self._app = FaceAnalysis(
                name=settings.face_model,
                root=str(settings.model_dir.parent),
                providers=["CPUExecutionProvider"],
            )
            self._app.prepare(ctx_id=-1, det_size=(640, 640))
        except Exception as exc:  # model and runtime failures are reported to setup UI
            self._error = str(exc)

    def ready(self) -> bool:
        return self._app is not None

    def metadata(self) -> dict:
        return {
            "provider": "InsightFace",
            "model": settings.face_model,
            "version": "insightface-evaluation-v1",
            "ready": self.ready(),
            "error": self._error,
            "license": "Pretrained models: non-commercial research/evaluation only",
            "model_path": str(settings.model_dir / settings.face_model),
        }

    def detect_and_embed(self, image: np.ndarray, det_size: int = 640) -> list[DetectedFace]:
        if not self._app:
            raise RuntimeError(self._error or "Recognition model is not ready")
        requested_size = (det_size, det_size)
        if self._app.det_model.input_size != requested_size:
            self._app.det_model.input_size = requested_size
        results = []
        for face in self._app.get(image):
            embedding = np.asarray(face.normed_embedding, dtype=np.float32)
            results.append(
                DetectedFace(
                    bbox=tuple(int(v) for v in face.bbox),
                    confidence=float(face.det_score),
                    embedding=embedding / max(np.linalg.norm(embedding), 1e-12),
                    landmarks=np.asarray(face.kps) if face.kps is not None else None,
                    yaw=float(face.pose[1]) if getattr(face, "pose", None) is not None else None,
                )
            )
        return results


_provider: RecognitionProvider | None = None


def get_provider() -> RecognitionProvider:
    global _provider
    model_path = settings.model_dir / settings.face_model
    if _provider is None or (not _provider.ready() and model_path.exists()):
        _provider = InsightFaceProvider()
    return _provider
