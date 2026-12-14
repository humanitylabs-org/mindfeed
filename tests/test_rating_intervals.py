"""Rating buttons say when the card comes back (mindfeed#10, switch mindfeed:rating-intervals).

The today/feed response carries the schedule's gaps (days, None = never) from GAP, so the page never hard-codes them,
and the page learns the owner's switch state from today/status. The switch itself is wizard.app-switches/1, off by
default, owner only. Run: python3 -m unittest tests/test_rating_intervals.py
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


class SwitchEndpoint(unittest.TestCase):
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

    def test_off_by_default_linked_to_the_issue_and_flipped_by_the_owner(self):
        code, doc = self.call("/api/switches", headers=OWNER)
        self.assertEqual(code, 200)
        self.assertEqual(doc["contract"], "wizard.app-switches/1")
        sw = {s["id"]: s for s in doc["switches"]}["rating-intervals"]
        self.assertFalse(sw["on"]); self.assertFalse(sw["default"])
        self.assertEqual(sw["issues"], ["humanitylabs-org/mindfeed#10"])
        self.assertEqual(self.call("/api/today")[1]["switches"]["rating-intervals"], False)
        hs = {s["id"]: s for s in doc["switches"]}["header-stop"]  # mindfeed#12
        self.assertFalse(hs["on"]); self.assertFalse(hs["default"])
        self.assertEqual(hs["issues"], ["humanitylabs-org/mindfeed#12"])
        self.assertEqual(self.call("/api/today")[1]["switches"]["header-stop"], False)

        self.assertEqual(self.call("/api/switches", {"id": "rating-intervals", "on": True})[0], 403)
        self.assertEqual(self.call("/api/switches", {"id": "nope", "on": True}, OWNER)[0], 404)
        code, doc = self.call("/api/switches", {"id": "rating-intervals", "on": True}, OWNER)
        self.assertEqual(code, 200)
        self.assertTrue({s["id"]: s for s in doc["switches"]}["rating-intervals"]["on"])
        self.assertEqual(self.call("/api/today")[1]["switches"]["rating-intervals"], True)
        self.assertEqual(self.call("/api/status")[1]["switches"]["rating-intervals"], True)
        self.assertEqual(self.call("/api/switches", {"id": "rating-intervals", "on": False}, OWNER)[0], 200)
        self.assertEqual(self.call("/api/today")[1]["switches"]["rating-intervals"], False)

    def test_box_local_callers_cannot_see_or_flip_switches(self):
        self.assertEqual(self.call("/api/switches", headers={"X-Wizard-Switch": "1"})[0], 403)


if __name__ == "__main__":
    unittest.main()
