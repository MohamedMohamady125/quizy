# CLAUDE.md — Wa-Pa context for future sessions

Wa-Pa ("Quiz & Conquer") is a self-hosted Kahoot!-style trivia game that runs
on a **Raspberry Pi 3 Model B** on the local network. The authoritative specs
are `WAPA_BUILD_SPEC.md` (behaviour) and `Wa-Pa_Design_Reference.pdf` (appearance).
Read both before changing anything. Build one sprint phase at a time (§12) and
confirm the target phase with Mohamed before starting.

## 1. Hard constraints
- Runs on a **Pi 3 Model B**: 1.2 GHz quad A53, **1 GB RAM**, 2.4 GHz-only Wi-Fi.
  No heavy frameworks, no build step on the Pi, no Electron, no database server.
- **No internet at game time.** Zero CDN links. Every font, script, style and
  audio file is vendored into `static/`. System font stack only — no webfonts.
- **No accounts, no persistence of player data.** Game state lives in memory;
  nothing about a player is written to disk except the host-triggered CSV export,
  which is generated in memory and streamed.
- **WebSockets, not polling.** One persistent socket per client; no fetch loops.
- **Accessibility is a requirement** (§11): colour is never the only signal;
  everything is keyboard-operable; `prefers-reduced-motion` kills all animation.
- Target **30 concurrent players**. Keep broadcast payloads small.

## 2. Stack (this is the whole list — ask before adding anything)
- Backend: Python 3.11+, Flask, `flask-sock` (WebSockets), `qrcode[pil]`, and
  the standard library (`json`, `random`, `secrets`, `dataclasses`, `difflib`,
  `threading`, `time`).
- Frontend: plain HTML + CSS + vanilla ES modules. **No React/Vue/Tailwind/
  Bootstrap, no bundler, no TypeScript, no build step.** One stylesheet with the
  design tokens from spec §10. SVG generated in Python for avatars and QR codes.
- Dev/test: `pytest` for scoring/matching; `tools/fake_players.py` load test
  (stdlib-only WebSocket client — no extra dependency).
- **Forbidden without asking:** any npm package, any CSS framework, any database
  (SQLite included — the question bank is a JSON file), any Google Fonts link,
  any analytics.

## 3. Repo layout
```
wapa/            create_app(), config, routes, sockets, game (state machine),
                 models, scoring (pure, tested), matching (pure, tested),
                 avatars (procedural SVG), questions (load+validate),
                 wordlist, templates/, static/{css,js,audio}
data/            questions.json (the hard-coded bank)
tests/           test_scoring.py, test_matching.py
tools/           fake_players.py, deploy.sh
deploy/          wapa.service (systemd unit)
run.py           dev entrypoint: python run.py  ->  http://localhost:8080
```

## 13. Rules for the agent
- **Ask before adding a dependency.** §2 is the whole list.
- **Never add a CDN link.** If you catch yourself typing `https://cdn`, stop.
- **Server owns the clock.** Never trust a client timestamp; `response_ms` is
  stamped server-side in `game.py` on answer arrival.
- **Never store player data on disk.** The CSV export is in-memory and streamed.
- **Keep broadcasts small.** The lobby broadcast sends nickname + avatar_id, not
  the whole Player object with its answer history.
- **Write pure logic first and test it.** `scoring.py` and `matching.py` import
  and test with no Flask app running.
- **Match the figures** in the PDF. Gold timer ring with a numeric countdown,
  not a progress bar. The four answer identities (red triangle, blue diamond,
  amber circle, green square) are fixed and never reordered.
- **One commit per work package.** Message format: `WP-4: QR join flow`.
- **If something in the spec is wrong or impossible, say so and stop.** Do not
  invent a workaround and keep going.

## Current status
Phase A (WP-2/3/4) + Phase B (WP-5/6) are implemented: start screen, avatar
selector, QR + lobby join, and a full classic question round (timer, scoring,
reveal distribution, leaderboard, winners podium, CSV export). The other three
question types (True/False, Type Answer, Order It) are graded in `game.py` and
`scoring.py`/`matching.py` but only `classic` is wired into the player/host UI —
the Phase B round filters the bank to classic questions. Phase C lights up the
rest; audio (§15) is Phase D.
