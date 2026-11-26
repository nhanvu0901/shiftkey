import json
from unittest.mock import Mock

import pytest

from app.core.exceptions import AIError
from app.models.calendar import CalendarConflict, CalendarEvent, ConflictMatch
from app.services.draft_service import DraftService


def conflict():
    work = CalendarEvent(id="work", title="Work shift", category="WORK",
                         start="2026-10-24T09:00:00-03:00", end="2026-10-24T15:00:00-03:00")
    swim = CalendarEvent(id="swim", title="Swim meet", category="SWIM",
                         start="2026-10-24T08:00:00-03:00", end="2026-10-24T17:00:00-03:00")
    return CalendarConflict(work_shift=work, commitments=[ConflictMatch(event=swim, conflict_type="overlap")], priority="high")


GOOD = "Hi Dana, could we adjust my shift because of a swim meet?\n- 2026-10-24 09:00-15:00\nThank you, Chloe"


def chat(text):
    return {"choices": [{"finish_reason": "stop", "message": {"content": text}}]}


def decision(probability=.95):
    return {"answers": {"draft_ok": {"type": "noul", "noul": probability}}}


def service(*replies):
    client = Mock()
    client.post_json.side_effect = replies
    return DraftService(client, "test/chat", "test/decision")


def test_draft_is_generated_and_checked_against_conflicts():
    draft_service = service(chat(GOOD), decision())
    draft = draft_service.create([conflict()])
    assert draft.text == GOOD
    assert draft.checks.passed
    paths = [call.args[0] for call in draft_service.client.post_json.call_args_list]
    assert paths == ["/api/v1/chat/completions", "/api/alpha/decisions"]
    state = json.loads(draft_service.client.post_json.call_args_list[0].args[1]["messages"][1]["content"])
    assert state["conflicts"][0]["work_shift"]["id"] == "work"


@pytest.mark.parametrize("text", [
    "Hi Dana, could I change my shift? Thanks, Chloe",
    GOOD.replace("09:00-15:00", "10:00-16:00"),
    GOOD + "\nAlso 2026-10-25.",
])
def test_missing_dates_wrong_times_and_extra_dates_fail_python_checks(text):
    draft_service = service()
    checks = draft_service.check(text, [conflict()])
    assert not checks.facts_ok
    assert not checks.passed
    assert checks.issues
    draft_service.client.post_json.assert_not_called()


def test_failed_draft_is_regenerated_once():
    draft_service = service(chat("Missing dates."), chat(GOOD), decision())
    assert draft_service.create([conflict()]).checks.passed
    assert draft_service.client.post_json.call_count == 3


def test_twice_failed_draft_is_returned_for_manual_editing():
    draft_service = service(chat("Missing dates."), chat("Still missing."))
    draft = draft_service.create([conflict()])
    assert draft.text == "Still missing."
    assert not draft.checks.passed
    assert draft_service.client.post_json.call_count == 2


@pytest.mark.parametrize("answer", [
    {"type": "refusal"}, {"type": "noul", "noul": True},
    {"type": "noul", "noul": float("nan")}, {"type": "noul", "noul": 2},
])
def test_uncertain_ai_checks_do_not_pass(answer):
    draft_service = service({"answers": {"draft_ok": answer}})
    checks = draft_service.check(GOOD, [conflict()])
    assert checks.facts_ok
    assert checks.ai_ok is None
    assert not checks.passed


def test_ai_rejection_does_not_pass():
    checks = service(decision(.3)).check(GOOD, [conflict()])
    assert checks.facts_ok
    assert checks.ai_ok is False
    assert not checks.passed


def test_ai_check_failure_preserves_draft_for_editing():
    draft_service = service(chat(GOOD), AIError("AI unavailable"))
    draft = draft_service.create([conflict()])
    assert draft.text == GOOD
    assert not draft.checks.passed
    assert draft.checks.issues


def test_incomplete_retry_preserves_previous_draft_for_editing():
    draft_service = service(chat("Please add the shifts manually."), {"choices": []})
    draft = draft_service.create([conflict()])
    assert draft.text == "Please add the shifts manually."
    assert not draft.checks.passed


def test_no_conflicts_does_not_generate_a_message():
    draft_service = service()
    assert draft_service.create([]) is None
    draft_service.client.post_json.assert_not_called()


def test_resolved_old_shift_cannot_be_requested_again_in_the_shift_list():
    from app.models.shift_context import ShiftContext
    original = conflict()
    moved = original.work_shift.model_copy(update={
        "start": original.work_shift.start.replace(hour=18),
        "end": original.work_shift.end.replace(hour=22),
    })
    current = original.model_copy(update={"work_shift": moved})
    context = ShiftContext(original_shift=original.work_shift, updated_shift=moved,
                           status="change_confirmed", summary="Changed", source_notifications=[], applied=True)
    draft_service = service()
    text = GOOD + "\n- 2026-10-24 18:00-22:00"
    checks = draft_service.check(text, [current], [context])
    assert not checks.facts_ok
    draft_service.client.post_json.assert_not_called()


def test_model_markdown_is_turned_into_plain_text_before_the_check():
    reply = "## Hi Dana\n**Shifts to adjust**\n- 2026-10-24 09:00-15:00\n* __2026-10-24__ 09:00-15:00\nThank you, Chloe"
    draft_service = service(chat(reply), decision())
    draft = draft_service.create([conflict()])
    assert "**" not in draft.text and "__" not in draft.text and "#" not in draft.text
    assert "Shifts to adjust" in draft.text
    assert "\n- 2026-10-24 09:00-15:00" in draft.text and "\n* 2026-10-24 09:00-15:00" in draft.text
    checked = json.loads(draft_service.client.post_json.call_args_list[1].args[1]["state"])["draft"]
    assert checked == draft.text
