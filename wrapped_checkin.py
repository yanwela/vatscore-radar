"""Check-in before Wrapped opens: the finished months of a member are fetched from statsim.net in good time, one member after the other, so that at
the opening only the current month and VATSIM's hours are left to ask for. Nothing is shown from it except the airport on the boarding pass."""
import queue
import threading
import time
from collections import Counter
from datetime import datetime, timezone

import error_log
import wrapped_data

PAUSE_S = 2  # between two members: statsim.net is shared with everybody else
MAX_PER_HOUR, MAX_WAITING = 300, 200  # new check-ins of the whole site: whatever anybody tries, statsim.net and the data repo get no more than this
_jobs = queue.Queue()
_lock = threading.Lock()
_state = {"running": False, "waiting": set(), "ready": {}, "taken": []}  # ready: cid -> when its months were fetched; taken: times of new check-ins


def known(cid):
    """Already checked in on this server (or being prepared): doing it again costs nothing."""
    with _lock:
        return str(cid) in _state["waiting"] or str(cid) in _state["ready"]


def room(now=None):
    """True, and counted, when the site takes one more new check-in now."""
    now = time.time() if now is None else now
    with _lock:
        _state["taken"] = [t for t in _state["taken"] if now - t < 3600]
        if len(_state["taken"]) >= MAX_PER_HOUR or len(_state["waiting"]) >= MAX_WAITING:
            return False
        _state["taken"].append(now)
        return True


def closed_months(year, now):
    """The months that are over and will not change any more (statsim.net may still add the last flights of a month for a day or two)."""
    return [w for w in wrapped_data.month_windows(year, now) if (now - w[1]).days >= 2]


def check_in(cid, year, api_key):
    """Puts a member in line for the preparation. Nothing happens twice for the same member."""
    cid = str(cid)
    with _lock:
        if cid in _state["waiting"] or cid in _state["ready"]:
            return
        _state["waiting"].add(cid)
        _jobs.put((cid, year, api_key))
        if _state["running"]:
            return
        _state["running"] = True
    threading.Thread(target=_work, daemon=True, name="wrapped-checkin").start()


def _work():
    while True:
        try:
            cid, year, api_key = _jobs.get(timeout=30)
        except queue.Empty:
            with _lock:
                if _jobs.empty():
                    _state["running"] = False
                    return
            continue
        try:
            months = closed_months(year, datetime.now(timezone.utc))
            if months:
                wrapped_data.fetch_year("Flights", cid, year, api_key, datetime.now(timezone.utc), months)
                wrapped_data.fetch_year("Atcsessions", cid, year, api_key, datetime.now(timezone.utc), months)
            with _lock:
                _state["ready"][cid] = time.time()
        except Exception as e:
            error_log.note("wrapped check-in", e)
        finally:
            with _lock:
                _state["waiting"].discard(cid)
        time.sleep(PAUSE_S)


def ready(cid):
    with _lock:
        return str(cid) in _state["ready"]


def waiting():
    with _lock:
        return len(_state["waiting"])


def home(cid, year):
    """The airport the member took off from and landed at most in the finished months, or None while they are not fetched yet."""
    book = wrapped_data._book(str(cid))
    visits = Counter()
    for key, rows in book.items():
        if key.startswith(f"Flights-{year}-"):
            for r in rows:
                if r.get("departed") and r.get("departure"):
                    visits[str(r["departure"]).upper()] += 1
                if r.get("arrived") and r.get("destination"):
                    visits[str(r["destination"]).upper()] += 1
    return min(visits, key=lambda c: (-visits[c], c)) if visits else None

