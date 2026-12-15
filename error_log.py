"""Remembers the errors visitors ran into, for the admin panel.

Streamlit shows a crashed page as a short neutral message and writes the details only to the server log. install() listens in on that, record()
groups equal errors (same type, same place) and keeps them in error_log.json, which is saved to the data repo like the other admin data.
No personal data is kept: numbers that could be a CID, the query part of addresses and anything that looks like a key are cut out."""
import json
import os
import re
import sys
import threading
import time
import traceback

FILE = "error_log.json"
BASE = os.path.dirname(os.path.abspath(__file__))
MAX_GROUPS = 100
MAX_BROWSER = 25  # rows from visitors' browsers: anybody can send those, so they may never push the server's own errors out of the list
MAX_MESSAGE = 300
MAX_FRAMES = 12
NEW_DELAY, COUNT_DELAY, MIN_GAP = 5, 600, 60  # seconds: a new error is saved soon, a higher count of a known one can wait


def _fresh_state():
    return {"lock": threading.RLock(), "io": threading.Lock(), "groups": {}, "loaded": False, "due": None, "saver": False, "last_save": 0.0, "active": False}


def _state():
    # Kept on a Streamlit module, not here: after a push Streamlit Cloud loads changed modules again in the same process, and the list must survive that.
    import streamlit.error_util as home
    if not hasattr(home, "_vatscore_errors"):
        home._vatscore_errors = _fresh_state()
    return home._vatscore_errors


def _secrets():
    try:
        import streamlit as st
        return [v for v in st.secrets.values() if isinstance(v, str) and len(v) >= 6]
    except Exception:
        return []


def clean(text, secrets=()):
    text = str(text)
    for value in secrets:
        text = text.replace(value, "<secret>")
    text = text.replace(BASE + os.sep, "").replace(BASE, ".")
    text = re.sub(r"\?[^\s'\")>]*=[^\s'\")>]*", "?...", text)
    text = re.sub(r"[A-Za-z0-9_\-]{32,}", "<long>", text)
    text = re.sub(r"(?<![\d.])\d{6,}", "<number>", text)
    text = " ".join(text.split())
    return text if len(text) <= MAX_MESSAGE else text[:MAX_MESSAGE] + "..."


def version():
    """Short id of the commit that is running, to see whether an error is older than its fix."""
    try:
        git = os.path.join(BASE, ".git")
        with open(os.path.join(git, "HEAD"), encoding="utf-8") as f:
            head = f.read().strip()
        if not head.startswith("ref: "):
            return head[:7]
        ref = head[5:]
        path = os.path.join(git, *ref.split("/"))
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return f.read().strip()[:7]
        with open(os.path.join(git, "packed-refs"), encoding="utf-8") as f:
            for line in f:
                if line.strip().endswith(" " + ref):
                    return line[:7]
    except Exception:
        pass
    return ""


def _frames(error):
    """[(file, line, function)] from the outermost call to the innermost, files of the site relative to its folder."""
    out = []
    for frame in traceback.extract_tb(error.__traceback__):
        path = os.path.abspath(frame.filename)
        ours = path.startswith(BASE + os.sep) and "site-packages" not in path and os.path.isfile(path)  # compiled libraries give paths that do not exist
        name = os.path.relpath(path, BASE).replace(os.sep, "/") if ours else os.path.basename(path)
        out.append((ours, name, frame.lineno or 0, frame.name))
    return out


def describe(error, where=None, secrets=()):
    frames = _frames(error)
    ours = [f for f in frames if f[0]]
    first, last = (ours or frames or [(False, "?", 0, "?")])[0], (ours or frames or [(False, "?", 0, "?")])[-1]
    start = next((i for i, f in enumerate(frames) if f[0]), 0)
    return {
        "type": type(error).__name__,
        "message": clean(error, secrets),
        "page": where or first[1],
        "place": f"{last[1]}:{last[2]}" + (f" in {last[3]}" if last[3] != "<module>" else ""),
        "trace": [f"{name}:{line} {function}" for _, name, line, function in frames[start:]][-MAX_FRAMES:],
    }


def record(error, where=None, handled=False, now=None):
    """handled: the visitor did not notice, the site went on without that part."""
    try:
        _keep(describe(error, where, _secrets()), handled, now)
    except Exception:
        pass  # keeping the list must never cause an error of its own


def report(page, message, place, handled=True, now=None):
    """An error that happened in a visitor's browser (see /w/err in wrapped_share.py). Cleaned like the others: no CID, no address, no key."""
    try:
        secrets = _secrets()
        _keep({"type": "Browser", "message": clean(message, secrets) or "?", "page": clean(page, secrets)[:60], "place": clean(place, secrets)[:120], "trace": []}, handled, now)
    except Exception:
        pass


def _keep(row, handled, now):
    now = time.time() if now is None else now
    key = "|".join((row["type"], row["page"], row["place"]))
    state = _state()
    with state["lock"]:
        known = state["groups"].get(key)
        new = known is None
        if new and row["type"] == "Browser" and sum(g.get("type") == "Browser" for g in state["groups"].values()) >= MAX_BROWSER:
            return
        if new:
            known = state["groups"][key] = {"count": 0, "first": now}
        known.update(row, handled=handled, count=known["count"] + 1, last=now, version=version())
        _trim(state["groups"])
    _save_soon(NEW_DELAY if new else COUNT_DELAY)


def note(where, error):
    """For an error the code deals with itself: also goes to the server log."""
    print(f"{where}:", repr(error)[:200])
    record(error, where, handled=True)


def _trim(groups):
    while len(groups) > MAX_GROUPS:  # the oldest goes, a row from a browser first
        del groups[min(groups, key=lambda k: (groups[k].get("type") != "Browser", groups[k]["last"]))]


def _valid(row):
    return (isinstance(row, dict) and all(isinstance(row.get(k), (int, float)) for k in ("count", "first", "last"))
            and all(isinstance(row.get(k), str) for k in ("type", "message", "page", "place")) and isinstance(row.get("trace"), list))


def merge(groups, text):
    """Adds the stored list to the one in memory. Anything unreadable is left out."""
    try:
        stored = json.loads(text)
    except Exception:
        return
    for key, old in (stored.items() if isinstance(stored, dict) else ()):
        if not _valid(old):
            continue
        mine = groups.get(key)
        if mine is None:
            groups[key] = old
        else:
            mine["count"] += old["count"]
            mine["first"] = min(mine["first"], old["first"])
    _trim(groups)


def _load():
    """Once per server process. False: the data repo did not answer, so nothing may be written over the list there."""
    state = _state()
    if state["loaded"]:
        return True
    text = None
    import data_sync
    if data_sync.enabled():
        text = data_sync.pull_one(FILE)
        if text is None and data_sync._get_store().last_error:
            return False
    if text is None and os.path.exists(FILE):
        with open(FILE, encoding="utf-8") as f:
            text = f.read()
    with state["lock"]:
        if text:
            merge(state["groups"], text)
        state["loaded"] = True
    return True


def save():
    state = _state()
    with state["io"]:
        state["last_save"] = time.time()
        if not _load():
            return False
        with state["lock"]:
            text = json.dumps(state["groups"], ensure_ascii=False, indent=1)
        with open(FILE, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        import data_sync
        if data_sync.enabled():
            return data_sync.push(FILE, "update error list")
        return True


def _save_soon(delay):
    state = _state()
    with state["lock"]:
        due = max(time.time() + delay, state["last_save"] + MIN_GAP)
        state["due"] = due if state["due"] is None else min(state["due"], due)
        if state["saver"]:
            return
        state["saver"] = True
    threading.Thread(target=_saver, daemon=True, name="error-log").start()


def _saver():
    state = _state()
    while True:
        with state["lock"]:
            if state["due"] is None:
                state["saver"] = False
                return
            wait = state["due"] - time.time()
            if wait <= 0:
                state["due"] = None
        if wait > 0:
            time.sleep(min(wait, 1))
            continue
        try:
            done = save()
        except Exception:
            done = False
        if not done:
            with state["lock"]:
                state["due"] = time.time() + COUNT_DELAY


def rows():
    """Newest first, for the admin panel."""
    state = _state()
    with state["io"]:
        try:
            _load()
        except Exception:
            pass
    with state["lock"]:
        return sorted((dict(g) for g in state["groups"].values()), key=lambda g: -g["last"])


def clear():
    state = _state()
    with state["io"]:
        state["loaded"] = True  # what is stored is meant to go as well
        with state["lock"]:
            state["groups"].clear()
    return save()


def active():
    return _state()["active"]


def install():
    """Called first on every page, so that a crash while the rest is still being loaded is seen too."""
    try:
        state = _state()
        if state["active"]:
            return True
        import streamlit.runtime.fragment as fragment
        import streamlit.runtime.scriptrunner.exec_code as exec_code
        original = exec_code.handle_uncaught_app_exception

        def handler(error):
            current = sys.modules.get("error_log")
            if current is not None:
                current.record(error)
            original(error)

        exec_code.handle_uncaught_app_exception = handler
        fragment.handle_uncaught_app_exception = handler

        before = threading.excepthook

        def thread_handler(args):
            current = sys.modules.get("error_log")
            if current is not None and args.exc_value is not None:
                current.record(args.exc_value, f"background: {args.thread.name if args.thread else '?'}", handled=True)
            before(args)

        threading.excepthook = thread_handler
        state["active"] = True
        return True
    except Exception as e:
        print("error log:", repr(e)[:200])  # a later Streamlit version may look different inside: the site runs on without the list
        return False
