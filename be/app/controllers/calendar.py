from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_calendar_service
from app.models.calendar import CalendarConflictsResponse, CalendarEvent
from app.services.calendar_service import CalendarService

router = APIRouter(prefix="/calendar", tags=["calendar"])

@router.post("/load_event", response_model=list[CalendarEvent])
def load_event(
    calender_service: Annotated[CalendarService, Depends(get_calendar_service)]
) -> list[CalendarEvent]:
    return calender_service.load_events()


@router.get("/conflicts", response_model=CalendarConflictsResponse)
def find_conflicts(
    service: Annotated[CalendarService, Depends(get_calendar_service)],
    buffer_minutes: Annotated[int, Query(ge=0, le=180)] = 30,
) -> CalendarConflictsResponse:
    return CalendarConflictsResponse(
        buffer_minutes=buffer_minutes,
        conflicts=service.find_conflicts(service.load_events(), buffer_minutes),
    )
