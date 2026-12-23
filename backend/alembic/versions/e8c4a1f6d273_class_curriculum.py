"""A class has a curriculum of units, in place of the one list of what it studies

Revision ID: e8c4a1f6d273
Revises: d6b9e3f8a025
"""

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'e8c4a1f6d273'
down_revision: Union[str, None] = 'd6b9e3f8a025'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: By the class's language.
TITLES = {'cs': 'Co studujeme'}
TITLE = 'What we study'


def upgrade() -> None:
    op.create_table(
        'class_units',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=128), nullable=False),
        sa.Column('opening', sa.String(length=8), nullable=False),
        sa.Column('opens_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("opening IN ('now', 'at', 'later')", name=op.f('ck_class_units_opening')),
        sa.CheckConstraint("(opening = 'at') = (opens_at IS NOT NULL)", name=op.f('ck_class_units_opens_at')),
        sa.ForeignKeyConstraint(
            ['classroom_id'], ['classrooms.id'], name=op.f('fk_class_units_classroom_id_classrooms'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_class_units')),
    )
    op.create_index(op.f('ix_class_units_classroom_id'), 'class_units', ['classroom_id'])
    op.create_table(
        'class_unit_items',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('unit_id', sa.Uuid(), nullable=False),
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('deck_id', sa.Uuid(), nullable=True),
        sa.Column('lesson_keys', postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column('assignment_id', sa.Uuid(), nullable=True),
        sa.Column('test_id', sa.Uuid(), nullable=True),
        sa.Column('title', sa.String(length=128), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('url', sa.String(length=2048), nullable=True),
        sa.CheckConstraint(
            "CASE kind"
            " WHEN 'lessons' THEN deck_id IS NOT NULL AND assignment_id IS NULL AND test_id IS NULL"
            " WHEN 'homework' THEN assignment_id IS NOT NULL AND deck_id IS NULL AND test_id IS NULL"
            " WHEN 'test' THEN test_id IS NOT NULL AND deck_id IS NULL AND assignment_id IS NULL"
            " WHEN 'note' THEN deck_id IS NULL AND assignment_id IS NULL AND test_id IS NULL"
            " ELSE false END",
            name=op.f('ck_class_unit_items_kind'),
        ),
        *(
            sa.ForeignKeyConstraint(
                [column], [f'{table}.id'], name=op.f(f'fk_class_unit_items_{column}_{table}'), ondelete='CASCADE'
            )
            for column, table in (
                ('unit_id', 'class_units'),
                ('classroom_id', 'classrooms'),
                ('deck_id', 'decks'),
                ('assignment_id', 'assignments'),
                ('test_id', 'tests'),
            )
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_class_unit_items')),
        sa.UniqueConstraint('classroom_id', 'assignment_id', name=op.f('uq_class_unit_items_classroom_id')),
        sa.UniqueConstraint('classroom_id', 'test_id', name='uq_class_unit_items_classroom_id_test_id'),
    )
    for column in ('unit_id', 'deck_id', 'assignment_id', 'test_id'):
        op.create_index(op.f(f'ix_class_unit_items_{column}'), 'class_unit_items', [column])

    # What each class studied becomes one unit, open as it was.
    connection = op.get_bind()
    units: dict[uuid.UUID, uuid.UUID] = {}
    for row in connection.execute(sa.text(
        "SELECT s.classroom_id, s.deck_id, s.position, s.lesson_keys, c.meaning_language"
        " FROM classroom_studies s JOIN classrooms c ON c.id = s.classroom_id"
        " ORDER BY s.classroom_id, s.position"
    )).mappings().all():
        room = row['classroom_id']
        if room not in units:
            units[room] = uuid.uuid4()
            connection.execute(
                sa.text(
                    "INSERT INTO class_units (id, classroom_id, position, title, opening)"
                    " VALUES (:id, :room, 0, :title, 'now')"
                ),
                {'id': units[room], 'room': room, 'title': TITLES.get(row['meaning_language'], TITLE)},
            )
        connection.execute(
            sa.text(
                "INSERT INTO class_unit_items"
                " (id, unit_id, classroom_id, position, kind, deck_id, lesson_keys, title, text)"
                " VALUES (:id, :unit, :room, :position, 'lessons', :deck, CAST(:keys AS jsonb), '', '')"
            ),
            {
                'id': uuid.uuid4(), 'unit': units[room], 'room': room, 'position': row['position'],
                'deck': row['deck_id'],
                'keys': None if row['lesson_keys'] is None else json.dumps(row['lesson_keys']),
            },
        )
    op.drop_index(op.f('ix_classroom_studies_deck_id'), table_name='classroom_studies')
    op.drop_table('classroom_studies')


def downgrade() -> None:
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

    # The lessons open by now; the rest of the plan has nowhere to go.
    connection = op.get_bind()
    studies: dict[tuple, list | None] = {}
    for row in connection.execute(sa.text(
        "SELECT i.classroom_id, i.deck_id, i.lesson_keys"
        " FROM class_unit_items i JOIN class_units u ON u.id = i.unit_id"
        " WHERE i.kind = 'lessons' AND (u.opening = 'now' OR u.opens_at <= now())"
        " ORDER BY i.classroom_id, u.position, i.position"
    )).mappings().all():
        key, taught = (row['classroom_id'], row['deck_id']), row['lesson_keys']
        if key not in studies:
            studies[key] = taught
        elif studies[key] is not None:
            studies[key] = None if taught is None else list(dict.fromkeys(studies[key] + taught))
    for position, ((room, deck), keys) in enumerate(studies.items()):
        connection.execute(
            sa.text(
                "INSERT INTO classroom_studies (classroom_id, deck_id, position, lesson_keys)"
                " VALUES (:room, :deck, :position, CAST(:keys AS jsonb))"
            ),
            {'room': room, 'deck': deck, 'position': position, 'keys': None if keys is None else json.dumps(keys)},
        )
    op.drop_table('class_unit_items')
    op.drop_table('class_units')
