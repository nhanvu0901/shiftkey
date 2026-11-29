import html
import os

import streamlit as st

from ui.api import BackendClient, BackendError
from ui.formatting import event_label, format_moment, format_span, format_time_range, local_time

COPY_SCRIPT = """<script>
if (!window.shiftcheckCopy) {
  window.shiftcheckCopy = true;
  document.addEventListener("click", async (click) => {
    const button = click.target.closest("[data-copy-text]");
    if (!button) return;
    const text = button.dataset.copyText;
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = "Copied";
    } catch (error) {
      button.textContent = "Copy failed \u2014 select the text above";
    }
    setTimeout(() => { button.textContent = "Copy message"; }, 2000);
  });
}
</script>"""


def message_state(analysis: dict) -> str:
    if analysis.get("draft") is None:
        return "Unavailable" if analysis.get("draft_error") else "Not needed"
    checks = st.session_state.get("draft_checks")
    unchanged = st.session_state.get("edited_draft") == st.session_state.get("checked_text")
    return "Ready" if unchanged and checks and checks["facts_ok"] and checks["ai_ok"] else "Check needed"


def show_summary(analysis: dict):
    left, middle, right = st.columns(3)
    left.metric("Shifts to adjust", sum(item["priority"] == "high" for item in analysis.get("conflicts", [])), border=True)
    middle.metric("Updates applied", sum(bool(item.get("applied")) for item in analysis.get("shift_contexts", [])), border=True)
    right.metric("Message", message_state(analysis), border=True)
    caption = f"Analyzed {format_moment(st.session_state['analyzed_at'], with_year=True)}"
    if analysis.get("demo_now"):
        caption += f" · Demo date {format_moment(analysis['demo_now'], with_year=True)}"
    st.caption(caption)


def show_shift_contexts(contexts: list[dict]):
    st.subheader("Updates from notifications")
    st.caption("Confirmed updates are reflected in Calendar, the conflicts and the draft for this analysis.")
    labels = {
        "unchanged": "Schedule unchanged", "change_confirmed": "Shift change confirmed",
        "new_shift_confirmed": "New shift confirmed",
        "cancelled": "No longer assigned to this shift", "swap_declined": "Swap declined — still scheduled",
        "pending": "Change pending", "uncertain": "Please confirm this update",
    }
    visible = [context for context in contexts if context.get("applied") or context.get("needs_review")]
    if not visible:
        st.info("No shift changes were identified in the notifications.")
    for index, context in enumerate(sorted(visible, key=lambda item: not item.get("applied"))):
        with st.container(border=True, key=f"context-card-{index}"):
            label = labels.get(context["status"], "Please check this update")
            if (context.get("extraction") or {}).get("change_type") == "covered" and context.get("applied"):
                label = "Shift covered by someone else"
            color = "orange" if context.get("needs_review") else "green" if context.get("applied") else "gray"
            st.markdown(f":{color}-badge[{label}]")
            original = context.get("original_shift")
            updated = context.get("updated_shift") if context.get("applied") else None
            if original and updated:
                st.markdown(f"**{updated['title']}**")
                st.markdown(f"~~{format_span(original['start'], original['end'])}~~ → **{format_span(updated['start'], updated['end'])}**")
            elif original:
                span = format_span(original["start"], original["end"])
                gone = context.get("applied") and (label == "Shift covered by someone else" or context["status"] == "cancelled")
                st.markdown(f"**{original['title']}** · {'~~' + span + '~~' if gone else span}")
            elif updated:
                st.markdown(f"**{updated['title']}** · {format_span(updated['start'], updated['end'])}")
            st.write(context["summary"])
            with st.expander("Source notifications"):
                for note in context["source_notifications"]:
                    st.caption(f"{note['source']} · {format_moment(note['received_at'])}")
                    st.write(note["text"])


def show_conflicts(conflicts: list[dict]):
    st.subheader("Shifts to adjust")
    important = [conflict for conflict in conflicts if conflict["priority"] == "high"]
    optional = [conflict for conflict in conflicts if conflict["priority"] == "low"]
    if not important:
        st.success("No upcoming shifts conflict with required commitments.")
    for index, conflict in enumerate(important):
        with st.container(border=True, key=f"conflict-card-{index}"):
            st.markdown(f"**{event_label(conflict['work_shift'])}**")
            for item in conflict["commitments"]:
                badge = ":red-badge[Overlaps]" if item["conflict_type"] == "overlap" else ":orange-badge[Not enough travel time]"
                event = item["event"]
                if local_time(event["start"]).date() == local_time(conflict["work_shift"]["start"]).date():
                    label = f"{event['title']} · {format_time_range(event['start'], event['end'])}"
                else:
                    label = event_label(event)
                st.markdown(f"{badge} {label}{' · optional' if event.get('optional') else ''}")
            st.caption("Included in the message to Dana")
    if optional:
        with st.expander(f"Optional clashes ({len(optional)})"):
            st.caption("These activities are optional and are not included in the message.")
            for conflict in optional:
                st.write(event_label(conflict["work_shift"]))
                for item in conflict["commitments"]:
                    st.caption(event_label(item["event"]))


def _message_changed():
    st.session_state["edited_draft"] = st.session_state["draft_editor"]


def show_draft(client: BackendClient, draft: dict | None, draft_error: str | None):
    st.subheader("Message to Dana")
    if draft_error:
        st.warning(f"The message could not be prepared: {draft_error}")
    if draft is None:
        if not draft_error:
            st.info("No message is needed for the current schedule.")
        return
    if "draft_editor" not in st.session_state:
        st.session_state["draft_editor"] = st.session_state["edited_draft"]
    st.text_area("Edit message", key="draft_editor", height=260, on_change=_message_changed)
    text = st.session_state["draft_editor"]
    st.caption("Keep shift dates and times as YYYY-MM-DD HH:MM-HH:MM so they can be checked.")
    checks = st.session_state.get("draft_checks")
    checked = text == st.session_state.get("checked_text")
    passed = checked and checks and checks["facts_ok"] and checks["ai_ok"]
    copy, check = st.columns(2)
    with copy:
        st.html(
            f'<button class="shiftcheck-copy" data-copy-text="{html.escape(text)}">Copy message</button>{COPY_SCRIPT}',
            unsafe_allow_javascript=True,
        )
    if check.button("Check edited message", disabled=not text.strip() or bool(passed), width="stretch"):
        st.session_state.update(draft_checks=None, draft_check_error=None)
        try:
            with st.spinner("Checking your edited message..."):
                st.session_state["draft_checks"] = client.check_draft(
                    text, os.getenv("SHIFTCHECK_CACHE_MODE", "off"), st.session_state.get("review_notifications", []),
                )
                st.session_state["checked_text"] = text
        except BackendError as error:
            st.session_state["draft_check_error"] = str(error)
        st.rerun()
    if st.session_state.get("draft_check_error"):
        st.error(st.session_state["draft_check_error"])
    if not checked:
        st.markdown(":orange-badge[Edited since last check]")
        st.caption("Select Check edited message before using it.")
    elif checks:
        facts = ":green-badge[Dates and times match]" if checks["facts_ok"] else ":orange-badge[Dates or times need correcting]"
        probability = checks.get("ai_probability")
        score = f" ({probability:.0%})" if probability is not None else ""
        ai = f":green-badge[AI check passed{score}]" if checks["ai_ok"] is True else ":orange-badge[AI check needs your attention]"
        st.markdown(f"{facts} {ai}")
        for issue in checks.get("issues", []):
            st.write(f"• {issue}")
