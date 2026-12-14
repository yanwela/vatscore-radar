"""Where the aircraft went that a controller had around them: every flight from or to the airport, or through the airspace, of the position they
worked most, while they were on it. It takes too long to wait for, so it is worked out while the story is already playing; the browser fetches the
answer when it is there, and the story skips the page when it is not."""
import hashlib
import json
import os
import secrets
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests
from shapely.ops import unary_union

import error_log
import wrapped_names
from atc_area_data import fetch_flights_between
from atc_area_pick import pick_crossing_flights
from atc_flight_pick import pick_flights
from atc_replay_data import fetch_airport_flights
from wrapped_atc import field_of, parts_of, usable
from wrapped_tags import SKIES, sky_of

PUBLIC_DIR = "static/wrapped/traffic"
AREA_SESSIONS, FIELD_SESSIONS = 5, 20  # only the longest sessions: an airspace needs every flight in the world of those hours
LOOKBACK_S = 8 * 3600  # an aircraft may have left long before it crossed
MAX_ROUTES, FEWEST = 140, 3
_KEY = secrets.token_bytes(16)
_turns, _lock, _busy = threading.Semaphore(2), threading.Lock(), set()


def _longest(sessions, prefix, role, most):
    mine = [s for s in usable(sessions) if (parts_of(s["callsign"])[0][0], parts_of(s["callsign"])[1]) == (prefix, role)]
    return sorted(mine, key=lambda s: -s["minutes"])[:most], len(mine)


def find(sessions, place, airports, keys, shape_of, api_key):
    """{"big", "text", "top", "routes"}, {} when there is nothing to show, None when statsim.net did not answer. `place`: (prefix, role) of the position
    held most and its name; `shape_of(callsign parts)`: the outline of an airspace, or None."""
    (prefix, role), name = place
    area = role in ("CTR", "FSS")
    chosen, total = _longest(sessions, prefix, role, AREA_SESSIONS if area else FIELD_SESSIONS)
    field = None if area else field_of(prefix, airports, keys)
    if not chosen or not area and not field:
        return {}
    http, found, failed = requests.Session(), {}, 0

    def field_flights(s):
        on, off = s["on"].timestamp(), s["on"].timestamp() + s["minutes"] * 60
        raw = fetch_airport_flights(field, on - 3600, off + 3600, api_key, http, timeout=20)
        return None if raw is None else pick_flights(raw, field, "APP" if role == "DEP" else role, on, off, limit=9999)

    def area_flights(s):
        on, off = s["on"].timestamp(), s["on"].timestamp() + s["minutes"] * 60
        shape = shape_of(parts_of(s["callsign"])[0])
        if shape is None:
            return []
        raw = fetch_flights_between(on - LOOKBACK_S, off, api_key, http, timeout=40)
        return None if raw is None else pick_crossing_flights(raw, airports, shape, on, off, limit=9999, steps=24, margin_deg=0, slack_s=0)

    with ThreadPoolExecutor(max_workers=1 if area else 4) as pool:
        for flights in pool.map(area_flights if area else field_flights, chosen):
            if flights is None:
                failed += 1
            for f in flights or []:
                found[f["id"]] = f
    if failed > len(chosen) / 4:
        return None
    flights = [f for f in found.values() if f["departure"] in airports and f["destination"] in airports and f["departure"] != f["destination"]]
    going = Counter(f["destination"] for f in flights if area or f["departure"] == field)
    if len(going) < FEWEST:
        return {}
    called = wrapped_names.airports(sorted(going), airports)
    best = sorted(going.items(), key=lambda kv: (-kv[1], kv[0]))
    routes, light = Counter(), defaultdict(Counter)
    for f in flights:
        pair = (f["departure"], f["destination"])
        routes[pair] += 1
        if f["t_dep"]:
            light[pair][sky_of({"dep": f["departure"], "when": _when(f["t_dep"])}, airports)] += 1
    used = len(chosen) - failed
    when = "while you were on" if used == total else f"in your {used} longest sessions"
    n = sum(going.values())
    first = called[best[0][0]]
    did = f"crossed {name}" if area else f"left {name.rsplit(' ', 1)[0]}"
    return {
        "big": [f"{len(going):,}", "destinations"], "text": f"{n:,} aircraft {did} {when}. {first} was the favourite, with {best[0][1]:,}.",
        "top": [[c, called[c], k] for c, k in best[:5]],
        "routes": [[*(round(airports[c][k], 2) for c in pair for k in ("lat", "lon")), k_, max(SKIES, key=lambda s: light[pair][s])] for pair, k_ in routes.most_common(MAX_ROUTES)],
    }


def _when(epoch):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(epoch, timezone.utc)


def shapes(fir_index, fir_prefixes):
    """A function callsign parts -> outline of the airspace: the longest known prefix wins."""
    by_prefix, outline = defaultdict(set), defaultdict(list)
    for boundary, prefixes in fir_prefixes.items():
        for p in [*prefixes, boundary]:
            by_prefix[p].add(boundary)
    for f in fir_index:
        outline[f["id"].upper()].append(f["geometry"])

    def shape_of(parts):
        for k in range(len(parts), 0, -1):
            found = [g for b in by_prefix.get("_".join(parts[:k]), ()) for g in outline.get(b, [])]
            if found:
                return unary_union(found)
        return None
    return shape_of


def _file(cid, year):
    # the name says nothing about the member, and is another one after every restart
    return hashlib.sha256(_KEY + f"{cid}-{year}".encode()).hexdigest()[:32] + ".json"


def _publish(name, data):
    os.makedirs(PUBLIC_DIR, exist_ok=True)
    for old in os.listdir(PUBLIC_DIR):
        path = os.path.join(PUBLIC_DIR, old)
        if time.time() - os.path.getmtime(path) > 3600:
            os.remove(path)
    part = os.path.join(PUBLIC_DIR, name + ".part")
    with open(part, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(part, os.path.join(PUBLIC_DIR, name))


def start(cid, year, work, keep):
    """Runs `work()` in the background, hands the result to `keep` and puts it where the browser can fetch it. Returns the name of that file."""
    name = _file(cid, year)
    with _lock:
        if name in _busy or len(_busy) >= 30:
            return name
        _busy.add(name)

    def run():
        try:
            with _turns:
                data = work()
            if data is not None:
                keep(data)
                _publish(name, data)
        except Exception as e:
            error_log.note("wrapped traffic", e)
        finally:
            with _lock:
                _busy.discard(name)
    threading.Thread(target=run, daemon=True).start()
    return name
