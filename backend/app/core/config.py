"""Application configuration.

Every value can be overridden with an environment variable prefixed with
``KANTANJI_`` (for example ``KANTANJI_DATA_DIR=/app/data``), which is how the
Docker image points the app at its bundled data directory.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# .../backend/app/core/config.py -> parents[2] == .../backend
BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KANTANJI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Kantanji API"
    version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"

    # --- mock "database" -------------------------------------------------
    # Swapping this for a real database means replacing the repository
    # implementations in app/repositories, nothing else.
    data_dir: Path = PROJECT_ROOT / "data"

    # --- auth ------------------------------------------------------------
    secret_key: str = "dev-only-secret-change-me"
    token_ttl_seconds: int = 7 * 24 * 60 * 60
    seed_demo_user: bool = True
    demo_username: str = "demo"
    demo_password: str = "demo1234"

    # --- quiz defaults ---------------------------------------------------
    default_question_count: int = 10
    default_choice_count: int = 4
    max_question_count: int = 50

    # --- http ------------------------------------------------------------
    cors_origins: list[str] = ["*"]

    @property
    def decks_dir(self) -> Path:
        return self.data_dir / "decks"

    @property
    def users_path(self) -> Path:
        return self.data_dir / "users.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
