from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import get_review_service
from app.models.review import MatchNotificationsRequest, ReviewRequest, ReviewResponse, ReviewAnalysisResponse
from app.models.draft import DraftCheckRequest, DraftChecks
from app.services.review_service import ReviewService

router = APIRouter(prefix="/review", tags=["review"])


@router.post("", response_model=ReviewAnalysisResponse)
def review(
    body: ReviewRequest,
    service: Annotated[ReviewService, Depends(get_review_service)],
) -> ReviewAnalysisResponse:
    return service.review(body.notifications)


@router.post("/draft/check", response_model=DraftChecks)
def check_draft(
    body: DraftCheckRequest,
    service: Annotated[ReviewService, Depends(get_review_service)],
) -> DraftChecks:
    events = service.calendar_service.load_events()
    events, contexts = service.shift_context_service.resolve(body.notifications, events)
    important = [conflict for conflict in service.upcoming_conflicts(events) if conflict.priority == "high"]
    return service.draft_service.check(body.text, important, [context for context in contexts if context.applied])


@router.post("/matches", response_model=ReviewResponse)
def match_notifications(
    body: MatchNotificationsRequest,
    service: Annotated[ReviewService, Depends(get_review_service)],
) -> ReviewResponse:
    events = service.calendar_service.load_events()
    return ReviewResponse(matches=service.match_event_notifications(body.notifications, events))
