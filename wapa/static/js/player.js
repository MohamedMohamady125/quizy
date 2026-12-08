// Player phone controller (spec §6 /play). Three stages — join, avatar, game —
// live in one page and are toggled client-side. Reconnection keeps the same sid
// in sessionStorage so a dropped phone keeps its score (spec §7).
import { connect } from "./socket.js";
import * as psfx from "./audio.js";

const $ = (id) => document.getElementById(id);
const AVATARS = 12;

// Fixed answer identities (spec §10).
const SLOT = [
  { cls: "p1", clip: "polygon(50% 0,100% 100%,0 100%)", round: "0" },
  { cls: "p2", clip: "polygon(50% 0,100% 50%,50% 100%,0 50%)", round: "0" },
  { cls: "p3", clip: "none", round: "50%" },
  { cls: "p4", clip: "none", round: "8px" },
];

function glyph(slot, size = 64) {
  const s = SLOT[slot];
  const d = document.createElement("span");
  d.className = "glyph";
  d.setAttribute("aria-hidden", "true");
  d.style.cssText = `width:${size}px;height:${size}px;background:#fff;` +
    `border-radius:${s.round};` + (s.clip !== "none" ? `clip-path:${s.clip};` : "");
  return d;
}

const root = $("player-root");
let api = null;
let gameId = root.dataset.prefill || "";
let avatarId = Math.floor(Math.random() * AVATARS);
let nickname = "";
let myLockTimer = null;

function showStage(name) {
  ["p-join", "p-avatar", "p-game"].forEach((s) =>
    $(s).classList.toggle("hidden", s !== name));
}

function setAvatar(targetId, i) {
  fetch(`/avatar/${i}.svg`).then((r) => r.text()).then((svg) => { $(targetId).innerHTML = svg; });
}

// ---- stage 1: game id -----------------------------------------------------
$("to-avatar").addEventListener("click", () => {
  const v = $("gid").value.replace(/\D/g, "").slice(0, 6);
  if (v.length !== 6) {
    $("join-err").textContent = "Enter the 6-digit Game ID.";
    $("gid").classList.add("shake");
    setTimeout(() => $("gid").classList.remove("shake"), 320);
    return;
  }
  gameId = v;
  setAvatar("avatar-big", avatarId);
  showStage("p-avatar");
});

// ---- stage 2: avatar + nickname ------------------------------------------
function moveAvatar(delta) {
  avatarId = (avatarId + delta + AVATARS) % AVATARS;
  setAvatar("avatar-big", avatarId);
}
$("av-prev").addEventListener("click", () => moveAvatar(-1));
$("av-next").addEventListener("click", () => moveAvatar(1));
$("av-shuffle").addEventListener("click", () => {
  let n;
  do { n = Math.floor(Math.random() * AVATARS); } while (n === avatarId);
  avatarId = n;
  setAvatar("avatar-big", avatarId);
});

$("lock-in").addEventListener("click", () => {
  nickname = $("nickname").value.trim();
  if (!nickname) {
    $("av-err").textContent = "Pick a nickname first.";
    return;
  }
  connectAndJoin(false);
});

// ---- socket ---------------------------------------------------------------
function connectAndJoin(resume) {
  if (api) {
    sendJoin(resume);
    return;
  }
  api = connect({
    onOpen: () => sendJoin(resume),
    onMessage,
    onClose: () => { $("p-status").textContent = "Reconnecting…"; },
  });
}

function sendJoin(resume) {
  const payload = { t: "join", game_id: gameId };
  const sid = sessionStorage.getItem("wapa_sid");
  if (resume && sid) payload.sid = sid;
  else { payload.nickname = nickname; payload.avatar_id = avatarId; }
  api.send(payload);
}

function lockInputs() {
  $("p-question").querySelectorAll("button,input").forEach((b) => (b.disabled = true));
}

function startLockoutTimer(sec) {
  clearTimeout(myLockTimer);
  myLockTimer = setTimeout(() => {
    lockInputs();
    $("p-status").textContent = "Time's up";
  }, sec * 1000);
}

// The server grades every answer; the phone only has to send the right shape of
// value per type: int (classic), bool (truefalse), string (type), or a list of
// original option indices in the player's order (order).
function submitAnswer(value) {
  lockInputs();
  api.send({ t: "answer", value });
  $("p-locked").classList.remove("hidden");
  $("p-status").textContent = "Locked in";
}

function shapeTile(i) {
  const b = document.createElement("button");
  b.className = `p-tile ${SLOT[i].cls}`;
  b.setAttribute("aria-label", `Answer ${i + 1}`);
  b.appendChild(glyph(i, 64));
  return b;
}

function renderAnswer(m) {
  $("p-qnum").textContent = `Question ${m.index + 1} of ${m.total}`;
  const hint = $("p-hint");
  const box = $("p-tiles");
  box.innerHTML = "";
  box.className = "p-tiles";

  if (m.type === "truefalse") {
    hint.textContent = "Is the statement true or false?";
    box.className = "p-tf";
    [["True", true, "tf-true"], ["False", false, "tf-false"]].forEach(([label, val, cls]) => {
      const b = document.createElement("button");
      b.className = `p-tile ${cls}`;
      b.textContent = label;
      b.addEventListener("click", () => { b.classList.add("chosen"); submitAnswer(val); });
      box.appendChild(b);
    });

  } else if (m.type === "type") {
    hint.textContent = "Type your answer, then submit.";
    box.className = "p-answer";
    const inp = document.createElement("input");
    inp.className = "field";
    inp.setAttribute("aria-label", "Your answer");
    inp.placeholder = "Your answer";
    const btn = document.createElement("button");
    btn.className = "btn btn-gold";
    btn.style.width = "100%";
    btn.textContent = "Submit";
    const go = () => { const v = inp.value.trim(); if (v) submitAnswer(v); };
    btn.addEventListener("click", go);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    box.append(inp, btn);
    setTimeout(() => inp.focus(), 60);

  } else if (m.type === "order") {
    hint.textContent = "Tap the steps in the correct order.";
    box.className = "p-order";
    const opts = m.options || [];
    const map = m.order_map || opts.map((_, i) => i);
    const chosen = [];
    const btns = [];
    const submit = document.createElement("button");
    submit.className = "btn btn-gold";
    submit.style.width = "100%";
    submit.textContent = "Submit order";
    submit.disabled = true;
    function renumber() {
      btns.forEach((b, p) => {
        const at = chosen.indexOf(p);
        b.querySelector(".ord-badge").textContent = at >= 0 ? at + 1 : "";
        b.classList.toggle("picked", at >= 0);
      });
      submit.disabled = chosen.length !== opts.length;
    }
    opts.forEach((text, p) => {
      const b = document.createElement("button");
      b.className = "ord-item";
      const badge = document.createElement("span");
      badge.className = "ord-badge";
      const s = document.createElement("span");
      s.className = "ord-text";
      s.textContent = text;
      b.append(badge, s);
      b.addEventListener("click", () => {
        const at = chosen.indexOf(p);
        if (at >= 0) chosen.splice(at, 1); else chosen.push(p);
        renumber();
      });
      btns.push(b);
      box.appendChild(b);
    });
    submit.addEventListener("click", () => {
      if (chosen.length === opts.length) submitAnswer(chosen.map((p) => map[p]));
    });
    box.appendChild(submit);

  } else { // classic
    hint.textContent = "Tap the shape that matches your answer on the host screen.";
    (m.options || [0, 1, 2, 3]).forEach((_, i) => {
      const b = shapeTile(i);
      b.addEventListener("click", () => { b.classList.add("chosen"); submitAnswer(i); });
      box.appendChild(b);
    });
  }
}

function show(ids) {
  ["p-wait", "p-question", "p-locked", "p-result", "p-board", "p-final"]
    .forEach((id) => $(id).classList.toggle("hidden", !ids.includes(id)));
}

psfx.init({ on: sessionStorage.getItem("quizy_p_sound") === "1" });

export function togglePlayerSound() {
  const on = sessionStorage.getItem("quizy_p_sound") !== "1";
  sessionStorage.setItem("quizy_p_sound", on ? "1" : "0");
  psfx.setEnabled(on);
  return on;
}

(function wireSound() {
  const b = document.getElementById("p-sound");
  if (!b) return;
  const paint = (on) => {
    b.textContent = on ? "Sound on" : "Sound off";
    b.setAttribute("aria-pressed", on ? "true" : "false");
  };
  paint(sessionStorage.getItem("quizy_p_sound") === "1");
  b.addEventListener("click", () => paint(togglePlayerSound()));
})();

function onMessage(m) {
  switch (m.t) {
    case "joined":
      sessionStorage.setItem("wapa_sid", m.sid);
      sessionStorage.setItem("wapa_gid", gameId);
      sessionStorage.setItem("wapa_name", nickname || (m.player && m.player.nickname) || "");
      sessionStorage.setItem("wapa_av", m.player ? m.player.avatar_id : avatarId);
      showStage("p-game");
      $("p-status").textContent = "You're in";
      $("p-myname").textContent = m.player ? m.player.nickname : nickname;
      setAvatar("p-myavatar", m.player ? m.player.avatar_id : avatarId);
      if (m.state === "QUESTION") $("p-status").textContent = "Question in progress";
      else show(["p-wait"]);
      break;
    case "error":
      if (!$("p-join").classList.contains("hidden")) $("join-err").textContent = m.message;
      else if (!$("p-avatar").classList.contains("hidden")) $("av-err").textContent = m.message;
      else $("p-status").textContent = m.message;
      break;
    case "question":
      $("p-status").textContent = "Your turn";
      renderAnswer(m);
      show(["p-question"]);
      startLockoutTimer(m.timer);
      break;
    case "reveal": {
      clearTimeout(myLockTimer);
      psfx.play(m.your_correct ? "correct" : "wrong");
      const r = $("p-result");
      r.className = "result " + (m.your_correct ? "good" : "bad");
      r.innerHTML =
        `<div class="big">${m.your_correct ? "Correct!" : "Missed"}</div>` +
        `<div class="lbl">+${m.your_points} points</div>` +
        `<div class="lbl" style="margin-top:8px;">Score: ${m.your_score}</div>`;
      $("p-status").textContent = m.your_correct ? "Nice!" : "Next time";
      show(["p-result"]);
      break;
    }
    case "leaderboard":
      $("p-rank").textContent = "#" + m.your_rank;
      $("p-score").textContent = m.your_score;
      $("p-status").textContent = "Leaderboard";
      show(["p-board"]);
      break;
    case "winners": {
      const me = sessionStorage.getItem("wapa_name");
      const all = [...m.podium, ...m.runners];
      const idx = all.findIndex((p) => p.nickname === me);
      const place = idx >= 0 ? idx + 1 : null;
      $("p-place").textContent = place ? `You finished #${place}` : "Game over";
      const stats = idx >= 0 ? all[idx] : null;
      $("p-stats").innerHTML = stats
        ? `<div class="big">${stats.score}</div><div class="lbl">points</div>` +
          `<div class="lbl" style="margin-top:8px;">${stats.accuracy}% accuracy · ` +
          `longest streak ${stats.longest_streak}</div>`
        : "";
      $("p-status").textContent = "Final";
      show(["p-final"]);
      break;
    }
    case "ended":
      sessionStorage.clear();
      $("p-status").textContent = "The host ended the game";
      show(["p-wait"]);
      $("p-wait").innerHTML = "<h1>Thanks for playing!</h1>";
      break;
  }
}

// ---- resume on reload -----------------------------------------------------
(function init() {
  const sid = sessionStorage.getItem("wapa_sid");
  const gid = sessionStorage.getItem("wapa_gid");
  if (sid && gid) {
    gameId = gid;
    nickname = sessionStorage.getItem("wapa_name") || "";
    avatarId = parseInt(sessionStorage.getItem("wapa_av") || "0", 10);
    showStage("p-game");
    show(["p-wait"]);
    $("p-status").textContent = "Reconnecting…";
    connectAndJoin(true);
  } else {
    showStage("p-join");
    if (gameId) $("gid").value = gameId;
  }
})();
