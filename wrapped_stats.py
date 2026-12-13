import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

EARTH_NM = 21600
MAX_FLIGHT_MIN = 24 * 60  # a longer "flight" is a connection left running, not a flight
ATC_POSITIONS = {"DEL", "GND", "RMP", "TWR", "APP", "DEP", "CTR", "FSS"}  # leaves out _ATIS and _OBS connections
_AIRLINE_CALLSIGN = re.compile(r"^([A-Z]{3})\d")


def parse_time(value):
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def distance_nm(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3440.065 * 2 * math.asin(min(1.0, math.sqrt(h)))


def _text(value):
    return value.strip().upper() if isinstance(value, str) else ""


def clean_flights(raw, airports, since, until):
    """One row per flight that connected in [since, until). Minutes and distance need a recorded landing."""
    rows, seen = [], set()
    for f in raw:
        on = parse_time(f.get("loggedOn")) or parse_time(f.get("departed"))
        if on is None or not since <= on < until:
            continue
        key = f.get("id") or (f.get("callsign"), on)
        if key in seen:
            continue
        seen.add(key)
        dep, arr = _text(f.get("departure")), _text(f.get("destination"))
        off, landed = parse_time(f.get("departed")), parse_time(f.get("arrived"))
        a, b = airports.get(dep), airports.get(arr)
        nm = distance_nm((a["lat"], a["lon"]), (b["lat"], b["lon"])) if landed and a and b else 0
        # no take-off seen: the time since connecting is the next best, unless nobody could have flown that far in it (they reconnected on the way)
        minutes = (landed - (off or on)).total_seconds() / 60 if landed else 0
        # the same for a take-off seen too late: nothing but a Concorde is faster than 660 knots on average
        if nm > minutes * (22 if _text(f.get("aircraft")).startswith(("CONC", "T144")) else 11 if off else 10):
            minutes = 0
        rows.append({
            "dep": dep, "arr": arr, "callsign": _text(f.get("callsign")), "ac": _text(f.get("aircraft")).split("/")[0],
            "when": off or on, "off": off, "landed": landed, "minutes": minutes if 0 < minutes <= MAX_FLIGHT_MIN else 0,
            "nm": nm,
        })
    return sorted(rows, key=lambda r: r["when"])


def clean_atc(raw, since, until):
    rows, seen = [], set()
    for s in raw:
        on, off = parse_time(s.get("loggedOn")), parse_time(s.get("loggedOff"))
        callsign = _text(s.get("callsign"))
        key = s.get("id") or (callsign, on)
        if on is None or not since <= on < until or key in seen or callsign.split("_")[-1] not in ATC_POSITIONS:
            continue
        seen.add(key)
        rows.append({"callsign": callsign, "on": on, "minutes": max(0, (off - on).total_seconds() / 60) if off else 0, "tracked": s.get("tracked") or 0, "squawks": s.get("squawks") or 0})
    return rows


def longest_streak(days):
    best, run, previous = 0, 0, None
    for day in sorted(set(days)):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best, previous = max(best, run), day
    return best


def _top(counter, n):
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]  # ties by name, so a reload never reshuffles them


def pilot_type(flights, atc_minutes, airports, minutes):
    """(title, the numbers that earned it). The first rule that fits wins."""
    if atc_minutes > minutes:
        return "The Controller", f"{atc_minutes / 60:,.0f} hours on position against {minutes / 60:,.0f} as a pilot."
    flown = [f for f in flights if f["nm"] > 0]
    if len(flights) < 5:
        return "The Weekend Flyer", "A handful of flights, each one worth logging on for."
    local = sum(1 for f in flights if f["dep"] and f["dep"] == f["arr"])
    if local / len(flights) >= 0.5:
        return "The Local", f"{local} of your {len(flights)} flights ended where they began."
    if len(flown) < 5:
        return "The Free Spirit", f"{len(flights)} flights, and few of them followed a plan from A to B."
    average = sum(f["nm"] for f in flown) / len(flown)
    (route, route_n), = Counter((f["dep"], f["arr"]) for f in flown).most_common(1)
    types = Counter(f["ac"] for f in flights if f["ac"])
    if average >= 2000:
        return "The Long Hauler", f"Your average flight was {average:,.0f} NM."
    if route_n >= 5 and route_n / len(flown) >= 0.2:
        return "The Commuter", f"You flew {route[0]} to {route[1]} {route_n} times."
    if airports / len(flights) >= 0.5:
        return "The Explorer", f"{airports} different airports in {len(flights)} flights."
    if types and max(types.values()) / len(flights) >= 0.5:
        ac, n = _top(types, 1)[0]
        return "The Type Specialist", f"{n} of your {len(flights)} flights were in the {ac}."
    if average <= 400:
        return "The Short Hopper", f"Your average flight was just {average:,.0f} NM."
    return "The All-Rounder", f"{len(types)} aircraft types and {airports} airports, with no single habit."


def build_wrapped(flights, atc, airports, airline_name=lambda code: "", aircraft_name=lambda code: "", online=None):
    """`online`: minutes as a pilot according to VATSIM. Without it the hours are those of the flights whose landing was recorded."""
    visits, lines = Counter(), Counter()
    for f in flights:
        if f["off"] and f["dep"] in airports:
            visits[f["dep"]] += 1
        if f["landed"] and f["arr"] in airports:
            visits[f["arr"]] += 1
        m = _AIRLINE_CALLSIGN.match(f["callsign"])
        if m:
            lines[m.group(1)] += 1
    flown = [f for f in flights if f["nm"] > 0]
    routes = Counter((f["dep"], f["arr"]) for f in flown)
    types = Counter(f["ac"] for f in flights if f["ac"] and f["ac"] != "ZZZZ")
    months, hours = [0] * 12, [0] * 24
    for f in flights:
        months[f["when"].month - 1] += 1
        hours[f["when"].hour] += 1
    days = Counter(f["when"].date() for f in flights)
    nm, minutes = sum(f["nm"] for f in flown), online or sum(f["minutes"] for f in flights)
    longest = max(flown, key=lambda f: f["nm"], default=None)
    positions = defaultdict(float)
    for s in atc:
        positions[s["callsign"]] += s["minutes"]
    atc_minutes = sum(positions.values())
    used = {code for pair in routes for code in pair} | set(visits)
    busiest = min(days.items(), key=lambda kv: (-kv[1], kv[0]), default=None)
    title, reason = pilot_type(flights, atc_minutes, len(visits), minutes)
    return {
        "flights": len(flights), "completed": len(flown), "minutes": round(minutes), "nm": round(nm), "laps": round(nm / EARTH_NM, 2),
        "airports": len(visits), "countries": len({airports[c]["country"] for c in visits if airports[c].get("country")}),
        "topAirports": [{"icao": c, "name": airports[c].get("city") or airports[c].get("name") or "", "n": n} for c, n in _top(visits, 5)],
        "routes": [{"dep": d, "arr": a, "n": n} for (d, a), n in _top(routes, 300)],
        "coords": {c: [round(airports[c]["lat"], 2), round(airports[c]["lon"], 2)] for c in sorted(used)},
        "aircraft": [{"code": c, "name": aircraft_name(c), "n": n} for c, n in _top(types, 5)], "aircraftTypes": len(types),
        "airlines": [{"code": c, "name": airline_name(c), "n": n} for c, n in _top(lines, 5)],
        "longest": longest and {"dep": longest["dep"], "arr": longest["arr"], "nm": round(longest["nm"]), "minutes": round(longest["minutes"]),
                                "ac": longest["ac"], "date": longest["when"].date().isoformat()},
        "months": months, "hours": hours, "streak": longest_streak(days),
        "busiestDay": busiest and {"date": busiest[0].isoformat(), "n": busiest[1]},
        "atc": {"sessions": len(atc), "minutes": round(atc_minutes), "positions": [{"callsign": c, "minutes": round(m)} for c, m in _top(positions, 5)]},
        "type": {"title": title, "reason": reason},
    }


def world_dots(airports, step=2.0):
    """The world drawn by its airports: one dot per grid cell that has any."""
    cells = {(math.floor(a["lat"] / step), math.floor(a["lon"] / step)) for a in airports.values()}
    return [[round((la + .5) * step, 1), round((lo + .5) * step, 1)] for la, lo in sorted(cells)]
