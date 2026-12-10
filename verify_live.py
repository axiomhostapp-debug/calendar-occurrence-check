"""Exercise the CLI against source downloads in live/; no network during tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
AWARDS_EXPORT = os.environ.get('GAME_AWARDS_ICS')


class RealExports(unittest.TestCase):
    def invoke(self, calendar, expectations):
        return self.invoke_path(calendar, ROOT/'live'/f'{expectations}.json')

    def invoke_path(self, calendar, expectations):
        return subprocess.run(
            [sys.executable, str(ROOT/'occurrence_check.py'),
             str(ROOT/'live'/f'{calendar}.ics'), str(expectations)],
            capture_output=True, text=True, check=False
        )

    def good(self, calendar, expectations, count):
        result = self.invoke(calendar, expectations)
        self.assertEqual((result.returncode, result.stdout.strip()),
                         (0, f'Matched {count} expected occurrences.'), result.stderr)

    def run_with_spec(self, calendar, spec):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'expectations.json'
            path.write_text(json.dumps(spec), encoding='utf-8')
            return subprocess.run(
                [sys.executable, str(ROOT/'occurrence_check.py'), str(calendar), str(path)],
                capture_output=True, text=True, check=False
            )

    @unittest.skipUnless(AWARDS_EXPORT, "Original AddEvent ICS not supplied")
    def test_game_awards_end_and_window(self):
        # Independently documented as Dec 10, 16:30-20:00 America/Los_Angeles.
        start = "2026-12-11T00:30:00Z"
        row = dict(id=start, start=start, status="CONFIRMED", end="2026-12-11T04:00:00Z")
        spec = {"uid": "bc8199e44a814fe6ad43295097f22ecdaddeventcom", "from": "2026-12-11T00:00:00Z",
                "until": "2026-12-11T01:00:00Z", "occurrences": [row]}
        result = self.run_with_spec(AWARDS_EXPORT, spec)
        self.assertEqual((result.returncode, result.stdout.strip()),
                         (0, "Matched 1 expected occurrences."), result.stderr)
        offset_row = dict(row, end="2026-12-10T23:00:00-05:00")
        result = self.run_with_spec(AWARDS_EXPORT, dict(spec, occurrences=[offset_row]))
        self.assertEqual(result.returncode, 0, result.stderr)
        wrong = dict(row, end="2026-12-11T03:00:00Z")
        result = self.run_with_spec(AWARDS_EXPORT, dict(spec, occurrences=[wrong]))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.strip(), f"{start}: expected end 2026-12-11T03:00:00Z, got 2026-12-11T04:00:00Z")
        legacy = {k: v for k, v in row.items() if k != "end"}
        result = self.run_with_spec(AWARDS_EXPORT, dict(spec, occurrences=[legacy]))
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_with_spec(AWARDS_EXPORT, dict(spec, occurrences=[], **{"from": "2026-12-11T00:31:00Z"}))
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "Matched 0 expected occurrences."), result.stderr)

    def test_end_assertions_reject_recurring_and_date_only_sources(self):
        for calendar, expectations, stop in (("moved", "moved-window", "2026-06-23T10:00:00Z"),
                                                ("holidays", "holiday", "2026-12-29")):
            with self.subTest(calendar=calendar):
                spec = json.loads((ROOT/'live'/f'{expectations}.json').read_text(encoding='utf-8'))
                spec["occurrences"][0]["end"] = stop
                result = self.run_with_spec(ROOT/'live'/f'{calendar}.ics', spec)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("End expectations require a one-off timed event.", result.stderr)

    def test_nextcloud_organizer(self):
        self.good('organizer', 'nextcloud', 4)

    def test_nextcloud_attendee(self):
        result = self.invoke('attendee', 'nextcloud')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            f'2025-01-{d}T23:30:00Z: expected 2025-01-{d}T23:30:00Z CONFIRMED, got 2025-01-{d}T23:30:00Z CANCELLED'
            for d in (27, 28, 29)
        ])

    def test_nextcloud_move(self):
        self.good('moved', 'moved', 4)

    def test_nextcloud_move_with_original_id_outside_window(self):
        self.good('moved', 'moved-window', 1)

    def test_nextcloud_move_old_slot_is_empty(self):
        self.good('moved', 'moved-empty-old', 0)

    def test_nextcloud_move_new_slot_is_not_empty(self):
        result = self.invoke('moved', 'moved-empty-new')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.strip(),
                         '2026-06-23T08:00:00Z: expected absent, got 2026-06-23T09:00:00Z CONFIRMED')

    def test_empty_expectations_require_explicit_array(self):
        base = json.loads((ROOT/'live'/'moved-empty-old.json').read_text(encoding='utf-8'))
        del base['occurrences']
        cases = [base] + [dict(base, occurrences=value) for value in (None, {}, "", 0)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'expectations.json'
            for spec in cases:
                with self.subTest(spec=spec):
                    path.write_text(json.dumps(spec), encoding='utf-8')
                    result = self.invoke_path('moved', path)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("Expected 'occurrences' to be a JSON array.", result.stderr)

    def test_empty_expectations_still_require_known_uid(self):
        spec = json.loads((ROOT/'live'/'moved-empty-old.json').read_text(encoding='utf-8'))
        spec['uid'] = 'missing-' + spec['uid']
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'expectations.json'
            path.write_text(json.dumps(spec), encoding='utf-8')
            result = self.invoke_path('moved', path)
        self.assertEqual(result.returncode, 2)
        self.assertIn("No event matches the specified UID.", result.stderr)

    def test_w3c_daylight_saving(self):
        self.good('w3c', 'w3c', 2)

    def test_w3c_single_cancellation(self):
        self.good('w3c', 'w3c-cancelled', 1)

    def test_govuk_all_day_event(self):
        self.good('holidays', 'holiday', 1)

    def test_govuk_all_day_half_open_window(self):
        self.good('holidays', 'holiday-empty-before', 0)
        self.good('holidays', 'holiday-empty-after', 0)

    def test_govuk_all_day_difference_has_no_synthetic_time(self):
        result = self.invoke('holidays', 'holiday-unexpected')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.strip(),
                         '2026-12-28: expected absent, got 2026-12-28 UNSPECIFIED')

    def test_rejects_mixed_date_and_timestamp(self):
        original = json.loads((ROOT/'live'/'holiday.json').read_text(encoding='utf-8'))
        specs = [dict(original, until='2026-12-29T00:00:00Z'),
                 dict(original, occurrences=[dict(original['occurrences'][0], start='2026-12-28T00:00:00Z')])]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'expectations.json'
            for spec in specs:
                with self.subTest(spec=spec):
                    path.write_text(json.dumps(spec), encoding='utf-8')
                    result = self.invoke_path('holidays', path)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("require YYYY-MM-DD dates", result.stderr)

    def test_timed_event_cannot_be_checked_with_dates(self):
        spec = json.loads((ROOT/'live'/'moved-empty-old.json').read_text(encoding='utf-8'))
        spec['from'], spec['until'] = '2026-06-23', '2026-06-24'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'expectations.json'
            path.write_text(json.dumps(spec), encoding='utf-8')
            result = self.invoke_path('moved', path)
            self.assertEqual(result.returncode, 2)
            self.assertIn("A date-only window requires an all-day event", result.stderr)

    def test_missing_source_input(self):
        result = self.invoke('not-downloaded', 'nextcloud')
        self.assertEqual(result.returncode, 2)
        self.assertIn('FileNotFoundError', result.stderr)


if __name__ == '__main__':
    unittest.main()
