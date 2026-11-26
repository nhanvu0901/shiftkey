import json
import math
import re
from zoneinfo import ZoneInfo

from app.clients.openrouter import OpenRouterClient
from app.core.config import DEMO_NOW
from app.core.exceptions import AIError
from app.models.calendar import CalendarConflict
from app.models.draft import DraftChecks, MessageDraft
from app.models.shift_context import ShiftContext
from app.prompts.drafts import DRAFT_INSTRUCTIONS, DRAFT_QUESTIONS

LOCAL_ZONE = ZoneInfo("America/Halifax")


class DraftService:
    def __init__(self, client: OpenRouterClient, chat_model: str, decision_model: str):
        self.client = client
        self.chat_model = chat_model
        self.decision_model = decision_model

    def create(self, conflicts: list[CalendarConflict], shift_contexts: list[ShiftContext] | None = None) -> MessageDraft | None:
        if not conflicts:
            return None
        state = self._state(conflicts, shift_contexts)
        draft = None
        for _ in range(2):
            try:
                response = self.client.post_json("/api/v1/chat/completions", {
                    "model": self.chat_model, "temperature": 0, "max_tokens": 2048,
                    "messages": [
                        {"role": "system", "content": DRAFT_INSTRUCTIONS},
                        {"role": "user", "content": json.dumps(state)},
                    ],
                })
                choice = response["choices"][0]
                text = choice["message"]["content"]
                if choice.get("finish_reason") == "length" or not isinstance(text, str) or not text.strip():
                    raise ValueError("Incomplete draft")
                text = self._plain_text(text.strip())
            except (KeyError, IndexError, TypeError, ValueError):
                if draft is not None:
                    draft.checks.issues.append("The replacement draft was incomplete; please edit this version manually.")
                    return draft
                raise AIError("The AI returned an incomplete message. Please try analyzing again.") from None
            except AIError:
                if draft is not None:
                    draft.checks.issues.append("The draft could not be regenerated; please edit it manually.")
                    return draft
                raise
            try:
                checks = self.check(text, conflicts, shift_contexts)
            except AIError:
                return MessageDraft(text=text, checks=DraftChecks(
                    facts_ok=self._facts_check(text, conflicts, shift_contexts).facts_ok,
                    issues=["The AI check is unavailable. Please check the message before using it."],
                ))
            draft = MessageDraft(text=text, checks=checks)
            if checks.passed:
                return draft
            state.update(previous_draft=text, issues_to_fix=checks.issues)
        return draft

    def check(self, text: str, conflicts: list[CalendarConflict], shift_contexts: list[ShiftContext] | None = None) -> DraftChecks:
        checks = self._facts_check(text, conflicts, shift_contexts)
        if not checks.facts_ok:
            return checks
        response = self.client.post_json("/api/alpha/decisions", {
            "model": self.decision_model,
            "state": json.dumps({**self._state(conflicts, shift_contexts), "draft": text}),
            "questions": DRAFT_QUESTIONS,
        })
        answers = response.get("answers")
        answer = answers.get("draft_ok") if isinstance(answers, dict) else None
        probability = answer.get("noul") if isinstance(answer, dict) and answer.get("type") == "noul" else None
        if (isinstance(probability, (int, float)) and not isinstance(probability, bool)
                and 0 <= probability <= 1 and math.isfinite(probability)):
            checks.ai_probability = probability
            checks.ai_ok = probability >= .8
            if not checks.ai_ok:
                checks.issues.append("The AI check flagged the wording or facts. Please review the message.")
        else:
            checks.issues.append("The AI could not confirm the message. Please review it manually.")
        return checks

    @staticmethod
    def _plain_text(text: str) -> str:
        text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda match: match.group(1) or match.group(2), text)
        return re.sub(r"(?m)^#{1,6}[ \t]+", "", text)

    @staticmethod
    def _state(conflicts: list[CalendarConflict], shift_contexts: list[ShiftContext] | None = None) -> dict:
        return {
            "demo_now": DEMO_NOW, "timezone": "America/Halifax",
            "conflicts": [conflict.model_dump(mode="json") for conflict in conflicts],
            "shift_contexts": [context.model_dump(mode="json") for context in shift_contexts or []],
        }

    @staticmethod
    def _facts_check(text: str, conflicts: list[CalendarConflict], shift_contexts: list[ShiftContext] | None = None) -> DraftChecks:
        normalized = re.sub(r"[ \t]+", " ", text.replace("–", "-").replace("—", "-"))
        expected_dates, expected_shifts, issues = set(), set(), []
        if not conflicts:
            issues.append("There are no upcoming required conflicts to include.")
        for conflict in conflicts:
            work = conflict.work_shift
            start, end = work.start.astimezone(LOCAL_ZONE), work.end.astimezone(LOCAL_ZONE)
            day = start.date().isoformat()
            expected_dates.add(day)
            required = f"{day} {start:%H:%M}-{end:%H:%M}"
            expected_shifts.add(required)
            if required not in normalized:
                issues.append(f"Include the correct shift: {required}.")
        listed_shifts = set(re.findall(
            r"(?m)^\s*[-*]\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}-\d{2}:\d{2})\b", normalized,
        ))
        if listed_shifts - expected_shifts:
            issues.append("Remove shift requests that are not in the remaining conflicts: "
                          + ", ".join(sorted(listed_shifts - expected_shifts)) + ".")
        for context in shift_contexts or []:
            if context.applied:
                for shift in (context.original_shift, context.updated_shift):
                    if shift:
                        expected_dates.add(shift.start.astimezone(LOCAL_ZONE).date().isoformat())
        extra_dates = set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)) - expected_dates
        if extra_dates:
            issues.append(f"Remove unsupported dates: {', '.join(sorted(extra_dates))}.")
        return DraftChecks(facts_ok=not issues, issues=issues)
