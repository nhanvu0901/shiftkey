from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel

from app.models.calendar import CalendarEvent
from app.models.notification import Notification

ShiftStatus = Literal["unchanged", "new_shift_confirmed", "change_confirmed", "cancelled", "swap_declined", "pending", "uncertain"]


class ShiftExtraction(BaseModel):
    confirmed_change: bool
    change_type: Literal["reschedule", "add", "covered"] | None = None
    old_date: date | None = None
    old_start: AwareDatetime | None = None
    old_end: AwareDatetime | None = None
    new_start: AwareDatetime | None = None
    new_end: AwareDatetime | None = None


class ShiftContext(BaseModel):
    original_shift: CalendarEvent | None = None
    updated_shift: CalendarEvent | None = None
    status: ShiftStatus
    summary: str
    source_notifications: list[Notification]
    applied: bool = False
    needs_review: bool = False
    extraction: ShiftExtraction | None = None
