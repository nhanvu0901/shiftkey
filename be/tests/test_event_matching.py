import json
from unittest.mock import Mock

import pytest

from app.models.calendar import CalendarEvent
from app.models.notification import NotificationAnalysis
from app.services.review_service import ReviewService


def notification(uid="n1", source="ShiftPal", needs_review=False):
    return NotificationAnalysis(
        id=uid, source=source, sender=source,
        received_at="2026-10-22T20:15:00-03:00", text="Swap request declined for Oct 24.",
        category="swap_result", confidence=0.95,
        needs_review=needs_review,
    )


def event(uid="work"):
    return CalendarEvent(
        id=uid, title="Work shift", category="WORK",
        start="2026-10-24T09:00:00-03:00", end="2026-10-24T15:00:00-03:00",
    )


def response(ids=None, candidates=None, status="matched", needs_review=False):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
        "matched_event_ids": ["work"] if ids is None else ids,
        "candidate_event_ids": [] if candidates is None else candidates,
        "match_status": status, "needs_review": needs_review, "reason": "Test explanation.",
    })}}]}


@pytest.fixture
def matcher():
    client = Mock()
    client.post_json.return_value = response()
    return ReviewService(
        calendar_service=Mock(),
        client=client, chat_model="test/chat-only",
        draft_service=Mock(),
        shift_context_service=Mock(),
    )


def test_loop_calls_chat_once_per_related_notification_regardless_of_source(matcher):
    matcher.client.post_json.side_effect = [response(), response(), response()]
    notes = [notification("n1"), notification("private", "Messages"), notification("n2")]
    events = [event()]
    results = matcher.match_event_notifications(notes, events)

    assert [item.notification.id for item in results] == ["n1", "private", "n2"]
    assert matcher.client.post_json.call_count == 3
    for call, note in zip(matcher.client.post_json.call_args_list, notes):
        path, body = call.args
        assert path == "/api/v1/chat/completions"
        assert body["model"] == "test/chat-only"
        assert "response_format" not in body
        assert "2026-10-23T09:00:00-03:00" in body["messages"][0]["content"]
        state = json.loads(body["messages"][1]["content"])
        assert state["notification"]["id"] == note.id
        assert state["notification"]["received_at"] == note.received_at.isoformat()
        assert "notifications" not in state
        assert state["calendar_events"] == [item.model_dump(mode="json") for item in events]
    assert results[0].matched_events == events


def test_one_notification_can_match_multiple_events_in_one_call(matcher):
    matcher.client.post_json.return_value = response(ids=["work", "second", "work"])
    events = [event(), event("second")]
    result = matcher.match_event_notifications([notification()], events)[0]
    assert [item.id for item in result.matched_events] == ["work", "second"]
    assert matcher.client.post_json.call_count == 1
    assert events[0].start.hour == 9


@pytest.mark.parametrize("model_result", [
    {}, {"choices": []}, {"choices": [{"message": {"content": "not JSON"}}]},
    {"choices": [{"message": {"content": None}}]},
    response(ids=["invented-event"]),
    response(candidates=["invented-event"]),
    response(ids=[]),
    response(candidates=["work"]),
    response(status="not_found"),
    response(ids=[], status="ambiguous"),
    response(ids=[], candidates=["work"], status="not_found"),
    response(ids=["work"], candidates=["work"], status="partial"),
])
def test_invalid_or_invented_model_matches_require_review(matcher, model_result):
    matcher.client.post_json.return_value = model_result
    result = matcher.match_event_notifications([notification()], [event()])[0]
    assert result.matched_events == []
    assert result.needs_review
    assert result.match_status == "not_found"
    assert "validated" in result.reason


@pytest.mark.parametrize("status,ids,candidates", [
    ("partial", ["work"], []),
    ("ambiguous", [], ["work", "second"]),
    ("not_found", [], []),
])
def test_uncertain_status_forces_review_even_if_model_says_false(matcher, status, ids, candidates):
    matcher.client.post_json.return_value = response(ids=ids, candidates=candidates, status=status)
    result = matcher.match_event_notifications([notification()], [event(), event("second")])[0]
    assert result.match_status == status
    assert result.needs_review
    assert [item.id for item in result.candidate_events] == candidates


def test_existing_classification_review_flag_is_preserved(matcher):
    result = matcher.match_event_notifications([notification(needs_review=True)], [event()])[0]
    assert result.match_status == "matched"
    assert result.needs_review


def test_invalid_response_does_not_prevent_matching_next_notification(matcher):
    matcher.client.post_json.side_effect = [{"choices": []}, response()]
    results = matcher.match_event_notifications([notification("n1"), notification("n2")], [event()])
    assert results[0].needs_review
    assert results[1].matched_events[0].id == "work"
    assert matcher.client.post_json.call_count == 2


def test_json_code_fence_is_accepted(matcher):
    model_result = response()
    content = model_result["choices"][0]["message"]["content"]
    model_result["choices"][0]["message"]["content"] = "\u0060\u0060\u0060json\n" + content + "\n\u0060\u0060\u0060"
    matcher.client.post_json.return_value = model_result
    assert matcher.match_event_notifications([notification()], [event()])[0].match_status == "matched"


@pytest.mark.parametrize("needs_review", [False, True])
def test_not_related_skips_chat_and_preserves_classification_review_flag(matcher, needs_review):
    note = notification(source="Instagram", needs_review=needs_review).model_copy(update={"category": "not_related"})
    results = matcher.match_event_notifications([note], [event()])
    assert len(results) == 1
    assert results[0].notification.category == "not_related"
    assert results[0].matched_events == []
    assert results[0].needs_review is needs_review
    matcher.client.post_json.assert_not_called()


def test_truncated_response_requires_review_even_if_json_looks_complete(matcher):
    model_result = response()
    model_result["choices"][0]["finish_reason"] = "length"
    matcher.client.post_json.return_value = model_result
    result = matcher.match_event_notifications([notification()], [event()])[0]
    assert result.matched_events == []
    assert result.needs_review
