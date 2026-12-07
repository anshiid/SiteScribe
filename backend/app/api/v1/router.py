from fastapi import APIRouter

from app.api.v1 import (
    admin,
    agent,
    ask,
    auth,
    dependencies,
    digest,
    documents,
    health,
    invitations,
    projects,
    risks,
    search,
    tasks,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(invitations.router)
api_router.include_router(projects.router)
api_router.include_router(documents.router)
api_router.include_router(search.router)
api_router.include_router(ask.router)
api_router.include_router(agent.router)
api_router.include_router(tasks.router)
api_router.include_router(dependencies.router)
api_router.include_router(risks.router)
api_router.include_router(health.router)
api_router.include_router(digest.router)
api_router.include_router(users.router)
api_router.include_router(admin.router)
