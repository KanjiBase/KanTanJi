"""Initial KanjiBase schema: content, history, proposals, jobs.

Revision ID: 0001
Revises:
Create Date: 2026-10-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE SCHEMA IF NOT EXISTS kb")
    op.create_table('user',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('display_name', sa.String(length=128), nullable=False),
    sa.Column('email', sa.String(length=256), nullable=True),
    sa.Column('password_hash', sa.String(length=256), nullable=False),
    sa.Column('role', sa.Enum('contributor', 'reviewer', 'admin', name='kb_user_role', native_enum=False, length=32), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user')),
    sa.UniqueConstraint('username', name=op.f('uq_user_username')),
    schema='kb'
    )
    op.create_table('job',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('kind', sa.String(length=32), nullable=False),
    sa.Column('params', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('revision_id', sa.Integer(), nullable=False),
    sa.Column('cache_key', sa.String(length=64), nullable=False),
    sa.Column('status', sa.Enum('queued', 'running', 'done', 'failed', name='kb_job_status', native_enum=False, length=32), nullable=False),
    sa.Column('result_file', sa.String(length=512), nullable=True),
    sa.Column('result_name', sa.String(length=256), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('requested_by_id', sa.String(length=36), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['requested_by_id'], ['kb.user.id'], name=op.f('fk_job_requested_by_id_user'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_job')),
    sa.UniqueConstraint('cache_key', name='uq_job_cache_key'),
    schema='kb'
    )
    op.create_table('revision',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('author_id', sa.String(length=36), nullable=True),
    sa.Column('proposer', sa.String(length=128), nullable=False),
    sa.Column('proposal_id', sa.Integer(), nullable=True),
    sa.Column('change_count', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['author_id'], ['kb.user.id'], name=op.f('fk_revision_author_id_user'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_revision')),
    schema='kb'
    )
    op.create_table('suppression',
    sa.Column('finding_id', sa.String(length=16), nullable=False),
    sa.Column('rule', sa.String(length=64), nullable=False),
    sa.Column('entity_id', sa.String(length=36), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('created_by_id', sa.String(length=36), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['kb.user.id'], name=op.f('fk_suppression_created_by_id_user'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('finding_id', name=op.f('pk_suppression')),
    schema='kb'
    )
    op.create_table('entity',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('type', sa.String(length=16), nullable=False),
    sa.Column('key', sa.String(length=256), nullable=False),
    sa.Column('parent', sa.String(length=16), nullable=True),
    sa.Column('data', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('revision_id', sa.Integer(), nullable=False),
    sa.Column('created_revision_id', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_revision_id'], ['kb.revision.id'], name=op.f('fk_entity_created_revision_id_revision')),
    sa.ForeignKeyConstraint(['revision_id'], ['kb.revision.id'], name=op.f('fk_entity_revision_id_revision')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_entity')),
    schema='kb'
    )
    op.create_table('entity_version',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('revision_id', sa.Integer(), nullable=False),
    sa.Column('entity_id', sa.String(length=36), nullable=False),
    sa.Column('entity_type', sa.String(length=16), nullable=False),
    sa.Column('key', sa.String(length=256), nullable=False),
    sa.Column('op', sa.Enum('create', 'update', 'delete', name='kb_change_op', native_enum=False, length=32), nullable=False),
    sa.Column('data', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.ForeignKeyConstraint(['revision_id'], ['kb.revision.id'], name=op.f('fk_entity_version_revision_id_revision')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_entity_version')),
    schema='kb'
    )
    op.create_table('proposal',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('title', sa.String(length=256), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('status', sa.Enum('open', 'changes_requested', 'merged', 'rejected', 'withdrawn', name='kb_proposal_status', native_enum=False, length=32), nullable=False),
    sa.Column('source', sa.Enum('web', 'csv', 'sheets', 'autofix', 'api', name='kb_proposal_source', native_enum=False, length=32), nullable=False),
    sa.Column('author_id', sa.String(length=36), nullable=True),
    sa.Column('author_name', sa.String(length=128), nullable=False),
    sa.Column('author_email', sa.String(length=256), nullable=True),
    sa.Column('client_fingerprint', sa.String(length=32), nullable=True),
    sa.Column('ip_fingerprint', sa.String(length=32), nullable=True),
    sa.Column('base_revision_id', sa.Integer(), nullable=True),
    sa.Column('merged_revision_id', sa.Integer(), nullable=True),
    sa.Column('resolved_by_id', sa.String(length=36), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('check_summary', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['author_id'], ['kb.user.id'], name=op.f('fk_proposal_author_id_user'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['base_revision_id'], ['kb.revision.id'], name=op.f('fk_proposal_base_revision_id_revision')),
    sa.ForeignKeyConstraint(['merged_revision_id'], ['kb.revision.id'], name=op.f('fk_proposal_merged_revision_id_revision')),
    sa.ForeignKeyConstraint(['resolved_by_id'], ['kb.user.id'], name=op.f('fk_proposal_resolved_by_id_user'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_proposal')),
    schema='kb'
    )
    op.create_table('release',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('tag', sa.String(length=64), nullable=False),
    sa.Column('revision_id', sa.Integer(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('created_by_id', sa.String(length=36), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['kb.user.id'], name=op.f('fk_release_created_by_id_user'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['revision_id'], ['kb.revision.id'], name=op.f('fk_release_revision_id_revision')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_release')),
    sa.UniqueConstraint('tag', name=op.f('uq_release_tag')),
    schema='kb'
    )
    op.create_table('proposal_change',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('proposal_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('entity_type', sa.String(length=16), nullable=False),
    sa.Column('entity_id', sa.String(length=36), nullable=False),
    sa.Column('op', sa.Enum('create', 'update', 'delete', name='kb_change_op', native_enum=False, length=32), nullable=False),
    sa.Column('base', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('data', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('status', sa.Enum('pending', 'accepted', 'rejected', name='kb_change_status', native_enum=False, length=32), nullable=False),
    sa.ForeignKeyConstraint(['proposal_id'], ['kb.proposal.id'], name=op.f('fk_proposal_change_proposal_id_proposal'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_proposal_change')),
    schema='kb'
    )
    op.create_table('proposal_comment',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('proposal_id', sa.Integer(), nullable=False),
    sa.Column('change_id', sa.Integer(), nullable=True),
    sa.Column('author_id', sa.String(length=36), nullable=True),
    sa.Column('author_name', sa.String(length=128), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['author_id'], ['kb.user.id'], name=op.f('fk_proposal_comment_author_id_user'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['change_id'], ['kb.proposal_change.id'], name=op.f('fk_proposal_comment_change_id_proposal_change'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['proposal_id'], ['kb.proposal.id'], name=op.f('fk_proposal_comment_proposal_id_proposal'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_proposal_comment')),
    schema='kb'
    )
    op.create_index(op.f('ix_kb_job_status'), 'job', ['status'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_suppression_entity_id'), 'suppression', ['entity_id'], unique=False, schema='kb')
    op.create_index('ix_entity_type_key', 'entity', ['type', 'key'], unique=False, schema='kb')
    op.create_index('ix_entity_type_parent', 'entity', ['type', 'parent'], unique=False, schema='kb')
    op.create_index('ix_entity_version_entity', 'entity_version', ['entity_id', 'revision_id'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_entity_version_revision_id'), 'entity_version', ['revision_id'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_proposal_author_id'), 'proposal', ['author_id'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_proposal_client_fingerprint'), 'proposal', ['client_fingerprint'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_proposal_status'), 'proposal', ['status'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_proposal_change_entity_id'), 'proposal_change', ['entity_id'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_proposal_change_proposal_id'), 'proposal_change', ['proposal_id'], unique=False, schema='kb')
    op.create_index(op.f('ix_kb_proposal_comment_proposal_id'), 'proposal_comment', ['proposal_id'], unique=False, schema='kb')


def downgrade() -> None:
    op.drop_table('proposal_comment', schema='kb')
    op.drop_table('proposal_change', schema='kb')
    op.drop_table('release', schema='kb')
    op.drop_table('proposal', schema='kb')
    op.drop_table('entity_version', schema='kb')
    op.drop_table('entity', schema='kb')
    op.drop_table('suppression', schema='kb')
    op.drop_table('revision', schema='kb')
    op.drop_table('job', schema='kb')
    op.drop_table('user', schema='kb')
