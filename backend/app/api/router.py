from fastapi import APIRouter

from app.api.routes import (
    agent,
    chat,
    datasets,
    experiences,
    experiments,
    health,
    journals,
    literature,
    mcp,
    modules,
    papers,
    ppt,
    rag,
    repro,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(modules.router)
api_router.include_router(chat.router)
api_router.include_router(papers.router)
api_router.include_router(ppt.router)
api_router.include_router(journals.router)
api_router.include_router(rag.router)
api_router.include_router(datasets.router)
api_router.include_router(literature.router)
api_router.include_router(mcp.router)
api_router.include_router(repro.router)
api_router.include_router(experiments.router)
api_router.include_router(experiences.router)
api_router.include_router(agent.router)
