"""Everything the Wrapped story (wrapped_story.html) needs to know about one member's year, and the page itself."""
import math
import re
from collections import Counter
from datetime import datetime, timezone
from html import escape

from flight_replay_view import _js, asset
from wrapped_view import error_reporter, fullscreen_script, tell_script
import wrapped_airlines
import wrapped_names
from wrapped_copy import lines_for, next_round
from wrapped_stats import build_wrapped
from wrapped_tags import ALL_TITLES, SKIES, deck, local_time, sky_of, titles_for

SITE = "vatscore-radar.streamlit.app"
# where the glass of the display is in the two rendered seat pictures (top left, top right, bottom right, bottom left; parts of the picture)
SEAT = {"land": {"w": 1920, "h": 1080, "c": [[.25032, .29753], [.69519, .30074], [.68134, .71427], [.25711, .74985]], "src": "seat_land.jpg"},
        "port": {"w": 720, "h": 1548, "c": [[.03581, .3398], [.95555, .34189], [.93421, .57294], [.05131, .57685]], "src": "seat_port.jpg"}}
# the radio callsign of some airlines says little to people who do not fly them
_OF_SKY = {"dawn": "at dawn", "day": "in daylight", "dusk": "at dusk", "night": "in the dark"}


def three_of(options):
    """The first three options in a neutral order, or nothing when the question would have no single right answer."""
    return sorted(options[:3], key=lambda o: o[0]) if len(options) > 2 and options[0][2] > options[1][2] else []


def middle_of(points):
    """The point of the globe a card looks at: the middle of its flights, not too close to a pole."""
    v = [0.0, 0.0, 0.0]
    for p in points:
        la, lo = math.radians(p["lat"]), math.radians(p["lon"])
        v = [v[0] + math.cos(la) * math.sin(lo), v[1] + math.sin(la), v[2] + math.cos(la) * math.cos(lo)]
    return round(max(-52, min(52, math.degrees(math.atan2(v[1], math.hypot(v[0], v[2]))))), 1), round(math.degrees(math.atan2(v[0], v[2])), 1)


def home_of(flights, airports):
    """(airport used most, sky most flown under, busiest local hour of that sky): decides which airport and which light the take-off gets.
    The hour is taken from inside the winning sky, so that the display, the colours of the map and the words all tell the same story."""
    visits = Counter(f["dep"] for f in flights if f["off"] and f["dep"] in airports) + Counter(f["arr"] for f in flights if f["landed"] and f["arr"] in airports)
    if not visits or not flights:
        return None, "dusk", 18
    skies = Counter(sky_of(f, airports) for f in flights)
    sky = max(SKIES, key=lambda k: skies[k])
    hours = Counter(local_time(f, airports).hour for f in flights if sky_of(f, airports) == sky)
    return min(visits, key=lambda c: (-visits[c], c)), sky, min(hours, key=lambda h: (-hours[h], h))


def build_story(cid, year, flights, atc, airports, scene, now, before=0, airline_name=lambda c: "", aircraft_name=lambda c: "", online=None, frozen=False):
    """The data of the page, or None for a year without a single completed flight between two known airports (the story is drawn from those).
    `now` is the last moment that counts; `frozen`: nothing will be added any more, so nothing is said about what could still come."""
    flown = [f for f in flights if f["nm"] > 1]
    if not flown:
        return None
    start, so_far = datetime(year, 1, 1, tzinfo=timezone.utc), year == now.year
    days = min((now - start).days + 1, 366) if so_far else (datetime(year + 1, 1, 1, tzinfo=timezone.utc) - start).days
    day = lambda f: round(max(0, (f["when"] - start).total_seconds() / 86400), 3)
    w = build_wrapped(flights, atc, airports, lambda c: airline_name(c) or wrapped_airlines.name(c), lambda c: wrapped_names.aircraft(c, aircraft_name(c)), online)
    called = wrapped_names.airports([a["icao"] for a in w["topAirports"]], airports)
    for a in w["topAirports"]:
        a["name"] = called[a["icao"]]
    n, home, longest = len(flights), w["topAirports"][0], max(flown, key=lambda f: f["nm"])
    top_aircraft, top_line = (w["aircraft"] or [None])[0], (w["airlines"] or [None])[0]
    ask_home = three_of([[a["icao"], escape(a["name"]), a["n"]] for a in w["topAirports"]])
    ask_aircraft = three_of([[a["code"], escape(a["name"]), a["n"]] for a in w["aircraft"]])

    def entry(f):
        place = airports.get(f["dep"], {})
        return {"cs": escape(f["callsign"]), "r": escape(f"{f['dep'] or '????'} to {f['arr'] or '????'}"), "y": day(f), "nm": round(f["nm"]), "s": sky_of(f, airports), "la": place.get("lat", 45), "lo": place.get("lon", 20)}

    lines = [{**entry(f), "a": [round(airports[f["dep"]][k], 2) for k in ("lat", "lon")], "b": [round(airports[f["arr"]][k], 2) for k in ("lat", "lon")], "long": f is longest, "home": home["icao"] in (f["dep"], f["arr"]),
              "ac": escape(f["ac"]), "dur": f"{int(f['minutes']) // 60}h {int(f['minutes']) % 60:02d}m", "ac1": bool(top_aircraft) and f["ac"] == top_aircraft["code"],
              "al1": bool(top_line) and f["callsign"][:3] == top_line["code"] and f["callsign"][3:4].isdigit(),
              "q": next((i + 1 for i, o in enumerate(ask_aircraft) if o[0] == f["ac"]), 0) + 4 * sum(2 ** i for i, o in enumerate(ask_home) if o[0] in (f["dep"], f["arr"]))} for f in flown]

    titles = titles_for(flights, w, airports, now if so_far else None)
    at = {id(f): i for i, f in enumerate(flown)}
    cards = []
    for t in deck(titles["earned"]):
        chosen = [at[id(flights[i])] for i in t["flights"] if id(flights[i]) in at] or list(range(len(flown)))
        cards.append([t["title"], escape(t["reason"]), chosen, *middle_of([airports[flown[i][e]] for i in chosen for e in ("dep", "arr")]), t["reason"], t["colours"]])
    going = so_far and not frozen
    near = titles["near"] if going or titles["near"] and titles["near"]["left"] <= 5 else None

    skies = Counter(sky_of(f, airports) for f in flights)
    share = lambda k: k / n
    round_ = next_round(n)
    _top, sky, hour = home_of(flights, airports)
    facts = {
        "n": n, "before": before, "soFar": going, "every": max(1, round(days / n)), "types": w["aircraftTypes"], "airports": w["airports"], "titles": titles["count"], "shown": len(cards), "toRound": round_ - n, "round": round_,
        "lines": len({f["callsign"][:3] for f in flights if f["callsign"][3:4].isdigit()}), "sky": sky, "skyPct": round(100 * share(skies[sky])), "hour": f"{hour:02d}:00",
        "missingSky": next((_OF_SKY[k] for k in ("dawn", "night", "dusk", "day") if not skies[k]), "") if n >= 8 else "", "equator": sum(airports[f["dep"]]["lat"] * airports[f["arr"]]["lat"] < 0 for f in flown),
        "longNm": round(longest["nm"]), "longRoute": f"{longest['dep']} to {longest['arr']}", "longDate": f"{longest['when'].day} {longest['when']:%B}", "longTime": lines[flown.index(longest)]["dur"] if longest["minutes"] else "",
        "longAc": longest["ac"] or "aircraft", "longCs": longest["callsign"], "homeName": home["name"], "homeN": home["n"], "homeShare": home["n"] / max(1, sum(bool(f["off"]) + bool(f["landed"]) for f in flights)),
    }
    if top_aircraft:
        facts.update(acName=top_aircraft["name"], acN=top_aircraft["n"], acShare=share(top_aircraft["n"]), acPct=round(100 * share(top_aircraft["n"])))
    if top_line:
        facts.update(alCode=top_line["code"], alN=top_line["n"], alShare=share(top_line["n"]))
    words = lines_for(facts, f"{cid}-{year}")
    words = {k: v if k == "replies" else [escape(x) for x in v] if isinstance(v, list) and k not in ("reaction", "ready") else escape(v) if isinstance(v, str) else v for k, v in words.items()}

    landed = [f for f in flown if f["landed"]]
    last = max(landed or flown, key=lambda f: f["landed"] or f["when"])
    end = airports[last["arr"]]
    scene_home = airports.get(scene["icao"], {}) if scene else airports[home["icao"]]
    named = lambda items: [[i["code"], escape(i["name"]), i["n"]] for i in items]
    return {
        "site": SITE, "online": bool(online), "lineLight": wrapped_airlines.light(top_line["code"], cid) if top_line else None, "cid": str(cid), "year": year, "soFar": going, "until": f"{now.day} {now:%B %Y}" if frozen else "", "days": days, "n": n, "nm": w["nm"], "atc": None, "atcHours": round(w["atc"]["minutes"] / 60, 2), "hours": round(w["minutes"] / 60, 2), "flights": lines, "log": [entry(f) for f in flights],
        "fleet": named(w["aircraft"]), "lines": named(w["airlines"]), "homes": [[a["icao"], escape(a["name"]), a["n"]] for a in w["topAirports"]], "opts": ask_home, "acq": ask_aircraft,
        "home": home["icao"], "homeName": escape(home["name"]), "homeN": home["n"], "homeLL": [airports[home["icao"]]["lat"], airports[home["icao"]]["lon"]],
        "end": {"icao": last["arr"], "city": escape(wrapped_names.city(last["arr"], end)), "y": day(last), "ll": [end["lat"], end["lon"]]},
        "tags": cards, "titles": titles["count"], "all": ALL_TITLES, "copy": words,
        "near": near and {"title": near["title"], "text": (f"{near['left']} {near['unit']} short" if near["left"] > 1 else "One short") if not going else "One more to go" if near["left"] == 1 else f"{near['left']} more {near['unit']} to go", "colours": near["colours"]},
        "scene": scene, "sceneCity": wrapped_names.city(scene["icao"] if scene else home["icao"], scene_home), "hour": hour, "sky": sky,
    }


def story_document(story):
    """One self-contained page; pictures, sounds and the world map are loaded from static/wrapped."""
    parts = {"DATA": _js(story), "SEAT": _js(SEAT), "SCENE": asset("wrapped_scene.js"), "FULLSCREEN": error_reporter("Wrapped story") + fullscreen_script() + tell_script()}
    return re.sub(r"/\*(DATA|SEAT|SCENE|FULLSCREEN)\*/", lambda m: parts[m.group(1)], asset("wrapped_story.html"))
