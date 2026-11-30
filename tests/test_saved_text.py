"""Words saved from the Wizard shell's text selection menu (wizard-ux#2186, contract wizard.saved-text/1).

GET api/saved-text tells the shell MindFeed takes saved words; POST adds the exact words as a quote card by the agent
that said them, linking back to the chat. Only the owner's shell may save: its Origin plus X-Wizard-Save: 1.
Run: python3 -m unittest tests/test_saved_text.py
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
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


class SavedTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); cls.port = s.getsockname()[1]
        env = {**os.environ, "APP_PORT": str(cls.port), "APP_BASE_PATH": "/mindfeed", "MINDFEED_DATA": cls.tmp.name, "MINDFEED_SOURCES": "[]"}
        cls.proc = subprocess.Popen([sys.executable, str(ROOT / "app/server.py")], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urlopen(f"http://127.0.0.1:{cls.port}/mindfeed/api/health"); break
            except OSError:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate(); cls.proc.wait(5); cls.tmp.cleanup()

    def call(self, path, body=None, headers=None):
        h = {"Origin": f"http://127.0.0.1:{self.port}", **(headers or {})}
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

    def stored(self, cid):
        return json.loads((Path(self.tmp.name) / "state.json").read_text())["cards"][cid]

    def test_says_it_takes_saved_words(self):
        self.assertEqual(self.call("/api/saved-text"), (200, {"schema": "wizard.saved-text/1", "name": "MindFeed"}))

    def test_saves_the_exact_words_as_a_quote_card_with_a_link_back(self):
        words = "Emptiness wrongly grasped\nis like a snake wrongly held."
        src = {"app": "chats", "url": "https://box.example/wizard-os-home/?session=s-9", "title": "Madhyamaka", "agent": "Philosopher"}
        code, j = self.call("/api/saved-text", {"text": words, "source": src}, {"X-Wizard-Save": "1"})
        self.assertEqual((code, j["ok"]), (200, True))
        card = self.stored(j["id"])
        self.assertEqual(card["text"], words)
        self.assertEqual((card["kind"], card["attribution"], card["title"], card["href"]), ("quote", "Philosopher", "Madhyamaka", src["url"]))

    def test_only_the_owners_shell_may_save(self):
        n = len(self.call("/api/cards")[1]["cards"])
        self.assertEqual(self.call("/api/saved-text", {"text": "No header here"})[0], 403)
        self.assertEqual(self.call("/api/saved-text", {"text": "Another site"}, {"X-Wizard-Save": "1", "Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.call("/api/saved-text", {"text": "", "source": {}}, {"X-Wizard-Save": "1"})[0], 400)
        code, j = self.call("/api/saved-text", {"text": "A javascript link", "source": {"url": "javascript:alert(1)"}}, {"X-Wizard-Save": "1"})
        self.assertIsNone(self.stored(j["id"])["href"])
        self.assertEqual(len(self.call("/api/cards")[1]["cards"]), n + 1)


if __name__ == "__main__":
    unittest.main()
