"""Run with: streamlit run streamlit_app.py"""
import json
import logging
import os
from datetime import datetime
from pathlib import Path

import streamlit as st

from ui.api import BackendClient, BackendError
from ui.analysis import show_conflicts, show_draft, show_shift_contexts, show_summary
from ui.formatting import LOCAL_ZONE, format_moment, format_time_range, local_time

FE_ROOT = Path(__file__).resolve().parent
SAMPLE_PATH = FE_ROOT.parent / "data" / "notifications.json"
CATEGORIES = {"WORK": "Work", "SWIM": "Swimming", "SCHOOL": "School"}


def read_notifications(raw: bytes) -> list[dict]:
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ValueError("Choose a valid JSON file.") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("notifications"), list):
        raise ValueError('The JSON file must contain a "notifications" list.')
    notifications = payload["notifications"]
    if not notifications or any(not isinstance(item, dict) for item in notifications):
        raise ValueError("Add at least one notification object to the list.")
    return notifications


def show_notification_content(notification: dict):
    source = notification.get("source") or "Unknown source"
    sender = notification.get("sender")
    try:
        received = format_moment(notification.get("received_at"))
    except (TypeError, ValueError, OverflowError):
        received = "Time unavailable"
    left, right = st.columns([3, 2])
    left.markdown(f"**{source}**")
    right.caption(received)
    if sender and sender != source:
        st.caption(f"From {sender}")
    st.write(notification.get("text") or "No message text.")


def show_review_result(match: dict):
    if match["needs_review"]:
        st.warning(match["reason"])
    else:
        st.caption(match["reason"])


def show_calendar(client: BackendClient):
    st.subheader("Calendar")
    analysis = st.session_state.get("analysis")
    if analysis is not None and "effective_calendar" in analysis:
        calendar = analysis["effective_calendar"]
        st.caption("In-memory calendar from the latest analysis. Analyze starts fresh each time.")
    else:
        st.caption("Sample calendar before analysis.")
        try:
            calendar = client.calendar()
        except BackendError as error:
            st.error(str(error))
            return
    selected = st.selectbox("Calendar category", ["All", *CATEGORIES.values()])
    rows = [{
        "Date": local_time(event["start"]).date(),
        "Time": format_time_range(event["start"], event["end"]),
        "Event": event["title"], "Category": CATEGORIES[event["category"]],
        "Optional": "Yes" if event.get("optional") else "",
    } for event in sorted(calendar, key=lambda item: item["start"])
        if selected == "All" or CATEGORIES[event["category"]] == selected]
    st.caption(f"{len(rows)} events · America/Halifax")
    st.dataframe(
        rows, hide_index=True, width="stretch",
        column_config={"Date": st.column_config.DateColumn("Date", format="ddd D MMM")},
    )


VIEWS = {"notifications": "Notifications", "calendar": "Calendar", "results": "Results"}
DRAFT_STATE = dict(edited_draft="", draft_editor="", draft_checks=None, checked_text=None, draft_check_error=None)


def start_analysis():
    st.session_state.update(running=True, view="results", review_error=None)


def request_analysis(has_results: bool):
    if has_results:
        st.session_state["confirm_requested"] = True
    else:
        start_analysis()


@st.dialog("Run a new analysis?")
def confirm_new_analysis():
    st.write("This replaces your current results, including any edits to your message. It can take a few minutes.")
    run, keep = st.columns(2)
    if run.button("Run new analysis", type="primary", on_click=start_analysis, width="stretch"):
        st.rerun()
    if keep.button("Keep current results", width="stretch"):
        st.rerun()


def store_results(analysis: dict, notifications: list[dict], context: tuple):
    draft = analysis.get("draft")
    draft_state = dict(DRAFT_STATE)
    if draft:
        draft_state.update(
            edited_draft=draft["text"], draft_editor=draft["text"],
            draft_checks=draft["checks"], checked_text=draft["text"],
        )
    st.session_state.update(
        analysis=analysis, review_notifications=notifications, matches=analysis["matches"],
        analyzed_at=datetime.now(LOCAL_ZONE),
        analysis_input=context, review_error=None, **draft_state,
    )


def run_analysis(client: BackendClient, notifications: list[dict], context: tuple):
    count = len(notifications)
    try:
        with st.status(f"Analyzing {count} {'notification' if count == 1 else 'notifications'}…", expanded=True):
            st.write("Reading each notification for confirmed shift changes")
            st.write("Checking the updated calendar for clashes")
            st.write("Drafting a message to Dana")
            with st.spinner("This can take a few minutes. Keep this tab open.", show_time=True):
                analysis = client.review(notifications, os.getenv("SHIFTCHECK_CACHE_MODE", "off"))
        store_results(analysis, notifications, context)
    except BackendError as error:
        st.session_state["review_error"] = str(error)
    except Exception:
        logging.getLogger(__name__).exception("Unexpected analysis response")
        st.session_state["review_error"] = "The analysis returned an unexpected result."
    finally:
        st.session_state["running"] = False


def show_notifications(notifications: list[dict], source: str):
    st.subheader("Notifications")
    name = "Sample data" if source == "Sample data" else "Uploaded data"
    st.caption(f"{name} · {len(notifications)} messages")
    if not notifications:
        st.info("Choose Sample data or upload a notifications file in Your data.")
    for index, notification in enumerate(notifications):
        with st.container(border=True, key=f"notification-card-{index}"):
            show_notification_content(notification)


def show_results_view(client: BackendClient, context: tuple):
    """Body of the Results view: status messages first, then the stored analysis."""
    matches = st.session_state.get("matches")
    error = st.session_state.get("review_error")
    if error:
        st.error(error)
        st.caption("Showing your previous results." if matches is not None else "Select Analyze notifications to try again.")
    if matches is None:
        if not error:
            st.info("No results yet. Select Analyze notifications to check your shifts and draft a message to Dana.")
        return
    if st.session_state.get("analysis_input") != context:
        st.warning("These results come from different data or settings than you have selected now. "
                   "Select Analyze notifications to update them.")
    st.subheader("Analysis results")
    st.caption("Review the shifts that clash, then check and copy your message to Dana.")
    analysis = st.session_state["analysis"]
    show_summary(analysis)
    show_conflicts(analysis.get("conflicts", []))
    show_draft(client, analysis.get("draft"), analysis.get("draft_error"))
    show_shift_contexts(analysis.get("shift_contexts", []))
    st.subheader("Notification details")
    needs_review = sum(match["needs_review"] for match in matches)
    st.caption(f"{len(matches)} reviewed · {needs_review} need checking")
    if not matches:
        st.info("No analysis results were returned.")
    with st.expander(f"View all analyzed notifications ({len(matches)})"):
        for index, match in enumerate(matches):
            with st.container(border=True, key=f"analysis-card-{index}"):
                show_notification_content(match["notification"])
                st.divider()
                show_review_result(match)


def main():
    st.set_page_config(page_title="ShiftCheck", page_icon="🏊", layout="wide")
    styles = (FE_ROOT / "ui" / "styles.css").read_text()
    st.markdown(f"<style>{styles}</style>", unsafe_allow_html=True)
    st.session_state.setdefault("view", "notifications")
    running = st.session_state.get("running", False)

    notifications = []
    raw = None
    with st.sidebar:
        st.header("Your data")
        source = st.radio("Notification data", ["Sample data", "Upload JSON"], disabled=running)
        if source == "Sample data":
            try:
                raw = SAMPLE_PATH.read_bytes()
            except OSError:
                st.error("The sample notification file could not be read.")
        else:
            uploaded = st.file_uploader("Choose notifications JSON", type=["json"], disabled=running)
            if uploaded is not None:
                raw = uploaded.getvalue()
        if raw is not None:
            try:
                notifications = read_notifications(raw)
                st.caption(f"{len(notifications)} notifications ready")
            except ValueError as error:
                st.error(str(error))
        st.divider()
        with st.expander("Connection"):
            api_url = st.text_input(
                "Backend URL", value=os.getenv("SHIFTCHECK_API_URL", "http://127.0.0.1:8000"), disabled=running,
            )
        st.caption("Times shown in America/Halifax")
        st.caption("[Source code on GitHub](https://github.com/nhanvu0901/shiftkey)")

    context = (api_url, raw)
    has_results = st.session_state.get("matches") is not None
    title, action = st.columns([4, 1], vertical_alignment="center")
    with title:
        st.title("ShiftCheck")
        st.caption("Your messages and calendar, in one place.")
    action.button(
        "Analyze notifications", type="primary", width="stretch", disabled=not notifications or running,
        on_click=request_analysis, args=(has_results,),
    )
    st.segmented_control(
        "View", list(VIEWS), format_func=VIEWS.get, key="view", required=True,
        label_visibility="collapsed", disabled=running,
    )
    if st.session_state.pop("confirm_requested", False):
        confirm_new_analysis()
    st.divider()

    client = BackendClient(api_url)
    body = st.empty()
    with body.container(key="analysis-running" if running else None):
        if running:
            run_analysis(client, notifications, context)
        elif st.session_state["view"] == "notifications":
            show_notifications(notifications, source)
        elif st.session_state["view"] == "calendar":
            show_calendar(client)
        else:
            show_results_view(client, context)
    if running:
        st.rerun()


if __name__ == "__main__":
    main()
