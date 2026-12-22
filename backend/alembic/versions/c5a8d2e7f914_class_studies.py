"""What a class studies: its decks, and the lessons of each it covers

Revision ID: c5a8d2e7f914
Revises: b7d1e4f8a350
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'c5a8d2e7f914'
down_revision: Union[str, None] = 'b7d1e4f8a350'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'classroom_studies',
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('lesson_keys', postgresql.JSONB(none_as_null=True), nullable=True),
        sa.ForeignKeyConstraint(
            ['classroom_id'], ['classrooms.id'], name=op.f('fk_classroom_studies_classroom_id_classrooms'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['deck_id'], ['decks.id'], name=op.f('fk_classroom_studies_deck_id_decks'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('classroom_id', 'deck_id', name=op.f('pk_classroom_studies')),
    )
    op.create_index(op.f('ix_classroom_studies_deck_id'), 'classroom_studies', ['deck_id'])


def downgrade() -> None:
    op.drop_index(op.f('ix_classroom_studies_deck_id'), table_name='classroom_studies')
    op.drop_table('classroom_studies')
