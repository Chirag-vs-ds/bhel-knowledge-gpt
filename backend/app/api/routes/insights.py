from fastapi import APIRouter, Depends, HTTPException

from app.auth import get_current_user
from app.models.schemas import DocumentInsights
from app.services.document_insights import get_all_insights, get_insights

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("", response_model=list[DocumentInsights])
def list_insights(_user: dict | None = Depends(get_current_user)) -> list[DocumentInsights]:
    return [DocumentInsights(**i) for i in get_all_insights()]


@router.get("/{document_id}", response_model=DocumentInsights)
def document_insights(
    document_id: str,
    _user: dict | None = Depends(get_current_user),
) -> DocumentInsights:
    data = get_insights(document_id)
    if not data:
        raise HTTPException(status_code=404, detail="Insights not found")
    return DocumentInsights(**data)
