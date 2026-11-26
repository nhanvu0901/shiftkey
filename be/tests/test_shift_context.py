import json
from unittest.mock import Mock

import pytest

from app.models.calendar import CalendarEvent
from app.models.notification import Notification
from app.services.shift_context_service import ShiftContextService

WORK = CalendarEvent(
    id="work", title="Work shift", category="WORK",
    start="2026-10-24T09:00:00-03:00", end="2026-10-24T15:00:00-03:00",
)
NOTE = Notification(
    id="n1", source="ShiftPal", sender="ShiftPal",
    received_at="2026-10-23T08:00:00-03:00",
    text="Confirmed: your Oct 24 shift is now 18:00-22:00, replacing 09:00-15:00.",
)


def response(**fields):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(fields)}}]}


def apply(notifications, events, *replies):
    client = Mock()
    client.post_json.side_effect = replies
    service = ShiftContextService(client, "chat")
    updated, contexts = service.resolve(notifications, events)
    assert client.post_json.call_count == len(notifications)
    for call in client.post_json.call_args_list:
        path, body = call.args
        assert path == "/api/v1/chat/completions"
        assert set(json.loads(body["messages"][1]["content"])) == {"notification"}
    return updated, contexts


def test_reschedule_uses_old_time_to_find_one_shift_on_the_same_day():
    other = WORK.model_copy(update={"id": "other", "start": WORK.start.replace(hour=7),
                                    "end": WORK.end.replace(hour=8)})
    events, contexts = apply([NOTE], [WORK, other], response(
        confirmed_change=True, change_type="reschedule",
        old_start="2026-10-24T09:00:00-03:00",
        new_start="2026-10-24T18:00:00-03:00", new_end="2026-10-24T22:00:00-03:00",
    ))
    assert events[0].id == "work" and events[0].start.hour == 18
    assert events[1] == other and WORK.start.hour == 9
    assert contexts[0].original_shift == WORK
    assert contexts[0].source_notifications == [NOTE]
    assert contexts[0].applied


def test_cover_removes_only_the_identified_work_shift():
    swim = WORK.model_copy(update={"id": "swim", "category": "SWIM"})
    events, contexts = apply([NOTE], [WORK, swim], response(
        confirmed_change=True, change_type="covered", old_date="2026-10-24",
    ))
    assert events == [swim]
    assert contexts[0].applied and contexts[0].updated_shift is None


def test_new_shift_is_added_only_once():
    new_note = NOTE.model_copy(update={"id": "n2"})
    new_assignment = response(confirmed_change=True, change_type="add",
                              new_start="2026-10-25T10:00:00-03:00", new_end="2026-10-25T16:00:00-03:00")
    events, contexts = apply([NOTE, new_note], [WORK], new_assignment, new_assignment)
    assert len(events) == 2
    assert events[1].category == "WORK"
    assert events[1].start.date().isoformat() == "2026-10-25"
    assert contexts[0].applied and not contexts[1].applied


def test_unconfirmed_notification_leaves_times_empty_and_schedule_unchanged():
    events, contexts = apply([NOTE], [WORK], response(confirmed_change=False))
    assert events == [WORK]
    assert not contexts[0].applied and not contexts[0].needs_review
    assert contexts[0].extraction.model_dump() == {
        "confirmed_change": False, "change_type": None, "old_date": None,
        "old_start": None, "old_end": None, "new_start": None, "new_end": None,
    }


@pytest.mark.parametrize("reply, second_shift", [
    (response(confirmed_change=True, change_type="covered", old_date="2026-10-24"), True),
    (response(confirmed_change=True, change_type="reschedule", old_date="2026-10-24",
              new_start="2026-10-24T18:00:00-03:00"), False),
    (response(confirmed_change=True, change_type="covered", old_start="2026-10-24T08:00:00-03:00"), False),
    ({"choices": []}, False),
])
def test_ambiguous_or_invalid_notification_does_not_block_another_change(reply, second_shift):
    later = NOTE.model_copy(update={"id": "n2", "received_at": NOTE.received_at.replace(minute=15)})
    base = [WORK]
    if second_shift:
        base.append(WORK.model_copy(update={"id": "other", "start": WORK.start.replace(hour=16),
                                           "end": WORK.end.replace(hour=18)}))
    events, contexts = apply([later, NOTE], base, reply, response(
        confirmed_change=True, change_type="add",
        new_start="2026-10-25T10:00:00-03:00", new_end="2026-10-25T16:00:00-03:00",
    ))
    assert events[:-1] == base and events[-1].start.day == 25
    assert contexts[1].needs_review and not contexts[1].applied
    assert contexts[0].applied
