"""The member's months from statsim.net, asked for as sparingly as possible: a finished month is kept on
disk and in the data repo (it never changes), a member who
cannot control is not asked for controller sessions, and last year is only counted as far as it can still matter."""
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
import streamlit as st

import data_sync

STATSIM_API = "https://api.statsim.net/api"
STORE, UPLOAD_PAUSE_S = "wrapped_years", 12
FIELDS = ("id", "callsign", "departure", "destination", "aircraft", "departed", "arrived", "loggedOn", "loggedOff")  # all the story needs
OBSERVER = 1  # VATSIM's rating number of a member who may not control
_lock = threading.Lock()
_slots = threading.Semaphore(12)  # requests to statsim.net at the same moment, all visitors together
_books, _waiting, _uploader = {}, {}, {"running": False}


def _fetch(endpoint, cid, start, end, api_key):
    fmt = "%Y-%m-%dT%H:%M:%S.000Z"
    with _slots:
        r = requests.get(f"{STATSIM_API}/{endpoint}/VatsimId", params={"vatsimId": cid, "from": start.strftime(fmt), "to": end.strftime(fmt)},
                         headers={"X-API-Key": api_key, "accept": "application/json", "User-Agent": "VatScore/4.0"}, timeout=25)
    if r.status_code == 404:
        return []  # no records in this month
    r.raise_for_status()  # an exception is never cached, so the next visit tries this month again
    data = r.json()
    if not isinstance(data, list):
        raise ValueError("unexpected answer")
    return data


def _path(cid):
    return f"{STORE}/{cid}.json"


def _book(cid):
    """Everything already known about a member, {"Flights-2026-01": [records]}: from memory, this server's disk or the data repo, in that order."""
    with _lock:
        if cid in _books:
            return _books[cid]
    book = {}
    for read in (lambda: open(_path(cid), encoding="utf-8").read(), lambda: data_sync.pull_one(_path(cid))):
        try:
            text = read()
            saved = json.loads(text) if text else None
        except (OSError, ValueError):
            continue
        if isinstance(saved, dict):
            book = {k: v for k, v in saved.items() if re.fullmatch(r"(Flights|Atcsessions)-\d{4}-\d{2}|(Online|Atc|Traffic)-\d{4}", k) and isinstance(v, list)}
            break
    with _lock:
        if len(_books) > 300:
            _books.clear()
        return _books.setdefault(cid, book)


def _save(cid):
    with _lock:
        book = _books.get(cid)
        if not book:
            return
        os.makedirs(STORE, exist_ok=True)
        part = f"{_path(cid)}.part"
        with open(part, "w", encoding="utf-8") as f:
            json.dump(book, f, separators=(",", ":"))
        os.replace(part, _path(cid))
        if not data_sync.enabled(_path(cid)):
            return
        _waiting[cid] = True
        if _uploader["running"]:
            return
        _uploader["running"] = True
    threading.Thread(target=_upload, daemon=True).start()


def _upload():
    """One member at a time with a pause: GitHub allows only a few hundred changes an hour, and the rest of the site saves there as well."""
    while True:
        with _lock:
            cid = next(iter(_waiting), None)
            if cid is None:
                _uploader["running"] = False
                return
            del _waiting[cid]
        try:
            if os.path.exists(_path(cid)):
                data_sync.push(_path(cid), "wrapped months")
        except Exception:
            pass
        time.sleep(UPLOAD_PAUSE_S)


def forget(cid):
    """Deletes what is stored about a member, here and in the data repo (used when a CID is blocked)."""
    cid = str(cid).strip()
    if not re.fullmatch(r"[0-9]{1,10}", cid):
        return
    with _lock:
        _books.pop(cid, None)
        _waiting.pop(cid, None)
    if os.path.exists(_path(cid)):
        os.remove(_path(cid))
    if data_sync.enabled(_path(cid)):
        threading.Thread(target=data_sync.push, args=(_path(cid), "wrapped months removed"), daemon=True).start()


def _closed_month(endpoint, cid, start, end, api_key):
    """A finished month never changes, so it is asked for once."""
    if not re.fullmatch(r"[0-9]{1,10}", str(cid)):
        raise ValueError("not a CID")
    book, name = _book(cid), f"{endpoint}-{start:%Y-%m}"
    if name not in book:
        rows = [{k: r.get(k) for k in FIELDS if r.get(k) is not None} for r in _fetch(endpoint, cid, start, end, api_key) if isinstance(r, dict)]
        with _lock:
            book[name] = rows
    return book[name]


@st.cache_data(ttl=600, max_entries=500, show_spinner=False)
def _open_month(endpoint, cid, start, end, _api_key):
    return _fetch(endpoint, cid, start, end, _api_key)


def month_windows(year, now):
    """Calendar months of the year up to the current one; statsim.net accepts at most 31 days per request, so one month always fits."""
    out = []
    for m in range(1, 13):
        start = datetime(year, m, 1, tzinfo=timezone.utc)
        if start > now:
            break
        out.append((start, datetime(year + m // 12, m % 12 + 1, 1, tzinfo=timezone.utc)))
    return out


def flown_months(year, now, flying):
    """The months worth asking statsim.net for: those in which VATSIM saw the member connect, and the one that is still going on. All of them
    when VATSIM did not say (`flying` is None)."""
    return [(start, end) for start, end in month_windows(year, now) if not flying or (now - end).days < 2 or f"{start:%Y-%m}" in flying["months"]]


def _month(endpoint, cid, window, api_key, now):
    """Records of one month, or None when it could not be loaded."""
    start, end = window
    try:
        return (_open_month if (now - end).days < 2 else _closed_month)(endpoint, cid, start, end, api_key)
    except Exception:
        return None


def fetch_year(endpoint, cid, year, api_key, now, months=None):
    """(records, number of months that failed) of one year, at most five requests at a time."""
    known = len(_book(cid))
    with ThreadPoolExecutor(max_workers=5) as pool:
        got = list(pool.map(lambda w: _month(endpoint, cid, w, api_key, now), month_windows(year, now) if months is None else months))
    if len(_book(cid)) > known:
        try:
            _save(cid)
        except OSError:
            pass
    return [row for rows in got if rows for row in rows], sum(rows is None for rows in got)


VATSIM_FRESH_S = 6 * 3600  # a year that is still going on is asked for again after this long


def from_vatsim(name, cid, year, now, ask, until=None, stale_ok=True):
    """What VATSIM itself knows about one year ("Online": time as a pilot and the months of it, "Atc": controller sessions), or None. `ask(cid, since, until)` gets it; the
    answer is kept, because VATSIM allows only a few requests a minute. `until`: nothing later counts. `stale_ok`: when VATSIM does not answer, an
    older answer is better than none; with False the answer is None then, so that no number is shown that may be out of date."""
    key, book = f"{name}-{year}", _book(cid)
    since, last = datetime(year, 1, 1, tzinfo=timezone.utc), datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    until = min(until or last, last)
    try:
        known, at = book[key][0], float(book[key][1])
        if len(book[key]) < 3 and until != last or len(book[key]) > 2 and book[key][2] != until.timestamp():
            at = 0  # made for another last moment
    except (KeyError, TypeError, ValueError, IndexError):
        known, at = None, 0
    known = known if isinstance(known, list if name == "Atc" else dict) else None
    if known is not None and (at >= until.timestamp() + 86400 or now.timestamp() - at < VATSIM_FRESH_S):
        return known
    found = ask(cid, since, until)
    if found is None:
        return known if stale_ok else None
    with _lock:
        book[key] = [found, round(now.timestamp()), until.timestamp()]
    try:
        _save(cid)
    except OSError:
        pass
    return found


def stored(name, cid, year, now, fresh_s):
    """Something worked out earlier for this member and year, or None when there is none or it is too old (a year that is over never is)."""
    try:
        value, at = _book(cid)[f"{name}-{year}"]
        return value if at >= datetime(year + 1, 1, 2, tzinfo=timezone.utc).timestamp() or now.timestamp() - at < fresh_s else None
    except (KeyError, TypeError, ValueError):
        return None


def store(name, cid, year, value):
    book = _book(cid)
    with _lock:
        book[f"{name}-{year}"] = [value, round(time.time())]
    _save(cid)


def fetch_controlling(cid, year, api_key, now, rating, ask, until=None):
    """(controller sessions of the year, months that failed). The rating decides: a member who may not control (OBSERVER) is only looked up at
    statsim.net, in the newest month and in the others when that one has something; anybody with a controller rating is asked at VATSIM (`ask`, see
    from_vatsim), which has every session with the aircraft tracked; with no rating known statsim.net says first whether there are any. When VATSIM
    does not answer the sessions are None: an older or a partial list would show wrong numbers."""
    windows = month_windows(year, now)
    if rating == OBSERVER:
        rows, failed = fetch_year("Atcsessions", cid, year, api_key, now, windows[-1:])
        if not rows and not failed:
            return [], 0
        return fetch_year("Atcsessions", cid, year, api_key, now, windows)
    if rating is None:
        rows, failed = fetch_year("Atcsessions", cid, year, api_key, now, windows)
        if not rows and not failed:
            return [], 0
    sessions = from_vatsim("Atc", cid, year, now, ask, until, stale_ok=False)
    return (sessions, 0) if isinstance(sessions, list) else (None, 0)


def fetch_before(cid, year, api_key, now, enough, count, flying=None):
    """Flights of an earlier year, or None as soon as there are more than `enough` of them (or a month is missing): the only thing said about
    last year is that this one is at least twice as big, and from there on that cannot be true any more. `count(rows)` counts like the page does."""
    rows, windows = [], flown_months(year, now, flying)
    for i in range(0, len(windows), 3):
        more, failed = fetch_year("Flights", cid, year, api_key, now, windows[i:i + 3])
        rows += more
        if failed or count(rows) > enough:
            return None
    return rows
