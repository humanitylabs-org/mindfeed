"""Rating buttons say when the card comes back (mindfeed#10). Switch removed (switch-default): this is now the
only behaviour, for everyone, always on.

The today/feed response carries the schedule's gaps (days, None = never) from GAP, so the page never hard-codes
them. Run: python3 -m unittest tests/test_rating_intervals.py
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import mindfeed  # noqa: E402

OWNER = {"X-Wizard-Switch": "1", "Host": "box.example.ts.net", "Origin": "https://box.example.ts.net",
         "Tailscale-User-Login": "owner@example.com"}


class GapsFollowTheSchedule(unittest.TestCase):
    def test_today_carries_the_gaps_of_GAP(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as d:
            feed = mindfeed.Feed(Path(d), [])
            self.assertEqual(feed.today("2026-12-14")["gaps"], {"1": None, "2": 45, "3": 12, "4": 4})
            with mock.patch.dict(mindfeed.GAP, {4: 0.25, 3: 7, 2: 90}):
                self.assertEqual(feed.today("2026-12-14")["gaps"], {"1": None, "2": 90, "3": 7, "4": 0.25})


class SwitchEndpointNoLongerCarriesRatingIntervals(unittest.TestCase):
    """mindfeed#10 and mindfeed#12 are both switch-default now: the endpoint still works, but carries no
    switches at all."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); cls.port = s.getsockname()[1]
        env = {**os.environ, "APP_PORT": str(cls.port), "APP_BASE_PATH": "/mindfeed", "MINDFEED_DATA": cls.tmp.name,
               "MINDFEED_SOURCES": "[]"}
        env.pop("WIZARD_OWNER_PROOF_KEY_FILE", None); env.pop("WIZARD_SWITCHES_DIR", None)
        cls.proc = subprocess.Popen([sys.executable, str(ROOT / "app/server.py")], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urlopen(f"http://127.0.0.1:{cls.port}/mindfeed/api/health"); break
            except OSError:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate(); cls.proc.wait(5); cls.tmp.cleanup()

    def call(self, path, body=None, headers=None):
        h = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
        req = Request(f"http://127.0.0.1:{self.port}/mindfeed{path}", data=data, method="POST" if data else "GET", headers=h)
        try:
            with urlopen(req) as r:
                return r.status, json.loads(r.read())
        except HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_rating_intervals_is_not_a_switch_any_more(self):
        code, doc = self.call("/api/switches", headers=OWNER)
        self.assertEqual(code, 200)
        self.assertEqual(doc["contract"], "wizard.app-switches/1")
        self.assertEqual(doc["switches"], [])
        self.assertNotIn("rating-intervals", {s["id"] for s in doc["switches"]})
        self.assertNotIn("header-stop", {s["id"] for s in doc["switches"]})
        self.assertNotIn("rating-intervals", self.call("/api/today")[1]["switches"])
        self.assertNotIn("header-stop", self.call("/api/today")[1]["switches"])
        self.assertEqual(self.call("/api/switches", {"id": "rating-intervals", "on": True}, OWNER)[0], 404)
        self.assertEqual(self.call("/api/switches", {"id": "header-stop", "on": True}, OWNER)[0], 404)

    def test_the_gaps_show_with_no_switch_to_flip(self):
        self.assertEqual(self.call("/api/today")[1]["gaps"], {"1": None, "2": 45, "3": 12, "4": 4})


if __name__ == "__main__":
    unittest.main()
