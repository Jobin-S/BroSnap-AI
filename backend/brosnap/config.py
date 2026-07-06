from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BROSNAP_", env_file=".env")

    data_dir: Path = Path("data")
    model_dir: Path = Path("models")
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

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir.resolve() / 'brosnap.db'}"

    def prepare(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "projects").mkdir(exist_ok=True)


settings = Settings()

