import json

import pytest
import requests

from ui.api import BackendClient, BackendError


def response(status, body):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(body).encode()
    return result


def test_review_posts_to_fastapi_with_selected_cache_mode(monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return response(200, {"matches": []})

    monkeypatch.setattr(requests, "request", request)
    client = BackendClient("http://localhost:8000/")
    assert client.review([{"id": "n1"}], "readonly") == {"matches": []}
    method, url, options = calls[0]
    assert (method, url) == ("POST", "http://localhost:8000/api/review")
    assert options["json"] == {"notifications": [{"id": "n1"}]}
    assert options["params"] == {"cache_mode": "readonly"}
    assert options["timeout"][1] >= 120


def test_calendar_posts_to_load_event_endpoint(monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url))
        return response(200, [])

    monkeypatch.setattr(requests, "request", request)
    assert BackendClient("http://localhost:8000").calendar() == []
    assert calls == [("POST", "http://localhost:8000/api/calendar/load_event")]


@pytest.mark.parametrize("error", [requests.ConnectionError(), requests.Timeout()])
def test_connection_failures_have_readable_messages(monkeypatch, error):
    def request(*args, **kwargs):
        raise error

    monkeypatch.setattr(requests, "request", request)
    with pytest.raises(BackendError):
        BackendClient("http://localhost:8000").calendar()


def test_api_error_detail_is_shown_without_a_traceback(monkeypatch):
    monkeypatch.setattr(requests, "request", lambda *a, **k: response(503, {"detail": "No matching AI cache."}))
    with pytest.raises(BackendError, match="No saved analysis"):
        BackendClient("http://localhost:8000").review([], "readonly")


def test_unreadable_backend_response_is_reported(monkeypatch):
    result = requests.Response()
    result.status_code = 200
    result._content = b"<html>unexpected response</html>"
    monkeypatch.setattr(requests, "request", lambda *a, **k: result)
    with pytest.raises(BackendError, match="unreadable"):
        BackendClient("http://localhost:8000").calendar()


def test_validation_error_identifies_the_field_without_echoing_input(monkeypatch):
    body = {"detail": [{"loc": ["body", "notifications", 0, "received_at"], "msg": "Invalid datetime"}]}
    monkeypatch.setattr(requests, "request", lambda *a, **k: response(422, body))
    with pytest.raises(BackendError, match="notifications.0.received_at: Invalid datetime"):
        BackendClient("http://localhost:8000").review([{}], "readonly")
