"""Custom decks from several sources, kana sections, and a deck's own kanji data

* **A deck's own kanji data.** ``deck_kanji`` gains nullable ``kunyomi``,
  ``onyomi`` and ``meanings``. A personal import keeps its readings there
  instead of overwriting the shared ``kanji`` row, which is KanjiBase's and is
  written only by the library sync. Null means "use the shared row".
* **Kana sections.** ``deck_kanji.kanji_id`` becomes nullable: the row with no
  kanji holds a deck's words written without kanji. A partial unique index
  allows one per deck. Personal decks that filed such words under a stand-in
  kanji (かな, as KanjiBase's kana block calls it, or 𱁬 from the old trial
  branch) are converted, and the stand-in kanji rows deleted.
* **Several sources.** ``decks.source_deck_id`` becomes the ``deck_sources``
  table, and ``deck_selected_kanji`` (a *global* kanji id, ambiguous once two
  sources teach the same kanji) becomes ``deck_selected_entries`` (a
  ``deck_kanji`` id, which belongs to exactly one deck). Selections whose kanji
  has left the source are dropped; they already selected nothing.
* **Guards, as triggers**, so they hold whatever writes the rows:
  - only a custom deck has sources, and only a library or personal deck is
    one, so references are one level deep and can never loop;
  - a custom deck left with no sources is deleted, as one whose only source
    was deleted always has been. Deferred to commit, so replacing a deck's
    sources within a transaction does not delete it half-way.

Downgrade loses data: a custom deck keeps only its first source (and is
deleted if it has none), kana sections and their words are deleted, and a
deck's own readings and meanings are dropped.

Revision ID: b7e3c9d15a24
Revises: a6d2f8c41e93
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'b7e3c9d15a24'
down_revision: Union[str, None] = 'a6d2f8c41e93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Characters that stood in for "no kanji" before kana sections existed.
STAND_INS = "('かな', U&'\\+03106C')"


def upgrade() -> None:
    # -- a deck's own kanji data, and the kana section --------------------
    op.add_column('deck_kanji', sa.Column('kunyomi', postgresql.JSONB(), nullable=True))
    op.add_column('deck_kanji', sa.Column('onyomi', postgresql.JSONB(), nullable=True))
    op.add_column('deck_kanji', sa.Column('meanings', postgresql.JSONB(), nullable=True))
    op.alter_column('deck_kanji', 'kanji_id', existing_type=sa.Integer(), nullable=True)
    # A personal deck's kanji that no library course teaches got its readings
    # from an import — the shared row is all it had. They become the deck's
    # own, so it keeps showing them. Kanji the library teaches show KanjiBase's
    # from now on (an import used to overwrite those, which is the bug fixed
    # here).
    op.execute(
        """
        UPDATE deck_kanji dk SET kunyomi = k.kunyomi, onyomi = k.onyomi
        FROM kanji k, decks d
        WHERE k.id = dk.kanji_id AND d.id = dk.deck_id AND d.kind = 'personal'
          AND (jsonb_array_length(k.kunyomi) > 0 OR jsonb_array_length(k.onyomi) > 0)
          AND NOT EXISTS (
              SELECT 1 FROM deck_kanji ldk JOIN decks ld ON ld.id = ldk.deck_id
              WHERE ldk.kanji_id = k.id AND ld.kind = 'library'
          )
        """
    )

    # -- sources ----------------------------------------------------------
    op.create_table(
        'deck_sources',
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('source_deck_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.CheckConstraint('deck_id <> source_deck_id', name=op.f('ck_deck_sources_not_own_source')),
        sa.ForeignKeyConstraint(
            ['deck_id'], ['decks.id'], name=op.f('fk_deck_sources_deck_id_decks'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['source_deck_id'],
            ['decks.id'],
            name=op.f('fk_deck_sources_source_deck_id_decks'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('deck_id', 'source_deck_id', name=op.f('pk_deck_sources')),
    )
    op.create_index(
        op.f('ix_deck_sources_source_deck_id'), 'deck_sources', ['source_deck_id'], unique=False
    )
    op.execute(
        "INSERT INTO deck_sources (deck_id, source_deck_id, position) "
        "SELECT id, source_deck_id, 0 FROM decks "
        "WHERE kind = 'custom' AND source_deck_id IS NOT NULL"
    )

    # -- selections: global kanji id -> the source's deck_kanji row ------
    op.create_table(
        'deck_selected_entries',
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('deck_kanji_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['deck_id'],
            ['decks.id'],
            name=op.f('fk_deck_selected_entries_deck_id_decks'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['deck_kanji_id'],
            ['deck_kanji.id'],
            name=op.f('fk_deck_selected_entries_deck_kanji_id_deck_kanji'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('deck_id', 'deck_kanji_id', name=op.f('pk_deck_selected_entries')),
    )
    op.create_index(
        op.f('ix_deck_selected_entries_deck_kanji_id'),
        'deck_selected_entries',
        ['deck_kanji_id'],
        unique=False,
    )
    op.execute(
        "INSERT INTO deck_selected_entries (deck_id, deck_kanji_id) "
        "SELECT s.deck_id, dk.id FROM deck_selected_kanji s "
        "JOIN decks d ON d.id = s.deck_id "
        "JOIN deck_kanji dk ON dk.deck_id = d.source_deck_id AND dk.kanji_id = s.kanji_id"
    )

    # -- stand-in kanji become kana sections (after the join above) ------
    # A deck holding both stand-ins keeps one section: the other's words move
    # into it, then its row goes.
    op.execute(
        f"""
        WITH stand_in AS (
            SELECT dk.id, dk.deck_id,
                   row_number() OVER (PARTITION BY dk.deck_id ORDER BY dk.position, dk.id) AS n
            FROM deck_kanji dk
            JOIN kanji k ON k.id = dk.kanji_id
            JOIN decks d ON d.id = dk.deck_id
            WHERE k.character IN {STAND_INS} AND d.kind = 'personal'
        ),
        keeper AS (SELECT deck_id, id FROM stand_in WHERE n = 1)
        UPDATE vocab_items v SET deck_kanji_id = keeper.id
        FROM stand_in, keeper
        WHERE v.deck_kanji_id = stand_in.id AND stand_in.n > 1 AND keeper.deck_id = stand_in.deck_id
        """
    )
    op.execute(
        f"""
        DELETE FROM deck_kanji dk USING kanji k, decks d
        WHERE k.id = dk.kanji_id AND d.id = dk.deck_id
          AND k.character IN {STAND_INS} AND d.kind = 'personal'
          AND EXISTS (
              SELECT 1 FROM deck_kanji other JOIN kanji ok ON ok.id = other.kanji_id
              WHERE other.deck_id = dk.deck_id AND ok.character IN {STAND_INS}
                AND (other.position, other.id) < (dk.position, dk.id)
          )
        """
    )
    op.execute(
        f"""
        UPDATE deck_kanji dk SET kanji_id = NULL
        FROM kanji k, decks d
        WHERE k.id = dk.kanji_id AND d.id = dk.deck_id
          AND k.character IN {STAND_INS} AND d.kind = 'personal'
        """
    )
    op.execute(
        f"""
        DELETE FROM kanji k WHERE k.character IN {STAND_INS}
          AND NOT EXISTS (SELECT 1 FROM deck_kanji dk WHERE dk.kanji_id = k.id)
          AND NOT EXISTS (SELECT 1 FROM deck_selected_kanji s WHERE s.kanji_id = k.id)
        """
    )
    op.create_index(
        'uq_deck_kanji_kana_section',
        'deck_kanji',
        ['deck_id'],
        unique=True,
        postgresql_where=sa.text('kanji_id IS NULL'),
    )

    # -- the old single-source columns go --------------------------------
    op.drop_table('deck_selected_kanji')
    op.drop_index('ix_decks_source_deck_id', table_name='decks')
    op.drop_constraint('fk_decks_source_deck_id_decks', 'decks', type_='foreignkey')
    op.drop_column('decks', 'source_deck_id')

    # -- guards ------------------------------------------------------------
    op.execute(
        """
        CREATE FUNCTION deck_sources_check() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (SELECT kind::text FROM decks WHERE id = NEW.deck_id) IS DISTINCT FROM 'custom' THEN
                RAISE EXCEPTION 'Only a custom deck has sources.';
            END IF;
            IF (SELECT kind::text FROM decks WHERE id = NEW.source_deck_id) = 'custom' THEN
                RAISE EXCEPTION 'A custom deck cannot be the source of another deck.';
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER deck_sources_check BEFORE INSERT OR UPDATE ON deck_sources "
        "FOR EACH ROW EXECUTE FUNCTION deck_sources_check()"
    )
    op.execute(
        """
        CREATE FUNCTION deck_sources_orphan() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM decks d
            WHERE d.id = OLD.deck_id AND d.kind = 'custom'
              AND NOT EXISTS (SELECT 1 FROM deck_sources s WHERE s.deck_id = OLD.deck_id);
            RETURN NULL;
        END
        $$
        """
    )
    op.execute(
        "CREATE CONSTRAINT TRIGGER deck_sources_orphan AFTER DELETE ON deck_sources "
        "DEFERRABLE INITIALLY DEFERRED "
        "FOR EACH ROW EXECUTE FUNCTION deck_sources_orphan()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER deck_sources_orphan ON deck_sources")
    op.execute("DROP FUNCTION deck_sources_orphan()")
    op.execute("DROP TRIGGER deck_sources_check ON deck_sources")
    op.execute("DROP FUNCTION deck_sources_check()")

    # -- back to one source ----------------------------------------------
    op.add_column('decks', sa.Column('source_deck_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        'fk_decks_source_deck_id_decks', 'decks', 'decks', ['source_deck_id'], ['id'], ondelete='CASCADE'
    )
    op.create_index('ix_decks_source_deck_id', 'decks', ['source_deck_id'], unique=False)
    op.execute(
        """
        UPDATE decks d SET source_deck_id = (
            SELECT s.source_deck_id FROM deck_sources s
            WHERE s.deck_id = d.id ORDER BY s.position, s.source_deck_id LIMIT 1
        )
        WHERE d.kind = 'custom'
        """
    )
    op.execute("DELETE FROM decks WHERE kind = 'custom' AND source_deck_id IS NULL")

    op.create_table(
        'deck_selected_kanji',
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('kanji_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['deck_id'], ['decks.id'], name='fk_deck_selected_kanji_deck_id_decks', ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['kanji_id'], ['kanji.id'], name='fk_deck_selected_kanji_kanji_id_kanji', ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('deck_id', 'kanji_id', name='pk_deck_selected_kanji'),
    )
    op.execute(
        "INSERT INTO deck_selected_kanji (deck_id, kanji_id) "
        "SELECT DISTINCT e.deck_id, dk.kanji_id FROM deck_selected_entries e "
        "JOIN deck_kanji dk ON dk.id = e.deck_kanji_id "
        "JOIN decks d ON d.id = e.deck_id "
        "WHERE dk.deck_id = d.source_deck_id AND dk.kanji_id IS NOT NULL"
    )
    op.drop_index(op.f('ix_deck_selected_entries_deck_kanji_id'), table_name='deck_selected_entries')
    op.drop_table('deck_selected_entries')
    op.drop_index(op.f('ix_deck_sources_source_deck_id'), table_name='deck_sources')
    op.drop_table('deck_sources')

    # -- no kana sections, no own kanji data ------------------------------
    op.drop_index('uq_deck_kanji_kana_section', table_name='deck_kanji')
    op.execute("DELETE FROM deck_kanji WHERE kanji_id IS NULL")
    op.alter_column('deck_kanji', 'kanji_id', existing_type=sa.Integer(), nullable=False)
    op.drop_column('deck_kanji', 'meanings')
    op.drop_column('deck_kanji', 'onyomi')
    op.drop_column('deck_kanji', 'kunyomi')
