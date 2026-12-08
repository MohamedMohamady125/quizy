// Global accessibility + sound panel (spec §11 ADA requirements).
//
// One floating "Accessibility & sound" control that appears on every screen.
// It adjusts colour/contrast, text size, motion and sound, persists each choice
// in localStorage (per device), and applies them live. Host defaults set by the
// professor in /admin/settings are used as the starting point until a viewer
// overrides them here.
//
// Audio pages register their audio engine via window.wapaSettings.registerAudio(api);
// the panel then drives volume / mute / track selection through it.

const LS = {
  contrast: "wapa_contrast",
  font: "wapa_font",
  reduce: "wapa_reduce",
  sound: "wapa_sound",
  vol: "wapa_music_vol",
  track: "wapa_music_track",
};

const state = {
  contrast: "default",       // default | high | max
  font: "m",                 // s? no — m | l | xl
  reduce: false,
  sound: true,
  vol: 32,                   // 0..100 music volume
  track: "lobby",
};

let audio = null;            // registered audio engine (host / player pages)
let hostDefaults = null;

function lsGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch {} }

function loadState() {
  const c = lsGet(LS.contrast); if (c) state.contrast = c;
  const f = lsGet(LS.font); if (f) state.font = f;
  const r = lsGet(LS.reduce); if (r != null) state.reduce = r === "1";
  const s = lsGet(LS.sound); if (s != null) state.sound = s === "1";
  const v = lsGet(LS.vol); if (v != null) state.vol = clampVol(+v);
  const t = lsGet(LS.track); if (t) state.track = t;
}

function clampVol(n) { return Math.max(0, Math.min(100, Math.round(n || 0))); }

// ---- apply ---------------------------------------------------------------
function applyDisplay() {
  const el = document.documentElement;
  el.dataset.contrast = state.contrast;
  el.dataset.font = state.font;
  if (state.reduce) el.dataset.reduce = "1"; else delete el.dataset.reduce;
  document.body.classList.toggle("reduce-motion", state.reduce);
}

function applyAudio() {
  if (!audio) return;
  try {
    if (audio.setEnabled) audio.setEnabled(state.sound);
    if (audio.setMasterVolume) audio.setMasterVolume(state.vol / 100);
    if (audio.setTrack && state.track) audio.setTrack(state.track);
  } catch {}
}

// ---- public API ----------------------------------------------------------
window.wapaSettings = {
  get: () => ({ ...state }),
  registerAudio(api) { audio = api; applyAudio(); },
  musicEnabled: () => state.sound,
  musicVolume: () => state.vol / 100,
  musicTrack: () => state.track,
  setSound(on) {
    state.sound = !!on;
    lsSet(LS.sound, state.sound ? "1" : "0");
    applyAudio();
    if (soundCb) soundCb.checked = state.sound;
    if (volRow) volRow.style.opacity = state.sound ? "1" : ".45";
    return state.sound;
  },
};

// ---- panel UI ------------------------------------------------------------
function h(tag, attrs = {}, kids = []) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("aria") || k === "role" || k === "type" || k === "for" ||
             k === "id" || k === "min" || k === "max" || k === "step" || k === "value")
      e.setAttribute(k, v);
    else e[k] = v;
  }
  (Array.isArray(kids) ? kids : [kids]).forEach((k) =>
    e.appendChild(typeof k === "string" ? document.createTextNode(k) : k));
  return e;
}

function segmented(label, options, current, onPick) {
  const group = h("div", { class: "aset-seg", role: "group", "aria-label": label });
  options.forEach(([val, text]) => {
    const b = h("button", { type: "button", class: "aset-opt" + (val === current() ? " on" : "") }, text);
    b.addEventListener("click", () => {
      onPick(val);
      [...group.children].forEach((c) => c.classList.remove("on"));
      b.classList.add("on");
    });
    group.appendChild(b);
  });
  return group;
}

let trackSelect = null;
let soundCb = null;
let volRow = null;

function buildPanel() {
  const btn = h("button", {
    class: "aset-fab", type: "button", id: "aset-fab",
    "aria-label": "Accessibility and sound settings", "aria-expanded": "false",
  });
  btn.innerHTML = '<span aria-hidden="true">&#9881;</span><span class="aset-fab-txt">Settings</span>';

  const panel = h("div", { class: "aset-panel", id: "aset-panel", role: "dialog",
    "aria-label": "Accessibility and sound", "aria-modal": "false" });

  const title = h("div", { class: "aset-title" }, [
    h("span", {}, "Accessibility & sound"),
  ]);
  const closeBtn = h("button", { type: "button", class: "aset-x", "aria-label": "Close settings" }, "×");
  title.appendChild(closeBtn);

  // contrast
  const rowContrast = h("div", { class: "aset-row" }, [
    h("label", { class: "aset-lab" }, "Colour / contrast"),
    segmented("Contrast", [["default", "Default"], ["high", "High"], ["max", "Max"]],
      () => state.contrast, (v) => { state.contrast = v; lsSet(LS.contrast, v); applyDisplay(); }),
  ]);

  // font size
  const rowFont = h("div", { class: "aset-row" }, [
    h("label", { class: "aset-lab" }, "Text size"),
    segmented("Text size", [["m", "Normal"], ["l", "Large"], ["xl", "Larger"]],
      () => state.font, (v) => { state.font = v; lsSet(LS.font, v); applyDisplay(); }),
  ]);

  // reduce motion
  const reduceWrap = h("label", { class: "aset-check" });
  const reduceCb = h("input", { type: "checkbox" });
  reduceCb.checked = state.reduce;
  reduceCb.addEventListener("change", () => {
    state.reduce = reduceCb.checked; lsSet(LS.reduce, state.reduce ? "1" : "0"); applyDisplay();
  });
  reduceWrap.append(reduceCb, h("span", {}, "Reduce motion & animation"));

  // sound on/off
  const soundWrap = h("label", { class: "aset-check" });
  soundCb = h("input", { type: "checkbox" });
  soundCb.checked = state.sound;
  soundCb.addEventListener("change", () => {
    state.sound = soundCb.checked; lsSet(LS.sound, state.sound ? "1" : "0");
    applyAudio(); volRow.style.opacity = state.sound ? "1" : ".45";
  });
  soundWrap.append(soundCb, h("span", {}, "Sound effects & music"));

  // music volume
  const vol = h("input", { type: "range", min: "0", max: "100", step: "1",
    value: String(state.vol), class: "aset-range", "aria-label": "Music volume" });
  const volVal = h("span", { class: "aset-volval" }, state.vol + "%");
  vol.addEventListener("input", () => {
    state.vol = clampVol(+vol.value); volVal.textContent = state.vol + "%";
    lsSet(LS.vol, String(state.vol)); applyAudio();
  });
  volRow = h("div", { class: "aset-row" }, [
    h("label", { class: "aset-lab" }, "Music volume"),
    h("div", { class: "aset-rangewrap" }, [vol, volVal]),
  ]);
  volRow.style.opacity = state.sound ? "1" : ".45";

  // music track (populated from /api/music)
  trackSelect = h("select", { class: "aset-select", "aria-label": "Music track" });
  const trackRow = h("div", { class: "aset-row" }, [
    h("label", { class: "aset-lab" }, "Music track"),
    trackSelect,
  ]);
  trackSelect.addEventListener("change", () => {
    state.track = trackSelect.value; lsSet(LS.track, state.track); applyAudio();
  });

  panel.append(title, rowContrast, rowFont,
    h("div", { class: "aset-checks" }, [reduceWrap, soundWrap]),
    volRow, trackRow,
    h("p", { class: "aset-note" }, "Saved on this device."));

  function toggle(open) {
    const show = open ?? panel.classList.contains("hidden");
    panel.classList.toggle("hidden", !show);
    btn.setAttribute("aria-expanded", show ? "true" : "false");
    if (show) closeBtn.focus();
  }
  btn.addEventListener("click", () => toggle());
  closeBtn.addEventListener("click", () => { toggle(false); btn.focus(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.classList.contains("hidden")) { toggle(false); btn.focus(); }
  });

  panel.classList.add("hidden");
  document.body.append(btn, panel);
}

function populateTracks() {
  if (!trackSelect) return;
  fetch("/api/music").then((r) => r.json()).then((d) => {
    trackSelect.innerHTML = "";
    (d.tracks || []).forEach((t) => {
      const o = document.createElement("option");
      o.value = t.url; o.textContent = t.label;
      // stored track may be an id ("lobby") or a url; match either
      if (t.id === state.track || t.url === state.track) { o.selected = true; state.track = t.url; }
      trackSelect.appendChild(o);
    });
    if (![...trackSelect.options].some((o) => o.selected) && trackSelect.options.length) {
      trackSelect.options[0].selected = true; state.track = trackSelect.value;
    }
    applyAudio();
  }).catch(() => {});
}

function fetchDefaults() {
  // Only use host defaults for keys the viewer hasn't personally set.
  return fetch("/api/settings").then((r) => r.json()).then((d) => {
    hostDefaults = d;
    if (lsGet(LS.contrast) == null && d.default_contrast) state.contrast = d.default_contrast;
    if (lsGet(LS.vol) == null && typeof d.music_volume === "number") state.vol = clampVol(d.music_volume);
    if (lsGet(LS.sound) == null && typeof d.music_on === "boolean") state.sound = d.music_on;
    if (lsGet(LS.track) == null && d.music_track) state.track = d.music_track;
  }).catch(() => {});
}

// ---- boot ----------------------------------------------------------------
loadState();
applyDisplay();
fetchDefaults().finally(() => {
  applyDisplay();
  buildPanel();
  populateTracks();
  // An audio engine (home / host / player page) may have registered itself
  // before this panel finished booting; pick it up now so volume, track and
  // mute controls actually drive it.
  if (window.wapaAudio && !audio) audio = window.wapaAudio;
  applyAudio();
});
