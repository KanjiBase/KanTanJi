"""The external API, version 1: the account, its wallet, and game sessions.

See ``docs/ext-api.md``. Nothing here reaches tests, homework, classes or
other learners.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request, status

from app.api.deps import ConnectServiceDep, DeckCatalogDep, SessionDep, SettingsDep
from app.api.ext.deps import AnyCaller, GameServiceDep, PracticeCaller, ReadingCaller
from app.api.ext.limits import limiter
from app.schemas.connect import ConnectPoll, ConnectPolled, ConnectStart, ConnectStarted
from app.schemas.game import (
    AnswerRequest,
    AnswerResult,
    Currency,
    GameDeck,
    GameQuestion,
    Hint,
    HintRequest,
    Me,
    QuestionRequest,
    SessionFinished,
    SessionStart,
    SessionStarted,
    Wallet,
)
from app.services.game_connect import POLL_SECONDS, ConnectError
from app.services.game_service import BAMBOO, GameError

EXT_PREFIX = "/api/ext"
#: Codes one address may ask for a minute.
CONNECTS_PER_MINUTE = 10
_APP_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")

ext_router = APIRouter(tags=["external"])


def _failed(exc: GameError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


@ext_router.post("/connect", response_model=ConnectStarted, status_code=status.HTTP_201_CREATED)
async def connect(
    payload: ConnectStart, request: Request, connecting: ConnectServiceDep, session: SessionDep
) -> ConnectStarted:
    """Signed in by nobody yet: limited by the caller's address instead."""
    address = request.client.host if request.client else "unknown"
    if not limiter.allow(f"connect:{address}", CONNECTS_PER_MINUTE):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many codes asked for. Wait a minute.",
            headers={"Retry-After": "60"},
        )
    try:
        started = await connecting.start(app=payload.app, name=payload.name, scopes=payload.scopes)
    except ConnectError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
    await session.commit()
    return ConnectStarted(**vars(started))


@ext_router.post("/connect/poll", response_model=ConnectPolled, response_model_exclude_none=True)
async def connect_poll(payload: ConnectPoll, connecting: ConnectServiceDep, session: SessionDep) -> ConnectPolled:
    try:
        polled = await connecting.poll(payload.device_code)
    except ConnectError as exc:
        wait = {"Retry-After": str(POLL_SECONDS)} if exc.status == status.HTTP_429_TOO_MANY_REQUESTS else None
        raise HTTPException(exc.status, detail=str(exc), headers=wait) from exc
    await session.commit()
    return ConnectPolled(**vars(polled))


@ext_router.get("/me", response_model=Me)
async def me(caller: AnyCaller) -> Me:
    return Me(display_name=caller.user.display_name, scopes=list(caller.scopes), app=caller.app)


@ext_router.get("/currencies", response_model=list[Currency])
async def currencies(caller: AnyCaller, settings: SettingsDep) -> list[Currency]:
    return [Currency(id=BAMBOO, name="Bamboo", daily_limit=settings.game_bamboo_per_day)]


@ext_router.get("/wallet", response_model=Wallet)
async def wallet(caller: ReadingCaller, games: GameServiceDep) -> Wallet:
    return Wallet(balances=await games.balances(caller.user))


@ext_router.get("/decks", response_model=list[GameDeck])
async def decks(caller: PracticeCaller, catalog: DeckCatalogDep) -> list[GameDeck]:
    """The decks a session can be dealt from."""
    return [GameDeck(id=deck.id, title=deck.title) for deck in await catalog.list_for(caller.user.id)]


@ext_router.post("/sessions", response_model=SessionStarted, status_code=status.HTTP_201_CREATED)
async def start_session(
    payload: SessionStart, caller: PracticeCaller, games: GameServiceDep, session: SessionDep
) -> SessionStarted:
    app = caller.app or payload.app or "kantanji"
    if not _APP_NAME.match(app):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The app name is lower-case letters, digits and dashes.")
    try:
        started = await games.start(caller.user, payload, app=app, token_id=caller.token_id)
    except GameError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return started


@ext_router.post("/sessions/{session_id}/questions", response_model=GameQuestion, status_code=status.HTTP_201_CREATED)
async def ask(
    session_id: str, payload: QuestionRequest, caller: PracticeCaller, games: GameServiceDep, session: SessionDep
) -> GameQuestion:
    try:
        question = await games.ask(caller.user, session_id, payload)
    except GameError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return question


@ext_router.post("/sessions/{session_id}/hints", response_model=Hint)
async def hint(
    session_id: str, payload: HintRequest, caller: PracticeCaller, games: GameServiceDep, session: SessionDep
) -> Hint:
    try:
        shown = await games.hint(caller.user, session_id, payload.item)
    except GameError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return shown


@ext_router.post("/sessions/{session_id}/answers", response_model=AnswerResult)
async def answer(
    session_id: str, payload: AnswerRequest, caller: PracticeCaller, games: GameServiceDep, session: SessionDep
) -> AnswerResult:
    try:
        result = await games.answer(caller.user, session_id, payload)
    except GameError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return result


@ext_router.post("/sessions/{session_id}/finish", response_model=SessionFinished)
async def finish(session_id: str, caller: PracticeCaller, games: GameServiceDep, session: SessionDep) -> SessionFinished:
    try:
        result = await games.finish(caller.user, session_id)
    except GameError as exc:
        raise _failed(exc) from exc
    await session.commit()
    if "progress:read" not in caller.scopes:
        result.balances = []
    return result
