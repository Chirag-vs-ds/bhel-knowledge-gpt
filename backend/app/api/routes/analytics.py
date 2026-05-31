from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.models.schemas import AnalyticsDashboard
from app.services.analytics_store import get_dashboard

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsDashboard)
def analytics(_user: dict | None = Depends(get_current_user)) -> AnalyticsDashboard:
    return AnalyticsDashboard(**get_dashboard())
