// Host display controller (spec §6 /host/game). Socket-driven: one scene is
// visible at a time, chosen by the server's state messages.
import { connect } from "./socket.js";
import * as sfx from "./audio.js";

const $ = (id) => document.getElementById(id);
const SCENES = ["lobby", "question", "reveal", "leaderboard", "winners"];
const RING_C = 326.7; // 2 * pi * 52

// Fixed answer identities (spec §10). Index = tile slot, never reordered.
const SLOT = [
  { cls: "t1", clip: "polygon(50% 0,100% 100%,0 100%)", round: "0" },     // red triangle
  { cls: "t2", clip: "polygon(50% 0,100% 50%,50% 100%,0 50%)", round: "0" }, // blue diamond
  { cls: "t3", clip: "none", round: "50%" },                              // amber circle
  { cls: "t4", clip: "none", round: "6px" },                             // green square
];

function glyph(slot, size = 34) {
  const s = SLOT[slot];
  const d = document.createElement("span");
  d.className = "glyph";
  d.setAttribute("aria-hidden", "true");
  d.style.cssText = `width:${size}px;height:${size}px;background:#fff;` +
    `border-radius:${s.round};` + (s.clip !== "none" ? `clip-path:${s.clip};` : "");
  return d;
}

function showScene(name) {
  SCENES.forEach((s) => $("scene-" + s).classList.toggle("hidden", s !== name));
}

// ---- timer ----------------------------------------------------------------
let timerInt = null;
let lastWhole = -1;
function startTimer(totalSec) {
  stopTimer();
  lastWhole = -1;
  const start = performance.now();
  const arc = $("timer-arc");
  const num = $("timer-num");
  function tick() {
    const elapsed = (performance.now() - start) / 1000;
    const remain = Math.max(0, totalSec - elapsed);
    const frac = totalSec > 0 ? remain / totalSec : 0;
    arc.style.strokeDashoffset = (RING_C * (1 - frac)).toFixed(1);
    arc.style.stroke = frac > 0.5 ? "var(--gold)" : frac > 0.25 ? "#B05600" : "#C22B3F";
    const whole = Math.ceil(remain);
    if (whole !== lastWhole) {
      if (whole > 0 && whole <= 5) sfx.play(whole <= 3 ? "tick_urgent" : "tick");
      lastWhole = whole;
    }
    num.textContent = whole;
    if (remain <= 0) { stopTimer(); sfx.play("timeup"); }
  }
  tick();
  timerInt = setInterval(tick, 100);
}
function stopTimer() { if (timerInt) { clearInterval(timerInt); timerInt = null; } }

// ---- renderers ------------------------------------------------------------
function renderDigits(id) {
  const box = $("digits");
  box.innerHTML = "";
  [...id].forEach((ch) => {
    const d = document.createElement("div");
    d.className = "digit flip";
    d.textContent = ch;
    box.appendChild(d);
  });
}

function loadQR(id) {
  $("join-host").textContent = location.host;
  const enc = `${location.origin}/play?id=${id}`;
  $("qr-enc").textContent = enc;
  fetch(`/qr.svg?id=${id}`).then((r) => r.text()).then((svg) => { $("qr").innerHTML = svg; });
}

function renderChips(players) {
  const box = $("chips");
  box.innerHTML = "";
  players.forEach((p) => {
    const c = document.createElement("div");
    c.className = "chip slidein";
    c.innerHTML =
      `<img src="/avatar/${p.avatar_id}.svg" alt="" width="30" height="30">` +
      `<span></span>`;
    c.querySelector("span").textContent = p.nickname;
    box.appendChild(c);
  });
}

let totalQ = 0;
const TYPE_LABEL = {
  classic: "CLASSIC — tap a shape",
  truefalse: "TRUE / FALSE",
  type: "TYPE ANSWER — on your phone",
  order: "ORDER IT — sequence the steps",
};
function renderQuestion(m) {
  totalQ = m.total;
  $("q-counter").textContent =
    `Q ${m.index + 1}/${m.total} · ${TYPE_LABEL[m.type] || m.type.toUpperCase()}`;
  $("q-answered").textContent = "0 answered";
  $("q-text").textContent = m.text;
  $("q-points").textContent = m.max_points;
  const tiles = $("tiles");
  tiles.innerHTML = "";
  tiles.className = "tiles";

  if (m.type === "truefalse") {
    tiles.className = "tiles tf";
    [["True", "t-true"], ["False", "t-false"]].forEach(([label, cls]) => {
      const t = document.createElement("div");
      t.className = `tile ${cls}`;
      const s = document.createElement("span");
      s.textContent = label;
      t.appendChild(s);
      tiles.appendChild(t);
    });

  } else if (m.type === "type") {
    tiles.className = "tiles type-note";
    const note = document.createElement("div");
    note.className = "type-prompt";
    note.textContent = "Players type their answer on their phones.";
    tiles.appendChild(note);

  } else if (m.type === "order") {
    tiles.className = "tiles order-list";
    (m.options || []).forEach((opt, i) => {
      const row = document.createElement("div");
      row.className = "order-row";
      const badge = document.createElement("span");
      badge.className = "order-badge";
      badge.textContent = i + 1;
      const s = document.createElement("span");
      s.textContent = opt;
      row.append(badge, s);
      tiles.appendChild(row);
    });

  } else { // classic
    (m.options || []).forEach((opt, i) => {
      const t = document.createElement("div");
      t.className = `tile ${SLOT[i].cls}`;
      t.dataset.i = i;
      t.appendChild(glyph(i, 34));
      const label = document.createElement("span");
      label.textContent = opt;
      t.appendChild(label);
      tiles.appendChild(t);
    });
  }

  $("pbar").style.width = "0%";
  $("locked-count").textContent = "0 locked in";
  startTimer(m.timer);
}

function renderReveal(m) {
  stopTimer();
  $("reveal-correct").textContent = m.correct_text ?? "—";
  $("reveal-answered").textContent = `${m.answered}/${m.total} answered`;
  const dist = $("dist");
  dist.innerHTML = "";

  // True/False gets a two-bar distribution so its reveal matches classic.
  if (m.qtype === "truefalse") {
    if (!m.tf_distribution) { dist.className = "dist empty"; return; }
    dist.className = "dist tf-dist";
    const tf = m.tf_distribution;
    const tfmax = Math.max(1, ...tf);
    [["True", true, "var(--green)"], ["False", false, "var(--red)"]].forEach(([label, val, color], i) => {
      const col = document.createElement("div");
      col.className = "col";
      col.innerHTML =
        `<div class="tf-lab" style="color:${color}">${label}</div>` +
        `<div class="meter"><span style="width:${(100 * tf[i] / tfmax).toFixed(0)}%;background:${color}"></span></div>` +
        `<span class="n">${tf[i]}</span>`;
      if (m.correct_bool === val) col.querySelector(".meter").style.outline = "3px solid var(--gold)";
      dist.appendChild(col);
    });
    return;
  }

  if (m.qtype !== "classic") { dist.className = "dist empty"; return; }
  dist.className = "dist";
  const max = Math.max(1, ...m.distribution);
  m.distribution.forEach((n, i) => {
    const col = document.createElement("div");
    col.className = "col";
    col.innerHTML =
      `<div class="meter m${i + 1}"><span style="width:${(100 * n / max).toFixed(0)}%"></span></div>` +
      `<span class="n">${n}</span>`;
    col.prepend(glyph(i, 26));
    if (i === m.correct_index) col.querySelector(".meter").style.outline = "3px solid var(--gold)";
    dist.appendChild(col);
  });
}

function renderBoard(rows) {
  const box = $("board-rows");
  box.innerHTML = "";
  rows.forEach((p, i) => {
    const r = document.createElement("div");
    r.className = "row";
    r.innerHTML =
      `<span class="rk">${i + 1}</span>` +
      `<img src="/avatar/${p.avatar_id}.svg" alt="" width="40" height="40">` +
      `<span class="nm"></span><span class="sc">${p.score}</span>`;
    r.querySelector(".nm").textContent = p.nickname;
    box.appendChild(r);
  });
}

function renderWinners(m) {
  stopTimer();
  $("win-title").textContent = m.summary.title;
  $("win-sub").textContent = `${m.summary.questions} questions · ${m.summary.players} players`;
  const podium = $("podium");
  podium.innerHTML = "";
  const order = [1, 0, 2]; // 2nd, 1st, 3rd left-to-right
  order.forEach((rankIdx) => {
    const p = m.podium[rankIdx];
    if (!p) return;
    const el = document.createElement("div");
    el.className = `plinth p${rankIdx + 1} rise`;
    el.innerHTML =
      `<img src="/avatar/${p.avatar_id}.svg" alt="" width="72" height="72">` +
      `<div class="nm"></div><div class="sc">${p.score}</div>` +
      `<div class="block">${rankIdx + 1}</div>`;
    el.querySelector(".nm").textContent = p.nickname;
    podium.appendChild(el);
  });
  const runners = $("runners");
  runners.innerHTML = "";
  m.runners.forEach((p, i) => {
    const r = document.createElement("div");
    r.className = "row";
    r.innerHTML =
      `<span class="rk">${i + 4}</span>` +
      `<img src="/avatar/${p.avatar_id}.svg" alt="" width="40" height="40">` +
      `<span class="nm"></span><span class="sc">${p.score}</span>`;
    r.querySelector(".nm").textContent = p.nickname;
    runners.appendChild(r);
  });
}

// ---- wire up --------------------------------------------------------------
let api = null;
// Does the professor want the bed to keep playing at the leaderboard?
const musicAtBoard = sessionStorage.getItem("wapa_host_music_board") !== "0";

function onMessage(m) {
  switch (m.t) {
    case "host_ready":
      renderDigits(m.game_id);
      loadQR(m.game_id);
      showScene("lobby");
      sfx.startLoop();
      break;
    case "lobby":
      if (m.count > lastCount) sfx.play("join");
      lastCount = m.count;
      $("pcount").textContent = m.count;
      $("pword").textContent = m.count === 1 ? "player" : "players";
      renderChips(m.players);
      $("start-btn").disabled = m.count === 0;
      break;
    case "question":
      sfx.stopLoop();
      sfx.play("question");
      renderQuestion(m);
      showScene("question");
      break;
    case "extend":
      startTimer(m.timer - (m.started_at_offset || 0));
      break;
    case "locked":
      sfx.play("lock");
      $("q-answered").textContent = `${m.answered} answered`;
      $("locked-count").textContent = `${m.answered} of ${m.total} locked in`;
      $("pbar").style.width = (m.total ? 100 * m.answered / m.total : 0) + "%";
      break;
    case "reveal":
      sfx.play("reveal");
      renderReveal(m);
      showScene("reveal");
      break;
    case "leaderboard":
      sfx.play("board");
      renderBoard(m.top5);
      $("board-next").textContent = m.is_last ? "See winners →" : "Next question →";
      showScene("leaderboard");
      if (musicAtBoard) sfx.startLoop();   // music plays at the leaderboard too
      break;
    case "winners":
      sfx.stopLoop();
      sfx.play("podium");
      renderWinners(m);
      showScene("winners");
      break;
  }
}

// Forward the host's picked quiz + questions (stashed in sessionStorage by the
// setup screen) so the server builds the room from them (spec §6).
function hostHello(a) {
  const msg = { t: "host_hello" };
  try {
    const qs = JSON.parse(sessionStorage.getItem("wapa_host_qs") || "null");
    if (Array.isArray(qs) && qs.length) msg.questions = qs;
    const title = sessionStorage.getItem("wapa_host_title");
    if (title) msg.title = title;
    const quiz = sessionStorage.getItem("wapa_host_quiz");
    if (quiz) msg.quiz_id = parseInt(quiz, 10);
  } catch { /* no selection — server falls back to the default bank */ }
  a.send(msg);
}
let lastCount = 0;
sfx.init({ on: sessionStorage.getItem("wapa_host_music") !== "0" });
if (sessionStorage.getItem("wapa_host_reduce") === "1")
  document.body.classList.add("reduce-motion");

api = connect({
  onOpen: hostHello,
  onMessage,
});

$("start-btn").addEventListener("click", () => { sfx.play("start"); api.send({ t: "start_game" }); });
$("skip-btn").addEventListener("click", () => api.send({ t: "skip" }));
$("extend-btn").addEventListener("click", () => api.send({ t: "extend", seconds: 10 }));
$("reveal-next").addEventListener("click", () => api.send({ t: "next" }));
$("board-next").addEventListener("click", () => api.send({ t: "next" }));
