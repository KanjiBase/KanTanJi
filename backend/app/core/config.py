"""Application configuration.

Every value can be overridden with an environment variable prefixed with
``KANTANJI_`` (for example ``KANTANJI_DATABASE_URL=...``), which is how the
Docker image is pointed at its Postgres service.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, field_validator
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
    version: str = "0.3.0"
    api_v1_prefix: str = "/api/v1"

    # --- database --------------------------------------------------------
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://kantanji:kantanji@localhost:5432/kantanji",
        description="SQLAlchemy async URL. Must use the asyncpg driver.",
    )
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10

    # --- seed data -------------------------------------------------------
    #: JSON that ships with the app. Imported into an empty database on start-up
    #: and usable at any time through the import/export endpoints and CLI.
    data_dir: Path = PROJECT_ROOT / "data"
    seed_on_startup: bool = True

    # --- auth ------------------------------------------------------------
    secret_key: str = "dev-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "kantanji"
    jwt_audience: str = "kantanji-app"
    access_token_ttl_seconds: int = 7 * 24 * 60 * 60
    seed_demo_user: bool = True
    demo_username: str = "demo"
    demo_password: str = "demo1234"
    demo_teacher_username: str = "teacher"
    demo_teacher_password: str = "teacher1234"
    #: Seeded so the admin-only features (publishing to the shared library) are
    #: reachable without a CLI round trip. Change the password before this is
    #: exposed anywhere but localhost.
    demo_admin_username: str = "admin"
    demo_admin_password: str = "admin1234"

    # --- quiz defaults ---------------------------------------------------
    default_question_count: int = 10
    default_choice_count: int = 4
    max_question_count: int = 50

    # --- garden ----------------------------------------------------------
    garden_starting_bamboo: int = 60
    #: Fraction of the price returned when a plant is dug up.
    garden_refund_ratio: float = 0.5
    #: Bamboo awarded per point scored in a practice exercise.
    bamboo_per_point: int = 10
    #: Scenes are free-placement, so a cap replaces the old 8×8 tile limit.
    garden_max_items: int = 120
    #: How small and how large a single item may be drawn.
    garden_min_scale: float = 0.4
    garden_max_scale: float = 2.5
    #: Go this long without practising and the garden starts to suffer.
    garden_idle_hours: int = 48
    #: Finished practice sessions needed to bring a neglected garden back.
    garden_recovery_sessions: int = 3

    # --- text analyser ---------------------------------------------------
    max_analyze_length: int = 5000

    # --- http ------------------------------------------------------------
    cors_origins: list[str] = ["*"]

    @field_validator("database_url")
    @classmethod
    def require_async_driver(cls, value: PostgresDsn) -> PostgresDsn:
        if value.scheme != "postgresql+asyncpg":
            raise ValueError(
                "database_url must use the postgresql+asyncpg driver, "
                f"got {value.scheme!r}"
            )
        return value

    @property
    def decks_dir(self) -> Path:
        return self.data_dir / "decks"

    @property
    def plants_path(self) -> Path:
        return self.data_dir / "plants.json"

    @property
    def sync_database_url(self) -> str:
        """Alembic runs migrations synchronously."""
        return str(self.database_url).replace("+asyncpg", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
