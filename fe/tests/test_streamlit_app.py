import json
from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"
WORK = {"id": "work", "title": "Harbour Foods shift", "category": "WORK", "start": "2026-10-24T09:00:00-03:00", "end": "2026-10-24T15:00:00-03:00", "optional": False}
SWIM = {"id": "swim", "title": "Fundy Invitational", "category": "SWIM", "start": "2026-10-24T08:00:00-03:00", "end": "2026-10-24T17:00:00-03:00", "optional": False}
CONFLICT = {"work_shift": WORK, "commitments": [{"event": SWIM, "conflict_type": "overlap"}], "priority": "high"}
DRAFT = "Hi Dana, could we adjust this shift?\n- 2026-10-24 09:00-15:00\nThank you, Chloe"
CHECKS = {"facts_ok": True, "ai_ok": True, "ai_probability": .95, "issues": [], "passed": True}


@pytest.fixture
def backend(monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        assert method == "POST"
        if url.endswith("/api/calendar/load_event"):
            body = [WORK, SWIM]
        elif url.endswith("/api/review"):
            run = sum(call[1].endswith("/api/review") for call in calls)
            body = {"matches": [{
                "notification": {**kwargs["json"]["notifications"][0], "category": None},
                "matched_events": [WORK], "candidate_events": [], "match_status": "matched",
                "needs_review": False, "reason": f"Fresh analysis run {run}.",
            }], "demo_now": "2026-10-23T09:00:00-03:00", "conflicts": [CONFLICT],
                "draft": {"text": DRAFT, "checks": CHECKS}, "draft_error": None}
        elif url.endswith("/api/review/draft/check"):
            body = CHECKS
        else:
            raise AssertionError(url)
        result = requests.Response()
        result.status_code = 200
        result._content = json.dumps(body).encode()
        return result

    monkeypatch.setattr(requests, "request", request)
    return calls


def widget(elements, label):
    return next(element for element in elements if element.label == label)


def reviews(calls):
    return [call for call in calls if call[1].endswith("/api/review")]


def analyze_button(app):
    return widget(app.button, "Analyze notifications")


def go(app, view):
    app.segmented_control[0].set_value(view).run()
    assert not app.exception


def analyze(app):
    analyze_button(app).click().run()
    assert not app.exception


def confirm_new_analysis(app):
    widget(app.button, "Run new analysis").click().run()
    assert not app.exception


def all_widgets(app):
    # "Check edited message" is legitimately disabled while the checked message passes.
    buttons = [button for button in app.button if button.label != "Check edited message"]
    return [*buttons, *app.radio, *app.text_input, *app.file_uploader, *app.segmented_control]


def fail_backend(monkeypatch):
    def request(*args, **kwargs):
        raise requests.ConnectionError()

    monkeypatch.setattr(requests, "request", request)


def new_app():
    return AppTest.from_file(str(APP), default_timeout=10).run()


def test_initial_view_previews_notifications_without_ai(backend):
    app = new_app()
    assert not app.exception
    assert any(item.value == "Your data" for item in app.sidebar.header)
    assert app.segmented_control[0].options == ["Notifications", "Calendar", "Results"]
    assert app.segmented_control[0].value == "notifications"
    assert [button.label for button in app.main.button] == ["Analyze notifications"]
    assert not [button for button in app.sidebar.button if button.label == "Analyze notifications"]
    assert any(item.value == "maddie.swims and 3 others liked your story." for item in app.main.markdown)
    assert any("Mom" in item.value for item in app.main.caption)
    assert not backend
    assert not app.metric
    assert not app.tabs


def test_analyze_from_calendar_opens_results_and_results_survive_navigation(backend):
    app = new_app()
    go(app, "calendar")
    analyze(app)
    assert app.session_state["view"] == "results"
    assert app.segmented_control[0].value == "results"
    assert any(item.value == "Analysis results" for item in app.subheader)
    assert len(reviews(backend)) == 1
    assert reviews(backend)[0][2]["params"] == {"cache_mode": "off"}
    assert len(reviews(backend)[0][2]["json"]["notifications"]) == 12
    assert any("Fresh analysis run 1." in item.value for item in app.main.caption)
    go(app, "notifications")
    go(app, "results")
    assert any("Fresh analysis run 1." in item.value for item in app.main.caption)
    assert not app.warning
    assert len(reviews(backend)) == 1


def test_second_analyze_asks_before_replacing_and_confirming_replaces_results(backend):
    app = new_app()
    analyze(app)
    analyze(app)
    assert len(reviews(backend)) == 1
    assert any(item.label == "Run new analysis" and item.proto.type == "primary" for item in app.button)
    widget(app.button, "Keep current results").click().run()
    assert not app.exception
    assert len(reviews(backend)) == 1
    assert any("Fresh analysis run 1." in item.value for item in app.main.caption)
    assert not [button for button in app.button if button.label == "Run new analysis"]
    analyze(app)
    confirm_new_analysis(app)
    assert len(reviews(backend)) == 2
    assert app.session_state["view"] == "results"
    assert any("Fresh analysis run 2." in item.value for item in app.main.caption)
    assert not any("Fresh analysis run 1." in item.value for item in app.main.caption)


def test_analyze_rereads_sample_file(backend, monkeypatch):
    app = new_app()
    original_read = Path.read_bytes
    sample = APP.parents[1] / "data" / "notifications.json"
    changed = {"notifications": [{
        "id": "updated", "source": "Messages", "sender": "Manager",
        "received_at": "2026-11-24T10:00:00-04:00", "text": "Changed shift notice.",
    }]}

    def read_bytes(path):
        return json.dumps(changed).encode() if path == sample else original_read(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    analyze(app)
    assert backend[-1][2]["json"] == changed
    assert app.session_state["view"] == "results"
    assert not app.warning


def test_draft_can_be_edited_checked_and_copied_without_reanalyzing(backend):
    app = new_app()
    analyze(app)
    assert widget(app.text_area, "Edit message").value == DRAFT
    assert any("Dates and times match" in item.value for item in app.markdown)
    assert widget(app.button, "Check edited message").disabled
    edited = DRAFT.replace("Hi Dana", "Hello Dana")
    widget(app.text_area, "Edit message").set_value(edited).run()
    assert not any("Dates and times match" in item.value for item in app.markdown)
    assert any("Edited since last check" in item.value for item in app.markdown)
    copy = next(item for item in app.get("html") if "data-copy-text" in item.value)
    assert f'data-copy-text="{edited.splitlines()[0]}' in copy.value
    widget(app.button, "Check edited message").click().run()
    assert not app.exception
    assert backend[-1][1].endswith("/api/review/draft/check")
    assert backend[-1][2]["json"]["text"] == edited
    assert len(backend[-1][2]["json"]["notifications"]) == 12
    assert backend[-1][2]["params"] == {"cache_mode": "off"}
    assert any("Dates and times match" in item.value for item in app.markdown)
    assert len(reviews(backend)) == 1
    go(app, "notifications")
    analyze(app)
    confirm_new_analysis(app)
    assert widget(app.text_area, "Edit message").value == DRAFT


def test_edited_draft_survives_a_switch_to_calendar_and_back(backend):
    app = new_app()
    analyze(app)
    edited = DRAFT.replace("Hi Dana", "Hello Dana")
    widget(app.text_area, "Edit message").set_value(edited).run()
    go(app, "calendar")
    go(app, "results")
    assert widget(app.text_area, "Edit message").value == edited
    assert any("Edited since last check" in item.value for item in app.markdown)
    assert len(reviews(backend)) == 1


def test_changing_data_source_keeps_results_and_view_but_flags_them_as_stale(backend):
    app = new_app()
    analyze(app)
    widget(app.radio, "Notification data").set_value("Upload JSON").run()
    assert not app.exception
    assert app.session_state["view"] == "results"
    assert any("Fresh analysis run 1." in item.value for item in app.main.caption)
    assert any(item.value.startswith("These results come from different data or settings") for item in app.warning)
    assert analyze_button(app).disabled
    widget(app.radio, "Notification data").set_value("Sample data").run()
    assert not app.warning
    assert any("Fresh analysis run 1." in item.value for item in app.main.caption)


def test_review_failure_keeps_previous_results(backend, monkeypatch):
    app = new_app()
    analyze(app)
    fail_backend(monkeypatch)
    analyze(app)
    confirm_new_analysis(app)
    assert app.main.error
    assert any(item.value == "Showing your previous results." for item in app.caption)
    assert any("Fresh analysis run 1." in item.value for item in app.main.caption)
    assert not analyze_button(app).disabled


def malformed_review(monkeypatch):
    original_request = requests.request

    def request(method, url, **kwargs):
        response = original_request(method, url, **kwargs)
        if url.endswith("/api/review"):
            body = response.json()
            body["draft"] = {"text": "x"}
            response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(requests, "request", request)


def test_unexpected_response_shows_an_error_and_unlocks_the_ui(backend, monkeypatch, caplog):
    app = new_app()
    malformed_review(monkeypatch)
    analyze(app)
    assert any(item.value == "The analysis returned an unexpected result." for item in app.error)
    assert not any(item.disabled for item in all_widgets(app))
    assert not app.session_state["running"]
    assert "matches" not in app.session_state
    assert caplog.records


def test_upload_selection_has_no_data_to_analyze_but_keeps_view(backend):
    app = new_app()
    widget(app.radio, "Notification data").set_value("Upload JSON").run()
    assert not app.exception
    assert app.session_state["view"] == "notifications"
    assert app.file_uploader
    assert app.main.info
    assert analyze_button(app).disabled


def test_calendar_failure_keeps_navigation_available(monkeypatch):
    fail_backend(monkeypatch)
    app = new_app()
    go(app, "calendar")
    assert any("connect" in item.value.lower() for item in app.error)
    go(app, "notifications")
    assert any("liked your story." in item.value for item in app.main.markdown)


@pytest.mark.parametrize("status,label", [
    ("change_confirmed", "Shift change confirmed"),
    ("new_shift_confirmed", "New shift confirmed"),
])
def test_confirmed_changes_are_shown_with_source_and_no_duplicate_draft(backend, monkeypatch, status, label):
    note = {"id": "confirmed", "source": "ShiftPal", "sender": "ShiftPal",
            "received_at": "2026-10-23T08:00:00-03:00",
            "text": "Confirmed: your Oct 24 shift is now 18:00-22:00, replacing 09:00-15:00."}
    if status == "new_shift_confirmed":
        note["text"] = "New shift confirmed: You are assigned an additional Oct 24 shift, 18:00-22:00."
    original_read = Path.read_bytes
    sample = APP.parents[1] / "data" / "notifications.json"
    monkeypatch.setattr(Path, "read_bytes", lambda path: json.dumps({"notifications": [note]}).encode() if path == sample else original_read(path))
    original_request = requests.request

    def request(method, url, **kwargs):
        response = original_request(method, url, **kwargs)
        if url.endswith("/api/review"):
            body = response.json()
            body.update(conflicts=[], draft=None, shift_contexts=[{
                "original_shift": WORK if status == "change_confirmed" else None,
                "updated_shift": {**WORK, "start": "2026-10-24T18:00:00-03:00", "end": "2026-10-24T22:00:00-03:00"},
                "status": status, "applied": True, "needs_review": False,
                "summary": "The replacement shift no longer conflicts with the meet.", "source_notifications": [note],
            }])
            response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(requests, "request", request)
    app = new_app()
    analyze(app)
    assert any(f":green-badge[{label}]" == item.value for item in app.markdown)
    assert any("6:00–10:00 PM" in item.value for item in app.markdown)
    assert any(item.value == note["text"] for item in app.markdown)
    assert not app.text_area
    assert any("No message is needed" in item.value for item in app.info)


def test_calendar_filter_and_navigation_do_not_call_ai(backend):
    app = new_app()
    go(app, "calendar")
    widget(app.selectbox, "Calendar category").set_value("Swimming").run()
    assert not app.exception
    rows = app.dataframe[0].value
    assert len(rows) == 1
    assert rows.iloc[0]["Event"] == "Fundy Invitational"
    assert all(call[1].endswith("/api/calendar/load_event") for call in backend)


def test_calendar_uses_analysis_snapshot_and_replaces_it_on_next_analyze(backend, monkeypatch):
    original_request = requests.request
    runs = []

    def request(method, url, **kwargs):
        response = original_request(method, url, **kwargs)
        if url.endswith("/api/review"):
            runs.append(1)
            body = response.json()
            body["effective_calendar"] = [SWIM] if len(runs) == 1 else [WORK, SWIM]
            response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(requests, "request", request)
    app = new_app()
    analyze(app)
    go(app, "calendar")
    assert len(app.dataframe[0].value) == 1
    assert app.dataframe[0].value.iloc[0]["Event"] == "Fundy Invitational"
    analyze(app)
    confirm_new_analysis(app)
    go(app, "calendar")
    assert len(app.dataframe[0].value) == 2
    assert not any(call[1].endswith("/api/calendar/load_event") for call in backend)


@pytest.mark.parametrize("raw", [
    b"not JSON", b"[]", b'{"notifications": []}', b'{"notifications": [42]}',
])
def test_bad_notification_files_are_rejected_before_request(raw):
    from streamlit_app import read_notifications
    with pytest.raises(ValueError):
        read_notifications(raw)
