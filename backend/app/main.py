from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analytics, auth_routes, chat, conversations, documents, health, insights, voice
from app.config import settings
from app.logging_config import setup_logging

setup_logging()

app = FastAPI(
    title=settings.app_name,
    description=(
        "Enterprise RAG knowledge assistant for BHEL — upload technical documents "
        "and get grounded answers with source citations."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api = settings.api_prefix
app.include_router(health.router, prefix=api)
app.include_router(auth_routes.router, prefix=api)
app.include_router(documents.router, prefix=api)
app.include_router(chat.router, prefix=api)
app.include_router(voice.router, prefix=api)
app.include_router(analytics.router, prefix=api)
app.include_router(conversations.router, prefix=api)
app.include_router(insights.router, prefix=api)


@app.get("/")
def root() -> dict:
    return {
        "app": settings.app_name,
        "docs": "/docs",
        "api": settings.api_prefix,
    }
