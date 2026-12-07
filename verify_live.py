"""Exercise the CLI against source downloads in live/; no network during tests."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent


class RealExports(unittest.TestCase):
    def invoke(self, calendar, expectations):
        return subprocess.run(
            [sys.executable, str(ROOT/'occurrence_check.py'),
             str(ROOT/'live'/f'{calendar}.ics'), str(ROOT/'live'/f'{expectations}.json')],
            capture_output=True, text=True, check=False
        )

    def good(self, calendar, expectations, count):
        result = self.invoke(calendar, expectations)
        self.assertEqual((result.returncode, result.stdout.strip()),
                         (0, f'Matched {count} expected occurrences.'), result.stderr)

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

    def test_w3c_daylight_saving(self):
        self.good('w3c', 'w3c', 2)

    def test_w3c_single_cancellation(self):
        self.good('w3c', 'w3c-cancelled', 1)

    def test_missing_source_input(self):
        result = self.invoke('not-downloaded', 'nextcloud')
        self.assertEqual(result.returncode, 2)
        self.assertIn('FileNotFoundError', result.stderr)


if __name__ == '__main__':
    unittest.main()
