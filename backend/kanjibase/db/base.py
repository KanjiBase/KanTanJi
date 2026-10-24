"""Declarative base for the ``kb`` schema.

Column conventions come from :mod:`common.models`. SQLite (the test suite) has
no schemas, so the engine maps ``kb`` to the default one there.
"""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

from common.models import NAMING_CONVENTION, JsonType, TimestampMixin, utcnow
from kanjibase.core.config import DB_SCHEMA

__all__ = ["Base", "JsonType", "NAMING_CONVENTION", "TimestampMixin", "utcnow"]


class Base(DeclarativeBase):
    metadata = MetaData(schema=DB_SCHEMA, naming_convention=NAMING_CONVENTION)
