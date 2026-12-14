# MindFeed (Wizard app)

A few ideas that resonated, every day. Do at least three cards; keep going if you like. Each card gets one of four ratings, and the ratings steer what comes back:

| Rating | Effect |
|---|---|
| On point | back in ~4 days; that domain shows up more |
| Resonant | back in ~12 days |
| Not so much | back in ~45 days; that domain shows up less |
| Not for me | retired |

No memorisation, no Anki grind. The feed rotates across sources and domains so a day never becomes one thinker.

## Morning flow

Rating any of the first three cards advances directly to the next. After the third,
there is one checkpoint. **Keep going** opens the fourth card and then advances
card-to-card until you choose **Stop for now**, use Back, or exhaust eligible cards.
All four existing ratings advance; this version has no separate Skip action.
Re-rating a recap card returns to the recap without extending the feed.

The continuation/stop choice survives reload in the same browser tab for that feed
day (sessionStorage). Existing queued cards still resume. A new feed day resets the
choice and gets the initial three-card checkpoint. No rating/scheduling API changed.

Regression: `node --test tests/morning-keep-going-uninterrupted.test.cjs`.
Browser acceptance: `QA_PLAYWRIGHT=<module> QA_SHELL_ROOT=<shell export> node tests/morning-keep-going.browser.cjs`.

Reuse:
- Skin: REUSE shared `WizardApp` Appearance transport and existing `--wz-*` roles.
- Back: EXTEND the app's existing `WizardApp.back.register` callback with optional-run Stop.
- Progression: EXTEND existing app-local `current`/rating/`api/more` state; no new platform capability.

## Run

```
APP_PORT=9447 APP_BASE_PATH=/mindfeed MINDFEED_DATA=./data python3 app/server.py
```

Stdlib only (Python 3.10+). Colours follow Wizard Appearance v1 (`--wz-*` tokens) with a dark standalone fallback.

## Sources (`MINDFEED_SOURCES`, JSON list)

- `{"type":"wisdom","url":"http://127.0.0.1:9230/","view":"/wisdom/"}`: highlights from a Wisdom app.
- `{"type":"folder","path":"/path/to/cards","label":"Philosopher","prefix":"p"}`: a folder of Markdown card files. An agent with file access adds a card by writing one file:

```
---
title: Emptiness wrongly grasped
attribution: Nāgārjuna · MMK 24.11
domain: Buddhism / Madhyamaka
kind: quote
---
Emptiness wrongly grasped is like a snake wrongly held.
```

- Cards stored in MindFeed itself (added through the API below).

## API (under the base path)

- `GET api/today` · today's cards, progress, pool counts, `gaps` (days before a card rated 1-4 can come back; `null` = never) and `switches`
- `GET api/status` · `{day, rated, goal, done, switches}` (used by Morning to tick its step)
- `GET api/days` · days with the goal met
- `GET api/cards` · the whole library
- `POST api/rate {id, r}` · r = 1..4
- `POST api/more` · one more card today
- `POST api/cards {text, title?, attribution?, domain?, kind?: idea|quote, note?, added_by?, id?}` · add or update a card (same `id` updates)
- `POST api/cards/archive {id}`
- `GET api/saved-text` · `{schema: "wizard.saved-text/1", name}`: MindFeed takes words saved from Wizard's text selection menu (wizard-ux#2186)
- `GET/POST api/switches` · owner feature switches (`wizard.app-switches/1`, off by default): `rating-intervals` (mindfeed#10) shows on each rating button when the card comes back, icons replaced by a colour ramp; `header-stop` (mindfeed#12) ends a keep-going run from a top-left back button instead of the Stop for now row, so the rating buttons sit at the bottom
- `POST api/saved-text {text, source: {url?, title?, agent?}}` · the exact words become a quote card by that agent, its attribution linking back to the chat. Needs the box Origin and `X-Wizard-Save: 1`. Test: `python3 -m unittest tests/test_saved_text.py`

Browser POSTs must be same-origin or listed in `MINDFEED_ORIGINS`; local callers without an Origin header (agents, scripts) are allowed. Put the app behind your private gateway.

The day boundary follows Wizard's `settings.json` clock (`timezone`, `day_starts_at`), else `MINDFEED_TZ` at 06:00.

The original Anki-style MindFeed is kept for reference in `scripts/server.py` and `assets/`.
