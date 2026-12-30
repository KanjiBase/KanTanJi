"""v1 API router.

New feature areas are added by writing a module next to these and including its
router below.
"""

from fastapi import APIRouter

from app.api.v1 import admin, analyze, anki, assessments, auth, cards, classrooms, curriculum, decks, favourites, files, garden, preferences, quiz, schedule, stats, strokes, sync, tokens, words

api_router = APIRouter()
api_router.include_router(auth.router)
# Before the decks, whose addresses take anything for an id.
api_router.include_router(anki.router)
api_router.include_router(decks.router)
api_router.include_router(quiz.router)
api_router.include_router(garden.router)
api_router.include_router(cards.router)
api_router.include_router(analyze.router)
api_router.include_router(classrooms.router)
api_router.include_router(curriculum.router)
api_router.include_router(curriculum.plans)
api_router.include_router(files.router)
api_router.include_router(assessments.router)
api_router.include_router(sync.router)
api_router.include_router(preferences.router)
api_router.include_router(favourites.router)
api_router.include_router(tokens.router)
api_router.include_router(schedule.router)
api_router.include_router(stats.router)
api_router.include_router(strokes.router)
api_router.include_router(words.router)
api_router.include_router(admin.router)

__all__ = ["api_router"]
