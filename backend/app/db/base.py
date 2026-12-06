"""Declarative base. Column conventions are shared via :mod:`common.models`."""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

from common.models import NAMING_CONVENTION, TimestampMixin, utcnow

__all__ = ["Base", "NAMING_CONVENTION", "TimestampMixin", "utcnow"]


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
