// Question editor: build / edit / delete / reorder questions in a saved quiz.
// Talks to the JSON API in admin_routes.py; every write carries the CSRF token.
const root = document.getElementById("editor-root");
let quiz = JSON.parse(root.dataset.quiz || "{}");
let CSRF = root.dataset.csrf || "";
const QUIZ_ID = quiz.id;

const listEl = document.getElementById("q-editor-list");
const formSlot = document.getElementById("q-form-slot");

const TYPES = [
  ["classic", "Classic (4 answers)"],
  ["truefalse", "True / False"],
  ["type", "Type answer"],
  ["order", "Order it"],
];
const TYPE_LABEL = Object.fromEntries(TYPES);

function rawFetch(method, url, body) {
  return fetch(url, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRF": CSRF },
    body: body ? JSON.stringify(body) : undefined,
  });
}

async function api(method, url, body) {
  let r = await rawFetch(method, url, body);
  // A 400/403 is usually a stale CSRF token (server restarted, or a re-login in
  // another tab). Refresh the token once and retry transparently.
  if (r.status === 400 || r.status === 403) {
    try {
      const t = await fetch("/admin/api/csrf", { headers: { "X-CSRF": CSRF } })
        .then((x) => (x.ok ? x.json() : null));
      if (t && t.csrf) { CSRF = t.csrf; r = await rawFetch(method, url, body); }
    } catch { /* fall through to the error below */ }
  }
  if (r.status === 401 || r.redirected) {
    throw new Error("Your login expired — reload the page and sign in again.");
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "Couldn’t save — reload the page and try again.");
  return data;
}

function reload() {
  return api("GET", `/admin/api/quiz/${QUIZ_ID}`).then((q) => { quiz = q; render(); });
}

// ---- answer summary for the card -----------------------------------------
function answerSummary(q) {
  if (q.type === "classic") return (q.options || [])[q.correct_index] ?? "";
  if (q.type === "truefalse") return q.correct_bool ? "True" : "False";
  if (q.type === "type") return (q.accepted || []).join(", ");
  if (q.type === "order") return (q.options || []).join("  →  ");
  return "";
}

// ---- render question list -------------------------------------------------
function render() {
  listEl.innerHTML = "";
  if (!quiz.questions || !quiz.questions.length) {
    listEl.innerHTML = '<p class="hint">No questions yet. Click “Add question”.</p>';
    return;
  }
  quiz.questions.forEach((q, idx) => {
    const card = document.createElement("div");
    card.className = "q-edit-card";
    card.innerHTML = `
      <div class="qe-main">
        <div class="qe-top">
          <span class="badge b-${q.type}">${TYPE_LABEL[q.type] || q.type}</span>
          <span class="q-meta">${q.timer}s · ${q.max_points} pts</span>
        </div>
        <div class="qe-text"></div>
        <div class="qe-ans"><span>Answer</span> <b></b></div>
      </div>
      <div class="qe-actions">
        <button class="pill sm" data-act="up" ${idx === 0 ? "disabled" : ""} aria-label="Move up">↑</button>
        <button class="pill sm" data-act="down" ${idx === quiz.questions.length - 1 ? "disabled" : ""} aria-label="Move down">↓</button>
        <button class="pill sm" data-act="edit">Edit</button>
        <button class="pill sm danger" data-act="del">Delete</button>
      </div>`;
    card.querySelector(".qe-text").textContent = `${idx + 1}. ${q.text}`;
    card.querySelector(".qe-ans b").textContent = answerSummary(q);
    card.querySelector('[data-act="edit"]').addEventListener("click", () => openForm(q));
    card.querySelector('[data-act="del"]').addEventListener("click", () => del(q));
    card.querySelector('[data-act="up"]').addEventListener("click", () => move(idx, -1));
    card.querySelector('[data-act="down"]').addEventListener("click", () => move(idx, 1));
    listEl.appendChild(card);
  });
}

function del(q) {
  if (!confirm("Delete this question?")) return;
  api("DELETE", `/admin/api/question/${q.id}`).then(reload).catch(alertErr);
}

function move(idx, dir) {
  const ids = quiz.questions.map((q) => q.id);
  const j = idx + dir;
  if (j < 0 || j >= ids.length) return;
  [ids[idx], ids[j]] = [ids[j], ids[idx]];
  api("POST", `/admin/api/quiz/${QUIZ_ID}/reorder`, { order: ids }).then(reload).catch(alertErr);
}

function alertErr(e) { alert(e.message || String(e)); }

// ---- add / edit form ------------------------------------------------------
function field(label, input) {
  const w = document.createElement("div");
  w.className = "qf-field";
  const l = document.createElement("label");
  l.className = "label";
  l.textContent = label;
  w.append(l, input);
  return w;
}

function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
  if (text != null) e.textContent = text;
  return e;
}

function openForm(existing) {
  formSlot.innerHTML = "";
  const editing = !!existing;
  const q = existing || { type: "classic", text: "", timer: 20, max_points: 1000,
    options: ["", "", "", ""], correct_index: 0, correct_bool: true, accepted: [""] };

  const form = document.createElement("form");
  form.className = "q-form";
  form.innerHTML = `<h3>${editing ? "Edit question" : "New question"}</h3>`;

  // type
  const typeSel = el("select", { class: "field" });
  TYPES.forEach(([v, lbl]) => {
    const o = el("option", { value: v }, lbl);
    if (v === q.type) o.selected = true;
    typeSel.appendChild(o);
  });
  form.appendChild(field("Type", typeSel));

  // text
  const textInput = el("textarea", { class: "field", rows: "2", maxlength: "240" });
  textInput.value = q.text || "";
  form.appendChild(field("Question text", textInput));

  // dynamic type-specific area
  const dyn = document.createElement("div");
  dyn.className = "qf-dyn";
  form.appendChild(dyn);

  // timer + points
  const timer = el("input", { class: "field", type: "number", min: "3", max: "120", value: q.timer || 20 });
  const points = el("input", { class: "field", type: "number", min: "50", max: "2000", step: "50", value: q.max_points || 1000 });
  const grid = document.createElement("div");
  grid.className = "qf-grid";
  grid.append(field("Timer (seconds)", timer), field("Points", points));
  form.appendChild(grid);

  const err = el("div", { class: "qf-err", role: "alert" });
  err.style.display = "none";
  form.appendChild(err);

  const actions = document.createElement("div");
  actions.className = "qf-actions";
  const save = el("button", { type: "submit", class: "btn btn-gold sm" }, editing ? "Save changes" : "Add question");
  const cancel = el("button", { type: "button", class: "btn btn-ghost sm" }, "Cancel");
  cancel.addEventListener("click", () => { formSlot.innerHTML = ""; });
  actions.append(save, cancel);
  form.appendChild(actions);

  // --- build type-specific fields ---
  function buildDyn(type) {
    dyn.innerHTML = "";
    if (type === "classic") {
      const opts = (q.type === "classic" && q.options) ? q.options : ["", "", "", ""];
      const ci = (q.type === "classic") ? (q.correct_index ?? 0) : 0;
      const wrap = document.createElement("div");
      wrap.className = "qf-options";
      const legend = el("div", { class: "label" }, "Answers (pick the correct one)");
      wrap.appendChild(legend);
      for (let i = 0; i < 4; i++) {
        const row = document.createElement("div");
        row.className = "qf-opt-row";
        const radio = el("input", { type: "radio", name: "correct", "aria-label": `Answer ${i + 1} is correct` });
        radio.value = i; if (i === ci) radio.checked = true;
        const inp = el("input", { class: "field qf-opt", placeholder: `Answer ${i + 1}`, maxlength: "120" });
        inp.value = opts[i] || "";
        row.append(radio, inp);
        wrap.appendChild(row);
      }
      dyn.appendChild(wrap);
    } else if (type === "truefalse") {
      const sel = el("select", { class: "field" });
      [["true", "True"], ["false", "False"]].forEach(([v, l]) => {
        const o = el("option", { value: v }, l);
        if ((q.type === "truefalse" && q.correct_bool === (v === "true"))) o.selected = true;
        sel.appendChild(o);
      });
      sel.dataset.role = "tf";
      dyn.appendChild(field("Correct answer", sel));
    } else if (type === "type") {
      const ta = el("textarea", { class: "field", rows: "3",
        placeholder: "One accepted answer per line (fuzzy-matched)" });
      ta.dataset.role = "accepted";
      ta.value = (q.type === "type" && q.accepted) ? q.accepted.join("\n") : "";
      dyn.appendChild(field("Accepted answers", ta));
    } else if (type === "order") {
      const ta = el("textarea", { class: "field", rows: "4",
        placeholder: "One step per line, in the CORRECT order" });
      ta.dataset.role = "order";
      ta.value = (q.type === "order" && q.options) ? q.options.join("\n") : "";
      dyn.appendChild(field("Steps in correct order", ta));
    }
  }
  buildDyn(typeSel.value);
  typeSel.addEventListener("change", () => buildDyn(typeSel.value));

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const type = typeSel.value;
    const payload = { type, text: textInput.value.trim(),
      timer: parseInt(timer.value, 10), max_points: parseInt(points.value, 10) };
    if (type === "classic") {
      payload.options = [...dyn.querySelectorAll(".qf-opt")].map((i) => i.value.trim());
      const checked = dyn.querySelector('input[name="correct"]:checked');
      payload.correct_index = checked ? parseInt(checked.value, 10) : 0;
    } else if (type === "truefalse") {
      payload.correct_bool = dyn.querySelector('[data-role="tf"]').value === "true";
    } else if (type === "type") {
      payload.accepted = dyn.querySelector('[data-role="accepted"]').value
        .split("\n").map((s) => s.trim()).filter(Boolean);
    } else if (type === "order") {
      payload.options = dyn.querySelector('[data-role="order"]').value
        .split("\n").map((s) => s.trim()).filter(Boolean);
    }
    const url = editing
      ? `/admin/api/question/${existing.id}`
      : `/admin/api/quiz/${QUIZ_ID}/question`;
    api("POST", url, payload).then(() => { formSlot.innerHTML = ""; return reload(); })
      .catch((e2) => { err.textContent = e2.message; err.style.display = "block"; });
  });

  formSlot.appendChild(form);
  form.scrollIntoView({ behavior: "smooth", block: "center" });
  textInput.focus();
}

document.getElementById("add-q").addEventListener("click", () => openForm(null));
render();
