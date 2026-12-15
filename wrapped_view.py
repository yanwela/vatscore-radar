from flight_replay_view import _js, asset


def fullscreen_script():
    """JavaScript for a frame: puts wrapped_fullscreen.js into the page around it, once. `fs()` is then that page's controls, or undefined."""
    return ("const fs = () => { try { if (!parent.wrFullscreen) { const s = parent.document.createElement('script'); s.textContent = " + _js(asset("wrapped_fullscreen.js"))
            + "; parent.document.head.append(s); s.remove(); } return parent.wrFullscreen; } catch (e) {} };")


def error_reporter(where):
    """JavaScript for a page of Wrapped in the browser: an error there is sent to the server (wrapped_share.py, /w/err) and lands in the admin
    panel's list. At most five different ones per page, without anything about the visitor."""
    return ("(() => { const sent = new Set(), WHERE = " + _js(where) + ";"
            " const send = (msg, src, line) => { msg = String(msg || ''); if (!msg || /ResizeObserver|^Script error/.test(msg) || sent.size >= 5 || sent.has(msg + line)) return; sent.add(msg + line);"
            " let scene = ''; try { scene = typeof S !== 'undefined' && typeof i === 'number' && S[i] ? String(S[i].id) : ''; } catch (e) {}"
            " const body = JSON.stringify({ where: WHERE, msg: msg.slice(0, 300), src: String(src || '').split(/[?#]/)[0].split('/').pop().slice(0, 80), line: line | 0, scene, phone: matchMedia('(pointer:coarse)').matches });"
            " try { navigator.sendBeacon(new URL('w/err', document.baseURI).href, new Blob([body], { type: 'text/plain' })); } catch (e) {} };"
            " addEventListener('error', e => send(e.message, e.filename, e.lineno));"
            " addEventListener('unhandledrejection', e => send(e.reason && (e.reason.message || e.reason), '', 0)); })();")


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
    return (asset("wrapped_countdown.html").replace("<script>", "<script>" + error_reporter("Wrapped countdown"), 1).replace("/*LEFT*/", str(round(seconds * 1000))).replace("/*OPENS*/", "true" if opens else "false")
            .replace("/*CAP*/", _js([caption, done])).replace("/*SHARE*/", _js(share)).replace("/*SOUND*/", asset("wrapped_waiting_sound.js")))


def pass_document(cid, seconds, share):
    """A frame without anything to see: wrapped_pass.js for the boarding pass in the page around it. `seconds` until the opening (0: open now)."""
    return ("<!DOCTYPE html><html><head><meta name='page' content='vatsim-wrapped-pass'></head><body><script>" + error_reporter("Wrapped boarding pass") + fullscreen_script()
            + f"const CID = {_js(str(cid))}, LEFT_MS = {round(max(0, seconds) * 1000)}, SHARE = {_js(share)};" + asset("wrapped_pass.js") + "</script></body></html>")


def wrapped_document(payload):
    """One self-contained HTML page: the story player, fed with `payload`."""
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><meta name='page' content='vatsim-wrapped-plain'><link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Anybody:wght@900&family=Archivo:wght@400..800&display=swap'><style>" + asset("wrapped.css") + "</style></head><body>"
            "<main id='story' tabindex='0' aria-label='Year in review'></main>"
            "<script>" + error_reporter("Wrapped slides") + fullscreen_script() + "fs()?.exit();" + tell_script() + "</script><script>const WRAPPED = " + _js(payload) + ";</script><script>" + asset("wrapped.js") + "</script></body></html>")
