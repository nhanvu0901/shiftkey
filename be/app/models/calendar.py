from typing import Literal

from pydantic import AwareDatetime, BaseModel


class CalendarEvent(BaseModel):
    id: str
    title: str
    category: Literal["WORK", "SWIM", "SCHOOL"]
    start: AwareDatetime
    end: AwareDatetime
    optional: bool = False


class ConflictMatch(BaseModel):
    event: CalendarEvent
    conflict_type: Literal["overlap", "travel_buffer"]


class CalendarConflict(BaseModel):
    work_shift: CalendarEvent
    commitments: list[ConflictMatch]
    priority: Literal["high", "low"]


class CalendarConflictsResponse(BaseModel):
    buffer_minutes: int
    conflicts: list[CalendarConflict]
