"""Application configuration.

Every value can be overridden with an environment variable prefixed with
``KANTANJI_`` (for example ``KANTANJI_DATABASE_URL=...``), which is how the
Docker image is pointed at its Postgres service.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, PostgresDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.client_address import Network, trusted_networks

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
    #: Data that ships with the app: the garden catalogue (``plants.json``) and
    #: the shared test fixtures. The *library* is not here — it comes from
    #: KanjiBase.
    data_dir: Path = PROJECT_ROOT / "data"
    seed_on_startup: bool = True

    # --- the library ------------------------------------------------------
    #: The shared library is synced from KanjiBase, and only from there
    #: (``app.services.library_sync``). Off only for the test suites, which run
    #: a sync of their own against an in-process KanjiBase.
    library_sync_enabled: bool = True
    #: What the library follows: ``latest``, every merged change (built from
    #: KanjiBase's latest data, ``app.services.kanjibase_latest``), or
    #: ``release``, only what KanjiBase has tagged as a release.
    kanjibase_follow: Literal["latest", "release"] = "latest"
    #: KanjiBase's API. The default is the same server process, where the
    #: combined ``server.py`` mounts it at ``/db``.
    kanjibase_url: str = "http://localhost:8000/db/api/v1"
    #: How often to look for a new KanjiBase merge (or release), in seconds.
    kanjibase_poll_seconds: int = 900
    #: Wait this long after start-up before the first sync, so the server is
    #: already answering when it calls KanjiBase in the same process.
    kanjibase_start_delay_seconds: float = 10.0
    #: With ``kanjibase_follow = "release"`` only: only take content from a
    #: tagged release. Off, unreleased data is synced while nothing has been
    #: released yet (handy for a fresh development setup).
    kanjibase_require_release: bool = True
    #: KanjiBase's account for learners' words (a contributor called "KanTanJi
    #: learner"): they are suggested in its name. Without one, nothing is suggested.
    kanjibase_username: str = ""
    kanjibase_password: str = ""
    #: More of one learner's words than this wait for the next day.
    word_proposals_per_day: int = 20
    #: Which language's meaning fills the single ``imi`` column that older
    #: clients, the export and the Reader read. KanjiBase's primary language.
    library_primary_language: str = "cs"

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
    garden_starting_bamboo: int = 500
    #: Fraction of the price returned when a plant is dug up.
    garden_refund_ratio: float = 0.5
    #: Bamboo awarded per point scored in a practice exercise.
    bamboo_per_point: int = 10
    #: How long a quiz or a test that was started can still be finished.
    quiz_session_days: int = 7
    #: Right answers in a row multiply what practice pays: ``(in a row,
    #: multiplier)``. As JSON in the environment: ``[[3, 1.5], [6, 2], [10, 3]]``.
    combo_tiers: list[tuple[int, float]] = [(3, 1.5), (6, 2.0), (10, 3.0)]
    #: A flash card pays this whatever the learner says, for so many cards a day.
    card_bamboo: int = 5
    cards_paid_per_day: int = 20
    #: A wrong answer in practice costs this much bamboo, ``miss_penalty_step``
    #: more for each further one in a row, up to ``miss_penalty_max``. A cap
    #: equal to the first penalty makes it flat; 0 turns penalties off.
    miss_penalty: int = 5
    miss_penalty_step: int = 5
    miss_penalty_max: int = 15
    #: Scenes are free-placement, so a cap replaces the old 8×8 tile limit.
    garden_max_items: int = 120
    #: How small and how large a single item may be drawn.
    garden_min_scale: float = 0.4
    garden_max_scale: float = 2.5
    #: Go this long without practising and the garden starts to suffer.
    garden_idle_hours: int = 48
    #: Finished practice sessions needed to bring a neglected garden back.
    garden_recovery_sessions: int = 3

    # --- games (the external API, ``/api/ext``) ------------------------------
    #: Bamboo all games together may pay a learner in a day; past it, playing
    #: still teaches but pays nothing.
    game_bamboo_per_day: int = 150
    #: How long a game session can be played and finished.
    game_session_minutes: int = 120
    #: Requests one token (or signed-in account) may make a minute.
    ext_requests_per_minute: int = 240

    # --- streak chests -----------------------------------------------------
    #: Days of practice in a row that earn a chest (and again every as many).
    streak_days: int = 7
    #: A day counts once this many practices were finished without a mistake…
    streak_perfect_sessions: int = 1
    #: …or once this many were finished at ``streak_half_ratio`` or better.
    streak_half_sessions: int = 3
    streak_half_ratio: float = 0.5
    #: Practices shorter than this do not count, so a one-question round cannot
    #: keep a streak alive. 1 turns the guard off.
    streak_min_questions: int = 5
    #: How many recent practised days the garden sends the device.
    streak_history_days: int = 21

    # --- collectible cards ---------------------------------------------------
    #: Copies of one card at one rarity that combine into one copy at the next
    #: rarity. At least 2.
    card_combine_count: int = 3
    #: Right answers on words written with a kanji (practice and homework, not
    #: tests) that earn one common card of it. At least 1.
    practice_card_answers: int = 10
    #: The odds that a card from a chest is of a kanji the user has learned
    #: (memory step 1 or more): one they have no card of yet while there is one,
    #: else another copy. The rest of the time it is any kanji.
    card_learned_bias: float = 1.0
    #: Right answers in one day on words written with the day's wanted card
    #: that earn it (``app.services.card_wish``). At least 1.
    wanted_card_answers: int = 5
    #: Karuta with your own cards (``app.services.karuta``): cards taken in a
    #: round, what a finished round pays, the extra for each card taken whose
    #: kanji is known for good, and how many rounds a day are paid.
    karuta_calls: int = 10
    karuta_bamboo: int = 20
    karuta_mastered_bonus: int = 2
    karuta_rounds_paid_per_day: int = 5

    # --- text analyser ---------------------------------------------------
    max_analyze_length: int = 5000

    # --- files of classes --------------------------------------------------
    #: Private: served only through signed links, never as static files.
    class_files_dir: Path = BACKEND_ROOT / "class-files"
    class_file_max_bytes: int = 20 * 1024 * 1024
    #: All files of one teacher together.
    class_files_quota: int = 500 * 1024 * 1024

    # --- decks from Anki ---------------------------------------------------
    #: One export, media included.
    anki_max_bytes: int = 100 * 1024 * 1024
    #: Its collection, unpacked.
    anki_max_unpacked_bytes: int = 200 * 1024 * 1024

    # --- http ------------------------------------------------------------
    cors_origins: list[str] = ["*"]
    #: Proxies whose ``X-Forwarded-For`` is believed, as addresses or CIDR
    #: blocks, comma-separated (``app.core.client_address``). Loopback only by
    #: default: a private range would also trust Docker's gateway and LAN
    #: clients that reach port 8000 directly. docker-compose.yml names its
    #: nginx's fixed address.
    trusted_proxies: str = "127.0.0.0/8,::1/128"

    @field_validator("database_url")
    @classmethod
    def require_async_driver(cls, value: PostgresDsn) -> PostgresDsn:
        if value.scheme != "postgresql+asyncpg":
            raise ValueError(
                "database_url must use the postgresql+asyncpg driver, "
                f"got {value.scheme!r}"
            )
        return value

    @field_validator("trusted_proxies")
    @classmethod
    def parse_trusted_proxies(cls, value: str) -> str:
        trusted_networks(value)
        return value

    @property
    def trusted_proxy_networks(self) -> tuple[Network, ...]:
        return trusted_networks(self.trusted_proxies)

    @property
    def plants_path(self) -> Path:
        return self.data_dir / "plants.json"

    @property
    def chests_path(self) -> Path:
        """The kinds of chest: what each drops, and what it costs."""
        return self.data_dir / "chests.json"

    @property
    def card_sets_path(self) -> Path:
        """What finishing a set of cards pays."""
        return self.data_dir / "card-sets.json"

    @property
    def game_catalogs_dir(self) -> Path:
        """What each game's shop sells, one ``<app>.json`` per game."""
        return self.data_dir / "game-catalogs"

    @property
    def sync_database_url(self) -> str:
        """Alembic runs migrations synchronously."""
        return str(self.database_url).replace("+asyncpg", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
