from typing import Annotated

from fastapi import Depends

from app.clients.openrouter import OpenRouterClient
from app.core.config import PROJECT_ROOT, CacheMode, Settings, get_settings
from app.services.calendar_service import CalendarService
from app.services.notification_service import NotificationService
from app.services.review_service import ReviewService
from app.services.draft_service import DraftService
from app.services.shift_context_service import ShiftContextService


def get_notification_service(
    settings: Annotated[Settings, Depends(get_settings)],
    cache_mode: CacheMode | None = None,
) -> NotificationService:
    if cache_mode is not None:
        settings = settings.model_copy(update={"cache_mode": cache_mode})
    return NotificationService(
        client=OpenRouterClient(settings),
        decision_model=settings.jev_model,
        confidence_min=settings.confidence_min,
    )


def get_calendar_service() -> CalendarService:
    return CalendarService(calendar_path=PROJECT_ROOT / "data" / "calendar.ics")


def get_review_service(
    settings: Annotated[Settings, Depends(get_settings)],
    calendar_service: Annotated[CalendarService, Depends(get_calendar_service)],
    cache_mode: CacheMode | None = None,
) -> ReviewService:
    if cache_mode is not None:
        settings = settings.model_copy(update={"cache_mode": cache_mode})
    return ReviewService(
        client=OpenRouterClient(settings),
        chat_model=settings.chat_model,
        calendar_service=calendar_service,
        draft_service=DraftService(OpenRouterClient(settings), settings.chat_model, settings.jev_model),
        shift_context_service=ShiftContextService(OpenRouterClient(settings), settings.chat_model),
    )
