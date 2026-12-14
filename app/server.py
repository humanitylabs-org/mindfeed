#!/usr/bin/env python3
"""MindFeed server (stdlib only). Serves the feed UI and a small JSON API under APP_BASE_PATH.

Config (env):
  APP_HOST / APP_PORT / APP_BASE_PATH   listen address and URL prefix (default 127.0.0.1:8787, /mindfeed)
  MINDFEED_DATA                         state directory (default ./data)
  MINDFEED_SOURCES                      JSON list of sources, e.g.
      [{"type":"wisdom","url":"http://127.0.0.1:9230/","view":"/wisdom/","label":"Wisdom highlight"},
       {"type":"folder","path":"/path/to/wiki/mindfeed","label":"Philosopher","kind":"philosopher","prefix":"p"}]
  MINDFEED_ORIGINS                      comma-separated browser origins allowed to POST (same-origin always allowed)
  WIZARD_SETTINGS                       Wizard settings.json; its clock.timezone / clock.day_starts_at set the day
"""
from __future__ import annotations

import datetime as dt
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from mindfeed import Feed  # noqa: E402

HOST = os.environ.get("APP_HOST", "127.0.0.1")
PORT = int(os.environ.get("APP_PORT", "8787"))
BASE = "/" + os.environ.get("APP_BASE_PATH", "/mindfeed").strip("/")
DATA = Path(os.environ.get("MINDFEED_DATA", str(Path(__file__).parent.parent / "data")))
WEB = (Path(__file__).parent / "web").resolve()
# The UI files, listed once at start: requests pick from this map and never build a path from the URL.
STATIC = {f.relative_to(WEB).as_posix(): (f, mimetypes.guess_type(f.name)[0] or "application/octet-stream")
          for f in WEB.rglob("*") if f.is_file()}
SETTINGS = Path(os.environ.get("WIZARD_SETTINGS", str(Path.home() / ".wizard-os/settings.json")))
try:
    SOURCES = json.loads(os.environ.get("MINDFEED_SOURCES", "[]"))
except ValueError:
    SOURCES = []
ORIGINS = {o.strip().rstrip("/") for o in os.environ.get("MINDFEED_ORIGINS", "").split(",") if o.strip()}
FEED = Feed(DATA, SOURCES)


def day_now() -> str:
    tz, start = os.environ.get("MINDFEED_TZ", "UTC"), "06:00"
    try:
        c = json.loads(SETTINGS.read_text()).get("clock") or {}
        tz, start = c.get("timezone") or tz, c.get("day_starts_at") or start
    except Exception:
        pass
    hh, mm = (int(x) for x in start.split(":")[:2])
    now = dt.datetime.now(ZoneInfo(tz))
    st = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if now < st:
        st -= dt.timedelta(days=1)
    return st.date().isoformat()


class H(BaseHTTPRequestHandler):
    server_version = "MindFeed/1"

    def log_message(self, *a):
        pass

    def rel(self) -> str:
        p = urlparse(self.path).path
        if p == BASE:
            return ""
        return p[len(BASE):] if p.startswith(BASE + "/") else None

    def send(self, code: int, body: bytes, ctype: str, cache: str = "no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, obj, code: int = 200):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 64 * 1024:
            raise ValueError("body too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def origin_ok(self) -> bool:
        o = (self.headers.get("Origin") or "").rstrip("/")
        if not o:
            return True  # non-browser caller on the box (agents, scripts)
        host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or ""
        return o in ORIGINS or urlparse(o).netloc == host

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        p = self.rel()
        if p is None:
            return self.json({"error": "not found"}, 404)
        if p == "":
            self.send_response(308)
            self.send_header("Location", BASE + "/")
            self.end_headers()
            return
        day = day_now()
        if p in ("/api/health", "/healthz"):
            return self.json({"ok": True, "app": "mindfeed"})
        if p == "/api/today":
            return self.json(with_switches(FEED.today(day)))
        if p == "/api/status":
            return self.json(with_switches(FEED.status(day)))
        if p == "/api/days":
            return self.json({"days": FEED.done_days(), "goal": 3})
        if p == "/api/cards":
            return self.json({"cards": FEED.library()})
        if p == "/api/saved-text":
            # The shell's selection menu asks which apps take saved words (wizard.saved-text/1, wizard-ux#2186).
            return self.json({"schema": "wizard.saved-text/1", "name": "MindFeed"})
        hit = STATIC.get("index.html" if p == "/" else p.lstrip("/"))
        if not hit:
            return self.json({"error": "not found"}, 404)
        self.send(200, hit[0].read_bytes(), hit[1], "no-cache")

    def do_POST(self):
        p = self.rel()
        if not self.origin_ok():
            return self.json({"error": "forbidden origin"}, 403)
        try:
            b = self.body()
        except ValueError:
            return self.json({"error": "bad json"}, 400)
        day = day_now()
        try:
            if p == "/api/rate":
                return self.json(with_switches(FEED.rate(day, str(b.get("id")), int(b.get("r")))))
            if p == "/api/more":
                return self.json(with_switches(FEED.today(day, more=True)))
            if p == "/api/cards":
                out = FEED.add(text=b.get("text", ""), title=b.get("title", ""), attribution=b.get("attribution", ""),
                               domain=b.get("domain", ""), kind=b.get("kind", "idea"), note=b.get("note", ""),
                               added_by=str(b.get("added_by") or "owner"), source_label=b.get("source_label", ""),
                               card_id=b.get("id", ""))
                return self.json(out, 200 if out["updated"] else 201)
            if p == "/api/saved-text":
                # Words saved from the shell's selection menu (wizard-ux#2186): exact, never reworded, as a quote card
                # by the agent that said them, linking back to the chat. The owner's shell only (box Origin + header).
                if self.headers.get("X-Wizard-Save") != "1" or not self.headers.get("Origin"):
                    return self.json({"error": "only this Wizard's owner can save words here"}, 403)
                src = b.get("source") if isinstance(b.get("source"), dict) else {}
                one = lambda v, n: " ".join(v.split())[:n] if isinstance(v, str) else ""
                text = b.get("text")
                if not isinstance(text, str):
                    raise ValueError("text is required")
                out = FEED.add(text=text, title=one(src.get("title"), 160), attribution=one(src.get("agent"), 160), kind="quote",
                               added_by="owner", source_label="Saved from chats", href=one(src.get("url"), 2048))
                return self.json({"ok": True, "id": out["card"]["id"], "updated": out["updated"]})
            if p == "/api/cards/archive":
                return self.json({"archived": FEED.archive(str(b.get("id")))})
        except (KeyError, ValueError, TypeError) as e:
            return self.json({"error": str(e).strip('"')}, 400)
        return self.json({"error": "not found"}, 404)



def with_switches(doc: dict) -> dict:
    """The page's view of the owner's switches (state on the box), so it can follow a flip from the Tracker."""
    return doc | {"switches": {s["id"]: s["on"] for s in switches_doc()["switches"]}}


# ---- wizard.app-switches/1 ------------------------------------------------------------------------------------------
# Owner feature switches for the Tracker's Try it (wizard-os docs/APP_SWITCHES.md). Shared block: the same text ships in
# every Wizard app; `wam new` starts every app with it (wizard-os AGENTS.md: a new app repo ships it in its first PR). Every new feature ships behind a switch, off by
# default: append it to SWITCHES with the issue it delivers, e.g.
#   {'id': 'compact-header', 'name': 'Compact top bar', 'description': '...', 'default': False,
#    'issues': ['humanitylabs-org/<repo>#20']}
# and gate the feature on switch_on('compact-header'). State lives on the box (DATA_DIR/switches.json), so the app's
# page, the Tracker (through the App Manager) and the agent see one state. Each switch also lists `tried` (true once it
# was turned on, never reset) and `vote` ('up', 'down' or None) for the Try new features section (POST {id, vote}). GET/POST /api/switches, owner only, with
# X-Wizard-Switch: 1 and never a bearer or agent grant. An app with a platform owner-proof key (owner_proof in wizard.md,
# wizard-os spec/OWNER_PROOF.md) accepts only a valid signed proof: any process on the box can set the other headers.
# An app without one accepts the box's Tailscale Serve owner login, never a box-local host.
import hashlib as _sw_hashlib
import hmac as _sw_hmac
import json as _sw_json
import os as _sw_os
import re as _sw_re
import threading as _sw_threading
import time as _sw_time
from pathlib import Path as _SwPath
from urllib.parse import urlsplit as _sw_urlsplit

SWITCHES = [
    {'id': 'rating-intervals', 'name': 'When it comes back',
     'description': 'Each rating button shows how long until the card can come back (Anki-style); icons become a quiet colour ramp.',
     'default': False, 'issues': ['humanitylabs-org/mindfeed#10']},
    {'id': 'header-stop', 'name': 'Stop from the top',
     'description': 'In keep-going mode the Stop for now row goes: a back button at the top left ends the run and the rating buttons sit at the bottom.',
     'default': False, 'issues': ['humanitylabs-org/mindfeed#12']},
]
_SW_CONTRACT = 'wizard.app-switches/1'
_SW_ROUTE = _sw_re.compile(r'(?:/[a-z0-9][a-z0-9-]{0,62})?/api/switches/?')
_SW_LOCAL = {'localhost', '127.0.0.1', '::1', '[::1]', '0.0.0.0'}
_sw_lock = _sw_threading.Lock()
_sw_nonces = {}
_SW_PROOF = _sw_re.compile(r'(\d{1,12})\.([0-9a-f]{48})\.([0-9a-f]{64})')


def _sw_file():
    return _SwPath(_sw_os.environ.get('WIZARD_SWITCHES_DIR') or DATA) / 'switches.json'


def _sw_saved():
    try:
        saved = _sw_json.loads(_sw_file().read_text())
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def _sw_map(saved, key):
    m = saved.get(key)
    return m if isinstance(m, dict) else {}


def switches_doc():
    saved = _sw_saved()
    tried, votes = _sw_map(saved, '_tried'), _sw_map(saved, '_votes')

    def row(s):
        on = saved[s['id']] if isinstance(saved.get(s['id']), bool) else bool(s.get('default'))
        vote = votes.get(s['id'])
        return dict(s, on=on, tried=tried.get(s['id']) is True or (on and not s.get('default')),
                    vote=vote if vote in ('up', 'down') else None)
    return {'contract': _SW_CONTRACT, 'switches': [row(s) for s in SWITCHES]}


def switch_on(switch_id):
    return next((s['on'] for s in switches_doc()['switches'] if s['id'] == switch_id), False)


def _sw_set(switch_id, on=None, vote=False):
    """Save a flip (`on`) or a vote (`vote`: 'up', 'down' or None; False leaves it alone)."""
    with _sw_lock:
        ids = {s['id'] for s in SWITCHES}
        old = _sw_saved()
        saved = {k: v for k, v in old.items() if k in ids and isinstance(v, bool)}
        tried = {k: True for k, v in _sw_map(old, '_tried').items() if k in ids and v is True}
        votes = {k: v for k, v in _sw_map(old, '_votes').items() if k in ids and v in ('up', 'down')}
        if isinstance(on, bool):
            saved[switch_id] = on
            if on:
                tried[switch_id] = True
        if vote is None:
            votes.pop(switch_id, None)
        elif vote in ('up', 'down'):
            votes[switch_id] = vote
        if tried:
            saved['_tried'] = tried
        if votes:
            saved['_votes'] = votes
        f = _sw_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + '.tmp')
        tmp.write_text(_sw_json.dumps(saved))
        _sw_os.replace(tmp, f)
    return switches_doc()


def _sw_proof(h):
    """None when this app has no platform owner-proof key, else whether the request carries a valid, unused proof."""
    key_file = _sw_os.environ.get('WIZARD_OWNER_PROOF_KEY_FILE')
    if not key_file:
        return None
    try:
        with open(key_file, 'rb') as f:
            key = f.read(33)
    except OSError:
        return False                    # a key is named but unreadable: refuse, never fall back to headers
    app = _sw_os.environ.get('WIZARD_OWNER_PROOF_APP') or ''
    values = h.headers.get_all('X-Wizard-App-Owner-Proof') or []
    m = _SW_PROOF.fullmatch(values[0].strip()) if len(values) == 1 else None
    if len(key) != 32 or not app or not m or abs(_sw_time.time() - int(m.group(1))) > 30:
        return False
    msg = '\n'.join(('wizard-app-owner-v1', app, m.group(1), m.group(2), h.command, h.path)).encode()
    if not _sw_hmac.compare_digest(_sw_hmac.new(key, msg, _sw_hashlib.sha256).hexdigest(), m.group(3)):
        return False
    now = _sw_time.monotonic()
    with _sw_lock:
        for n in [n for n, until in _sw_nonces.items() if until < now]:
            del _sw_nonces[n]
        if m.group(2) in _sw_nonces:
            return False
        _sw_nonces[m.group(2)] = now + 60
    return True


def _sw_owner(h, write):
    hd = h.headers
    # A read from the app's own page (the shared Try new features section) may leave out X-Wizard-Switch: the browser's
    # Sec-Fetch-Site proves it is same-origin. Every write needs the header.
    page_read = not write and (hd.get('Sec-Fetch-Site') or '').lower() == 'same-origin'
    if hd.get('Authorization') or (hd.get('X-Wizard-Switch') != '1' and not page_read):
        return False
    proof = _sw_proof(h)
    if proof is not None:
        return proof
    if (hd.get('Sec-Fetch-Site') or 'same-origin').lower() not in ('same-origin', 'none'):
        return False
    host = (hd.get('Host') or '').strip().lower()
    name = host.split(']')[0] + ']' if host.startswith('[') else host.rsplit(':', 1)[0]
    if not name or name in _SW_LOCAL or '.' not in name:      # box-local and container hosts never prove the owner
        return False
    origin = hd.get('Origin')
    trusted = {o.strip() for o in (_sw_os.environ.get('WIZARD_TRUSTED_ORIGINS') or '').split(',') if o.strip()}
    if origin and _sw_urlsplit(origin).netloc.lower() != host and origin not in trusted:
        return False
    if write and not origin:
        return False
    logins = [x.strip() for x in (hd.get_all('Tailscale-User-Login') or [])]
    owners = {x.strip().lower() for x in (_sw_os.environ.get('WIZARD_OWNER_LOGINS') or '').split(',') if x.strip()}
    return len(logins) == 1 and '@' in logins[0] and (not owners or logins[0].lower() in owners)


def _sw_send(h, code, doc):
    body = _sw_json.dumps(doc).encode()
    h.send_response(code)
    h.send_header('Content-Type', 'application/json')
    h.send_header('Cache-Control', 'no-store')
    h.send_header('Content-Length', str(len(body)))
    h.end_headers()
    if h.command != 'HEAD':
        h.wfile.write(body)


def _sw_handle(h):
    """Serve /api/switches (or /<app>/api/switches) and return True; False for every other request."""
    if not _SW_ROUTE.fullmatch(_sw_urlsplit(h.path).path):
        return False
    if h.command in ('GET', 'HEAD'):
        if not _sw_owner(h, False):
            _sw_send(h, 403, {'error': "Only this Wizard's owner can see these switches.", 'code': 'owner_only'})
        else:
            _sw_send(h, 200, switches_doc())
        return True
    if not _sw_owner(h, True):
        _sw_send(h, 403, {'error': "Only this Wizard's owner can change these switches.", 'code': 'owner_only'})
        return True
    try:
        if (h.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
            raise ValueError
        size = int(h.headers.get('Content-Length') or '0')
        if size <= 0 or size > 4096:
            raise ValueError
        body = _sw_json.loads(h.rfile.read(size))
        if not isinstance(body, dict) or not isinstance(body.get('id'), str) or set(body) not in ({'id', 'on'}, {'id', 'vote'}) \
                or ('on' in body and not isinstance(body['on'], bool)) or ('vote' in body and body['vote'] not in ('up', 'down', None)):
            raise ValueError
    except (ValueError, TypeError):
        _sw_send(h, 400, {'error': 'Send JSON {"id": "...", "on": true|false} or {"id": "...", "vote": "up"|"down"|null}',
                          'code': 'invalid_input'})
        return True
    if body['id'] not in {s['id'] for s in SWITCHES}:
        _sw_send(h, 404, {'error': 'No such switch', 'code': 'unknown_switch'})
        return True
    try:
        _sw_send(h, 200, _sw_set(body['id'], on=body.get('on'), vote=body['vote'] if 'vote' in body else False))
    except OSError:
        _sw_send(h, 500, {'error': 'storage_failure'})
    return True


def wizard_switches_install(handler_cls):
    """Route the switch endpoint ahead of the app's own GET/HEAD/POST handlers."""
    for method in ('do_GET', 'do_HEAD', 'do_POST'):
        orig = getattr(handler_cls, method, None)
        if getattr(orig, '_wizard_switches', False):
            continue

        def wrapped(self, _orig=orig):
            if _sw_handle(self):
                return None
            if _orig is None:
                return self.send_error(501)
            return _orig(self)
        wrapped._wizard_switches = True
        setattr(handler_cls, method, wrapped)
    return handler_cls
# ---- end wizard.app-switches/1 ---------------------------------------------------------------------------------------


wizard_switches_install(H)


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    print(f"MindFeed on http://{HOST}:{PORT}{BASE}/ ({len(SOURCES)} sources)", flush=True)
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
