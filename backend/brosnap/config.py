from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .runtime import DEFAULT_MODEL_DOWNLOAD_URL, default_data_dir, prepare_runtime_dirs


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BROSNAP_", env_file=".env")

    packaged: bool = False
    data_dir: Path | None = None
    model_dir: Path | None = None
    bundled_model_dir: Path | None = None
    model_download_url: str | None = DEFAULT_MODEL_DOWNLOAD_URL
    model_download_sha256: str | None = None
    api_token: str | None = None
    host: str = "127.0.0.1"
    port: int = 8765
    face_model: str = "buffalo_l"
    min_face_width: int = 80
    min_detection_confidence: float = 0.75
    min_blur_score: float = 35.0
    min_brightness: float = 25.0
    max_brightness: float = 235.0
    cluster_eps: float = 0.38
    cluster_min_samples: int = 2

    @model_validator(mode="after")
    def resolve_runtime_paths(self):
        if self.data_dir is None:
            self.data_dir = default_data_dir(self.packaged)
        if self.model_dir is None:
            self.model_dir = self.data_dir / "models"
        return self

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    @property
    def database_path(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir.resolve() / "brosnap.db"

    def prepare(self) -> None:
        assert self.data_dir is not None and self.model_dir is not None
        prepare_runtime_dirs(self.data_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
