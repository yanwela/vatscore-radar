"""How often Wrapped is opened, watched to the end, saved and shared: totals per day and per member. Nothing about the visitor is kept, only
which CID was opened."""
import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone

COUNTS_FILE = "wrapped_counts.json"
# what is counted -> its name in the admin panel
EVENTS = {"open": "Opened", "finish": "Watched to the end", "poster": "Poster saved", "card": "Title card saved", "link": "Link shared", "friend": "Friend came by that link", "stats": "Went on to CID Stats",
          "again": "Played again", "plain": "Fell back to plain slides", "checkin": "Checked in before the opening", "pass": "Boarding pass shared",
          "board": "Boarded by tearing the stub"}
_lock = threading.Lock()


def _numbers(row):
    return {k: v for k, v in row.items() if k in EVENTS and isinstance(v, int) and not isinstance(v, bool) and v > 0} if isinstance(row, dict) else {}


def read_counts(path=COUNTS_FILE):
    """{"days": {"2026-12-13": {event: n}}, "cids": {"1863530": {event: n, "last": "2026-12-13 10:45"}}}"""
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    part = lambda name: saved[name] if isinstance(saved, dict) and isinstance(saved.get(name), dict) else {}
    return {"days": {day: _numbers(row) for day, row in part("days").items()},
            "cids": {cid: {**_numbers(row), "last": str(row.get("last", "")) if isinstance(row, dict) else ""} for cid, row in part("cids").items()}}


def _write(counts, path):
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(counts, f, separators=(",", ":"))
    os.replace(path + ".part", path)


def count(event, cid, path=COUNTS_FILE, now=None):
    cid = str(cid)
    if event not in EVENTS or not re.fullmatch(r"[0-9]{1,10}", cid):
        return False
    now = now or datetime.now(timezone.utc)
    with _lock:
        counts = read_counts(path)
        for row in (counts["days"].setdefault(f"{now:%Y-%m-%d}", {}), counts["cids"].setdefault(cid, {})):
            row[event] = row.get(event, 0) + 1
        counts["cids"][cid]["last"] = f"{now:%Y-%m-%d %H:%M}"
        _write(counts, path)
    return True


def remove_member(cid, path=COUNTS_FILE):
    """Takes a member off the list; the totals per day stay, they name nobody."""
    with _lock:
        counts = read_counts(path)
        if counts["cids"].pop(str(cid).strip(), None) is None:
            return False
        _write(counts, path)
        return True


def totals(counts, days=None, now=None):
    """{event: n} over the last `days` days including today, or over everything."""
    first = f"{(now or datetime.now(timezone.utc)) - timedelta(days=days - 1):%Y-%m-%d}" if days else ""
    return {event: sum(row.get(event, 0) for day, row in counts["days"].items() if day >= first) for event in EVENTS}


def member_rows(counts):
    """One row per member for the admin table, the most opened first."""
    rows = [{"CID": cid, **{label: row.get(event, 0) for event, label in EVENTS.items()}, "Last (UTC)": row["last"]} for cid, row in counts["cids"].items()]
    return sorted(rows, key=lambda r: (r["Opened"], r["Last (UTC)"]), reverse=True)
