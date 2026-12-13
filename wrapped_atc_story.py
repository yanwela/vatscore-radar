"""The story for members who controlled this year but did not fly. It is the same page: where a pilot has a line for every flight, a controller gets an
arc around the position for every session, as long as the session was: together they look like the range rings on a scope."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape

import wrapped_names
from wrapped_atc import ROLES, clock, controller, field_of, parts_of, spotter, usable
from wrapped_copy import atc_lines_for
from wrapped_stats import distance_nm, longest_streak
from wrapped_tags import PALETTES, SHOWN, SKIES, local_time, sky_of

# how far the outermost ring of a position lies from its centre, in degrees
REACH = {"DEL": 2.2, "GND": 2.8, "TWR": 3.5, "APP": 5.0, "DEP": 5.0, "CTR": 7.5, "FSS": 9.0}
TRACKS = 7  # at most about this many rings around one position, however many sessions there were
TITLES = {
    "The Controller": "green", "The Big Picture": "night", "The Approach Artist": "violet", "The Tower of Power": "ruby", "The Ground Boss": "forest", "The Clearance Machine": "day",
    "The Long Watch": "ember", "The Night Watch": "cobalt", "The Morning Shift": "dawn", "The Evening Rush": "dusk", "The Full Ladder": "teal", "The House Voice": "cherry", "The Relief Crew": "magenta",
    "The Hundred Club": "gold", "The Split Shift": "ink", "The Daily Driver": "ocean", "The Season Ticket": "steel", "The Opening Act": "dawn", "The Favourite": "cherry", "The Timekeeper": "violet", "The Voice": "polar",
    "The Longest One": "ember", "The Quick Opening": "gold",
}
_ROLE_TITLES = (("The Big Picture", ("CTR", "FSS"), "area control"), ("The Approach Artist", ("APP", "DEP"), "approach"), ("The Tower of Power", ("TWR",), "tower"), ("The Ground Boss", ("GND",), "ground"),
                ("The Clearance Machine", ("DEL",), "delivery"))


def _titles(rows, streak, months, called):
    """[(title, reason, sessions that earned it)], the most telling ones first. `rows` are the usable sessions in order of time."""
    n, total = len(rows), sum(r["minutes"] for r in rows)
    out, where = [], lambda test: [i for i, r in enumerate(rows) if test(r)]
    times = lambda k, one="session": f"{k:,} {one}{'' if k == 1 else 's'}"
    hours = lambda m: f"{m / 60:,.0f} {'hour' if round(m / 60) == 1 else 'hours'}" if m >= 60 else f"{m:.0f} minutes"

    def add(title, fits, reason, chosen=()):
        if fits and all(title != t[0] for t in out):
            out.append((title, reason(), list(chosen)))

    top = max(rows, key=lambda r: r["minutes"])
    spots, days, roles = Counter(r["key"] for r in rows), Counter(r["on"].date() for r in rows), {r["key"][1] for r in rows}
    best, often = min(spots.items(), key=lambda kv: (-kv[1], kv[0]))
    busy, most = min(days.items(), key=lambda kv: (-kv[1], kv[0]))
    skies = {s: where(lambda r, s=s: r["sky"] == s) for s in SKIES}
    add("The Controller", total >= 3000, lambda: f"{hours(total)} on frequency in one year.")
    for title, names, what in sorted(_ROLE_TITLES, key=lambda t: -sum(r["minutes"] for r in rows if r["key"][1] in t[1])):
        chosen = where(lambda r, names=names: r["key"][1] in names)
        minutes = sum(rows[i]["minutes"] for i in chosen)
        add(title, minutes >= 600, lambda minutes=minutes, what=what: f"{hours(minutes)} on {what}.", chosen)
    add("The Long Watch", top["minutes"] >= 300, lambda: f"{clock(top['minutes'])} in one session.", where(lambda r: r is top))
    add("The Full Ladder", len(roles) >= 4, lambda: f"{len(roles)} kinds of position in one year.")
    add("The Night Watch", n >= 10 and len(skies["night"]) / n >= .35, lambda: f"{times(len(skies['night']))} that started in the dark.", skies["night"])
    add("The Evening Rush", n >= 10 and len(skies["dusk"]) / n >= .45, lambda: f"{times(len(skies['dusk']))} that started between 17 and 21 local time.", skies["dusk"])
    add("The Morning Shift", n >= 10 and len(skies["dawn"]) / n >= .2, lambda: f"{times(len(skies['dawn']))} that started before 9 in the morning.", skies["dawn"])
    add("The House Voice", n >= 10 and often / n >= .5, lambda: f"{often} of your {n} sessions were {called[best]}.", where(lambda r: r["key"] == best))
    add("The Relief Crew", len(spots) >= 6, lambda: f"{len(spots)} different positions.")
    add("The Hundred Club", n >= 100, lambda: f"{times(n)} in one year.")
    add("The Split Shift", most >= 3, lambda: f"{times(most)} in a single day.", where(lambda r: r["on"].date() == busy))
    add("The Daily Driver", streak >= 5, lambda: f"{streak} days in a row.")
    add("The Season Ticket", len(months) >= 6 and all(months), lambda: f"You were on frequency in every one of {len(months)} months.")
    earned = len(out)
    # a small year still gets a full deck, made of things that are true for it
    if len(out) < SHOWN:
        add("The Opening Act", True, lambda: f"{called[rows[0]['key']]} opened your year on {rows[0]['on'].day} {rows[0]['on']:%B}.", [0])
        add("The Favourite", True, lambda: f"{called[best]}, {'once' if often == 1 else times(often, 'time')}.", where(lambda r: r["key"] == best))
        add("The Longest One", top["minutes"] < 300, lambda: f"{clock(top['minutes'])} on {called[top['key']]}.", where(lambda r: r is top))
        add("The Timekeeper", True, lambda: f"{hours(total)} on frequency.")
        add("The Voice", True, lambda: f"{times(n)} this year.")
        short = min(rows, key=lambda r: r["minutes"])
        add("The Quick Opening", n > 1, lambda: f"{clock(short['minutes'])} on {called[short['key']]}, your shortest.", where(lambda r: r is short))
        sky = max(SKIES, key=lambda s: len(skies[s]))
        add({"night": "The Night Watch", "dusk": "The Evening Rush", "dawn": "The Morning Shift", "day": "The Full Ladder"}[sky], sky != "day", lambda: f"{times(len(skies[sky]))} that started {'in the dark' if sky == 'night' else 'at ' + sky}.", skies[sky])
    return out[:SHOWN], max(earned, min(len(out), SHOWN))


def _arcs(minutes):
    """[(ring from the centre, start, length)] for sessions of these lengths; start and length are parts of a full turn."""
    turn, gap, out, track, at = max(240, sum(minutes) / (TRACKS - 1)), .012, [], 0, 0.0
    for m in minutes:
        part = max(.03, min(1 - gap, m / turn))
        if at + part > 1:
            track, at = track + 1, 0.0
        out.append((track, at, part))
        at += part + gap
    return out


def home_field(sessions, airports, keys):
    """The airport somebody controlled most: the one the story takes off from. None when all sessions were area control."""
    time = defaultdict(float)
    for s in usable(sessions):
        (prefix, *_), role = parts_of(s["callsign"])
        if role not in ("CTR", "FSS"):
            field = field_of(prefix, airports, keys)
            if field:
                time[field] += s["minutes"]
    return min(time, key=lambda a: (-time[a], a)) if time else None


def build_atc_story(cid, year, sessions, rating, airports, keys, area, scene, now, site, middle, three, frozen=False):
    """The data of the page, or None for a year that has nothing to show."""
    seed, page = f"{cid}-{year}", controller(sessions, rating, airports, keys, area, f"{cid}-{year}")
    if not page:
        return None
    start, so_far = datetime(year, 1, 1, tzinfo=timezone.utc), year == now.year
    days = min((now - start).days + 1, 366) if so_far else (datetime(year + 1, 1, 1, tzinfo=timezone.utc) - start).days
    rows, spot, spots = sorted(usable(sessions), key=lambda s: s["on"]), spotter(usable(sessions), airports, keys, area), {}
    for r in rows:
        bits, role = parts_of(r["callsign"])
        r["key"] = key = (bits[0], role)
        if key not in spots:
            name, word, at = spot(r["callsign"])
            # an airspace has no time zone of its own: the nearest airport lends one
            near = min(airports.values(), key=lambda a: distance_nm((a["lat"], a["lon"]), at)) if at else {}
            spots[key] = {"lines": [name, word], "name": f"{name} {word}", "at": at, "local": {"x": {"tz": near.get("tz"), "lon": at[1] if at else 0}}}
        r["sky"] = sky_of({"dep": "x", "when": r["on"]}, spots[key]["local"])
        r["hour"] = local_time({"dep": "x", "when": r["on"]}, spots[key]["local"]).hour
    shown = [r for r in rows if spots[r["key"]]["at"]]
    if not shown:
        return None
    n, total = len(rows), sum(r["minutes"] for r in rows)
    called, count = {k: v["name"] for k, v in spots.items()}, Counter(r["key"] for r in rows)
    code = lambda key: "_".join(key)
    ranked = sorted(count, key=lambda k: (-count[k], k))
    homes = [[escape(code(k)), escape(called[k]), count[k]] for k in ranked[:5]]
    quiz = three(homes)
    day = lambda r: round(max(0, (r["on"] - start).total_seconds() / 86400), 3)
    entry = lambda r: {"cs": escape(r["callsign"]), "r": clock(r["minutes"]), "y": day(r), "nm": 0, "min": round(r["minutes"]), "s": r["sky"]}
    rings, lies = [], {}
    for k in count:
        mine = [r for r in shown if r["key"] == k]
        arcs = _arcs([r["minutes"] for r in mine])
        step = REACH[k[1]] / max(4, arcs[-1][0] + 1) if arcs else 0
        lies.update({id(r): (round(step * (track + 1), 3), round(a + track * .19, 4), round(part, 4)) for r, (track, a, part) in zip(mine, arcs)})
    for r in shown:
        k = r["key"]
        at = [round(v, 2) for v in spots[k]["at"]]
        rings.append({**entry(r), "a": at, "b": at, "ring": lies[id(r)][0], "arc": lies[id(r)][1:], "long": False, "home": k == ranked[0], "ac1": False, "al1": False,
                      "q": 4 * sum(2 ** i for i, o in enumerate(quiz) if o[0] == escape(code(k)))})
    months = [sum(1 for r in rows if r["on"].month == m + 1) for m in range(now.month if so_far else 12)]
    earned, titles = _titles(rows, longest_streak([r["on"].date() for r in rows]), months, called)
    index, cards = {id(r): i for i, r in enumerate(shown)}, []
    for title, reason, chosen in earned:
        mine = [index[id(rows[i])] for i in chosen if id(rows[i]) in index] or list(range(len(shown)))
        cards.append([title, escape(reason), mine, *middle([{"lat": rings[i]["a"][0], "lon": rings[i]["a"][1]} for i in mine]), reason, PALETTES[TITLES[title]]])
    skies = Counter(r["sky"] for r in rows)
    sky = max(SKIES, key=lambda s: skies[s])
    hours = Counter(r["hour"] for r in rows if r["sky"] == sky)
    hour = min(hours, key=lambda h: (-hours[h], h))
    words = atc_lines_for({"n": n, "soFar": so_far and not frozen, "every": max(1, round(days / n)), "places": len(spots), "titles": titles, "shown": len(cards), "sky": sky, "skyPct": round(100 * skies[sky] / n), "hour": f"{hour:02d}:00"}, seed)
    home, first, last = home_field(sessions, airports, keys), shown[0], shown[-1]
    where = scene["icao"] if scene else home
    by_role = Counter()
    for r in rows:
        by_role[ROLES[r["key"][1]]] += r["minutes"]
    return {
        "onlyAtc": True, "site": site, "lineLight": None, "cid": str(cid), "year": year, "soFar": so_far and not frozen, "until": f"{now.day} {now:%B %Y}" if frozen else "", "days": days, "n": n, "nm": 0, "atc": {k: [escape(x) for x in v] if k in ("place", "total", "longest", "work", "key") and v else escape(v) if isinstance(v, str) else v for k, v in page.items()},
        "atcHours": round(total / 60, 2), "hours": round(total / 60, 2), "flights": rings, "log": [entry(r) for r in rows], "fleet": [], "lines": [], "homes": homes, "opts": quiz, "acq": [],
        "roles": [r for r, _ in by_role.most_common(5)], "places": len(spots), "home": homes[0][0], "homeName": homes[0][1], "homeN": homes[0][2], "homeLL": spots[ranked[0]]["at"] or rings[0]["a"], "field": home or "",
        "begin": [escape(x) for x in spots[first["key"]]["lines"]], "end": {"icao": escape(code(last["key"])), "lines": [escape(x) for x in spots[last["key"]]["lines"]], "city": escape(called[last["key"]]), "y": day(last), "ll": rings[-1]["a"]},
        "tags": cards, "titles": titles, "all": list(TITLES), "copy": words, "near": None, "scene": scene,
        "sceneCity": wrapped_names.city(where, airports.get(where, {})) if where else "", "hour": hour, "sky": sky,
    }
