from pathlib import Path

import pytest

from app.models.calendar import CalendarEvent
from app.services.calendar_service import CalendarService

ROOT = Path(__file__).resolve().parents[2]


def service():
    return CalendarService(ROOT / "data/calendar.ics")


def event(uid, category, start, end, optional=False):
    return CalendarEvent(
        id=uid, title=uid, category=category, start=start, end=end, optional=optional,
    )


def test_sample_conflicts_and_optional_commitments():
    calendar = service()
    events = calendar.load_events()
    conflicts = calendar.find_conflicts(events, buffer_minutes=30)
    assert [(str(item.work_shift.start.date()), item.priority) for item in conflicts] == [
        ("2026-10-17", "high"), ("2026-10-23", "high"), ("2026-10-24", "high"),
        ("2026-11-10", "low"), ("2026-11-14", "high"), ("2026-11-28", "high"),
    ]
    assert any(item.optional for item in events if item.title == "Patho study group")


@pytest.mark.parametrize("start,buffer,kind", [
    ("20261124T113000", 30, None),
    ("20261124T112900", 30, "travel_buffer"),
    ("20261124T110000", 0, None),
    ("20261124T105900", 0, "overlap"),
])
def test_buffer_boundaries(start, buffer, kind):
    from datetime import datetime, timezone
    other_start = datetime.strptime(start, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    events = [
        event("work", "WORK", "2026-11-24T10:00:00Z", "2026-11-24T11:00:00Z"),
        event("class", "SCHOOL", other_start, "2026-11-24T12:00:00Z"),
    ]
    conflicts = service().find_conflicts(events, buffer_minutes=buffer)
    assert len(conflicts) == (0 if kind is None else 1)
    if kind:
        assert conflicts[0].commitments[0].conflict_type == kind


def test_conflicts_compare_instants_and_group_by_shift():
    events = [
        event("work", "WORK", "2026-11-24T10:00:00Z", "2026-11-24T12:00:00Z"),
        event("study", "SCHOOL", "2026-11-24T06:30:00-04:00", "2026-11-24T07:30:00-04:00", True),
        event("swim", "SWIM", "2026-11-24T11:00:00Z", "2026-11-24T12:00:00Z"),
    ]
    conflicts = service().find_conflicts(events, buffer_minutes=0)
    assert len(conflicts) == 1
    assert len(conflicts[0].commitments) == 2
    assert conflicts[0].priority == "high"
