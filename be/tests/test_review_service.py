from types import SimpleNamespace
from unittest.mock import Mock

from app.core.exceptions import AIError
from app.models.calendar import CalendarEvent
from app.models.notification import Notification
from app.models.shift_context import ShiftContext
from app.services.review_service import ReviewService


def test_review_uses_updated_calendar_for_conflicts_even_if_draft_fails():
    note = Notification(
        id="n1", source="ShiftPal", sender="ShiftPal",
        received_at="2026-10-22T20:15:00-03:00", text="Morgan is covering your shift.",
    )
    event = CalendarEvent(
        id="work", title="Work shift", category="WORK",
        start="2026-10-24T09:00:00-03:00", end="2026-10-24T15:00:00-03:00",
    )
    context = ShiftContext(
        status="cancelled", summary="Shift covered.", original_shift=event,
        source_notifications=[note], applied=True,
    )
    calendar = SimpleNamespace(load_events=Mock(return_value=[event]), find_conflicts=Mock(return_value=[]))
    drafts = SimpleNamespace(create=Mock(side_effect=AIError("Draft service unavailable")))
    shifts = SimpleNamespace(resolve=Mock(return_value=([], [context])))
    service = ReviewService(
        calendar_service=calendar, client=Mock(), chat_model="test/chat",
        draft_service=drafts, shift_context_service=shifts,
    )

    result = service.review([note])

    shifts.resolve.assert_called_once_with([note], [event])
    calendar.find_conflicts.assert_called_once_with([])
    assert result.effective_calendar == []
    assert result.matches[0].matched_events == [event]
    assert result.shift_contexts == [context]
    assert result.draft is None
    assert result.draft_error == "Draft service unavailable"
