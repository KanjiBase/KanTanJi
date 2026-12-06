"""Offline-first sync: receipts, client ids for garden items, offline homework

Three changes, all in support of `POST /sync`:

* `sync_receipts` remembers every operation a device has sent, keyed by the
  id the device generated, so sending it again is answered from the receipt
  instead of being applied twice.
* `garden_items.client_id` lets a queued "move" or "remove" name an item that
  was placed offline, before the server had given it an id.
* `assignment_submissions.completed_offline` and `.synced_at` mark homework
  done without a connection. Existing rows were all handed in online, so the
  flag is backfilled to false by its server default.

Revision ID: d5e2a8f0b913
Revises: c91f3b2d47a8
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'd5e2a8f0b913'
down_revision: Union[str, None] = 'c91f3b2d47a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'sync_receipts',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('op_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('client_created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'],
            ['users.id'],
            name=op.f('fk_sync_receipts_user_id_users'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('user_id', 'op_id', name=op.f('pk_sync_receipts')),
    )

    op.add_column('garden_items', sa.Column('client_id', sa.Uuid(), nullable=True))
    # NULLs never collide in a Postgres unique constraint, so every item placed
    # online (no client id) is unaffected.
    op.create_unique_constraint(
        'uq_garden_items_user_id_client_id', 'garden_items', ['user_id', 'client_id']
    )

    op.add_column(
        'assignment_submissions',
        sa.Column(
            'completed_offline',
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        'assignment_submissions',
        sa.Column('synced_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('assignment_submissions', 'synced_at')
    op.drop_column('assignment_submissions', 'completed_offline')
    op.drop_constraint('uq_garden_items_user_id_client_id', 'garden_items', type_='unique')
    op.drop_column('garden_items', 'client_id')
    op.drop_table('sync_receipts')
