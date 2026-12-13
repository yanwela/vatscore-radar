// Full screen for the Wrapped story. This runs in the page itself, not in one of its frames: it has to outlive the entrance.
// A black layer hides the jump of the layout. Only on computers: phones and tablets just see the normal page.
window.wrFullscreen = window.wrFullscreen || (() => {
  const root = document.documentElement, FADE = 350, EXIT = 550, REVEAL = 1100, ARRIVE = 650;  // quickly to black, slowly back to the picture
  const computer = matchMedia("(hover:hover) and (pointer:fine)").matches;  // a mouse or touchpad is the main way to point
  let mine = false, since = 0, layer = null;
  const shade = (on, ms) => {
    if (!layer) {
      layer = document.createElement("div");
      layer.style.cssText = `position:fixed;inset:0;z-index:999999;background:#000;opacity:0;pointer-events:none;`;
      document.body.append(layer);
      layer.offsetWidth;  // the fade needs a starting point
    }
    layer.style.transition = ms === 0 ? "none" : `opacity ${ms || (on ? FADE : REVEAL)}ms ease-in-out`;
    layer.style.opacity = on ? 1 : 0;
  };
  const lift = ms => setTimeout(() => shade(false, ms), 300);  // the window needs a moment to reach its new size
  // Esc (or the browser) ended full screen without asking: there was no time to darken first, so the picture comes back from black instead
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement || !mine) return;
    mine = false;
    shade(true, 0);
    layer.offsetWidth;
    lift(REVEAL);
  });
  return {
    // only works shortly after a click or a key. `delay`: let the button finish first. True when it is going to try
    enter(delay = 0) {
      since = Date.now();
      if (!computer || !root.requestFullscreen || !document.fullscreenEnabled || document.fullscreenElement) return false;
      setTimeout(() => shade(true), delay);
      setTimeout(() => root.requestFullscreen({ navigationUI: "hide" }).then(() => { mine = true; }).catch(() => {}).then(() => lift(ARRIVE)), delay + FADE);
      return true;  // the picture starts to come back FADE + 300 ms after `delay`, and is fully there ARRIVE ms later
    },
    exit() {
      if (!mine || !document.fullscreenElement) return;
      mine = false;
      shade(true, EXIT);
      setTimeout(() => (document.fullscreenElement ? document.exitFullscreen() : Promise.resolve()).catch(() => {}).then(() => lift(REVEAL)), EXIT);
    },
    get age() { return since ? Date.now() - since : Infinity; },
    get mine() { return mine; },
  };
})();
