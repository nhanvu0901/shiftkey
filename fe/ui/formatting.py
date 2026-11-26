"""Date and time text shown to the user. All values are converted to Halifax time first."""
from datetime import datetime
from zoneinfo import ZoneInfo

LOCAL_ZONE = ZoneInfo("America/Halifax")


def local_time(value: str | datetime) -> datetime:
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    return moment.astimezone(LOCAL_ZONE)


def _clock(moment: datetime) -> str:
    return f"{moment.hour % 12 or 12}:{moment.minute:02d}"


def _meridiem(moment: datetime) -> str:
    return "AM" if moment.hour < 12 else "PM"


def format_time(value: str | datetime) -> str:
    moment = local_time(value)
    return f"{_clock(moment)} {_meridiem(moment)}"


def _day(moment: datetime) -> str:
    return f"{moment:%a} {moment.day} {moment:%b}"


def format_moment(value: str | datetime, with_year: bool = False) -> str:
    moment = local_time(value)
    year = f" {moment.year}" if with_year else ""
    return f"{_day(moment)}{year} · {format_time(moment)}"


def format_time_range(start: str | datetime, end: str | datetime) -> str:
    first, last = local_time(start), local_time(end)
    if first.date() == last.date() and _meridiem(first) == _meridiem(last):
        return f"{_clock(first)}–{format_time(last)}"
    return f"{format_time(first)}–{format_time(last)}"


def format_span(start: str | datetime, end: str | datetime) -> str:
    first, last = local_time(start), local_time(end)
    if first.date() != last.date():
        return f"{_day(first)} · {format_time(first)} – {_day(last)} · {format_time(last)}"
    return f"{_day(first)} · {format_time_range(first, last)}"


def event_label(event: dict) -> str:
    return f"{event['title']} · {format_span(event['start'], event['end'])}"
