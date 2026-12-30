"""Every answer names the item it was about and the skill it trained

``item`` is the same for a KanjiBase word in every deck (``word:<entity id>``);
a word of one's own goes by its row. A test's questions are about no item, so
both stay null there. ``self_graded`` is for exercises the learner marks
themselves; none exist yet.

The skills are written out as they are today, so running this later gives the
same result whatever the exercises have become.

Revision ID: b7d1e4f8a350
Revises: f3a9c6d1b728
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b7d1e4f8a350'
down_revision: Union[str, None] = 'f3a9c6d1b728'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('answer_events', sa.Column('item', sa.Text(), nullable=True))
    op.add_column('answer_events', sa.Column('skill', sa.String(length=16), nullable=True))
    op.add_column(
        'answer_events',
        sa.Column('self_graded', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute(
        """
        UPDATE answer_events
        SET item = 'word:' || coalesce(kb_entity_id, vocab_id::text),
            skill = CASE mode
                WHEN 'tango_to_imi' THEN 'meaning'
                WHEN 'tango_to_reading' THEN 'reading'
                WHEN 'imi_to_tango' THEN 'recall'
                WHEN 'imi_to_reading' THEN 'recall'
            END
        WHERE mode <> 'test'
        """
    )


def downgrade() -> None:
    op.drop_column('answer_events', 'self_graded')
    op.drop_column('answer_events', 'skill')
    op.drop_column('answer_events', 'item')
