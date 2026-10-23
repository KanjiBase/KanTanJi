"""Which parts of the server run, and where the data server is mounted.

    KANTANJI_SERVE_APP=true    mobile app API at /api/v1 (and its seeding)
    KANTANJI_SERVE_DATA=true   KanjiBase data server at KANTANJI_DATA_ROOT
    KANTANJI_DATA_ROOT=/db     its API is then /db/api/v1, its web UI /db/

Each part reads its own settings (``KANTANJI_*`` for the app, ``KANJIBASE_*``
for the data server); only these switches are shared.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KANTANJI_", env_file=".env", env_file_encoding="utf-8", extra="ignore")

    serve_app: bool = True
    serve_data: bool = True
    data_root: str = "/db"

    @field_validator("data_root")
    @classmethod
    def _normalise_root(cls, value: str) -> str:
        value = "/" + value.strip("/")
        if value == "/":
            raise ValueError("data_root must not be '/'; the mobile API owns the root.")
        return value

    @model_validator(mode="after")
    def _something_runs(self) -> ServerSettings:
        if not (self.serve_app or self.serve_data):
            raise ValueError("Both KANTANJI_SERVE_APP and KANTANJI_SERVE_DATA are off — nothing to serve.")
        return self


@lru_cache
def get_server_settings() -> ServerSettings:
    return ServerSettings()
