// Home-page audio. Plays the lobby music loop on the start screen and wires the
// "♪ Music" toggle in the header. Volume, track and mute are also driven by the
// global Accessibility & sound panel (settings.js) through the same engine.
//
// Browsers block audio until the first user gesture; audio.init() arms a one-
// time unlock listener, so the loop starts the moment the visitor clicks or
// presses a key (e.g. hitting "Host" / "Join").
import * as sfx from "./audio.js";

sfx.init({ on: true });   // settings.js then applies the saved sound/volume/track
sfx.startLoop();          // queued; begins on first interaction per autoplay rules

const pill = document.getElementById("music-pill");

function enabled() {
  return window.wapaSettings ? window.wapaSettings.musicEnabled() : sfx.isEnabled();
}
function paint() {
  if (!pill) return;
  const on = enabled();
  pill.textContent = on ? "♪ Music on" : "♪ Music off";
  pill.setAttribute("aria-pressed", on ? "true" : "false");
}

if (pill) {
  pill.addEventListener("click", () => {
    const next = !enabled();
    if (window.wapaSettings && window.wapaSettings.setSound) window.wapaSettings.setSound(next);
    else sfx.setEnabled(next);
    if (next) sfx.startLoop();
    paint();
  });
  // The sound setting / host defaults load asynchronously; reflect them shortly.
  setTimeout(paint, 400);
  paint();
}
