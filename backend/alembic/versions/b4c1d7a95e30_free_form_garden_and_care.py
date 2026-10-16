"""Free-form garden scene, ground surfaces and the care mechanic

The 8x8 grid is gone. `garden_tiles` becomes `garden_items`, whose x/y are
fractions of the scene rather than tile indices, with a size and a paint order
on top. Existing layouts are converted rather than dropped: a tile at (3, 5) on
the old 8x8 board becomes the point at the centre of that cell.

Revision ID: b4c1d7a95e30
Revises: e84e7ac21ec7
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b4c1d7a95e30'
down_revision: Union[str, None] = 'e84e7ac21ec7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: The board size the old integer coordinates were indices into.
OLD_GRID = 8


def upgrade() -> None:
    # -- gardens: surface + the two columns the care mechanic reads ----------
    # Added with a server default because the table is populated; the default is
    # dropped straight after so the application owns the value from now on.
    op.add_column(
        'gardens',
        sa.Column('ground', sa.String(length=16), nullable=False, server_default='grass'),
    )
    op.alter_column('gardens', 'ground', server_default=None)

    op.add_column('gardens', sa.Column('last_practised_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        'gardens',
        sa.Column('care_streak', sa.Integer(), nullable=False, server_default='0'),
    )
    op.alter_column('gardens', 'care_streak', server_default=None)

    # Nobody's garden should be wilted the moment they upgrade: existing players
    # start thriving, with the idle clock running from now.
    op.execute("UPDATE gardens SET last_practised_at = now(), care_streak = 3")

    # -- garden_tiles -> garden_items ----------------------------------------
    op.drop_constraint('uq_garden_tiles_user_id_x_y', 'garden_tiles', type_='unique')
    op.drop_index('ix_garden_tiles_user_id', table_name='garden_tiles')
    op.rename_table('garden_tiles', 'garden_items')

    # `postgresql_using` is what converts the data in place. Without it the cast
    # from integer to double precision would keep 3 as 3.0 — off the scene,
    # which only holds 0..1 — instead of as the centre of the old cell.
    op.alter_column(
        'garden_items',
        'x',
        type_=sa.Float(),
        existing_type=sa.Integer(),
        existing_nullable=False,
        postgresql_using=f'(x + 0.5) / {OLD_GRID}.0',
    )
    op.alter_column(
        'garden_items',
        'y',
        type_=sa.Float(),
        existing_type=sa.Integer(),
        existing_nullable=False,
        postgresql_using=f'(y + 0.5) / {OLD_GRID}.0',
    )

    op.add_column(
        'garden_items',
        sa.Column('scale', sa.Float(), nullable=False, server_default='1.0'),
    )
    op.alter_column('garden_items', 'scale', server_default=None)
    op.add_column(
        'garden_items',
        sa.Column('z', sa.Integer(), nullable=False, server_default='0'),
    )
    op.alter_column('garden_items', 'z', server_default=None)
    # Give converted rows a stable stacking order instead of all-zero, so the
    # first thing anyone does is not fighting a pile of ties.
    op.execute('UPDATE garden_items SET z = id')

    op.create_index(op.f('ix_garden_items_user_id'), 'garden_items', ['user_id'], unique=False)

    # Postgres keeps the old auto-generated names for the constraints that came
    # with the table, which makes a later migration's life confusing.
    op.execute('ALTER TABLE garden_items RENAME CONSTRAINT pk_garden_tiles TO pk_garden_items')
    op.execute(
        'ALTER TABLE garden_items '
        'RENAME CONSTRAINT fk_garden_tiles_plant_id_plants TO fk_garden_items_plant_id_plants'
    )
    op.execute(
        'ALTER TABLE garden_items '
        'RENAME CONSTRAINT fk_garden_tiles_user_id_gardens TO fk_garden_items_user_id_gardens'
    )
    op.execute('ALTER SEQUENCE garden_tiles_id_seq RENAME TO garden_items_id_seq')


def downgrade() -> None:
    op.execute('ALTER SEQUENCE garden_items_id_seq RENAME TO garden_tiles_id_seq')
    op.execute(
        'ALTER TABLE garden_items '
        'RENAME CONSTRAINT fk_garden_items_user_id_gardens TO fk_garden_tiles_user_id_gardens'
    )
    op.execute(
        'ALTER TABLE garden_items '
        'RENAME CONSTRAINT fk_garden_items_plant_id_plants TO fk_garden_tiles_plant_id_plants'
    )
    op.execute('ALTER TABLE garden_items RENAME CONSTRAINT pk_garden_items TO pk_garden_tiles')
    op.drop_index(op.f('ix_garden_items_user_id'), table_name='garden_items')

    op.drop_column('garden_items', 'z')
    op.drop_column('garden_items', 'scale')

    # Going back to a grid loses precision — several free-placed items can land
    # on the same cell. Deduplicate first, keeping the newest, or the unique
    # constraint below cannot be recreated.
    op.execute(
        f'UPDATE garden_items SET x = floor(x * {OLD_GRID}), y = floor(y * {OLD_GRID})'
    )
    op.alter_column(
        'garden_items',
        'x',
        type_=sa.Integer(),
        existing_type=sa.Float(),
        existing_nullable=False,
        postgresql_using='x::integer',
    )
    op.alter_column(
        'garden_items',
        'y',
        type_=sa.Integer(),
        existing_type=sa.Float(),
        existing_nullable=False,
        postgresql_using='y::integer',
    )
    op.execute(
        'DELETE FROM garden_items a USING garden_items b '
        'WHERE a.id < b.id AND a.user_id = b.user_id AND a.x = b.x AND a.y = b.y'
    )

    op.rename_table('garden_items', 'garden_tiles')
    op.create_index(op.f('ix_garden_tiles_user_id'), 'garden_tiles', ['user_id'], unique=False)
    op.create_unique_constraint(
        'uq_garden_tiles_user_id_x_y', 'garden_tiles', ['user_id', 'x', 'y']
    )

    op.drop_column('gardens', 'care_streak')
    op.drop_column('gardens', 'last_practised_at')
    op.drop_column('gardens', 'ground')
