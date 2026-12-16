"""The content model: what one kanji, word, collection or asset looks like.

Every piece of content is stored as a versioned JSON document of one of these
types (see :mod:`kanjibase.db.models`). Keeping the shape here, in plain
pydantic, means the importer, the checks, the proposal diff and the generators
all agree on it without touching the database.
"""

from __future__ import annotations

import enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from kanjibase.domain import furigana
from kanjibase.domain.slugs import SLUG_MAX_LENGTH, SLUG_PATTERN
from kanjibase.domain.tagging import normalise_tags


class EntityType(str, enum.Enum):
    kanji = "kanji"
    vocab = "vocab"
    collection = "collection"
    asset = "asset"
    #: One entry's text in one language (see :mod:`kanjibase.domain.translations`).
    translation = "translation"


#: The entries themselves: what is listed, searched, checked and generated.
CONTENT_TYPES: tuple[EntityType, ...] = (EntityType.kanji, EntityType.vocab, EntityType.collection, EntityType.asset)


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

#: Heading of the block that gathers words written without kanji.
KANA_LABEL = "かな"

#: Meaning per language code, e.g. ``{"cs": "jedna, první", "en": "one"}``.
Meanings = dict[str, str]

NonEmpty = Annotated[str, StringConstraints(min_length=1)]
#: Path segment of a public download link (see :mod:`kanjibase.domain.slugs`).
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=SLUG_MAX_LENGTH)]


class _Doc(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean_tags(value: list[str]) -> list[str]:
    return normalise_tags(value)


def _drop_empty(value: Meanings) -> Meanings:
    """An empty meaning is no meaning: the language is left out."""
    return {lang: text for lang, text in value.items() if text}


class TextFormat(str, enum.Enum):
    plain = "plain"
    markdown = "markdown"


class Note(_Doc):
    """Free-form extra column from the sheet (``備考`` and friends)."""

    label: str
    text: str
    format: TextFormat = TextFormat.plain
    #: 0 = shown normally; higher = less important (``備考-``).
    significance: int = 0


class Reading(_Doc):
    """One on'yomi or kun'yomi reading."""

    text: NonEmpty
    #: 0 = main reading; higher = less important (``onyomi-``).
    significance: int = 0


def readings_of(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """``onyomi`` / ``kunyomi`` of a stored document as reading dicts.

    Documents written before readings carried an importance hold plain strings;
    they are read as main readings.
    """
    return [{"text": r, "significance": 0} if isinstance(r, str) else r for r in data.get(key) or []]


def reading_texts(data: dict[str, Any], key: str) -> list[str]:
    return [r["text"] for r in readings_of(data, key)]


class KanjiDoc(_Doc):
    char: Annotated[str, StringConstraints(min_length=1, max_length=1)]
    meaning: Meanings = Field(default_factory=dict)
    onyomi: list[Reading] = Field(default_factory=list)
    kunyomi: list[Reading] = Field(default_factory=list)
    #: Kangxi radical number. ``None`` = derived from KANJIDIC2.
    radical: int | None = None
    #: 0 = shown. Higher = defined but kept out of generated material
    #: (the sheets' trailing-dash convention: ``kanji-``).
    significance: int = 0
    notes: list[Note] = Field(default_factory=list)
    #: Source tags (``jlpt:N5``, ``wk:3``) and free tags; see :mod:`kanjibase.domain.tagging`.
    tags: list[str] = Field(default_factory=list)

    clean_tags = field_validator("tags")(_clean_tags)
    drop_empty = field_validator("meaning")(_drop_empty)

    @field_validator("onyomi", "kunyomi", mode="before")
    @classmethod
    def _plain_readings(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [{"text": r, "significance": 0} if isinstance(r, str) else r for r in value]
        return value


class Example(_Doc):
    #: Japanese sentence, furigana markup allowed.
    text: str
    translation: str = ""


class VocabDoc(_Doc):
    #: The kanji this word is listed under. Words are kept per kanji (as in the
    #: sheets), so the same word can appear under several kanji. ``None`` = the
    #: word is written without kanji (あっさり).
    kanji: Annotated[str, StringConstraints(min_length=1, max_length=1)] | None = None
    #: Kanji a word without kanji travels with: it is listed under this kanji
    #: and so follows it into lessons. Optional, and only for such words.
    anchor: Annotated[str, StringConstraints(min_length=1, max_length=1)] | None = None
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
    #: Source tags (``genki:L03``, ``jlpt:N5``, ``wk:12``) and free tags; kept
    #: across sheet re-imports (see :mod:`kanjibase.domain.tagging`).
    tags: list[str] = Field(default_factory=list)

    clean_tags = field_validator("tags")(_clean_tags)
    drop_empty = field_validator("meaning")(_drop_empty)

    @model_validator(mode="after")
    def _anchor_needs_no_kanji(self) -> VocabDoc:
        if self.kanji is not None and self.anchor is not None:
            raise ValueError("A word listed under a kanji cannot also have an anchor.")
        return self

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
    #: URL name; follows ``name`` while unset.
    slug: Slug | None = None


class CollectionDoc(_Doc):
    """A study course (the sheets' dataset): ordered lessons of kanji."""

    name: NonEmpty
    description: str = ""
    #: The sheet's dataset ID, kept so re-imports land on the same collection.
    legacy_id: str | None = None
    lessons: list[Lesson] = Field(default_factory=list)
    published: bool = True
    #: URL name; follows ``name`` while unset.
    slug: Slug | None = None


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


class NoteText(_Doc):
    label: str = ""
    text: str = ""


class ExampleText(_Doc):
    #: The Japanese sentence it translates.
    text: str
    translation: str


class LessonText(_Doc):
    key: str
    name: str


class TranslationDoc(_Doc):
    """One entry's text in one language."""

    target_type: Literal["kanji", "vocab", "collection", "asset"]
    target_id: NonEmpty
    lang: NonEmpty
    #: Kanji and words.
    meaning: str = ""
    #: Kanji and words: by position, as the entry lists its notes.
    notes: list[NoteText] = Field(default_factory=list)
    #: Words: each example sentence with its translation. Matched to the
    #: entry's examples by sentence, so reordering keeps them together.
    examples: list[ExampleText] = Field(default_factory=list)
    #: Collections and assets.
    description: str = ""
    #: Collections.
    name: str = ""
    #: Collections: lesson names, matched to the lessons by key.
    lessons: list[LessonText] = Field(default_factory=list)
    #: Assets.
    title: str = ""
    attribution: str = ""
    #: Digest of the entry as it was when this text was last written or
    #: confirmed (:func:`kanjibase.domain.translations.source_digest`); set by
    #: the server. A different digest now means the entry changed since:
    #: the text may be outdated.
    source: str = ""


DOCUMENT_TYPES: dict[EntityType, type[_Doc]] = {
    EntityType.kanji: KanjiDoc,
    EntityType.vocab: VocabDoc,
    EntityType.collection: CollectionDoc,
    EntityType.asset: AssetDoc,
    EntityType.translation: TranslationDoc,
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
        case EntityType.translation:
            text = data.get("meaning") or data.get("name") or data.get("title") or data["target_id"]
            return f"{data['lang']}: {text}"


def word_home(data: dict[str, Any]) -> str | None:
    """Kanji whose page and lessons list this word; ``None`` for an unanchored word."""
    return data.get("kanji") or data.get("anchor")


def entity_parent(entity_type: EntityType | str, data: dict[str, Any]) -> str | None:
    """Kanji character a word hangs under; indexed so a kanji page loads in one query."""
    if EntityType(entity_type) is EntityType.vocab:
        return word_home(data)
    return None


def legacy_anki_guid(kanji: str | None, tango: str) -> str:
    """GUID the old generator gave a word (``remove_furigana(kanji.tango + "tango")``).

    Words without kanji pass ``None``, so moving their anchor keeps the GUID.
    """
    return furigana.strip(f"{kanji or ''}.{tango}tango")
