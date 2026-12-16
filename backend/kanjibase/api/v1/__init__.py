from fastapi import APIRouter

from kanjibase.api.v1 import auth, checks, content, files, generate, imports, proposals, publishing, translations

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(auth.users_router)
api_router.include_router(content.router)
api_router.include_router(proposals.router)
api_router.include_router(checks.router)
api_router.include_router(imports.router)
api_router.include_router(files.router)
api_router.include_router(generate.router)
api_router.include_router(publishing.router)
api_router.include_router(translations.router)
