"""Regression tests for explicit unchanged dates in council holiday tables."""
from datetime import date, datetime
import unittest

from test_greenwich_runtime import council, RuntimeCase, calendar_html, sources


def holiday_html(rows, heading="Christmas and New Year bin collections"):
    return (f"<h2>{heading}</h2><table><tr><th>Usual collection day</th>"
            "<th>Revised collection day</th></tr>"
            + "".join(f"<tr><td>{usual}</td><td>{revised}</td></tr>" for usual, revised in rows)
            + "</table>")


# Public collection dates only. This fixture contains no property or credentials.
CHRISTMAS_ROWS = [
    ("Monday 21 December", "No change"),
    ("Tuesday 22 December", "No change"),
    ("Wednesday 23 December", "No change"),
    ("Thursday 24 December", "No change"),
    ("Friday 25 December", "Tuesday 29 December"),
    ("Monday 28 December", "Wednesday 30 December"),
    ("Tuesday 29 December", "Thursday 31 December"),
    ("Wednesday 30 December", "Saturday 2 January"),
    ("Thursday 31 December", "Sunday 3 January"),
    ("Friday 1 January", "Monday 4 January"),
    ("Monday 4 January", "Tuesday 5 January"),
    ("Tuesday 5 January", "Wednesday 6 January"),
    ("Wednesday 6 January", "Thursday 7 January"),
    ("Thursday 7 January", "Friday 8 January"),
    ("Friday 8 January", "Saturday 9 January"),
    ("Monday 11 January", "No change"),
]


class HolidayNoChangeTests(unittest.TestCase):
    def test_current_council_christmas_table_and_year_rollover(self):
        for year in (2026, 2027):
            with self.subTest(year=year):
                mapping, warnings = council._holiday_mapping(holiday_html(CHRISTMAS_ROWS), year)
                self.assertEqual(len(mapping), 16)
                self.assertEqual(warnings, [])
                self.assertEqual(mapping[date(2026, 12, 21)], date(2026, 12, 21))
                self.assertEqual(mapping[date(2026, 12, 24)], date(2026, 12, 24))
                self.assertEqual(mapping[date(2026, 12, 25)], date(2026, 12, 29))
                self.assertEqual(mapping[date(2026, 12, 31)], date(2027, 1, 3))
                self.assertEqual(mapping[date(2027, 1, 4)], date(2027, 1, 5))
                self.assertEqual(mapping[date(2027, 1, 11)], date(2027, 1, 11))

    def test_case_whitespace_and_inline_markup(self):
        for text in ("No change", " NO   CHANGE ", "<span>No</span>&nbsp;change"):
            with self.subTest(text=text):
                mapping, warnings = council._holiday_mapping(
                    holiday_html([("Monday 21 December 2026", text)]), 2026)
                self.assertEqual(mapping, {date(2026, 12, 21): date(2026, 12, 21)})
                self.assertEqual(warnings, [])

    def test_explicit_no_change_confirms_holiday_week(self):
        mapping, _ = council._holiday_mapping(holiday_html(CHRISTMAS_ROWS), 2026)
        actual, _ = council._collection_date(date(2026, 12, 21), mapping, {date(2026, 12, 25)})
        self.assertEqual(actual, "2026-12-21")
        missing, _ = council._collection_date(date(2026, 12, 21), {}, {date(2026, 12, 25)})
        self.assertIsNone(missing)

    def test_unknown_revised_labels_are_not_no_change(self):
        for text in ("", "No changes", "Unchanged", "No change expected", "TBC"):
            with self.subTest(text=text):
                with self.assertRaises(council.CouncilError):
                    council._holiday_mapping(holiday_html([("Monday 21 December 2026", text)]), 2026)

    def test_invalid_usual_date_is_not_hidden(self):
        for text in ("No change", "Monday 32 December 2026", "Tuesday 21 December 2026"):
            with self.subTest(text=text):
                with self.assertRaises(council.CouncilError):
                    council._holiday_mapping(holiday_html([(text, "No change")]), 2026)

    def test_no_change_conflicts_with_another_published_revision(self):
        unchanged = holiday_html([("Monday 21 December 2026", "No change")])
        revised = holiday_html([("Monday 21 December 2026", "Tuesday 22 December 2026")])
        with self.assertRaises(council.CouncilError):
            council._holiday_mapping(unchanged + revised, 2026)

    def test_no_change_does_not_bypass_publication_year_validation(self):
        html = holiday_html([("Tuesday 21 December", "No change")], "Holiday dates 2026")
        with self.assertRaises(council.CouncilError):
            council._holiday_mapping(html, 2026)


class HolidayNoChangeScheduleTests(RuntimeCase):
    def test_current_table_does_not_block_december_14(self):
        raw = sources()
        raw[council.BLACK_URL] = calendar_html(start=date(2026, 12, 7), count=4)
        raw[council.HOLIDAY_URL] = holiday_html(CHRISTMAS_ROWS)
        result, _ = self.fetch(raw, now=datetime(2026, 12, 7, 12, tzinfo=council.LONDON))
        self.assertEqual(result["target_start"], "2026-12-14")
        self.assertEqual({c["date"] for c in result["collections"]}, {"2026-12-14"})
        self.assertEqual(result["warnings"], [])

    def test_explicit_no_change_confirms_christmas_week_schedule(self):
        raw = sources()
        raw[council.BLACK_URL] = calendar_html(start=date(2026, 12, 7), count=4)
        raw[council.HOLIDAY_URL] = holiday_html(CHRISTMAS_ROWS)
        result, _ = self.fetch(raw, now=datetime(2026, 12, 14, 12, tzinfo=council.LONDON))
        self.assertEqual({c["date"] for c in result["collections"]}, {"2026-12-21"})
        self.assertEqual(result["warnings"], [])


if __name__ == "__main__":
    unittest.main()
