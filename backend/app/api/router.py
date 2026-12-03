from fastapi import APIRouter

from app.api.routes import (
    agent,
    chat,
    datasets,
    experiences,
    experiments,
    health,
    modules,
    papers,
    repro,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(modules.router)
api_router.include_router(chat.router)
api_router.include_router(papers.router)
api_router.include_router(datasets.router)
api_router.include_router(repro.router)
api_router.include_router(experiments.router)
api_router.include_router(experiences.router)
api_router.include_router(agent.router)
