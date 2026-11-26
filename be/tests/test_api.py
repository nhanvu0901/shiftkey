import json

import pytest
import requests
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.dependencies import get_notification_service
from app.core.config import get_settings
from app.services.notification_service import NotificationService
from helpers import SampleClient, SampleMatchingClient, SampleDraftClient, SampleContextClient, review_reply, decisions

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def api():
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        yield client


async def test_health_and_interactive_docs_are_available(api):
    assert (await api.get("/health")).json() == {"status": "ok"}
    assert (await api.get("/docs")).status_code == 200


async def test_calendar_load_returns_a_list_of_events(api):
    response = await api.post("/api/calendar/load_event")
    assert response.status_code == 200
    events = response.json()
    assert isinstance(events, list)
    assert {event["category"] for event in events} == {"WORK", "SWIM", "SCHOOL"}
    assert all(event["id"] and event["title"] and event["start"] and event["end"] for event in events)


async def test_matching_endpoint_calls_chat_per_notification_and_replays_cache(api, monkeypatch, notification_payload):
    from app.models.notification import Notification
    analyzed = NotificationService(
        client=SampleClient(), decision_model="test/decision",
    ).analyze([Notification.model_validate(item) for item in notification_payload["notifications"]])
    sample = SampleMatchingClient()

    def post(url, **kwargs):
        data = sample.post_json(url.removeprefix("https://openrouter.ai"), kwargs["json"])
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(data).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    response = await api.post("/api/review/matches", json=analyzed.model_dump(mode="json"))
    assert response.status_code == 200
    matches = {item["notification"]["id"]: item for item in response.json()["matches"]}
    assert matches["n1"]["match_status"] == "matched"
    assert matches["n3"]["match_status"] == "partial"
    assert matches["n4"]["matched_events"] == []
    assert matches["n7"]["needs_review"]
    assert matches["n8"]["notification"]["category"] == "not_related"
    assert matches["n9"]["matched_events"] == []
    assert not matches["n9"]["needs_review"]
    assert [item["id"] for item in sample.states] == ["n1", "n2", "n3", "n4", "n5", "n6", "n7", "n10", "n11", "n12"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Readonly matching called network"))
    replay = await api.post("/api/review/matches?cache_mode=readonly", json=analyzed.model_dump(mode="json"))
    assert replay.status_code == 200
    assert replay.json() == response.json()


async def test_conflict_endpoint_is_independent_of_notifications_and_ai(api, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Conflicts called AI"))
    response = await api.get("/api/calendar/conflicts")
    assert response.status_code == 200
    assert response.json()["buffer_minutes"] == 30
    conflicts = response.json()["conflicts"]
    assert len(conflicts) == 6
    assert [item["priority"] for item in conflicts].count("low") == 1
    assert (await api.get("/api/calendar/conflicts?buffer_minutes=-1")).status_code == 422


async def test_matching_readonly_cache_miss_never_calls_chat(api, monkeypatch, notification_payload):
    from app.models.notification import Notification
    analyzed = NotificationService(
        client=SampleClient(), decision_model="test/decision",
    ).analyze([Notification.model_validate(item) for item in notification_payload["notifications"]])
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Readonly cache miss called network"))
    response = await api.post("/api/review/matches?cache_mode=readonly", json=analyzed.model_dump(mode="json"))
    assert response.status_code == 503
    assert "cache" in response.json()["detail"]


async def test_review_extracts_each_notification_and_replays_cache(api, monkeypatch, notification_payload):
    drafting = SampleDraftClient()
    context = SampleContextClient()

    def post(url, **kwargs):
        path = url.removeprefix("https://openrouter.ai")
        data = review_reply(path, kwargs["json"], drafting, context)
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(data).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    response = await api.post("/api/review", json=notification_payload)
    assert response.status_code == 200
    assert len(response.json()["matches"]) == 12
    assert len(context.states) == 12
    result = response.json()
    assert len(result["conflicts"]) == 4
    assert result["draft"]["checks"]["passed"]
    text = result["draft"]["text"]
    for day in ("2026-10-23", "2026-10-25", "2026-11-28"):
        assert day in text
    assert "2026-10-17" not in text and "2026-11-10" not in text
    assert "2026-10-24" not in text and "2026-11-14" not in text
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Readonly review called network"))
    replay = await api.post("/api/review?cache_mode=readonly", json=notification_payload)
    assert replay.status_code == 200
    assert replay.json() == response.json()


async def test_api_pipeline_and_offline_replay(api, monkeypatch, notification_payload):
    sample = SampleClient()

    def post(url, **kwargs):
        data = sample.post_json(url.removeprefix("https://openrouter.ai"), kwargs["json"])
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(data).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    live = await api.post("/api/notifications/analyze?cache_mode=readwrite", json=notification_payload)
    assert live.status_code == 200
    result = live.json()
    assert len(result["notifications"]) == 12
    assert len(sample.states) == 12
    assert result["notifications"][0]["category"] == "swap_result"
    assert set(result) == {"notifications"}

    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Offline replay called network"))
    replay = await api.post("/api/notifications/analyze?cache_mode=readonly", json=notification_payload)
    assert replay.status_code == 200
    assert replay.json() == result


async def test_review_off_bypasses_existing_cache_for_both_models(api, monkeypatch, notification_payload):
    drafting = SampleDraftClient()
    context = SampleContextClient()

    def post(url, **kwargs):
        path = url.removeprefix("https://openrouter.ai")
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(review_reply(path, kwargs["json"], drafting, context)).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    warm = await api.post("/api/review?cache_mode=readwrite", json=notification_payload)
    assert warm.status_code == 200
    cache_dir = get_settings().cache_dir
    original_cache = {p.name: p.read_bytes() for p in cache_dir.glob("*.json")}
    monkeypatch.setenv("CACHE_MODE", "readonly")
    for run in (2, 3):
        fresh = await api.post("/api/review?cache_mode=off", json=notification_payload)
        assert fresh.status_code == 200
        assert len(drafting.states) == 2 * run
        assert len(context.states) == 12 * run
    assert {p.name: p.read_bytes() for p in cache_dir.glob("*.json")} == original_cache


async def test_api_missing_key_returns_clear_service_error(api, notification_payload):
    result = await api.post("/api/notifications/analyze", json=notification_payload)
    assert result.status_code == 503
    assert "OPENROUTER_API_KEY" in result.json()["detail"]


async def test_confirmed_notifications_change_conflicts_and_dana_draft(api, monkeypatch):
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    payload = json.loads((root / "data/notifications.json").read_text())
    calendar_file = root / "data/calendar.ics"
    original_calendar = calendar_file.read_bytes()
    drafting, context = SampleDraftClient(), SampleContextClient()

    def post(url, **kwargs):
        path = url.removeprefix("https://openrouter.ai")
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(review_reply(path, kwargs["json"], drafting, context)).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    result = await api.post("/api/review?cache_mode=off", json=payload)
    assert result.status_code == 200
    data = result.json()
    assert len(data["matches"]) == 12
    contexts = {item["source_notifications"][0]["id"]: item for item in data["shift_contexts"]}
    assert {key: item["extraction"]["change_type"] for key, item in contexts.items() if item["applied"]} == {
        "n10": "covered", "n11": "reschedule", "n12": "add",
    }
    assert not contexts["n2"]["extraction"]["confirmed_change"]
    assert contexts["n2"]["extraction"]["new_start"] is None
    assert not contexts["n2"]["applied"]
    assert len(data["effective_calendar"]) == 101
    assert len(data["conflicts"]) == 4
    added = next(item for item in data["shift_contexts"] if item["status"] == "new_shift_confirmed")
    assert added["original_shift"] is None and added["applied"]
    assert added["updated_shift"]["start"] == "2026-10-25T10:00:00-03:00"
    assert next(item for item in data["matches"] if item["notification"]["id"] == "n12")["match_status"] == "not_found"
    text = data["draft"]["text"]
    assert "2026-10-23" in text and "2026-11-28" in text
    assert "2026-10-25 10:00-16:00" in text
    assert "2026-10-24" not in text and "2026-11-14" not in text
    assert any(item["status"] == "cancelled" for item in drafting.states[0]["shift_contexts"])
    assert any(item["status"] == "change_confirmed" for item in drafting.states[0]["shift_contexts"])
    checked = await api.post("/api/review/draft/check?cache_mode=off", json={"text": text, "notifications": payload["notifications"]})
    assert checked.status_code == 200 and checked.json()["passed"]
    assert len(context.states) == 24
    assert calendar_file.read_bytes() == original_calendar
    # A later run starts from the baseline, not the previous effective calendar.
    only_new_shift = {"notifications": [note for note in payload["notifications"] if note["id"] == "n12"]}
    fresh = await api.post("/api/review?cache_mode=off", json=only_new_shift)
    assert fresh.status_code == 200
    reset_calendar = fresh.json()["effective_calendar"]
    assert len(reset_calendar) == 102
    assert any(event["category"] == "WORK" and event["start"].startswith("2026-10-24") for event in reset_calendar)
    original_nov14 = next(event for event in reset_calendar if event["category"] == "WORK" and event["start"].startswith("2026-11-14"))
    assert original_nov14["start"][11:16] == "10:00"
    assert calendar_file.read_bytes() == original_calendar


async def test_edited_draft_is_checked_against_server_conflicts(api, monkeypatch):
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["json"])
        assert url.endswith("/api/alpha/decisions")
        state = json.loads(kwargs["json"]["state"])
        assert [item["work_shift"]["start"][:10] for item in state["conflicts"]] == [
            "2026-10-23", "2026-10-24", "2026-11-14", "2026-11-28",
        ]
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"answers": {"draft_ok": {"type": "noul", "noul": .95}}}).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    wrong = await api.post("/api/review/draft/check?cache_mode=off", json={"text": "Hi Dana, I cannot work tomorrow."})
    assert wrong.status_code == 200
    assert not wrong.json()["facts_ok"] and not wrong.json()["passed"]
    assert not calls
    text = ("Hi Dana, could we adjust these shifts because they overlap required meets and travel?\n"
            "- 2026-10-23 16:00-22:00\n- 2026-10-24 09:00-15:00\n"
            "- 2026-11-14 10:00-16:00\n- 2026-11-28 09:00-15:00\nThank you, Chloe")
    checked = await api.post("/api/review/draft/check?cache_mode=off", json={"text": text})
    assert checked.status_code == 200
    assert checked.json()["passed"]
    assert len(calls) == 1


async def test_api_readonly_cache_miss_returns_clear_service_error(api, notification_payload):
    result = await api.post("/api/notifications/analyze?cache_mode=readonly", json=notification_payload)
    assert result.status_code == 503
    assert "cache" in result.json()["detail"]


async def test_api_rejects_unknown_cache_mode(api, notification_payload):
    assert (await api.post("/api/notifications/analyze?cache_mode=wrong", json=notification_payload)).status_code == 422


async def test_api_honors_environment_readonly(api, monkeypatch, notification_payload):
    monkeypatch.setenv("CACHE_MODE", "readonly")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Environment readonly called network"))
    result = await api.post("/api/notifications/analyze", json=notification_payload)
    assert result.status_code == 503
    assert "cache" in result.json()["detail"]
    # An explicit mode takes precedence over the environment.
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    override = await api.post("/api/notifications/analyze?cache_mode=readwrite", json=notification_payload)
    assert override.status_code == 503
    assert "OPENROUTER_API_KEY" in override.json()["detail"]


async def test_invalid_environment_mode_has_clear_error(api, monkeypatch, notification_payload):
    monkeypatch.setenv("CACHE_MODE", "typo")
    result = await api.post("/api/notifications/analyze", json=notification_payload)
    assert result.status_code == 503
    assert "CACHE_MODE" in result.json()["detail"]


async def test_nonfinite_confidence_does_not_break_json_response(notification_payload):
    class Client(SampleClient):
        def post_json(self, path, body):
            return decisions("new_shift", confidence=float("inf"))

    application = create_app()
    settings = get_settings()
    application.dependency_overrides[get_notification_service] = lambda: NotificationService(
        client=Client(), decision_model=settings.jev_model, confidence_min=settings.confidence_min,
    )
    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as api:
        result = await api.post("/api/notifications/analyze", json=notification_payload)
    assert result.status_code == 200
    assert all(n["needs_review"] and n["confidence"] is None for n in result.json()["notifications"])


async def test_analysis_uses_request_data_instead_of_sample_files(api, monkeypatch):
    states = []

    def post(url, **kwargs):
        state = json.loads(kwargs["json"]["state"])
        states.append(state)
        data = decisions("not_related" if state["id"] == "private" else "info_only")
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(data).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    result = await api.post("/api/notifications/analyze", json={"notifications": [
        {"id": "custom-school", "source": "Brightspace", "sender": "School",
         "received_at": "2026-11-23T10:00:00-04:00", "text": "The course handbook has been updated."},
        {"id": "private", "source": "Messages", "sender": "Friend",
         "received_at": "2026-11-23T10:00:00-04:00", "text": "See you tomorrow at 2."},
    ]})
    assert result.status_code == 200
    assert [n["id"] for n in result.json()["notifications"]] == ["custom-school", "private"]
    assert [n["category"] for n in result.json()["notifications"]] == ["info_only", "not_related"]
    assert set(result.json()) == {"notifications"}
    assert [state["id"] for state in states] == ["custom-school", "private"]
    assert "evaluation" not in result.json()


async def test_analysis_rejects_notifications_with_missing_fields(api):
    result = await api.post("/api/notifications/analyze", json={"notifications": [{"id": "incomplete"}]})
    assert result.status_code == 422


async def test_any_source_requires_an_ai_key_when_uncached(api, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Missing API key reached network"))
    result = await api.post("/api/notifications/analyze", json={"notifications": [
        {"id": "private", "source": "Messages", "sender": "Friend",
         "received_at": "2026-11-23T10:00:00-04:00", "text": "Private message."},
    ]})
    assert result.status_code == 503
    assert "OPENROUTER_API_KEY" in result.json()["detail"]
    assert "Private message." not in result.text


async def test_instagram_notification_is_classified_as_not_related(api, monkeypatch):
    states = []

    def post(url, **kwargs):
        states.append(json.loads(kwargs["json"]["state"]))
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(decisions("not_related")).encode()
        return response

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    payload = {
        "id": "n9", "source": "Instagram", "sender": "Instagram",
        "received_at": "2026-10-23T00:48:00-03:00",
        "text": "maddie.swims and 3 others liked your story.",
    }
    response = await api.post("/api/notifications/analyze", json={"notifications": [payload]})
    assert response.status_code == 200
    assert states == [payload]
    result = response.json()["notifications"][0]
    assert result["category"] == "not_related"
    assert not result["needs_review"]


async def test_analysis_rejects_timestamp_without_timezone(api, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Invalid input reached AI"))
    result = await api.post("/api/notifications/analyze", json={"notifications": [
        {"id": "missing-timezone", "source": "ShiftPal", "sender": "ShiftPal",
         "received_at": "2026-11-23T10:00:00", "text": "Shift tomorrow at 4 PM."},
    ]})
    assert result.status_code == 422


async def test_analysis_requires_a_request_body(api):
    assert (await api.post("/api/notifications/analyze")).status_code == 422


async def test_validation_errors_do_not_echo_private_message_content(api):
    result = await api.post("/api/notifications/analyze", json={"notifications": [
        {"source": "Messages", "sender": "Private sender", "text": "PRIVATE_MARKER",
         "received_at": "2026-11-23T10:00:00-04:00"},
    ]})
    assert result.status_code == 422
    assert "PRIVATE_MARKER" not in result.text
    assert "Private sender" not in result.text
    assert result.json()["detail"][0]["loc"] == ["body", "notifications", 0, "id"]


@pytest.mark.parametrize("timestamp", [123, "123"])
async def test_numeric_timestamp_is_rejected(api, timestamp):
    result = await api.post("/api/notifications/analyze", json={"notifications": [
        {"id": "private", "source": "Messages", "sender": "Friend",
         "received_at": timestamp, "text": "Private message."},
    ]})
    assert result.status_code == 422
