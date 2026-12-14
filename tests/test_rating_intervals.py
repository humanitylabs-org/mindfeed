"""Rating buttons say when the card comes back (mindfeed#10). Switch removed (switch-default): this is now the
only behaviour, for everyone, always on.

The today/feed response carries the schedule's gaps (days, None = never) from GAP, so the page never hard-codes
them. Run: python3 -m unittest tests/test_rating_intervals.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import mindfeed  # noqa: E402


class GapsFollowTheSchedule(unittest.TestCase):
    def test_today_carries_the_gaps_of_GAP(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
            feed = mindfeed.Feed(Path(d), [])
            self.assertEqual(feed.today("2026-12-14")["gaps"], {"1": None, "2": 45, "3": 12, "4": 4})
            with mock.patch.dict(mindfeed.GAP, {4: 0.25, 3: 7, 2: 90}):
                self.assertEqual(feed.today("2026-12-14")["gaps"], {"1": None, "2": 90, "3": 7, "4": 0.25})


if __name__ == "__main__":
    unittest.main()
