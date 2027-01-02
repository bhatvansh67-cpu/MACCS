from fastapi import APIRouter

from app.api.v1 import (
    agents,
    audit,
    auth,
    checkpoints,
    contexts,
    github,
    impact,
    organizations,
    repositories,
    retention,
    subscriptions,
    webhooks,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(repositories.router)
api_v1_router.include_router(agents.router)
api_v1_router.include_router(webhooks.router)
api_v1_router.include_router(github.router)
api_v1_router.include_router(contexts.router)
api_v1_router.include_router(checkpoints.router)
api_v1_router.include_router(impact.router)
api_v1_router.include_router(subscriptions.router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(retention.router)
