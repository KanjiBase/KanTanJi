"""Units hold steps, which keep their settings by kind; a class follows an ordering

Revision ID: a7d2c5e90b41
Revises: e8c4a1f6d273
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'a7d2c5e90b41'
down_revision: Union[str, None] = 'e8c4a1f6d273'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD, NEW = 'class_unit_items', 'steps'
REFERENCES = (
    ('unit_id', 'class_units'),
    ('classroom_id', 'classrooms'),
    ('deck_id', 'decks'),
    ('assignment_id', 'assignments'),
    ('test_id', 'tests'),
)
KIND = (
    "CASE kind"
    " WHEN '{exercise}' THEN deck_id IS NOT NULL AND assignment_id IS NULL AND test_id IS NULL"
    " WHEN 'homework' THEN assignment_id IS NOT NULL AND deck_id IS NULL AND test_id IS NULL"
    " WHEN 'test' THEN test_id IS NOT NULL AND deck_id IS NULL AND assignment_id IS NULL"
    "{others}"
)


def _rename(old: str, new: str) -> None:
    op.rename_table(old, new)
    for name in (
        'pk_{}',
        *(f'fk_{{}}_{column}_{table}' for column, table in REFERENCES),
        'uq_{}_classroom_id',
        'uq_{}_classroom_id_test_id',
    ):
        op.execute(f'ALTER TABLE {new} RENAME CONSTRAINT {name.format(old)} TO {name.format(new)}')
    for column in ('unit_id', 'deck_id', 'assignment_id', 'test_id'):
        op.execute(f'ALTER INDEX ix_{old}_{column} RENAME TO ix_{new}_{column}')


def upgrade() -> None:
    op.drop_constraint(op.f('ck_class_unit_items_kind'), OLD, type_='check')
    _rename(OLD, NEW)
    op.add_column(
        NEW, sa.Column('settings', postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False)
    )
    op.execute(
        "UPDATE steps SET kind = 'exercise',"
        " settings = CASE WHEN lesson_keys IS NULL THEN '{}'::jsonb"
        " ELSE jsonb_build_object('lesson_keys', lesson_keys) END"
        " WHERE kind = 'lessons'"
    )
    op.execute(
        "UPDATE steps SET settings = jsonb_strip_nulls(jsonb_build_object('text', NULLIF(text, ''), 'url', url))"
        " WHERE kind = 'note'"
    )
    op.alter_column(NEW, 'settings', server_default=None)
    op.create_check_constraint(
        op.f('ck_steps_kind'),
        NEW,
        KIND.format(
            exercise='exercise',
            others=" ELSE deck_id IS NULL AND assignment_id IS NULL AND test_id IS NULL END",
        ),
    )
    for column in ('lesson_keys', 'text', 'url'):
        op.drop_column(NEW, column)

    op.add_column('class_units', sa.Column('characters', postgresql.JSONB(none_as_null=True), nullable=True))
    op.add_column('classrooms', sa.Column('ordering_id', sa.Uuid(), nullable=True))
    op.add_column('classrooms', sa.Column('first_character', sa.String(length=2), nullable=True))
    op.add_column('classrooms', sa.Column('last_character', sa.String(length=2), nullable=True))
    op.create_index(op.f('ix_classrooms_ordering_id'), 'classrooms', ['ordering_id'])
    op.create_foreign_key(
        op.f('fk_classrooms_ordering_id_decks'), 'classrooms', 'decks', ['ordering_id'], ['id'], ondelete='SET NULL'
    )


def downgrade() -> None:
    op.drop_constraint(op.f('fk_classrooms_ordering_id_decks'), 'classrooms', type_='foreignkey')
    op.drop_index(op.f('ix_classrooms_ordering_id'), table_name='classrooms')
    for column in ('ordering_id', 'first_character', 'last_character'):
        op.drop_column('classrooms', column)
    op.drop_column('class_units', 'characters')

    op.add_column(NEW, sa.Column('lesson_keys', postgresql.JSONB(none_as_null=True), nullable=True))
    op.add_column(NEW, sa.Column('text', sa.Text(), server_default='', nullable=False))
    op.add_column(NEW, sa.Column('url', sa.String(length=2048), nullable=True))
    op.drop_constraint(op.f('ck_steps_kind'), NEW, type_='check')
    # An exercise was lessons or a whole deck: chosen characters become the
    # lessons that teach them.
    op.execute(
        "UPDATE steps s SET lesson_keys = COALESCE(s.settings -> 'lesson_keys', ("
        "  SELECT jsonb_agg(DISTINCT l.key) FROM deck_kanji dk"
        "  JOIN kanji k ON k.id = dk.kanji_id JOIN deck_lessons l ON l.id = dk.lesson_id"
        "  WHERE dk.deck_id = s.deck_id AND s.settings -> 'characters' ? k.character))"
        " WHERE kind = 'exercise'"
    )
    op.execute("UPDATE steps SET kind = 'lessons', title = '' WHERE kind = 'exercise'")
    op.execute(
        "UPDATE steps SET text = COALESCE(settings ->> 'text', ''), url = settings ->> 'url' WHERE kind = 'note'"
    )
    op.alter_column(NEW, 'text', server_default=None)
    op.drop_column(NEW, 'settings')
    _rename(NEW, OLD)
    op.create_check_constraint(
        op.f('ck_class_unit_items_kind'),
        OLD,
        KIND.format(
            exercise='lessons',
            others=(
                " WHEN 'note' THEN deck_id IS NULL AND assignment_id IS NULL AND test_id IS NULL"
                " ELSE false END"
            ),
        ),
    )
