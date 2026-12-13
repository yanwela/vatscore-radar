from flight_replay_view import _js, asset


def fullscreen_script():
    """JavaScript for a frame: puts wrapped_fullscreen.js into the page around it, once. `fs()` is then that page's controls, or undefined."""
    return ("const fs = () => { try { if (!parent.wrFullscreen) { const s = parent.document.createElement('script'); s.textContent = " + _js(asset("wrapped_fullscreen.js"))
            + "; parent.document.head.append(s); s.remove(); } return parent.wrFullscreen; } catch (e) {} };")


def tell_script():
    """JavaScript for a frame: tell("poster") reports to the hidden box of the page (see `counting` in pages/5_Wrapped.py), each event once and one after the other."""
    return """const tell = (() => { const told = new Set(), line = []; let busy = false;
      const next = () => { const what = line.shift(); if (!what) { busy = false; return; } busy = true; setTimeout(next, 800);
        try { const w = parent, box = w.document.querySelector('input[aria-label="vs_wrapped_event"]'); if (!box) return;
          Object.getOwnPropertyDescriptor(w.HTMLInputElement.prototype, "value").set.call(box, what); box.dispatchEvent(new w.Event("input", { bubbles: true }));
          for (const t of ["keydown", "keypress", "keyup"]) box.dispatchEvent(new w.KeyboardEvent(t, { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
        } catch (e) {} };
      return what => { if (told.has(what)) return; told.add(what); what === 'link' ? line.unshift(what) : line.push(what); if (!busy) next(); }; })();"""


def countdown_document(seconds, opens, caption, done, share):
    """The departure board on the coming soon screen. `opens`: it counts down to the opening and the page reloads at zero; otherwise it only
    counts down to the end of the year. `caption`, `done`: the line under it while counting and at zero. `share`: the title of the link the share button copies."""
    return (asset("wrapped_countdown.html").replace("/*LEFT*/", str(round(seconds * 1000))).replace("/*OPENS*/", "true" if opens else "false")
            .replace("/*CAP*/", _js([caption, done])).replace("/*SHARE*/", _js(share)).replace("/*SOUND*/", asset("wrapped_waiting_sound.js")))


def wrapped_document(payload):
    """One self-contained HTML page: the story player, fed with `payload`."""
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><meta name='page' content='vatsim-wrapped-plain'><link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Anybody:wght@900&family=Archivo:wght@400..800&display=swap'><style>" + asset("wrapped.css") + "</style></head><body>"
            "<main id='story' tabindex='0' aria-label='Year in review'></main>"
            "<script>" + fullscreen_script() + "fs()?.exit();" + tell_script() + "</script><script>const WRAPPED = " + _js(payload) + ";</script><script>" + asset("wrapped.js") + "</script></body></html>")
