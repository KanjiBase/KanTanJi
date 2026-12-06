"""FastAPI dependencies: one session per request, services built around it."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from kanjibase.core.config import Settings, get_settings
from kanjibase.db.models import REVIEW_ROLES, User, UserRole
from kanjibase.db.session import get_session
from kanjibase.external.reference import ReferenceData, get_reference
from kanjibase.repositories import (
    ContentRepository,
    JobRepository,
    ProposalRepository,
    PublicationRepository,
    SuppressionRepository,
    UserRepository,
)
from kanjibase.services.auth import AuthService
from kanjibase.services.checks import CheckService
from kanjibase.services.content import ContentService
from kanjibase.services.proposals import Author, ProposalService

SettingsDep = Annotated[Settings, Depends(get_settings)]
# Committed before the response goes out (FastAPI's default ends a dependency only
# after sending it): a client acting on a 201 straight away must find what it made.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="JWT")
CredentialsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_reference_data(settings: SettingsDep) -> ReferenceData:
    return get_reference(settings.data_dir, settings.primary_language)


ReferenceDep = Annotated[ReferenceData, Depends(get_reference_data)]


def get_content_repository(session: SessionDep) -> ContentRepository:
    return ContentRepository(session)


ContentRepositoryDep = Annotated[ContentRepository, Depends(get_content_repository)]


def get_auth_service(session: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(UserRepository(session), settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_content_service(content: ContentRepositoryDep, reference: ReferenceDep) -> ContentService:
    return ContentService(content, reference)


ContentServiceDep = Annotated[ContentService, Depends(get_content_service)]


def get_check_service(
    session: SessionDep, content: ContentRepositoryDep, reference: ReferenceDep, settings: SettingsDep
) -> CheckService:
    return CheckService(content, SuppressionRepository(session), reference, language=settings.primary_language)


CheckServiceDep = Annotated[CheckService, Depends(get_check_service)]


def get_proposal_service(
    session: SessionDep,
    content: ContentRepositoryDep,
    content_service: ContentServiceDep,
    checks: CheckServiceDep,
    settings: SettingsDep,
) -> ProposalService:
    return ProposalService(ProposalRepository(session), content, content_service, checks, settings)


ProposalServiceDep = Annotated[ProposalService, Depends(get_proposal_service)]


def get_job_repository(session: SessionDep) -> JobRepository:
    return JobRepository(session)


JobRepositoryDep = Annotated[JobRepository, Depends(get_job_repository)]


def get_publication_repository(session: SessionDep) -> PublicationRepository:
    return PublicationRepository(session)


PublicationRepositoryDep = Annotated[PublicationRepository, Depends(get_publication_repository)]


# -- identity ---------------------------------------------------------------
async def get_optional_user(auth: AuthServiceDep, credentials: CredentialsDep) -> User | None:
    if credentials is None or not credentials.credentials:
        return None
    return await auth.user_from_token(credentials.credentials)


OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]


def get_current_user(user: OptionalUserDep) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole):
    allowed = set(roles)

    def guard(user: CurrentUserDep) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account does not have access to this.")
        return user

    return guard


ReviewerDep = Annotated[User, Depends(require_roles(*REVIEW_ROLES))]
AdminDep = Annotated[User, Depends(require_roles(UserRole.admin))]


def get_author(
    request: Request,
    user: OptionalUserDep,
    client_token: Annotated[str | None, Header(alias="X-KB-Client")] = None,
    author_name: Annotated[str | None, Header(alias="X-KB-Name")] = None,
) -> Author:
    """The acting person. Anonymous browsers identify with a random token they
    keep in local storage (``X-KB-Client``) and an optional display name
    (``X-KB-Name``, URL-encoded)."""
    from urllib.parse import unquote

    ip = request.client.host if request.client else None
    return Author(
        user=user,
        name=unquote(author_name or "")[:128],
        client_token=(client_token or "")[:128] or None,
        ip=ip,
    )


AuthorDep = Annotated[Author, Depends(get_author)]
