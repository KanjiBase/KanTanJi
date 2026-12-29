"""games: connecting by device code, the shop and saves

Revision ID: 2cdc751857f9
Revises: 391ca9b6affc
Create Date: 2026-12-29 13:13:27.729347
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '2cdc751857f9'
down_revision: Union[str, None] = '391ca9b6affc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('game_items',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('app', sa.String(length=32), nullable=False),
    sa.Column('item', sa.String(length=64), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_game_items_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_game_items')),
    sa.UniqueConstraint('user_id', 'app', 'item', name='uq_game_items_user_id_app_item')
    )
    op.create_table('game_receipts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('app', sa.String(length=32), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('item', sa.String(length=64), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_game_receipts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_game_receipts')),
    sa.UniqueConstraint('user_id', 'app', 'kind', 'request_id', name='uq_game_receipts_request')
    )
    op.create_table('game_saves',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('app', sa.String(length=32), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_game_saves_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'app', name=op.f('pk_game_saves'))
    )
    op.create_table('connect_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('device_code_hash', sa.String(length=64), nullable=False),
    sa.Column('user_code', sa.String(length=8), nullable=False),
    sa.Column('app', sa.String(length=32), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('scopes', postgresql.ARRAY(sa.String(length=32)), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_polled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('token_id', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['token_id'], ['personal_tokens.id'], name=op.f('fk_connect_requests_token_id_personal_tokens'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_connect_requests_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_connect_requests')),
    sa.UniqueConstraint('device_code_hash', name=op.f('uq_connect_requests_device_code_hash')),
    sa.UniqueConstraint('user_code', name=op.f('uq_connect_requests_user_code'))
    )
    op.create_index(op.f('ix_connect_requests_expires_at'), 'connect_requests', ['expires_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_connect_requests_expires_at'), table_name='connect_requests')
    op.drop_table('connect_requests')
    op.drop_table('game_saves')
    op.drop_table('game_receipts')
    op.drop_table('game_items')
