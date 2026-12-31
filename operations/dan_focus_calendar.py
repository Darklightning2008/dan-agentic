"""Read-only iCalendar import for focus-session availability."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _timestamp(value, parameters, local):
    zone = local
    match = re.search(r"(?:^|;)TZID=([^;]+)", parameters)
    if value.endswith("Z"):
        zone = timezone.utc
        value = value[:-1]
    elif match:
        try:
            zone = ZoneInfo(match[1].strip('"'))
        except ZoneInfoNotFoundError as error:
            raise ValueError(f"Unknown calendar timezone {match[1]}. Export events in UTC.") from error
    pattern = "%Y%m%d" if len(value) == 8 else "%Y%m%dT%H%M%S"
    return datetime.strptime(value, pattern).replace(tzinfo=zone)


def calendar_busy(path, start, end):
    with Path(path).open("rb") as source:
        data = source.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Calendar export exceeds DAN's 2 MB limit.")
    text = re.sub(r"\r?\n[ \t]", "", data.decode("utf-8-sig"))
    if "BEGIN:VCALENDAR" not in text or "END:VCALENDAR" not in text:
        raise ValueError("Choose a valid iCalendar (.ics) export.")
    events = []
    for event in re.findall(r"(?ms)^BEGIN:VEVENT\r?\n(.*?)^END:VEVENT\r?$", text):
        fields = {}
        for line in event.splitlines():
            name, separator, value = line.partition(":")
            if separator:
                kind, _, parameters = name.partition(";")
                fields[kind.upper()] = (value, parameters)
        if fields.get("STATUS", ("", ""))[0] == "CANCELLED" or fields.get("TRANSP", ("", ""))[0] == "TRANSPARENT":
            continue
        if fields.keys() & {"RRULE", "RDATE", "RECURRENCE-ID", "DURATION"}:
            raise ValueError("Export expanded, non-recurring events with start and end times for the focus window.")
        if "DTSTART" not in fields:
            raise ValueError("A calendar event has no start time.")
        begin = _timestamp(*fields["DTSTART"], start.tzinfo)
        finish = (_timestamp(*fields["DTEND"], start.tzinfo) if "DTEND" in fields
                  else begin + timedelta(days=1) if len(fields["DTSTART"][0]) == 8 else begin)
        if finish < begin:
            raise ValueError("A calendar event ends before it starts.")
        if finish > begin and finish > start and begin < end:
            events.append((max(start, begin), min(end, finish)))
    return sorted(events)


def schedule_focus(tasks, start, minutes, busy):
    end = start + timedelta(minutes=minutes)
    slots = []
    cursor = start
    for begin, finish in sorted(busy):
        if begin > cursor:
            slots.append([cursor, begin])
        cursor = max(cursor, finish)
    if cursor < end:
        slots.append([cursor, end])
    planned, deferred = [], []
    for task in sorted(tasks, key=lambda entry: (entry["due"] is None, entry["due"], entry["row"])):
        duration = timedelta(minutes=task["minutes"])
        for slot in slots:
            finish = slot[0] + duration
            if finish <= slot[1]:
                planned.append({**task, "start": slot[0], "end": finish})
                slot[0] = finish
                break
        else:
            deferred.append(task)
    return sorted(planned, key=lambda task: task["start"]), deferred

def focus_voice_request(text):
    """Return an optional duration and calendar preference for a spoken focus goal."""
    match = re.fullmatch(
        r"(?:dan[ ,]+)?(?:plan (?:my |a )?focus(?: session)?|(?:open|show) (?:my |the )?focus planner|"
        r"(?:make|create) (?:a |my )?focus plan)"
        r"(?: for (\d{1,3}) minutes?)?(?: (with|using|without) (?:my |the |a )?calendar)?[.!?]?",
        text.strip(), re.I,
    )
    if match is None:
        return None
    duration, calendar = match.groups()
    return (int(duration) if duration else None,
            calendar.casefold() != "without" if calendar else None)


def calendar_suggestion(tasks, today=None):
    """Explain why the current task list would benefit from calendar review."""
    from datetime import date

    today = today or date.today()
    dated = [item for item in tasks if item.get("due") is not None]
    overdue = sum(item["due"] < today for item in dated)
    upcoming = sum(today <= item["due"] <= today + timedelta(days=7) for item in dated)
    if not overdue and not upcoming:
        return ""
    return (f"You have {overdue} overdue and {upcoming} due within seven days. "
            "Use a calendar export to find free time before those deadlines?")
