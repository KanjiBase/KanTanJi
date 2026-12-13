"""Reviewers per content language.

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def _schema() -> str | None:
    # SQLite (tests) has no schemas, and its ALTER TABLE does not go through
    # the schema translation the other statements get.
    return None if op.get_bind().dialect.name == 'sqlite' else 'kb'


def upgrade() -> None:
    op.add_column('user', sa.Column('review_languages', JSON, server_default='[]', nullable=False), schema=_schema())


def downgrade() -> None:
    with op.batch_alter_table('user', schema=_schema()) as batch:
        batch.drop_column('review_languages')
