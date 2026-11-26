from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.models.calendar import CalendarConflict, CalendarEvent
from app.models.draft import MessageDraft
from app.models.notification import Notification, NotificationAnalysis
from app.models.shift_context import ShiftContext

MatchStatus = Literal["matched", "partial", "ambiguous", "not_found"]


class ReviewRequest(BaseModel):
    notifications: list[Notification] = Field(min_length=1)


class MatchNotificationsRequest(BaseModel):
    notifications: list[NotificationAnalysis] = Field(min_length=1)


class EventMatchDecision(BaseModel):
    matched_event_ids: list[str]
    candidate_event_ids: list[str]
    match_status: MatchStatus
    needs_review: bool
    reason: str = Field(min_length=1)


class NotificationEventMatch(BaseModel):
    notification: NotificationAnalysis
    matched_events: list[CalendarEvent]
    needs_review: bool = False
    candidate_events: list[CalendarEvent] = Field(default_factory=list)
    match_status: MatchStatus = "matched"
    reason: str = ""


class ReviewResponse(BaseModel):
    matches: list[NotificationEventMatch]


class ReviewAnalysisResponse(ReviewResponse):
    demo_now: AwareDatetime
    buffer_minutes: int = 30
    conflicts: list[CalendarConflict]
    draft: MessageDraft | None
    draft_error: str | None = None
    shift_contexts: list[ShiftContext] = Field(default_factory=list)
    effective_calendar: list[CalendarEvent] = Field(default_factory=list)
