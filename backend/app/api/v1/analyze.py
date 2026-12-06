"""Furigana for arbitrary text, using the app's own vocabulary as the dictionary."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import SettingsDep, TextAnalyzerDep
from app.schemas.analyze import AnalyzeRequest, AnalyzeResponse

router = APIRouter(prefix="/analyze", tags=["analyze"])


@router.post("", response_model=AnalyzeResponse)
async def analyze_text(
    payload: AnalyzeRequest, analyzer: TextAnalyzerDep, settings: SettingsDep
) -> AnalyzeResponse:
    if len(payload.text) > settings.max_analyze_length:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Text is limited to {settings.max_analyze_length} characters.",
        )
    return AnalyzeResponse.from_result(await analyzer.analyze(payload.text, payload.language))
