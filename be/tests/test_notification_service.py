import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.core.config import Settings
from app.models.notification import Notification
from app.services.notification_service import NotificationService
from helpers import SampleClient, decisions


def analyze(client):
    path = Path(__file__).resolve().parents[2] / "data" / "notifications.json"
    payload = json.loads(path.read_text())
    notifications = [Notification.model_validate(item) for item in payload["notifications"]]
    settings = Settings()
    return NotificationService(
        client=client, decision_model=settings.jev_model, confidence_min=settings.confidence_min,
    ).analyze(notifications).model_dump(mode="json")


def test_notification_service_sends_its_injected_decision_model():
    calls = []

    class Client:
        def post_json(self, path, body):
            calls.append((path, body["model"]))
            return decisions()

    service = NotificationService(
        client=Client(), decision_model="test/decision-only", confidence_min=0.60,
    )
    notification = Notification(
        id="test", source="ShiftPal", sender="ShiftPal",
        received_at="2026-11-24T10:00:00-04:00", text="New work shift.",
    )
    service.analyze([notification])
    assert calls == [("/api/alpha/decisions", "test/decision-only")]


@pytest.mark.parametrize("source,text,category", [
    ("Instagram", "Someone liked your story.", "not_related"),
    ("Messages", "New work shift tomorrow at 9 AM.", "new_shift"),
    ("UnknownApp", "School immunization records are due Friday.", "deadline"),
])
def test_every_source_is_classified_by_the_model(source, text, category):
    states = []

    class Client:
        def post_json(self, path, body):
            states.append(json.loads(body["state"]))
            assert "not_related" in body["questions"]["category"]["criteria"]
            return decisions(category)

    note = Notification(
        id="custom", source=source, sender="Sender",
        received_at="2026-11-24T10:00:00-04:00", text=text,
    )
    result = NotificationService(client=Client(), decision_model="test/decision").analyze([note])
    assert len(states) == 1
    assert states[0]["source"] == source and states[0]["text"] == text
    assert len(result.notifications) == 1
    assert result.notifications[0].category == category
    assert not result.notifications[0].needs_review


def test_sample_pipeline_classifies_every_notification():
    client = SampleClient()
    result = analyze(client)
    assert [n["id"] for n in result["notifications"]] == ["n1", "n2", "n3", "n4", "n5", "n6", "n7", "n8", "n9", "n10", "n11", "n12"]
    assert len(client.states) == 12
    assert [n["category"] for n in result["notifications"]] == [
        "swap_result", "swap_result", "team_schedule", "deadline", "deadline", "new_shift", "team_schedule",
        "not_related", "not_related", "swap_result", "new_shift", "new_shift",
    ]
    assert not any(n["needs_review"] for n in result["notifications"])
    for notification in result["notifications"]:
        assert set(notification) == {
            "id", "source", "sender", "received_at", "text",
            "category", "confidence", "needs_review",
        }


def test_valid_category_alone_is_sufficient_for_analysis():
    class Client:
        def post_json(self, path, body):
            assert set(body["questions"]) == {"category"}
            return {"answers": {"category": {
                "type": "choice", "choice": "new_shift", "confidence": 0.95,
            }}}

    result = analyze(Client())
    assert all(item["category"] == "new_shift" for item in result["notifications"])
    assert not any(item["needs_review"] for item in result["notifications"])


@pytest.mark.parametrize("bad_answer", [
    {"type": "refusal"}, {},
    {"type": "choice", "choice": "new_shift"},
    {"type": "choice", "choice": "new_shift", "confidence": 0.4},
    {"type": "choice", "choice": "made_up", "confidence": 0.99},
    {"type": "choice", "choice": "new_shift", "confidence": "bad"},
    {"type": "choice", "choice": "new_shift", "confidence": 10 ** 1000},
    {"type": "choice", "choice": "new_shift", "confidence": float("nan")},
    {"type": "choice", "choice": ["new_shift"], "confidence": 0.99},
])
def test_uncertain_or_malformed_category_is_kept_for_review(bad_answer):
    class Client(SampleClient):
        def post_json(self, path, body):
            response = super().post_json(path, body)
            response["answers"]["category"] = deepcopy(bad_answer)
            return response

    result = analyze(Client())
    assert len(result["notifications"]) == 12
    assert all(n["needs_review"] for n in result["notifications"])
