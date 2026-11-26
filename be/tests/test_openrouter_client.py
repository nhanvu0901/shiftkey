import json

import pytest
import requests

from app.clients.openrouter import OpenRouterClient
from app.core.config import get_settings
from app.core.exceptions import AIError


def make_client(cache_mode=None, *, cache_dir, api_key=None):
    settings = get_settings()
    updates = {"cache_dir": cache_dir}
    if cache_mode is not None:
        updates["cache_mode"] = cache_mode
    if api_key is not None:
        updates["api_key"] = api_key
    return OpenRouterClient(settings.model_copy(update=updates))


def response(status=200, data=None):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(data if data is not None else {
        "answers": {}, "usage": {"cost": 0.003},
    }).encode()
    return result


def test_cache_replays_without_key_or_network(tmp_path, monkeypatch):
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return response()

    monkeypatch.setattr(requests, "post", post)
    live = make_client(cache_dir=tmp_path, api_key="test-secret")
    original = live.post_json("/api/alpha/decisions", {"model": "test", "state": "work"})
    assert calls[0][0] == "https://openrouter.ai/api/alpha/decisions"
    assert calls[0][1]["headers"]["Authorization"] == "Bearer test-secret"
    assert calls[0][1]["timeout"] > 0

    def no_network(*args, **kwargs):
        pytest.fail("Cached requests must never call the network")

    monkeypatch.setattr(requests, "post", no_network)
    for mode in ("readonly", "readwrite"):
        cached = make_client(mode, cache_dir=tmp_path, api_key="")
        assert cached.post_json("/api/alpha/decisions", {"state": "work", "model": "test"}) == original


def test_readonly_cache_miss_never_calls_network(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("readonly called network"))
    with pytest.raises(AIError, match="cache"):
        make_client("readonly", cache_dir=tmp_path).post_json("/test", {})


def test_cache_off_does_not_require_or_write_cache_storage(tmp_path, monkeypatch):
    blocked = tmp_path / "cache-is-a-file"
    blocked.write_text("Leave this alone")
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        return response(data={"run": len(calls)})

    monkeypatch.setattr(requests, "post", post)
    client = make_client("off", cache_dir=blocked, api_key="test")
    assert client.post_json("/test", {}) == {"run": 1}
    assert client.post_json("/test", {}) == {"run": 2}
    assert blocked.read_text() == "Leave this alone"
    assert len(list(tmp_path.iterdir())) == 1


def test_missing_key_has_clear_error(tmp_path):
    with pytest.raises(AIError, match="OPENROUTER_API_KEY"):
        make_client(cache_dir=tmp_path, api_key="").post_json("/test", {})


def test_invalid_cache_directory_is_detected_before_paid_request(tmp_path, monkeypatch):
    blocked_directory = tmp_path / "blocked"
    blocked_directory.write_text("This is a file, not a directory.")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("Invalid cache configuration called AI"))
    with pytest.raises(AIError, match="cache"):
        make_client(cache_dir=blocked_directory, api_key="test").post_json("/test", {})


@pytest.mark.parametrize("status", [429, 500, 502, 503, 524, 529])
def test_transient_errors_retry_at_most_three_times(tmp_path, monkeypatch, status):
    calls, delays = [], []

    def post(*args, **kwargs):
        calls.append(1)
        return response(status)

    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr("app.clients.openrouter.time.sleep", delays.append)
    with pytest.raises(AIError, match=str(status)):
        make_client(cache_dir=tmp_path, api_key="test").post_json("/test", {})
    assert len(calls) == 4  # Initial request plus three retries.
    assert delays == [2, 4, 8]
    assert list(tmp_path.iterdir()) == []


def test_transient_error_can_recover_and_cache(tmp_path, monkeypatch):
    replies = iter([response(429), response()])
    monkeypatch.setattr(requests, "post", lambda *a, **k: next(replies))
    monkeypatch.setattr("app.clients.openrouter.time.sleep", lambda seconds: None)
    client = make_client(cache_dir=tmp_path, api_key="test")
    assert client.post_json("/test", {})["answers"] == {}
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_auth_error_is_not_retried_or_leaked(tmp_path, monkeypatch):
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        return response(401, {"error": {"message": "test-secret"}})

    monkeypatch.setattr(requests, "post", post)
    with pytest.raises(AIError, match="401") as caught:
        make_client(cache_dir=tmp_path, api_key="test-secret").post_json("/test", {})
    assert "test-secret" not in str(caught.value)
    assert len(calls) == 1


def test_timeout_becomes_safe_service_error(tmp_path, monkeypatch):
    def post(*args, **kwargs):
        raise requests.Timeout("internal request containing test-secret")

    monkeypatch.setattr(requests, "post", post)
    with pytest.raises(AIError) as caught:
        make_client(cache_dir=tmp_path, api_key="test-secret").post_json("/test", {})
    assert "test-secret" not in str(caught.value)


def test_provider_error_payload_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: response(data={"error": {"message": "bad request"}}))
    with pytest.raises(AIError):
        make_client(cache_dir=tmp_path, api_key="test").post_json("/test", {})
    assert list(tmp_path.iterdir()) == []


def test_malformed_success_is_returned_as_empty_object_for_review(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: response(data=[1, 2]))
    client = make_client(cache_dir=tmp_path, api_key="test")
    assert client.post_json("/test", {}) == {}
    assert make_client("readonly", cache_dir=tmp_path).post_json("/test", {}) == {}


def test_environment_readonly_never_calls_network(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_MODE", "readonly")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("CACHE_MODE=readonly called network"))
    with pytest.raises(AIError, match="cache"):
        make_client(cache_dir=tmp_path, api_key="test").post_json("/test", {})


def test_corrupt_cache_has_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: response())
    make_client(cache_dir=tmp_path, api_key="test").post_json("/test", {})
    next(tmp_path.glob("*.json")).write_text("broken JSON")
    with pytest.raises(AIError, match="cache"):
        make_client("readonly", cache_dir=tmp_path).post_json("/test", {})


def test_different_path_model_and_prompt_do_not_share_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: response())
    live = make_client(cache_dir=tmp_path, api_key="test")
    live.post_json("/test", {"model": "first", "state": "work"})
    cached = make_client("readonly", cache_dir=tmp_path)
    for path, body in [
        ("/other", {"model": "first", "state": "work"}),
        ("/test", {"model": "second", "state": "work"}),
        ("/test", {"model": "first", "state": "school"}),
    ]:
        with pytest.raises(AIError, match="cache"):
            cached.post_json(path, body)
