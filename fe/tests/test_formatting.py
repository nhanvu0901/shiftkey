from datetime import datetime, timezone

import pytest

from ui.formatting import event_label, format_moment, format_span


@pytest.mark.parametrize("call,expected", [
    (lambda: format_span("2026-10-23T16:00:00-03:00", "2026-10-23T22:00:00-03:00"), "Fri 23 Oct · 4:00–10:00 PM"),
    (lambda: format_span("2026-10-23T10:00:00-03:00", "2026-10-23T12:00:00-03:00"), "Fri 23 Oct · 10:00 AM–12:00 PM"),
    (lambda: format_span("2026-10-23T22:00:00-03:00", "2026-10-24T02:00:00-03:00"),
     "Fri 23 Oct · 10:00 PM – Sat 24 Oct · 2:00 AM"),
    (lambda: format_moment("2026-10-23T19:00:00+00:00"), "Fri 23 Oct · 4:00 PM"),
    (lambda: format_moment(datetime(2026, 11, 14, 22, tzinfo=timezone.utc)), "Sat 14 Nov · 6:00 PM"),
    (lambda: format_moment("2026-10-23T09:00:00-03:00", with_year=True), "Fri 23 Oct 2026 · 9:00 AM"),
    (lambda: format_moment("2026-10-23T00:00:00-03:00"), "Fri 23 Oct · 12:00 AM"),
    (lambda: format_moment("2026-10-23T12:30:00-03:00"), "Fri 23 Oct · 12:30 PM"),
    (lambda: event_label({"title": "Harbour Foods shift", "start": "2026-10-23T16:00:00-03:00",
                          "end": "2026-10-23T22:00:00-03:00"}), "Harbour Foods shift · Fri 23 Oct · 4:00–10:00 PM"),
])
def test_formatting(call, expected):
    assert call() == expected
