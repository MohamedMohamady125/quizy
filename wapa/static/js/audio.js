// Wa-Pa audio. One-shot cues + a loopable music bed.
//
// Two rules from the spec still hold:
//   1. Browsers block audio before a user gesture; init() retries on the first
//      interaction, and the kiosk launcher passes --autoplay-policy=...
//   2. The host is one speaker; player phones stay quiet by default.
//
// New in this build: the music bed is selectable (setTrack) and its volume is
// adjustable (setMasterVolume), both driven by the accessibility/sound panel
// (settings.js) and the professor's saved defaults. The bed also plays at the
// leaderboard, not just the lobby, when enabled.

const BASE = "/static/audio/";

// cue -> [file, volume, how many can overlap]
const CUES = {
  join:        ["join.mp3",        0.55, 3],
  start:       ["start.mp3",       0.70, 1],
  question:    ["question.mp3",    0.75, 1],
  tick:        ["tick.mp3",        0.35, 2],
  tick_urgent: ["tick_urgent.mp3", 0.50, 2],
  lock:        ["lock.mp3",        0.30, 4],
  timeup:      ["timeup.mp3",      0.70, 1],
  reveal:      ["reveal.mp3",      0.60, 1],
  correct:     ["correct.mp3",     0.70, 1],
  wrong:       ["wrong.mp3",       0.60, 1],
  board:       ["board.mp3",       0.60, 1],
  podium:      ["podium.mp3",      0.85, 1],
};

const pools = {};
let loop = null;
let armed = false;
let enabled = true;
let loopWanted = false;
let musicVol = 0.32;                 // 0..1 — the music bed volume (slider-driven)
let trackUrl = BASE + "lobby.mp3";   // current bed source

function build() {
  for (const [name, [file, vol, n]] of Object.entries(CUES)) {
    pools[name] = { i: 0, vol, els: [] };
    for (let k = 0; k < n; k++) {
      const a = new Audio(BASE + file);
      a.preload = "auto";
      a.volume = vol;
      pools[name].els.push(a);
    }
  }
  loop = new Audio(trackUrl);
  loop.loop = true;
  loop.preload = "auto";
  loop.volume = 0.0; // faded up by startLoop
}

export function init({ on = true } = {}) {
  if (!loop) build();
  enabled = on;
  const unlock = () => {
    armed = true;
    if (loopWanted) startLoop();
    window.removeEventListener("pointerdown", unlock);
    window.removeEventListener("keydown", unlock);
  };
  window.addEventListener("pointerdown", unlock, { once: true });
  window.addEventListener("keydown", unlock, { once: true });
  const probe = loop.play();
  if (probe && probe.then) {
    probe.then(() => { loop.pause(); loop.currentTime = 0; armed = true; })
         .catch(() => { /* wait for the gesture */ });
  }
  // Let the accessibility/sound panel drive volume, mute and track. The panel
  // may not have booted yet, so also expose the engine globally for it to pick
  // up when it does (settings.js checks window.wapaAudio on boot).
  try { window.wapaAudio = api; } catch {}
  if (window.wapaSettings && window.wapaSettings.registerAudio) {
    window.wapaSettings.registerAudio(api);
  }
}

export function setEnabled(on) {
  enabled = on;
  if (!on) stopLoop();
  else if (loopWanted) startLoop();
}

export function isEnabled() { return enabled; }

/** Music bed volume, 0..1 (from the volume slider / saved default). */
export function setMasterVolume(v) {
  musicVol = Math.max(0, Math.min(1, v));
  if (loop && loopWanted && enabled) fadeTo(musicVol, 150);
}

/** Swap the music bed to another track (id or URL). Keeps it playing if on. */
export function setTrack(idOrUrl) {
  if (!idOrUrl) return;
  const url = idOrUrl.startsWith("/") || idOrUrl.startsWith("http")
    ? idOrUrl : `${BASE}music/${idOrUrl}.mp3`;
  if (url === trackUrl) return;
  trackUrl = url;
  if (!loop) return;
  const wasPlaying = loopWanted && enabled;
  try { loop.pause(); } catch {}
  loop.src = trackUrl;
  loop.currentTime = 0;
  if (wasPlaying) startLoop();
}

export function play(name) {
  if (!enabled || !pools[name]) return;
  const p = pools[name];
  const el = p.els[p.i];
  p.i = (p.i + 1) % p.els.length;
  try {
    el.currentTime = 0;
    const r = el.play();
    if (r && r.catch) r.catch(() => {});
  } catch { /* a cue failing must never break the game */ }
}

export function startLoop() {
  loopWanted = true;
  if (!enabled || !loop) return;
  const r = loop.play();
  if (r && r.catch) r.catch(() => {});
  fadeTo(musicVol, 900);
}

export function stopLoop() {
  loopWanted = false;
  if (!loop) return;
  fadeTo(0, 500, () => { try { loop.pause(); loop.currentTime = 0; } catch {} });
}

export function duck(level = 0.10, ms = 250) {
  if (loopWanted && enabled) fadeTo(Math.min(level, musicVol), ms);
}
export function unduck(ms = 600) {
  if (loopWanted && enabled) fadeTo(musicVol, ms);
}

let fadeTimer = null;
function fadeTo(target, ms, done) {
  if (!loop) return;
  clearInterval(fadeTimer);
  const from = loop.volume;
  const steps = Math.max(1, Math.round(ms / 40));
  let k = 0;
  fadeTimer = setInterval(() => {
    k += 1;
    loop.volume = Math.max(0, Math.min(1, from + (target - from) * (k / steps)));
    if (k >= steps) { clearInterval(fadeTimer); if (done) done(); }
  }, 40);
}

// Object form so settings.js can hold a reference and drive the engine.
export const api = {
  init, play, startLoop, stopLoop, duck, unduck,
  setEnabled, isEnabled, setMasterVolume, setTrack,
};
