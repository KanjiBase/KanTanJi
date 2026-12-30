"""FastAPI dependencies.

Repositories and services are request-scoped and built around the one database
session FastAPI hands out per request, so a request either commits as a whole or
rolls back as a whole. The only long-lived piece is the in-memory quiz session
store, which lives in ``quiz_service``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.models.user import User, UserRole
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.class_file_repository import ClassFileRepository
from app.repositories.connect_repository import ConnectRepository
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import DeckRepository
from app.repositories.deck_words_repository import DeckWordsRepository
from app.repositories.garden_repository import GardenRepository
from app.repositories.favourite_repository import FavouriteRepository
from app.repositories.personal_token_repository import PersonalTokenRepository
from app.repositories.preference_repository import PreferenceRepository
from app.repositories.quiz_session_repository import QuizSessionRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.word_proposal_repository import WordProposalRepository
from app.repositories.sync_repository import SyncRepository
from app.repositories.user_repository import UserRepository
from app.services.assessment_service import AssessmentService
from app.services.anki_import import AnkiImport
from app.services.auth_service import AuthService
from app.services.class_file_service import ClassFileService
from app.services.classroom_service import ClassroomService
from app.services.copy_class_service import CopyClassService
from app.services.curriculum_service import CurriculumService
from app.services.deck_catalog import DeckCatalog
from app.services.deck_words import DeckWords
from app.services.card_service import CardService
from app.services.practice_cards import PracticeCards
from app.services.card_sets import CardSets
from app.services.card_wish import CardWishes
from app.services.karuta import Karuta
from app.services.chest_service import ChestService
from app.services.garden_service import GardenService
from app.services.homework_results import HomeworkResults
from app.services.favourite_service import FavouriteService
from app.services.game_connect import ConnectService
from app.services.personal_tokens import PersonalTokens
from app.services.preference_service import PreferenceService
from app.services.quiz_service import QuizService
from app.services.schedule_service import ScheduleService
from app.services.stats_recorder import StatsRecorder
from app.services.stats_service import StatsService
from app.services.step_marks import StepMarks
from app.services.sync_service import SyncService
from app.services.item_names import ItemNames
from app.services.kanjibase_copies import KanjiBaseCopies
from app.services.word_service import WordService
from app.services.text_analyzer import TextAnalyzer
from app.services.unit_access import UnitAccess
from app.services.unit_progress import UnitProgress
from app.services.work_parts import WorkParts

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]

#: ``auto_error=False`` so anonymous requests reach endpoints that allow guests.
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="JWT")
CredentialsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


# -- repositories -----------------------------------------------------------
def get_deck_repository(session: SessionDep) -> DeckRepository:
    return DeckRepository(session)


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


def get_garden_repository(session: SessionDep) -> GardenRepository:
    return GardenRepository(session)


def get_classroom_repository(session: SessionDep) -> ClassroomRepository:
    return ClassroomRepository(session)


def get_assessment_repository(session: SessionDep) -> AssessmentRepository:
    return AssessmentRepository(session)


def get_curriculum_repository(session: SessionDep) -> CurriculumRepository:
    return CurriculumRepository(session)


def get_class_file_repository(session: SessionDep) -> ClassFileRepository:
    return ClassFileRepository(session)


DeckRepositoryDep = Annotated[DeckRepository, Depends(get_deck_repository)]
UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]
GardenRepositoryDep = Annotated[GardenRepository, Depends(get_garden_repository)]
ClassroomRepositoryDep = Annotated[ClassroomRepository, Depends(get_classroom_repository)]
AssessmentRepositoryDep = Annotated[AssessmentRepository, Depends(get_assessment_repository)]
CurriculumRepositoryDep = Annotated[CurriculumRepository, Depends(get_curriculum_repository)]
ClassFileRepositoryDep = Annotated[ClassFileRepository, Depends(get_class_file_repository)]


# -- services ---------------------------------------------------------------
def get_auth_service(users: UserRepositoryDep, settings: SettingsDep) -> AuthService:
    return AuthService(users, settings)


def get_deck_catalog(session: SessionDep, decks: DeckRepositoryDep) -> DeckCatalog:
    return DeckCatalog(session, decks)


def get_garden_service(gardens: GardenRepositoryDep, settings: SettingsDep) -> GardenService:
    return GardenService(gardens, settings)


def get_text_analyzer(decks: DeckRepositoryDep) -> TextAnalyzer:
    return TextAnalyzer(decks)


def get_homework_results(assessments: AssessmentRepositoryDep) -> HomeworkResults:
    return HomeworkResults(assessments)


HomeworkResultsDep = Annotated[HomeworkResults, Depends(get_homework_results)]


def get_work_parts(
    assessments: AssessmentRepositoryDep,
    classrooms: ClassroomRepositoryDep,
    decks: DeckRepositoryDep,
    files: ClassFileRepositoryDep,
) -> WorkParts:
    return WorkParts(assessments, classrooms, decks, files)


WorkPartsDep = Annotated[WorkParts, Depends(get_work_parts)]


def get_unit_progress(
    curricula: CurriculumRepositoryDep,
    homework: HomeworkResultsDep,
    catalog: Annotated[DeckCatalog, Depends(get_deck_catalog)],
) -> UnitProgress:
    return UnitProgress(curricula, homework, catalog)


UnitProgressDep = Annotated[UnitProgress, Depends(get_unit_progress)]


def get_unit_access(
    classrooms: ClassroomRepositoryDep, curricula: CurriculumRepositoryDep, progress: UnitProgressDep
) -> UnitAccess:
    return UnitAccess(classrooms, curricula, progress)


UnitAccessDep = Annotated[UnitAccess, Depends(get_unit_access)]


def get_class_file_service(
    session: SessionDep,
    files: ClassFileRepositoryDep,
    classrooms: ClassroomRepositoryDep,
    access: UnitAccessDep,
    assessments: AssessmentRepositoryDep,
    results: HomeworkResultsDep,
    settings: SettingsDep,
) -> ClassFileService:
    return ClassFileService(session, files, classrooms, access, assessments, results, settings)


ClassFileServiceDep = Annotated[ClassFileService, Depends(get_class_file_service)]


def get_classroom_service(
    session: SessionDep, classrooms: ClassroomRepositoryDep, decks: DeckRepositoryDep, access: UnitAccessDep
) -> ClassroomService:
    return ClassroomService(session, classrooms, decks, access)


def get_assessment_service(
    session: SessionDep,
    assessments: AssessmentRepositoryDep,
    classrooms: ClassroomRepositoryDep,
    decks: DeckRepositoryDep,
    curricula: CurriculumRepositoryDep,
    access: UnitAccessDep,
    parts: WorkPartsDep,
    results: HomeworkResultsDep,
) -> AssessmentService:
    return AssessmentService(session, assessments, classrooms, decks, curricula, access, parts, results)


def get_curriculum_service(
    session: SessionDep,
    curricula: CurriculumRepositoryDep,
    classrooms: ClassroomRepositoryDep,
    assessments: AssessmentRepositoryDep,
    decks: DeckRepositoryDep,
    progress: UnitProgressDep,
    access: UnitAccessDep,
    files: ClassFileRepositoryDep,
    parts: WorkPartsDep,
) -> CurriculumService:
    return CurriculumService(session, curricula, classrooms, assessments, decks, progress, access, files, parts)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
DeckCatalogDep = Annotated[DeckCatalog, Depends(get_deck_catalog)]
GardenServiceDep = Annotated[GardenService, Depends(get_garden_service)]


def get_card_service(session: SessionDep, settings: SettingsDep) -> CardService:
    return CardService(session, settings)


CardServiceDep = Annotated[CardService, Depends(get_card_service)]


def get_practice_cards(session: SessionDep, cards: CardServiceDep, settings: SettingsDep) -> PracticeCards:
    return PracticeCards(session, cards, settings)


PracticeCardsDep = Annotated[PracticeCards, Depends(get_practice_cards)]


def get_card_sets(
    session: SessionDep,
    cards: CardServiceDep,
    gardens: GardenRepositoryDep,
    garden: GardenServiceDep,
    settings: SettingsDep,
) -> CardSets:
    return CardSets(session, cards, gardens, garden, settings)


CardSetsDep = Annotated[CardSets, Depends(get_card_sets)]


def get_card_wishes(session: SessionDep, cards: CardServiceDep, settings: SettingsDep) -> CardWishes:
    return CardWishes(session, cards, settings)


CardWishesDep = Annotated[CardWishes, Depends(get_card_wishes)]


def get_karuta(
    session: SessionDep,
    cards: CardServiceDep,
    gardens: GardenRepositoryDep,
    garden: GardenServiceDep,
    settings: SettingsDep,
) -> Karuta:
    return Karuta(session, cards, gardens, garden, settings)


KarutaDep = Annotated[Karuta, Depends(get_karuta)]


def get_chest_service(
    gardens: GardenRepositoryDep, garden: GardenServiceDep, cards: CardServiceDep, settings: SettingsDep
) -> ChestService:
    return ChestService(gardens, garden, cards, settings)


ChestServiceDep = Annotated[ChestService, Depends(get_chest_service)]
TextAnalyzerDep = Annotated[TextAnalyzer, Depends(get_text_analyzer)]
ClassroomServiceDep = Annotated[ClassroomService, Depends(get_classroom_service)]
AssessmentServiceDep = Annotated[AssessmentService, Depends(get_assessment_service)]
def get_copy_class_service(
    session: SessionDep,
    curricula: CurriculumRepositoryDep,
    classrooms: ClassroomRepositoryDep,
    assessments: AssessmentRepositoryDep,
    files: ClassFileRepositoryDep,
) -> CopyClassService:
    return CopyClassService(session, curricula, classrooms, assessments, files)


CopyClassServiceDep = Annotated[CopyClassService, Depends(get_copy_class_service)]
CurriculumServiceDep = Annotated[CurriculumService, Depends(get_curriculum_service)]


def get_quiz_service(
    catalog: DeckCatalogDep, garden: GardenServiceDep, settings: SettingsDep, session: SessionDep
) -> QuizService:
    # The garden is the reward sink: scoring points pays out bamboo.
    return QuizService(catalog, settings, QuizSessionRepository(session), rewards=garden)


QuizServiceDep = Annotated[QuizService, Depends(get_quiz_service)]


def get_schedule_service(session: SessionDep) -> ScheduleService:
    return ScheduleService(ScheduleRepository(session))


ScheduleServiceDep = Annotated[ScheduleService, Depends(get_schedule_service)]


def get_anki_import(
    session: SessionDep, catalog: DeckCatalogDep, decks: DeckRepositoryDep, schedules: ScheduleServiceDep,
    settings: SettingsDep,
) -> AnkiImport:
    return AnkiImport(
        catalog, decks, DeckWordsRepository(session), ScheduleRepository(session), schedules, settings
    )


AnkiImportDep = Annotated[AnkiImport, Depends(get_anki_import)]


def get_stats_recorder(session: SessionDep, schedules: ScheduleServiceDep) -> StatsRecorder:
    return StatsRecorder(session, schedules)


StatsRecorderDep = Annotated[StatsRecorder, Depends(get_stats_recorder)]


def get_stats_service(
    session: SessionDep, classrooms: ClassroomRepositoryDep, catalog: DeckCatalogDep, access: UnitAccessDep
) -> StatsService:
    return StatsService(session, classrooms, catalog, access)


StatsServiceDep = Annotated[StatsService, Depends(get_stats_service)]


def get_preference_service(session: SessionDep) -> PreferenceService:
    return PreferenceService(PreferenceRepository(session))


PreferenceServiceDep = Annotated[PreferenceService, Depends(get_preference_service)]


def get_favourite_service(session: SessionDep) -> FavouriteService:
    return FavouriteService(FavouriteRepository(session))


FavouriteServiceDep = Annotated[FavouriteService, Depends(get_favourite_service)]


def get_personal_tokens(session: SessionDep, users: UserRepositoryDep) -> PersonalTokens:
    return PersonalTokens(PersonalTokenRepository(session), users)


PersonalTokensDep = Annotated[PersonalTokens, Depends(get_personal_tokens)]


def get_connect_service(session: SessionDep, tokens: PersonalTokensDep) -> ConnectService:
    return ConnectService(ConnectRepository(session), tokens)


ConnectServiceDep = Annotated[ConnectService, Depends(get_connect_service)]


def get_item_names(session: SessionDep, schedules: ScheduleServiceDep) -> ItemNames:
    return ItemNames(WordProposalRepository(session), schedules, FavouriteRepository(session))


ItemNamesDep = Annotated[ItemNames, Depends(get_item_names)]


def get_deck_words(session: SessionDep, catalog: DeckCatalogDep, names: ItemNamesDep) -> DeckWords:
    return DeckWords(DeckWordsRepository(session), catalog, names)


DeckWordsDep = Annotated[DeckWords, Depends(get_deck_words)]


def get_kanjibase_copies(
    session: SessionDep, catalog: DeckCatalogDep, words: DeckWordsDep, names: ItemNamesDep, settings: SettingsDep
) -> KanjiBaseCopies:
    return KanjiBaseCopies(DeckWordsRepository(session), catalog, words, names, settings)


KanjiBaseCopiesDep = Annotated[KanjiBaseCopies, Depends(get_kanjibase_copies)]


def get_word_service(
    session: SessionDep, catalog: DeckCatalogDep, names: ItemNamesDep, settings: SettingsDep
) -> WordService:
    return WordService(catalog, WordProposalRepository(session), names, settings)


WordServiceDep = Annotated[WordService, Depends(get_word_service)]


def get_sync_service(
    session: SessionDep,
    catalog: DeckCatalogDep,
    garden: GardenServiceDep,
    assessments: AssessmentServiceDep,
    preferences: PreferenceServiceDep,
    favourites: FavouriteServiceDep,
    words: WordServiceDep,
    settings: SettingsDep,
    stats: StatsRecorderDep,
    classrooms: ClassroomRepositoryDep,
    curricula: CurriculumRepositoryDep,
    work: AssessmentRepositoryDep,
    results: HomeworkResultsDep,
    access: UnitAccessDep,
) -> SyncService:
    # Replays offline work through the same services the live endpoints use.
    return SyncService(
        session, SyncRepository(session), catalog, garden, assessments, preferences, favourites, words, settings,
        StepMarks(classrooms, curricula, work, results, access), stats,
    )


SyncServiceDep = Annotated[SyncService, Depends(get_sync_service)]


# -- current user -----------------------------------------------------------
async def get_optional_user(auth: AuthServiceDep, credentials: CredentialsDep) -> User | None:
    """Resolve the bearer token if one was sent; never fails."""
    if credentials is None or not credentials.credentials:
        return None
    return await auth.user_from_token(credentials.credentials)


def get_current_user(user: Annotated[User | None, Depends(get_optional_user)]) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole):
    """Dependency factory gating an endpoint on the caller's role."""

    allowed = set(roles)

    def guard(user: CurrentUserDep) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account does not have access to this.",
            )
        return user

    return guard


#: Teachers and admins run classrooms; admins additionally manage the library.
TeacherDep = Annotated[User, Depends(require_roles(UserRole.teacher, UserRole.admin))]
AdminDep = Annotated[User, Depends(require_roles(UserRole.admin))]
