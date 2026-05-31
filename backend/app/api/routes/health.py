from fastapi import APIRouter

from app.config import settings
from app.models.schemas import HealthResponse
from app.services.rag import _llm_available
from app.services.vector_store import get_vector_store

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        documents_indexed=get_vector_store().count_documents(),
        chunks_indexed=get_vector_store().count_total_chunks(),
        llm_available=_llm_available(),
    )
