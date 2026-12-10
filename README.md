# Quizy — Quiz & Conquer

Quizy is a self-hosted, Kahoot!-style classroom trivia game that runs entirely on a
Raspberry Pi 3 on the local network. Players join from any phone browser by scanning a
QR code — no app, no accounts, and **no internet at game time**. The Pi hosts the game,
owns the clock and the scoring, and drives the shared screen.

## Features

- **QR join** — players scan a code, pick a Lope avatar, choose a nickname and are in.
- **Live rounds** — timed questions with a gold countdown ring, instant scoring,
  answer-distribution reveal, leaderboard and a winners podium.
- **Up to 30 players** — one WebSocket per phone; payloads stay small so the Pi keeps up.
- **Admin console** — professor accounts with quiz editor, nickname blacklist,
  settings, and a one-time recovery code shown at account creation for password resets.
- **Import** — upload a Kahoot! spreadsheet (.xlsx, quiz template or post-game report)
  or a quiz CSV exported from Quizy or another game; one upload becomes a playable quiz.
- **Export** — download any quiz as CSV (re-importable anywhere), and export game
  results as CSV. Both are built in memory and streamed; nothing is written to disk.
- **Accessibility** — colour is never the only signal (the four answer identities are
  shape + colour), everything is keyboard-operable, and `prefers-reduced-motion`
  disables all animation.
- **Hardened blacklist** — look-alike digits and symbols are normalised (`sh1t`,
  `f u c k`) before the blocked-word check.

## Hardware

- Raspberry Pi 3 Model B (1 GB RAM) or better — or any machine with Python 3.11+.
- A screen or projector for the host display, and a 2.4 GHz Wi-Fi network the
  player phones can reach.

## Installation

Download the ZIP from GitHub (green **Code** button → *Download ZIP*) and unzip it.
Then follow the steps for your system — no commands needed on Mac or Windows.
Quizy sets itself up on the first run, starts, and opens in your browser.

### Mac

1. Open the unzipped `quizy-main` folder.
2. Double-click **Start Quizy.command**.
3. First time only: macOS may block it — right-click the file → *Open* → *Open*.

### Windows

**Easiest — no Python needed:**

1. Download **Quizy.exe** from the
   [Releases page](https://github.com/MohamedMohamady125/quizy/releases).
2. Double-click it. SmartScreen may warn once — click *More info* → *Run anyway*
   (the file is unsigned, not harmful).
3. If Windows Firewall asks, click **Allow** so phones on the Wi-Fi can join.

The game opens in your browser; your scores and quizzes are kept in a `data`
folder next to the exe. Alternatively, from the ZIP: install
[Python](https://www.python.org/downloads/) once (tick *"Add python.exe to
PATH"*) and double-click **Start Quizy.bat**.

### Raspberry Pi / Linux

```bash
sh start.sh
```

**The manual way:**

```bash
git clone https://github.com/MohamedMohamady125/quizy.git
cd quizy
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py
```

The server starts at `http://<pi-address>:8080`. Open it on the host screen, create a
room, and players join at `http://<pi-address>:8080/play` or by scanning the QR code
in the lobby.

## Hosting a game

1. Log in to the admin console at `/login` and build or import a quiz.
2. Open `/host`, pick the quiz and the questions, and create the room.
3. Players scan the QR code, pick avatars and lock in.
4. Press **Start Game** — the Pi runs the timer, scoring, reveals and the podium.
5. Export the results CSV from the final screen if you want a record.

## Import and export

- **Import:** Admin → *Kahoot! import* box → upload a `.xlsx` (Kahoot! template or
  post-game report; convert PDF reports to .xlsx first) or a quiz `.csv`.
- **Export:** open a quiz in the editor → **Export CSV**. The exported file re-imports
  into Quizy — or into any game that reads a question CSV.

## Tests

```bash
python3 -m pytest tests/ -q
```

Pure game logic (scoring, matching, import parsing) is tested without a running
server; `tools/fake_players.py` load-tests a full 30-player game over WebSockets.

## License

MIT — see [LICENSE](LICENSE).
