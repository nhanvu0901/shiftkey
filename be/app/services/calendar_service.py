from pathlib import Path
from datetime import timedelta, timezone

from icalendar import Calendar, Event

from app.models.calendar import CalendarConflict, CalendarEvent, ConflictMatch

class CalendarService:
    def __init__(self, calendar_path: Path):
        self.calendar_path = calendar_path

    def load_events(self) -> list[CalendarEvent]:
        calendar_data = self.calendar_path.read_bytes()
        calendar = Calendar.from_ical(calendar_data)
        events = calendar.walk("VEVENT")
        list_calendar_events = [self.map_calender_info(event) for event in events]

        return list_calendar_events


    def map_calender_info(self, event: Event) -> CalendarEvent:
        return CalendarEvent(
            id=str(event["UID"]),
            title=str(event["SUMMARY"]),
            category=str(event["CATEGORIES"].cats[0]),
            start=event.decoded("DTSTART"),
            end=event.decoded("DTEND"),
            optional=str(event.get("X-SHIFTCHECK-OPTIONAL", "FALSE")).upper() == "TRUE",
        )

    def find_conflicts(
        self, events: list[CalendarEvent], buffer_minutes: int = 30,
    ) -> list[CalendarConflict]:
        if not 0 <= buffer_minutes <= 180:
            raise ValueError("buffer_minutes must be between 0 and 180.")
        buffer = timedelta(minutes=buffer_minutes)
        work_shifts = [event for event in events if event.category == "WORK"]
        commitments = [event for event in events if event.category in {"SWIM", "SCHOOL"}]
        conflicts = []
        for work in work_shifts:
            work_start, work_end = work.start.astimezone(timezone.utc), work.end.astimezone(timezone.utc)
            matches = []
            for event in commitments:
                start, end = event.start.astimezone(timezone.utc), event.end.astimezone(timezone.utc)
                if work_start - buffer < end and start < work_end + buffer:
                    overlaps = work_start < end and start < work_end
                    matches.append(ConflictMatch(
                        event=event, conflict_type="overlap" if overlaps else "travel_buffer",
                    ))
            if matches:
                conflicts.append(CalendarConflict(
                    work_shift=work, commitments=matches,
                    priority="high" if any(not item.event.optional for item in matches) else "low",
                ))
        return sorted(conflicts, key=lambda item: item.work_shift.start.astimezone(timezone.utc))
