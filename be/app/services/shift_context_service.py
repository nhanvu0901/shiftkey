import json
from datetime import timezone
from zoneinfo import ZoneInfo

from app.clients.openrouter import OpenRouterClient
from app.models.calendar import CalendarEvent
from app.models.notification import Notification
from app.models.shift_context import ShiftContext, ShiftExtraction
from app.prompts.shift_context import SHIFT_CONTEXT_INSTRUCTIONS

HALIFAX = ZoneInfo("America/Halifax")


class ShiftContextService:
    def __init__(self, client: OpenRouterClient, chat_model: str):
        self.client = client
        self.chat_model = chat_model

    def extract(self, notification: Notification) -> ShiftExtraction:
        response = self.client.post_json("/api/v1/chat/completions", {
            "model": self.chat_model,
            "temperature": 0,
            "max_tokens": 1024,
            "messages": [
                {"role": "system", "content": SHIFT_CONTEXT_INSTRUCTIONS},
                {"role": "user", "content": json.dumps({"notification": notification.model_dump(mode="json")})},
            ],
        })
        choice = response["choices"][0]
        content = choice["message"]["content"]
        if choice.get("finish_reason") == "length" or not isinstance(content, str):
            raise ValueError("Incomplete shift extraction")
        content = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        extraction = ShiftExtraction.model_validate_json(content, strict=True)
        if not extraction.confirmed_change:
            return ShiftExtraction(confirmed_change=False)
        return extraction

    def resolve(
        self, notifications: list[Notification], events: list[CalendarEvent],
    ) -> tuple[list[CalendarEvent], list[ShiftContext]]:
        calendar = {event.id: event for event in events}
        contexts: dict[int, ShiftContext] = {}
        for index, note in sorted(enumerate(notifications), key=lambda item: item[1].received_at):
            context = ShiftContext(status="unchanged", summary="No confirmed shift change.", source_notifications=[note])
            try:
                context.extraction = self.extract(note)
            except (KeyError, IndexError, TypeError, ValueError):
                self._needs_review(context, "Could not read this update. Check the source notification.")
            else:
                if context.extraction.confirmed_change:
                    self._apply(calendar, context, context.extraction)
            contexts[index] = context
        return list(calendar.values()), [contexts[index] for index in range(len(notifications))]

    @staticmethod
    def _needs_review(context: ShiftContext, reason: str):
        context.status = "uncertain"
        context.needs_review = True
        context.summary = reason

    @staticmethod
    def _find_original(calendar: dict[str, CalendarEvent], change: ShiftExtraction) -> list[CalendarEvent]:
        old_date = change.old_date
        if change.old_start is not None:
            start_date = change.old_start.astimezone(HALIFAX).date()
            if old_date is not None and old_date != start_date:
                return []
            old_date = start_date
        if old_date is None:
            return []
        return [
            event for event in calendar.values()
            if event.category == "WORK"
            and event.start.astimezone(HALIFAX).date() == old_date
            and (change.old_start is None or event.start == change.old_start)
            and (change.old_end is None or event.end == change.old_end)
        ]

    def _apply(self, calendar: dict[str, CalendarEvent], context: ShiftContext, change: ShiftExtraction):
        if change.change_type is None:
            self._needs_review(context, "The notification does not identify which type of shift change to apply.")
            return

        start, end = change.new_start, change.new_end
        if change.change_type in {"reschedule", "add"}:
            if start is None or end is None or end <= start:
                self._needs_review(context, "The new shift needs a valid start and end time.")
                return

        if change.change_type == "add":
            existing = next((event for event in calendar.values()
                             if event.category == "WORK" and event.start == start and event.end == end), None)
            if existing is not None:
                context.original_shift = existing
                context.summary = "This shift is already on the calendar."
                return
            start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
            event = CalendarEvent(id=f"notification-shift-{start_utc.isoformat()}-{end_utc.isoformat()}",
                                  title="Work shift", category="WORK", start=start, end=end)
            calendar[event.id] = event
            context.updated_shift = event
            context.status = "new_shift_confirmed"
            context.summary = "Added a confirmed work shift."
        else:
            candidates = self._find_original(calendar, change)
            if len(candidates) != 1:
                reason = (
                    "Several work shifts match this update."
                    if candidates else "The original shift could not be identified from this update."
                )
                self._needs_review(context, reason)
                return
            original = candidates[0]
            context.original_shift = original
            if change.change_type == "covered":
                del calendar[original.id]
                context.status = "cancelled"
                context.summary = "Someone else is confirmed to cover this shift."
            else:
                if original.start == start and original.end == end:
                    context.summary = "The confirmed time is already on the calendar."
                    return
                updated = original.model_copy(update={"start": start, "end": end})
                calendar[original.id] = updated
                context.updated_shift = updated
                context.status = "change_confirmed"
                context.summary = "Updated the shift to its confirmed time."
        context.applied = True
