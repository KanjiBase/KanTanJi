from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.deck import RubySegment
from app.services.text_analyzer import AnalysisResult, AnalyzedToken, KanjiSummary, TokenKind


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, description="Japanese text to annotate.")
    #: Which language's meanings to show; the library's primary one if omitted.
    language: str | None = Field(default=None, max_length=8)


class ReadingCandidatePublic(BaseModel):
    reading: str
    imi: str | None = None
    vocab_id: str | None = None
    deck_id: str | None = None


class TokenPublic(BaseModel):
    #: ``word`` = matched a word in the library, ``kanji`` = single character
    #: fallback, ``text`` = kana/punctuation passed through untouched.
    kind: TokenKind
    surface: str
    reading: str | None
    segments: list[RubySegment]
    candidates: list[ReadingCandidatePublic]
    imi: str | None
    known: bool

    @classmethod
    def from_token(cls, token: AnalyzedToken) -> "TokenPublic":
        return cls(
            kind=token.kind,
            surface=token.surface,
            reading=token.reading,
            segments=token.segments,
            candidates=[ReadingCandidatePublic(**vars(c)) for c in token.candidates],
            imi=token.imi,
            known=token.known,
        )


class KanjiSummaryPublic(BaseModel):
    character: str
    kunyomi: list[str]
    onyomi: list[str]
    known: bool
    occurrences: int

    @classmethod
    def from_summary(cls, summary: KanjiSummary) -> "KanjiSummaryPublic":
        return cls(**vars(summary))


class AnalyzeResponse(BaseModel):
    tokens: list[TokenPublic]
    kanji: list[KanjiSummaryPublic]
    total_kanji: int
    distinct_kanji: int
    unknown_kanji: int
    matched_words: int

    @classmethod
    def from_result(cls, result: AnalysisResult) -> "AnalyzeResponse":
        return cls(
            tokens=[TokenPublic.from_token(token) for token in result.tokens],
            kanji=[KanjiSummaryPublic.from_summary(item) for item in result.kanji],
            total_kanji=result.total_kanji,
            distinct_kanji=result.distinct_kanji,
            unknown_kanji=result.unknown_kanji,
            matched_words=result.matched_words,
        )
