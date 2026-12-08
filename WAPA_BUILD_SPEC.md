# Wa-Pa — Build Specification for Claude Code

**Project:** Wa-Pa ("Quiz & Conquer") — a self-hosted Kahoot!-style trivia game that runs on a Raspberry Pi 3 Model B on the local network.
**Owner:** Mohamed Mohamady · Grand Canyon University · Course project "Kahoot! on a Pi"
**Companion file:** `Wa-Pa_Design_Reference.pdf` — every screen mockup, the wireframe map, the palette with measured contrast ratios, and the per-screen component specs. **Read it before writing any front-end code.** Figure numbers referenced below (Fig. 1–11) are in that PDF.

---

## 0. How to use this document

You are building this project from scratch. This file is the single source of truth for *what* to build. The PDF is the source of truth for *what it looks like*.

**Before you start:**

1. Read this file end to end.
2. Open `Wa-Pa_Design_Reference.pdf` and look at every figure.
3. Confirm the target phase with me (see §12 Sprint Phases). Do **not** build the whole game in one pass — build Phase A, let me demo it, then move on.
4. Create `CLAUDE.md` in the repo root containing §1 (Constraints), §2 (Stack), §3 (Repo layout) and §13 (Rules) so future sessions inherit the context.

**While you work:**

- Commit after every working slice, with a message that names the work-package ID (e.g. `WP-2: start screen served from Flask`).
- Never introduce a dependency that is not in §2 without asking.
- Every screen you build must be checked against its figure in the PDF before you call it done.

---

## 1. Hard constraints

These are not preferences. They come from the hardware and from the Sprint 1 documentation that has already been submitted.

| Constraint | Why | What it means for you |
|---|---|---|
| Runs on a **Raspberry Pi 3 Model B** — 1.2 GHz quad A53, **1 GB RAM**, 2.4 GHz-only Wi-Fi | It is the course hardware | No heavy frameworks, no build step on the Pi, no Electron, no database server |
| **No internet at game time** | The Pi may be on a closed network | Zero CDN links. Every font, script, style and audio file is served from the Pi. If you cannot inline it or vendor it into `static/`, do not use it |
| **No accounts, no persistence of player data** | Privacy — stated in the Sprint 1 report | Game state lives in memory. Nothing about a player is written to disk except the optional CSV export the host triggers |
| **WebSockets, not polling** | Documented decision (Sprint 1 Record 10) | One persistent socket per client. No `setInterval` fetch loops |
| **Accessibility is a requirement, not a nice-to-have** | Documented ADA/WCAG commitment | See §11. Colour is never the only signal; everything is keyboard-operable |
| **Target 30 concurrent players** | Classroom size | Broadcast payloads stay small; no per-tick full-state rebroadcast |

---

## 2. Stack

**Backend**

- Python 3.11+ (ships with Raspberry Pi OS Trixie)
- Flask — HTTP + templating
- `flask-sock` — WebSockets (simple, ASGI-free, works fine under gunicorn's `gevent`/`threading` worker on a Pi)
- `qrcode[pil]` — generate the join QR as an inline SVG/PNG
- Standard library only for everything else (`json`, `random`, `secrets`, `dataclasses`, `difflib`, `threading`, `time`)

**Frontend**

- Plain HTML + CSS + vanilla ES modules. **No React, no Vue, no build step, no bundler, no TypeScript.**
- One stylesheet (`static/css/wapa.css`) holding the design tokens from §10.
- SVG generated in Python for avatars and QR codes.

**Dev/test**

- `pytest` for the scoring and matching logic
- A `tools/fake_players.py` script that opens N WebSocket clients to load-test the Pi

**Forbidden without asking:** any npm package, any CSS framework (Tailwind/Bootstrap), any database (SQLite included — the question bank is a JSON file), any Google Fonts link, any analytics.

---

## 3. Repo layout

```
wapa/
├── CLAUDE.md                     # context for future Claude Code sessions
├── README.md
├── requirements.txt
├── run.py                        # dev entrypoint: python run.py
├── wapa/
│   ├── __init__.py               # create_app()
│   ├── config.py                 # PORT, HOST, TIMER defaults, MAX_PLAYERS
│   ├── routes.py                 # HTTP routes (§6)
│   ├── sockets.py                # WebSocket endpoint + event dispatch (§7)
│   ├── game.py                   # GameRoom state machine (§8)
│   ├── models.py                 # dataclasses (§4)
│   ├── scoring.py                # points calculation (§9) — pure functions, unit-tested
│   ├── matching.py               # type-answer fuzzy matching — pure functions, unit-tested
│   ├── avatars.py                # procedural SVG avatar generator (§14)
│   ├── questions.py              # load + validate the question bank
│   ├── templates/
│   │   ├── base.html
│   │   ├── start.html            # Fig. 2
│   │   ├── host_setup.html
│   │   ├── host_lobby.html       # Fig. 3
│   │   ├── host_question.html    # Figs. 5–8
│   │   ├── host_reveal.html
│   │   ├── host_leaderboard.html
│   │   ├── host_winners.html     # Fig. 11
│   │   ├── player_join.html
│   │   ├── player_avatar.html    # Fig. 4
│   │   └── player_game.html      # one template, four modes
│   └── static/
│       ├── css/wapa.css
│       ├── js/host.js
│       ├── js/player.js
│       ├── js/socket.js          # thin reconnecting-WebSocket wrapper
│       └── audio/                # 5 OGG files, see §15
├── data/
│   └── questions.json            # the question bank (§5)
├── tests/
│   ├── test_scoring.py
│   └── test_matching.py
├── tools/
│   ├── fake_players.py
│   └── deploy.sh                 # rsync to the Pi + restart the service
└── deploy/
    └── wapa.service              # systemd unit
```

---

## 4. Data model

Use `@dataclass`. Everything lives in memory inside a single `GameRoom` instance held by the app.

```python
@dataclass
class Player:
    sid: str                 # socket id, server-generated
    nickname: str            # <= 12 chars, filtered
    avatar_id: int           # 0..11, index into the generated set
    score: int = 0
    streak: int = 0
    answers: list[Answer] = field(default_factory=list)
    connected: bool = True

@dataclass
class Answer:
    question_index: int
    value: str | int | list[int]   # depends on question type
    response_ms: int
    correct: bool
    points: int

@dataclass
class Question:
    type: str                # "classic" | "truefalse" | "type" | "order"
    text: str
    timer: int               # seconds
    max_points: int
    options: list[str] | None        # classic: 4 strings; order: the CORRECT sequence
    correct_index: int | None        # classic
    correct_bool: bool | None        # truefalse
    accepted: list[str] | None       # type-answer
    media: str | None = None         # optional image filename in static/img/

@dataclass
class GameRoom:
    game_id: str             # 6 digits
    state: str               # see §8
    players: dict[str, Player]
    questions: list[Question]
    current_index: int = -1
    question_started_at: float | None = None
    host_sid: str | None = None
```

**Rules**

- `game_id` is generated with `secrets.randbelow(900000) + 100000` so it is always 6 digits and never reused inside one process run.
- `nickname` is normalised: strip, collapse whitespace, truncate to 12, reject if it matches the blocked-word list in `wapa/wordlist.py`, reject duplicates (append a digit instead of failing).
- Nothing in this model is pickled, logged, or written to disk.

---

## 5. Question bank format

`data/questions.json`. Ship a hard-coded bank of 12 questions covering all four types (this satisfies the "hard-coded question bank" work package). Validate on load and fail loudly with the offending index.

```json
{
  "title": "Sprint Demo Quiz",
  "questions": [
    {
      "type": "classic",
      "text": "Which single-board computer hosts the Wa-Pa server?",
      "timer": 20,
      "max_points": 1000,
      "options": ["Raspberry Pi 3 Model B", "Arduino Uno", "ESP32", "BeagleBone Black"],
      "correct_index": 0
    },
    {
      "type": "truefalse",
      "text": "The Raspberry Pi 3 Model B+ has a full gigabit Ethernet port.",
      "timer": 10,
      "max_points": 500,
      "correct_bool": false
    },
    {
      "type": "type",
      "text": "What command opens the Raspberry Pi configuration tool?",
      "timer": 20,
      "max_points": 1000,
      "accepted": ["sudo raspi-config", "raspi-config", "raspiconfig"]
    },
    {
      "type": "order",
      "text": "Put the headless Pi setup steps in the correct order.",
      "timer": 25,
      "max_points": 1200,
      "options": [
        "Flash Raspberry Pi OS with Imager",
        "Create the ssh file on /boot/firmware",
        "Boot the Pi and find its IP",
        "ssh mohamed@raspberrypi.local"
      ]
    }
  ]
}
```

For `order`, `options` is stored in the **correct** order; the server shuffles it per game before sending it to clients.

---

## 6. HTTP routes

| Method | Path | Returns |
|---|---|---|
| GET | `/` | Start screen (Fig. 2) |
| GET | `/host` | Host setup — pick question set, timer override, music on/off |
| GET | `/host/game` | Host display — lobby → question → reveal → leaderboard → winners, driven by socket state |
| GET | `/play` | Player join screen; accepts `?id=742913` to prefill the Game ID |
| GET | `/qr.svg` | Inline SVG QR for the current join URL — generated server-side, no external service |
| GET | `/avatar/<int:i>.svg` | One generated avatar, `Cache-Control: max-age=86400` |
| GET | `/api/results.csv` | CSV export of the finished game (host only) |
| GET | `/healthz` | `{"ok": true}` — used by the deploy script |

The join URL is built from the request host so it works by hostname *or* IP: `http://{request.host}/play?id={game_id}`. This matters — mDNS (`wapa.local`) does not resolve on every Android phone, so the QR must encode whatever address the host actually loaded the page on.

---

## 7. WebSocket protocol

One endpoint: `/ws`. First message from the client declares its role.

Every message is JSON `{"t": "<type>", ...}`. Keep payloads minimal — this runs over 2.4 GHz Wi-Fi shared by 30 phones.

**Client → server (player)**

| `t` | Payload | Notes |
|---|---|---|
| `join` | `game_id`, `nickname`, `avatar_id` | Server replies `joined` or `error` |
| `answer` | `value` | Server stamps the time; clients never send their own timestamp |
| `ping` | — | Keep-alive every 20 s |

**Client → server (host)**

| `t` | Payload |
|---|---|
| `host_hello` | `game_id` (or none, to create a room) |
| `start_game` | — |
| `next` | — (advance: question → reveal → leaderboard → next question) |
| `skip` | — (end the current question early) |
| `extend` | `seconds` (accessibility: add time to the running timer) |
| `end_game` | — |

**Server → client**

| `t` | Payload | Sent to |
|---|---|---|
| `joined` | `player` | the joining player |
| `lobby` | `players[]` (nickname + avatar_id only), `count` | everyone |
| `question` | `index`, `total`, `type`, `text`, `options`, `timer`, `max_points`, `server_now` | everyone |
| `locked` | `answered`, `total` | host only |
| `reveal` | `correct`, `distribution[]`, `your_points`, `your_correct` | everyone (per-player fields differ) |
| `leaderboard` | `top5[]`, `your_rank`, `your_score` | everyone |
| `winners` | `podium[3]`, `runners[2]`, `summary` | everyone |
| `error` | `code`, `message` | the offending client |

**Timing rule.** The server is the clock. On `question`, it records `question_started_at = time.monotonic()`. When an `answer` arrives it computes `response_ms` itself. Clients run a *display-only* countdown seeded from `server_now`. A client that answers after `timer` expires gets `points = 0` and `correct = false` regardless of the value.

**Reconnection.** `static/js/socket.js` reconnects with exponential backoff (250 ms → 4 s, jittered) and re-sends `join` with the same `sid` stored in `sessionStorage`. A reconnecting player keeps their score.

---

## 8. Game state machine

```
IDLE ──start_game──► LOBBY ──host start──► QUESTION ──┐
                                               │      │ timer expires
                                               │      │ or all answered
                                               │      │ or host skip
                                               ▼      ▼
                                            REVEAL ──next──► LEADERBOARD
                                                                  │
                                 ┌────────────────────────────────┤
                                 │ more questions                 │ last question
                                 ▼                                ▼
                              QUESTION                          WINNERS ──► IDLE
```

Implement as an explicit `state` string with a `transition(new_state)` method that validates the move and broadcasts. Illegal transitions raise and are logged — never silently ignored.

The question timer runs in a single background thread per room using `threading.Timer`. Cancel it on early completion. Do **not** spawn a thread per player.

---

## 9. Scoring — implement exactly

This is documented in the submitted Sprint 1 report. Do not "improve" it.

```
points = round( (1 - ((response_time / timer) / 2)) * max_points )
```

where `response_time` and `timer` are in seconds.

Rules, in order:

1. Wrong answer → `0` points. Always.
2. Correct answer with `response_time < 0.5 s` → full `max_points` (anti-lag rule; the Pi's Wi-Fi can cost a player their reaction time).
3. Otherwise apply the formula above. A correct answer at the very last second still earns **50 %** of `max_points` — the floor is deliberate and must not be removed.
4. `order` type only: partial credit. `300 × (correctly placed items) × speed_factor`, where `speed_factor = 1 - ((response_time / timer) / 2)`. Add a flat **200-point bonus** if all four are in the right place. Maximum 1400.

Per-type maxima: classic 1000 · truefalse 500 · type 1000 · order 1200 (+200 bonus).

**Unit tests are required** for: 0.4 s, 2 s, 4 s, 10 s, full-timer, over-timer, wrong answer, and the order-type partial-credit cases. Expected values for a 20 s / 1000-point question: 2 s → 950, 4 s → 900, 10 s → 750, 20 s → 500.

### Type-answer matching

`matching.py`:

```python
def normalise(s: str) -> str:        # lower, strip, collapse internal whitespace
def is_match(given: str, accepted: list[str], threshold: float = 0.85) -> bool
```

Use `difflib.SequenceMatcher(None, a, b).ratio() >= threshold` against each accepted answer. Exact match after normalising short-circuits to `True`. Threshold is 0.85 — documented in the Sprint 1 report.

---

## 10. Design tokens — copy verbatim into `wapa.css`

Every one of these contrast ratios was measured for the submitted accessibility section. **Do not change a hex value.**

```css
:root{
  --purple:#522398;   /* GCU brand anchor — 10.23:1 with white text */
  --ink:#160B26;      /* page background    — 18.92:1 with white text */
  --violet:#7A4FD4;   /* secondary surfaces */
  --mist:#F4F1FA;     /* light text on dark */
  --gold:#FFC24B;     /* accent, timer ring, focus — 11.78:1 on --ink */

  --red:#C22B3F;      /* answer tile 1 — triangle — 5.66:1 with white */
  --blue:#125CA6;     /* answer tile 2 — diamond  — 6.76:1 with white */
  --amber:#B05600;    /* answer tile 3 — circle   — 5.03:1 with white */
  --green:#0E7A4D;    /* answer tile 4 — square   — 5.37:1 with white */

  --radius:18px;
  --gap:16px;
}
```

**Typography:** system font stack only — `-apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`. No webfonts (no internet at game time, and a webfont on a Pi 3 is a wasted round trip).

**Type scale:** host question text 34 px / 800 · answer tile text 26 px / 700 · host title 30 px / 800 · player body 16–18 px · labels 12–13 px uppercase, 2.5 px letter-spacing.

**Spacing:** 8 px base unit. Host screens use a 44 px / 56 px outer padding. Player screens use 18 px side padding.

**The four answer identities are fixed and never re-ordered:**

| Slot | Colour | Shape | Position (host 2×2 grid) |
|---|---|---|---|
| 1 | `--red` | triangle | top-left |
| 2 | `--blue` | diamond | top-right |
| 3 | `--amber` | circle | bottom-left |
| 4 | `--green` | square | bottom-right |

True/False is its own mapping and also fixed: **True = `--green` + check glyph (left)**, **False = `--red` + cross glyph (right)**.

---

## 11. Accessibility requirements (all must ship)

1. **Redundant coding.** Every answer carries shape **+** colour **+** text. The player phone shows the same shape and colour as the host screen. (WCAG 1.4.1)
2. **Timer state is never colour-only.** The ring changes colour *and* a numeric countdown is always visible.
3. **Touch targets** ≥ 44 × 44 px on the player view.
4. **Keyboard operable end to end**, including the drag-to-rank question — which must also support *tap item, then tap slot*. Drag-and-drop is an enhancement, never the only route.
5. **Visible focus ring** everywhere: 3 px `--gold`, dashed on keyboard focus, solid on selection.
6. **`prefers-reduced-motion`** disables all animation, plus an in-app "reduce motion + sound" toggle that also kills the ticking audio layer.
7. **Host can extend any running timer** (the `extend` socket event). This is the accommodation that matters most.
8. **200 % browser zoom** must not break the player layout — use relative units.
9. Every `<img>`/inline SVG has a text alternative; decorative shapes get `aria-hidden="true"`.
10. Live regions: the player's "answer locked in" confirmation is an `aria-live="polite"` announcement.

---

## 12. Sprint phases — build in this order

Each phase ends with a demo. Do not start the next one until I say so.

### Phase A — Sprint 2 (WP-2, WP-3, WP-4)
**Goal:** a player can join a lobby on the Pi from their phone.

- `WP-2` Start screen with Wa-Pa branding and the three animations (Fig. 2).
- `WP-3` Avatar selector — 12 generated avatars + nickname (Fig. 4).
- `WP-4` Player connection — Game ID screen with six-digit code and QR, player join flow, live lobby chips (Fig. 3).
- Flask app, socket layer, `GameRoom` in `LOBBY` state, systemd service on the Pi.

**Acceptance:** two phones on the same Wi-Fi scan the QR, pick different avatars, and both appear in the host lobby with the count updating live. Server restart-safe. No console errors.

### Phase B — Sprint 3 (WP-5, WP-6)
**Goal:** a complete playable round with one question type.

- `WP-5` Admin/host connection + hard-coded question bank loaded from `data/questions.json`.
- Classic question type end to end (Fig. 5), timer, scoring, answer reveal with the distribution bar chart.
- `WP-6` Leaderboard between questions.

**Acceptance:** a 5-question classic round plays start to finish with 3+ players; scores match the §9 unit tests.

### Phase C — Sprint 4
- The other three question types: True/False (Fig. 6), Type Answer (Fig. 7), Order It (Fig. 8).
- Winners podium with top 3 + places 4–5 (Fig. 11) and CSV export.

### Phase D — Sprint 5
- Audio system (§15), all five cues.
- Reduce-motion/sound toggle, host timer extension, full keyboard pass.
- Load test with `tools/fake_players.py` at 30 clients; record CPU and memory on the Pi.

### Phase E — polish
- Host question-bank editor (build / edit / delete questions).
- Single-player practice mode.
- Reconnection hardening.

---

## 13. Rules for you, the agent

- **Ask before adding a dependency.** The list in §2 is the whole list.
- **Never add a CDN link.** If you catch yourself typing `https://cdn`, stop.
- **Server owns the clock.** Never trust a client timestamp.
- **Never store player data on disk.** The CSV export is generated in memory and streamed.
- **Keep broadcasts small.** The lobby broadcast sends nickname + avatar id, not the whole `Player` object with its answer history.
- **Write the pure logic first and test it.** `scoring.py` and `matching.py` should be importable and testable with no Flask app running.
- **Match the figures.** If the PDF shows a gold ring with a numeric countdown inside it, build that — not a progress bar.
- **One commit per work package.** Message format: `WP-4: QR join flow`.
- **If something in this spec is wrong or impossible, say so and stop.** Do not invent a workaround and keep going.

---

## 14. Avatar generator spec

`avatars.py` exposes `avatar_svg(i: int, size: int = 120) -> str`. Deterministic: the same `i` always gives the same avatar.

- 8 two-colour palettes: gold, teal, coral, sky, lime, violet, amber, ice. Each is `(light, dark, ink)`.
- Four layers, each selected by a different function of `i` so the 12 avatars look clearly distinct:
  - **Head shape** (`i % 4`): rounded rect · circle · pentagon · square
  - **Eyes** (`i // 2 % 4`): round pupils with highlight · rounded bars · arched lines · visor with two dots
  - **Headgear** (`i // 3 % 4`): antenna · cap brim · side ears · crown spikes
  - **Mouth** (`i // 5 % 3`): smile curve · rounded bar · open circle
- Background is a `linearGradient` from the palette's dark to ink, on a `rx=30` rounded square.
- Output is a complete standalone `<svg>` string with no external references.
- Serve at `/avatar/<i>.svg`; also inline directly into templates where a round trip would be wasteful (lobby chips, podium).

Twelve avatars (`i` = 0..11) are offered to players.

---

## 15. Audio

Five OGG files, mono, 96 kbps, in `static/audio/`. Total must stay under 3 MB.

| File | Cue | When | Length |
|---|---|---|---|
| `lobby.ogg` | Lobby Loop | Room creation → host presses Start | ~45 s, loops |
| `question.ogg` | Question Bed | Question display → timer expiry | matches timer; ducks 6 dB under the tick |
| `tick.ogg` | Last 5 Seconds | Final 5 s of every question | 5 s, tempo +15 % |
| `sting.ogg` | Answer Sting | On reveal | 0.8 s — major triad if correct, muted thud if not |
| `fanfare.ogg` | Podium Fanfare | Over the winners reveal | 12 s, plays once |

Sources are royalty-free: **Kevin MacLeod / Incompetech (CC BY 4.0)** and **Pixabay Music (Pixabay Content License)**. Attribution goes in the About screen and the README. Nothing streams from the internet.

Audio plays on the **host** device only by default (one speaker in the room). The player phone gets the answer sting only, and only if the player enables it — thirty phones playing the same bed is noise, not atmosphere.

---

## 16. Running and deploying

### Local development (MacBook)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py                 # http://localhost:8080
```

Test the player view by opening `http://<your-mac-lan-ip>:8080/play` on a phone on the same Wi-Fi.

### Deploy to the Pi

The Pi is reachable at `wapa.local` (or its IP) as user `mohamed`, with key-based SSH already configured.

`tools/deploy.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
HOST="${1:-mohamed@wapa.local}"
rsync -az --delete \
  --exclude '.venv' --exclude '__pycache__' --exclude '.git' \
  ./ "$HOST:/opt/wapa/"
ssh "$HOST" '/opt/wapa/venv/bin/pip install -q -r /opt/wapa/requirements.txt && sudo systemctl restart wapa'
sleep 2
curl -fsS "http://${HOST#*@}:8080/healthz" && echo "  ✓ wapa is up"
```

`deploy/wapa.service`:

```ini
[Unit]
Description=Wa-Pa trivia server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=mohamed
WorkingDirectory=/opt/wapa
ExecStart=/opt/wapa/venv/bin/python /opt/wapa/run.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
```

Install once:

```bash
sudo cp deploy/wapa.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now wapa
systemctl status wapa
```

**Known Pi gotchas** (already documented in Sprint 1 — handle them, do not rediscover them):

- The Pi 3 radio is **2.4 GHz only**. It will not join a 5 GHz-only SSID.
- `wapa.local` does not resolve on every Android phone. The QR must encode the address the host page was actually loaded from, not a hard-coded hostname.
- The boot partition is `/boot/firmware`, not `/boot`.
- Undervoltage warnings mean the power supply, not the code. 5 V 2.5 A minimum.

---

## 17. Definition of done (per phase)

A phase is done when **all** of these are true:

- [ ] Every screen matches its figure in `Wa-Pa_Design_Reference.pdf`
- [ ] `pytest` passes
- [ ] No console errors or 404s in the browser dev tools, on host and player views
- [ ] Works on a real phone over the Pi's Wi-Fi, not just on localhost
- [ ] Keyboard-only run-through of the new screens succeeds
- [ ] `prefers-reduced-motion: reduce` removes all animation
- [ ] The service survives `sudo systemctl restart wapa` and a Pi reboot
- [ ] README updated with anything a human needs to know to run it
- [ ] Committed with the WP-prefixed message

---

## 18. Screen-by-screen build notes

Full visual specs are in the PDF. These are the behaviours that are not visible in a static image.

**Start screen (Fig. 2)** — three animations: orbit ring 360°/18 s, logo scale 1→1.04 on a 3 s ease loop, four shapes drifting ±10 px on staggered 6–9 s loops. All CSS, all disabled under reduced motion. Three buttons: Host (gold, primary), Join (purple), How to Play (ghost).

**Game ID / lobby (Fig. 3)** — six digit cards flip in on room creation. QR is server-rendered SVG. Player chips slide in from the left with a soft chime as they join. Host cannot start with zero players.

**Avatar selector (Fig. 4)** — player phone shows one large avatar with prev/next and Shuffle, nickname field (12 chars, filtered, duplicates get a suffix), then "Lock it in". Selected state is a 4 px gold ring + 6 px glow.

**Classic (Fig. 5)** — host shows question + four tiles; player phone shows four shape/colour tiles with **no text**, so eyes stay on the host screen. Bottom bar shows `n of m locked in`.

**True/False (Fig. 6)** — two targets filling the lower two-thirds. Fixed colours and positions across every T/F question so it becomes muscle memory.

**Type Answer (Fig. 7)** — free text, 20 s timer, fuzzy match at 0.85. Field shakes 300 ms on a rejected answer. Accepted-answer list is hidden on the host screen until reveal.

**Order It (Fig. 8)** — drag handles plus tap-to-place fallback plus keyboard. Partial credit per §9. Dragged row lifts 6 px with a shadow; the drop slot pulses gold.

**Timer (Fig. 9)** — gold above 50 %, amber 50–25 %, red below 25 %, numeric countdown always visible. Lock-out and grey-out at zero.

**Audio (Fig. 10)** — cue sheet in §15. Global mute in the host header.

**Winners (Fig. 11)** — plinths rise 3rd → 2nd → 1st, 400 ms apart, confetti on first, fanfare underneath. Places 4–5 as rows below. Per-player: final points, accuracy %, fastest answer, longest streak. Tapping a row expands the per-question breakdown. CSV export button.

---

## 19. What I will need back from you

When a phase is done, give me:

1. A one-paragraph summary of what now works.
2. The commands to run it on the Pi.
3. **Screenshots** — host screen and player phone for every new screen. I need these for my sprint stand-up deck, so: full-window captures, no browser chrome if you can avoid it, and one shot showing two players connected at once.
4. Anything in this spec that turned out to be wrong.
