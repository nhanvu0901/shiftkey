from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import get_notification_service
from app.models.analysis import AnalyzeNotificationsRequest, AnalyzeNotificationsResponse
from app.services.notification_service import NotificationService


router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/analyze", response_model=AnalyzeNotificationsResponse)
def analyze_notifications(
    body: AnalyzeNotificationsRequest,
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> AnalyzeNotificationsResponse:
    return service.analyze(body.notifications)
