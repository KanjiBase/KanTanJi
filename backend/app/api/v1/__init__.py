"""v1 API router.

New feature areas are added by writing a module next to these and including its
router below.
"""

from fastapi import APIRouter

from app.api.v1 import analyze, auth, decks, garden, quiz

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(decks.router)
api_router.include_router(quiz.router)
api_router.include_router(garden.router)
api_router.include_router(analyze.router)

__all__ = ["api_router"]
