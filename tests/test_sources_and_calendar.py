import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from operations.dan_focus_calendar import calendar_busy, schedule_focus
from operations.dan_research import research_sources


class SourcesAndCalendarTests(unittest.TestCase):
    def test_research_uses_extracted_pages_only(self):
        search = Mock(return_value={"results": [
            {"url": "https://example.test/one", "title": "One", "content": "Invented headline"},
            {"url": "https://example.test/two", "title": "Two"},
        ]})
        extract = Mock(return_value={"results": [
            {"url": "https://example.test/one", "raw_content": "Calendar planning reduces scheduling conflicts."},
            {"url": "https://example.test/unlisted", "raw_content": "Calendar planning is available from this unrelated page."},
        ]})
        rows, attempted = research_sources("Calendar planning", search, extract)
        self.assertEqual(attempted, 2)
        self.assertEqual(rows, [("One", "https://example.test/one",
                                 "Calendar planning reduces scheduling conflicts.")])

    def test_focus_plan_stays_inside_free_slots_and_leaves_calendar_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "calendar.ics")
            data = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20260102T092000Z\n"
                    "DTEND:20260102T094000Z\nEND:VEVENT\nEND:VCALENDAR\n")
            path.write_text(data)
            start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
            busy = calendar_busy(path, start, start + timedelta(hours=1))
            tasks = [{"row": row, "due": None, "minutes": minutes} for row, minutes in [(1, 25), (2, 15), (3, 20)]]
            planned, deferred = schedule_focus(tasks, start, 60, busy)
            self.assertEqual([row["start"].minute for row in planned], [0, 40])
            self.assertEqual([row["row"] for row in deferred], [1])
            self.assertEqual(path.read_text(), data)
            path.write_text(data.replace("DTEND:", "RRULE:FREQ=DAILY\nDTEND:"))
            with self.assertRaisesRegex(ValueError, "expanded"):
                calendar_busy(path, start, start + timedelta(hours=1))

    def test_focus_voice_duration_and_automatic_calendar_suggestion(self):
        from datetime import date
        from operations.dan_focus_calendar import calendar_suggestion, focus_voice_request

        self.assertEqual(focus_voice_request("Dan, plan my focus for 45 minutes with my calendar."), (45, True))
        self.assertEqual(focus_voice_request("Open my focus planner"), (None, None))
        self.assertEqual(focus_voice_request("Create a focus plan without a calendar"), (None, False))
        self.assertIsNone(focus_voice_request("Open my calendar"))
        today = date(2026, 1, 2)
        self.assertIn("1 overdue and 1 due", calendar_suggestion(
            [{"due": date(2026, 1, 1)}, {"due": date(2026, 1, 5)}, {"due": None}], today))
        self.assertEqual(calendar_suggestion([{"due": date(2026, 3, 1)}], today), "")
