"""Builds on request, with progress.

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')
CONSTRAINT = 'uq_publication_revision_version'


def _recreate_for_sqlite(*unique: str) -> None:
    """SQLite cannot alter a constraint. Its rows are only a cache of files, so
    the local database simply builds them again."""
    op.drop_table('publication', schema='kb')
    op.create_table('publication',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('revision_id', sa.Integer(), nullable=False),
    sa.Column('generator_version', sa.Integer(), nullable=False),
    sa.Column('generation', sa.Integer(), server_default='0', nullable=False),
    sa.Column('force', sa.Boolean(), server_default=sa.false(), nullable=False),
    sa.Column('progress', JSON, server_default='{}', nullable=False),
    sa.Column('status', sa.Enum('queued', 'running', 'done', 'failed', name='kb_job_status', native_enum=False, length=32), nullable=False),
    sa.Column('manifest', JSON, nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['revision_id'], ['kb.revision.id'], name=op.f('fk_publication_revision_id_revision')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_publication')),
    sa.UniqueConstraint(*unique, name=CONSTRAINT),
    schema='kb'
    )
    op.create_index(op.f('ix_kb_publication_status'), 'publication', ['status'], unique=False, schema='kb')


def upgrade() -> None:
    columns = ['revision_id', 'generator_version', 'generation']
    if op.get_bind().dialect.name == 'sqlite':
        _recreate_for_sqlite(*columns)
        return
    op.add_column('publication', sa.Column('generation', sa.Integer(), server_default='0', nullable=False), schema='kb')
    op.add_column('publication', sa.Column('force', sa.Boolean(), server_default=sa.false(), nullable=False), schema='kb')
    op.add_column('publication', sa.Column('progress', JSON, server_default='{}', nullable=False), schema='kb')
    op.drop_constraint(CONSTRAINT, 'publication', schema='kb', type_='unique')
    op.create_unique_constraint(CONSTRAINT, 'publication', columns, schema='kb')


def downgrade() -> None:
    if op.get_bind().dialect.name == 'sqlite':
        op.drop_table('publication', schema='kb')
        return
    # Requested rebuilds would break the narrower constraint.
    op.execute("DELETE FROM kb.publication WHERE generation > 0")
    op.drop_constraint(CONSTRAINT, 'publication', schema='kb', type_='unique')
    op.create_unique_constraint(CONSTRAINT, 'publication', ['revision_id', 'generator_version'], schema='kb')
    op.drop_column('publication', 'progress', schema='kb')
    op.drop_column('publication', 'force', schema='kb')
    op.drop_column('publication', 'generation', schema='kb')
