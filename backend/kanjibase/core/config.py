"""KanjiBase configuration.

Every value can be overridden with an environment variable prefixed with
``KANJIBASE_`` (for example ``KANJIBASE_DATABASE_URL=...``). The prefix is
deliberately different from the mobile API's ``KANTANJI_`` so both parts of the
server can share one environment without stepping on each other. Without its
own database URL, KanjiBase uses the mobile API's (``KANTANJI_DATABASE_URL``),
in its own ``kb`` schema.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import os
import re

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# .../backend/kanjibase/core/config.py -> parents[3] == repository root
REPO_ROOT = Path(__file__).resolve().parents[3]
#: Non-Python parts of KanjiBase: reference data and the web UI.
KANJIBASE_ROOT = REPO_ROOT / "kanjibase"
DEFAULT_DATABASE_URL = "postgresql+asyncpg://kantanji:kantanji@localhost:5432/kantanji"

#: Postgres schema that owns every KanjiBase table. The mobile backend lives in
#: ``public``; nothing here reads or writes it.
DB_SCHEMA = "kb"

#: Taken by the API and the web UI, so not available for ``downloads_path``.
RESERVED_PATHS = frozenset(
    {
        "api", "assets", "build", "catalog", "collections", "entity", "health", "history",
        "import", "kanji", "login", "orderings", "proposals", "users",
    }
)


#: Language codes stored with translations (``entity.parent`` holds at most 16 characters).
LANGUAGE_CODE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KANJIBASE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "KanjiBase"
    version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    #: Path the data server is mounted under in the combined server ("/db");
    #: used for links handed to clients. Set by ``server.py``.
    public_root: str = ""

    # --- database --------------------------------------------------------
    database_url: str = Field(
        default="",
        description="SQLAlchemy async URL (postgresql+asyncpg, or sqlite+aiosqlite for tests). "
        "Empty: the mobile API's KANTANJI_DATABASE_URL.",
    )
    db_echo: bool = False

    # --- files -----------------------------------------------------------
    #: Bundled reference data (KANJIDIC2, JMdict extracts, radicals, fonts).
    data_dir: Path = KANJIBASE_ROOT / "data"
    #: Uploaded asset files and generated packs.
    storage_dir: Path = KANJIBASE_ROOT / "storage"
    #: Built web UI. Served at ``/`` when the directory exists.
    web_dist_dir: Path = KANJIBASE_ROOT / "web" / "dist"
    max_upload_bytes: int = 10 * 1024 * 1024

    # --- auth ------------------------------------------------------------
    secret_key: str = "dev-only-kanjibase-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "kanjibase"
    jwt_audience: str = "kanjibase-web"
    access_token_ttl_seconds: int = 7 * 24 * 60 * 60
    #: Bootstrap admin, like Keycloak's ``KEYCLOAK_ADMIN``: created on start-up
    #: when no account with this username exists. The password is only the
    #: initial one — change it in the UI; later starts never overwrite it.
    #: Without a password no admin is created.
    admin_username: str = "admin"
    admin_password: str = ""

    #: Anyone may create a contributor account. Contributors can propose (like
    #: anonymous visitors) but their proposals are attributed and listed first.
    open_registration: bool = True

    # --- limits ----------------------------------------------------------
    # Safety nets against floods. Guests are counted per browser and per IP
    # address, contributors per account; reviewers and admins are exempt.
    # 0 turns a limit off.
    #: Proposals opened per hour.
    anonymous_proposals_per_hour: int = 20
    contributor_proposals_per_hour: int = 100
    #: Proposals waiting for review at once.
    anonymous_open_proposals: int = 10
    contributor_open_proposals: int = 50
    #: Changes in one proposal.
    anonymous_proposal_changes: int = 100
    contributor_proposal_changes: int = 1000
    #: Kanji in one pack a guest may build (PDFs are much costlier).
    anonymous_pack_kanji: int = 300
    anonymous_pdf_kanji: int = 100
    #: Build budget per hour, in points; a PDF costs most (see ``BUILD_COST``).
    #: Packs someone else already built are free.
    anonymous_build_points_per_hour: int = 30
    contributor_build_points_per_hour: int = 200

    # --- generation ------------------------------------------------------
    #: Build packs inside the web process. Turn off when running ``kanjibase worker``.
    inline_jobs: bool = True

    # --- public downloads ------------------------------------------------
    #: First path segment of the permanent links, after ``public_root``.
    downloads_path: str = "data"
    #: Keep the downloads built. Runs with the jobs: in the web process, or in
    #: ``kanjibase worker`` when ``inline_jobs`` is off.
    publish_enabled: bool = True
    publish_poll_seconds: int = 60
    #: A build silent for this long has died, and another one takes over.
    publish_stale_minutes: int = 5
    #: Each file is built by a process of its own, within these limits. One that
    #: exceeds them only loses its own link.
    publish_file_timeout_seconds: int = 900
    #: Retry files that failed in the last build, this long after it.
    publish_retry_minutes: int = 60
    publish_file_memory_mb: int = 2560
    #: Percent of an ordering's kanji and words that need a meaning in a language
    #: before its downloads are published in that language. Below it, the
    #: Downloads page shows how far the ordering is, and no files.
    publish_min_coverage: float = Field(80.0, ge=0, le=100)

    # --- content ---------------------------------------------------------
    #: Language every entry must have a meaning in; others are optional.
    primary_language: str = "cs"
    #: Languages entries are translated into, as a JSON list in the environment
    #: (``KANJIBASE_LANGUAGES='["cs","en","hr"]'``). Editors offer these, in this order.
    languages: list[str] = ["cs", "en", "hr"]

    # --- http ------------------------------------------------------------
    cors_origins: list[str] = ["*"]

    @model_validator(mode="after")
    def _shared_database(self) -> "Settings":
        if not self.database_url:
            self.database_url = os.environ.get("KANTANJI_DATABASE_URL") or DEFAULT_DATABASE_URL
        return self

    @model_validator(mode="after")
    def _primary_is_a_language(self) -> "Settings":
        bad = [lang for lang in self.languages if not LANGUAGE_CODE.fullmatch(lang)]
        if bad:
            raise ValueError(f"KANJIBASE_LANGUAGES has invalid language codes {bad} (expected e.g. cs, en, pt-BR).")
        if self.primary_language not in self.languages:
            raise ValueError(
                f"KANJIBASE_PRIMARY_LANGUAGE {self.primary_language!r} is not one of KANJIBASE_LANGUAGES {self.languages}."
            )
        return self

    @model_validator(mode="after")
    def _free_downloads_path(self) -> "Settings":
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.downloads_path) or self.downloads_path in RESERVED_PATHS:
            raise ValueError(f"KANJIBASE_DOWNLOADS_PATH {self.downloads_path!r} is not a free path segment.")
        return self

    @property
    def api_root(self) -> str:
        """Public path of the API, e.g. ``/db/api/v1``."""
        return f"{self.public_root}{self.api_v1_prefix}"

    @property
    def downloads_root(self) -> str:
        """Public path of the permanent links, e.g. ``/db/data``."""
        return f"{self.public_root}/{self.downloads_path}"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def sync_database_url(self) -> str:
        """Alembic runs migrations synchronously."""
        return self.database_url.replace("+asyncpg", "").replace("+aiosqlite", "")

    @property
    def external_dir(self) -> Path:
        return self.data_dir / "external"


@lru_cache
def get_settings() -> Settings:
    return Settings()
