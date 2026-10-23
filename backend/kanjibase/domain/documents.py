"""The content model: what one kanji, word, collection or asset looks like.

Every piece of content is stored as a versioned JSON document of one of these
types (see :mod:`kanjibase.db.models`). Keeping the shape here, in plain
pydantic, means the importer, the checks, the proposal diff and the generators
all agree on it without touching the database.
"""

from __future__ import annotations

import enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kanjibase.domain import furigana


class EntityType(str, enum.Enum):
    kanji = "kanji"
    vocab = "vocab"
    collection = "collection"
    asset = "asset"


#: ``raberu`` values the old sheets accepted, plus room for more later.
VOCAB_LABELS: tuple[str, ...] = (
    "ichidan",
    "godan",
    "tadoushi",
    "jidoushi",
    "suru",
    "i",
    "na",
    "fukisokuna",
    "meishi",
)

#: Meaning per language code, e.g. ``{"cs": "jedna, první", "en": "one"}``.
Meanings = dict[str, str]

NonEmpty = Annotated[str, StringConstraints(min_length=1)]


class _Doc(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TextFormat(str, enum.Enum):
    plain = "plain"
    markdown = "markdown"


class Note(_Doc):
    """Free-form extra column from the sheet (``備考`` and friends)."""

    label: str
    text: str
    format: TextFormat = TextFormat.plain


class KanjiDoc(_Doc):
    char: Annotated[str, StringConstraints(min_length=1, max_length=1)]
    meaning: Meanings = Field(default_factory=dict)
    onyomi: list[str] = Field(default_factory=list)
    kunyomi: list[str] = Field(default_factory=list)
    #: Kangxi radical number. ``None`` = derived from KANJIDIC2.
    radical: int | None = None
    #: 0 = shown. Higher = defined but kept out of generated material
    #: (the sheets' trailing-dash convention: ``kanji-``).
    significance: int = 0
    notes: list[Note] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class Example(_Doc):
    #: Japanese sentence, furigana markup allowed.
    text: str
    translation: str = ""


class VocabDoc(_Doc):
    #: The kanji this word is listed under. Words are kept per kanji (as in the
    #: sheets), so the same word can appear under several kanji.
    kanji: Annotated[str, StringConstraints(min_length=1, max_length=1)]
    #: Word with furigana markup: ``一<いち>年<ねん>生<せい>``.
    tango: NonEmpty
    meaning: Meanings = Field(default_factory=dict)
    labels: list[str] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    #: Manual importance offset (``tango-``); generators add the automatic one.
    significance: int = 0
    position: int = 0
    notes: list[Note] = Field(default_factory=list)
    #: Anki note GUID, fixed when the word is created so later furigana edits do
    #: not reset anyone's review history.
    anki_guid: str | None = None

    @property
    def surface(self) -> str:
        return furigana.strip(self.tango)

    @property
    def reading(self) -> str:
        return furigana.reading(self.tango)


class Lesson(_Doc):
    #: The sheet's ``subid`` — stable within its collection.
    key: NonEmpty
    name: str
    order: int = 0
    kanji: list[str] = Field(default_factory=list)
    #: Hidden lessons stay in the data but are not published (``setto-``).
    hidden: bool = False


class CollectionDoc(_Doc):
    """A study course (the sheets' dataset): ordered lessons of kanji."""

    name: NonEmpty
    description: str = ""
    #: The sheet's dataset ID, kept so re-imports land on the same collection.
    legacy_id: str | None = None
    lessons: list[Lesson] = Field(default_factory=list)
    published: bool = True


class License(str, enum.Enum):
    unknown = "unknown"
    cc0 = "cc0"
    cc_by = "cc-by"
    cc_by_sa = "cc-by-sa"
    cc_by_nc = "cc-by-nc"
    own = "own"
    permission = "permission"
    restricted = "restricted"


#: Licences generators may embed in material handed out publicly.
REDISTRIBUTABLE = {License.cc0, License.cc_by, License.cc_by_sa, License.own, License.permission}


class AssetLink(_Doc):
    entity_type: Literal["kanji", "vocab"]
    entity_id: str
    role: str = "illustration"


class AssetDoc(_Doc):
    title: NonEmpty
    description: str = ""
    license: License = License.unknown
    attribution: str = ""
    source_url: str = ""
    #: Content-addressed file in storage (sha256 hex).
    file: str
    mime: str
    size: int
    links: list[AssetLink] = Field(default_factory=list)


DOCUMENT_TYPES: dict[EntityType, type[_Doc]] = {
    EntityType.kanji: KanjiDoc,
    EntityType.vocab: VocabDoc,
    EntityType.collection: CollectionDoc,
    EntityType.asset: AssetDoc,
}


def validate_document(entity_type: EntityType | str, data: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalise a document; raises ``pydantic.ValidationError``."""
    model = DOCUMENT_TYPES[EntityType(entity_type)]
    return model.model_validate(data).model_dump(mode="json")


def entity_key(entity_type: EntityType | str, data: dict[str, Any]) -> str:
    """Human-facing identifier shown in lists and diffs."""
    match EntityType(entity_type):
        case EntityType.kanji:
            return data["char"]
        case EntityType.vocab:
            return furigana.strip(data["tango"])
        case EntityType.collection:
            return data["name"]
        case EntityType.asset:
            return data["title"]


def entity_parent(entity_type: EntityType | str, data: dict[str, Any]) -> str | None:
    """Kanji character a word hangs under; indexed so a kanji page loads in one query."""
    if EntityType(entity_type) is EntityType.vocab:
        return data["kanji"]
    return None


def legacy_anki_guid(kanji: str, tango: str) -> str:
    """GUID the old generator gave a word (``remove_furigana(kanji.tango + "tango")``)."""
    return furigana.strip(f"{kanji}.{tango}tango")
