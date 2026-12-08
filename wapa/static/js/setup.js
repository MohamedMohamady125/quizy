// Host question-picker. Reads the bank injected by the server, lets the host
// choose which questions play (bank order, top to bottom), stashes the choice
// in sessionStorage and hands off to /host/game, where host.js forwards it on
// the socket's host_hello (spec §6/§7).
const root = document.getElementById("setup-root");
const BANK = JSON.parse(root.dataset.bank || "[]");
const QUIZ_ID = root.dataset.quiz || "";

const TYPE = {
  classic:   { label: "Classic",      cls: "b-classic" },
  truefalse: { label: "True / False", cls: "b-truefalse" },
  type:      { label: "Type answer",  cls: "b-type" },
  order:     { label: "Order it",     cls: "b-order" },
};

const $ = (id) => document.getElementById(id);
const list = $("q-list");
const selected = new Set(BANK.map((q) => q.i)); // default: a full quiz
let filter = "all";

function card(q) {
  const el = document.createElement("label");
  el.className = "q-pick";
  el.dataset.type = q.type;
  el.dataset.i = q.i;

  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = selected.has(q.i);
  cb.addEventListener("change", () => {
    cb.checked ? selected.add(q.i) : selected.delete(q.i);
    el.classList.toggle("on", cb.checked);
    refresh();
  });

  const body = document.createElement("div");
  body.className = "q-pick-body";

  const top = document.createElement("div");
  top.className = "q-pick-top";
  const badge = document.createElement("span");
  const t = TYPE[q.type] || { label: q.type, cls: "" };
  badge.className = "badge " + t.cls;
  badge.textContent = t.label;
  const meta = document.createElement("span");
  meta.className = "q-meta";
  meta.textContent = `${q.timer}s · ${q.points} pts`;
  top.append(badge, meta);

  const text = document.createElement("div");
  text.className = "q-pick-text";
  text.textContent = q.text;

  const ans = document.createElement("div");
  ans.className = "q-pick-ans";
  ans.innerHTML = "<span>Answer</span>";
  const av = document.createElement("b");
  av.textContent = q.answer;
  ans.appendChild(av);

  body.append(top, text, ans);
  el.append(cb, body);
  el.classList.toggle("on", cb.checked);
  return el;
}

function render() {
  list.innerHTML = "";
  BANK.filter((q) => filter === "all" || q.type === filter)
      .forEach((q) => list.appendChild(card(q)));
}

function refresh() {
  const picks = BANK.filter((q) => selected.has(q.i));
  const secs = picks.reduce((s, q) => s + q.timer, 0);
  $("sel-count").textContent = picks.length;
  $("sel-time").textContent = secs >= 60
    ? `${Math.floor(secs / 60)}m ${secs % 60}s` : `${secs}s`;
  $("create-room").disabled = picks.length === 0;
}

// ---- quiz picker: reload the page for the chosen saved quiz ----------------
const quizSel = $("quiz-select");
if (quizSel) {
  quizSel.addEventListener("change", () => {
    location.href = `/host?quiz=${encodeURIComponent(quizSel.value)}`;
  });
}

// ---- filters --------------------------------------------------------------
$("filters").addEventListener("click", (e) => {
  const b = e.target.closest(".fchip");
  if (!b) return;
  filter = b.dataset.type;
  [...$("filters").children].forEach((c) => c.classList.toggle("active", c === b));
  render();
});

$("select-all").addEventListener("click", () => {
  BANK.filter((q) => filter === "all" || q.type === filter)
      .forEach((q) => selected.add(q.i));
  render(); refresh();
});
$("clear-all").addEventListener("click", () => {
  selected.clear(); render(); refresh();
});

// ---- create ---------------------------------------------------------------
$("create-room").addEventListener("click", () => {
  const indices = BANK.filter((q) => selected.has(q.i)).map((q) => q.i);
  if (!indices.length) return;
  sessionStorage.setItem("wapa_host_qs", JSON.stringify(indices));
  sessionStorage.setItem("wapa_host_title", $("quiz-title").value.trim());
  sessionStorage.setItem("wapa_host_music", $("music").checked ? "1" : "0");
  sessionStorage.setItem("wapa_host_music_board", $("music-board").checked ? "1" : "0");
  sessionStorage.setItem("wapa_host_reduce", $("reduce").checked ? "1" : "0");
  if (QUIZ_ID) sessionStorage.setItem("wapa_host_quiz", QUIZ_ID);
  const track = $("music-track");
  if (track && track.value) {
    try { localStorage.setItem("wapa_music_track", track.value); } catch {}
  }
  location.href = "/host/game";
});

render();
refresh();
