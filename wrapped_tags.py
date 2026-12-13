"""Wrapped titles ("The Explorer"): every rule that fits earns a title, and each one carries the numbers and the flights that earned it."""
import math
from collections import Counter
from datetime import timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

SKIES = ("dawn", "day", "dusk", "night")
CARGO = {"FDX", "UPS", "GTI", "CLX", "GEC", "BOX", "ABW", "CKS", "BCS", "DHK", "DHX", "PAC", "ABX", "ATN", "CAO", "NCA", "MPH", "TAY", "SQC", "ICL", "LCO", "SOO", "CKK"}
HEAVY = ("B74", "B76", "B77", "B78", "A30", "A31", "A33", "A34", "A35", "A38", "MD11", "DC10", "L101", "IL96", "IL86", "A124", "A225", "B703", "CONC")
LIGHT = ("C15", "C17", "C18", "C20", "C21", "P28", "PA", "SR2", "S22", "DA2", "DA4", "DA6", "DV20", "BE3", "BE5", "M20", "DR40", "TOBA", "TB2", "J3", "PC6", "DHC2")
PROPS = ("AT4", "AT7", "DH8", "SF34", "SB20", "E120", "B190", "F50", "JS", "D328", "L410", "AN2", "C130", "C30J")
HELIS = ("R22", "R44", "R66", "H125", "H135", "H145", "EC", "AS", "B06", "B407", "B412", "S76", "S92", "UH", "A109", "A139", "AW")
AIRBUS = ("A30", "A31", "A32", "A33", "A34", "A35", "A38", "A19N", "A20N", "A21N", "BCS")
BOEING = ("B7", "B3")

# title -> colours of its window (deep, main, light). Titles about the same thing share a family of colours.
PALETTES = {
    "dawn": ("#4a1030", "#ff5f86", "#ffd2a0"), "day": ("#0b3f7a", "#2fa0ff", "#d8f3ff"), "dusk": ("#25106b", "#ff3d8b", "#ffb45e"), "night": ("#050a35", "#3548e8", "#a9b8ff"),
    "ocean": ("#003a52", "#00aed0", "#c8ffdf"), "polar": ("#06304a", "#35d6c8", "#eafff6"), "cargo": ("#3b0b2c", "#ff5a1c", "#ffd447"), "green": ("#0a3a22", "#2fbf5c", "#f6ff94"),
    "teal": ("#053c46", "#12c6a0", "#ecff70"), "ruby": ("#56082a", "#f0284f", "#ffb3c8"), "cobalt": ("#07125c", "#2b63ff", "#92f4ff"), "violet": ("#2c0f78", "#8a52ff", "#ffc0f0"),
    "ember": ("#4b1500", "#ff7a1a", "#ffe9a8"), "magenta": ("#2a0a52", "#d13bff", "#8fe9ff"), "steel": ("#1b2433", "#6f8fb8", "#e6f1ff"), "gold": ("#3a2600", "#e0a100", "#fff3b0"),
    "cherry": ("#4a0038", "#ff2f6e", "#ff9d3c"), "forest": ("#14301a", "#6aa83a", "#f3ffc4"), "ink": ("#12081f", "#7a2bd6", "#ff8a5c"),
}
TITLES = {
    # who you are
    "The Controller": "green", "The Long Hauler": "cobalt", "The Commuter": "steel", "The Explorer": "dusk", "The Local": "forest", "The Freight Runner": "cargo", "The Loyalist": "ruby",
    "The Short Hopper": "teal", "The Stick and Rudder": "forest", "The Night Owl": "night", "The Sunset Chaser": "dusk", "The Early Bird": "dawn", "The Daywalker": "day", "The Heavyweight": "steel",
    # how far
    "The Iron Bladder": "ember", "The Marathoner": "cobalt", "The Earth Lapper": "violet", "The Six Figures": "gold", "The Ocean Regular": "ocean", "The Polar Explorer": "polar", "The Line Crosser": "ember",
    "The Time Traveller": "magenta", "The Red Eye": "night", "The Puddle Jumper": "ocean", "The Lunch Break": "gold",
    # where
    "The World Tour": "violet", "The Passport Filler": "ruby", "The Border Crosser": "teal", "The Homelander": "cherry", "The Homebody": "ember", "The Shuttle": "steel", "The Mountain Goat": "forest", "The Submariner": "ocean",
    # what
    "The Supersonic": "gold", "The Jumbo Fan": "day", "The Super Pilot": "violet", "The Triple Seven": "cobalt", "The Propeller Head": "green", "The Hoverer": "teal", "The Sidestick": "day", "The Yoke": "cobalt",
    "The Shapeshifter": "teal", "The One of a Kind": "magenta", "The Company Pilot": "ruby", "The Freelancer": "magenta",
    # when and how often
    "The Centurion": "gold", "The Double Shift": "cherry", "The Unstoppable": "cherry", "The Quick Turn": "ember", "The Boomerang": "ember", "The Season Ticket": "green", "The Comeback": "dawn",
    "The Weekend Warrior": "cherry", "The Weekender": "dusk", "The Weekday Regular": "steel", "The Winter Flyer": "polar", "The Summer Flyer": "gold",
    "The First Out": "gold", "The Black Cat": "ink", "The Haunted Flight": "ink", "The Safe Hands": "green",
    # on the scope
    "The Double Agent": "green", "The Ground Boss": "forest", "The Tower of Power": "ruby", "The Approach Artist": "violet", "The Big Picture": "night", "The Clearance Machine": "day",
    # when nothing else fits
    "The All-Rounder": "dusk", "The Weekend Flyer": "dawn", "The First Solo": "dawn",
    # true for anybody who flew: they fill the deck of a small year
    "The Opening Act": "dawn", "The Captain": "cobalt", "The Regular": "ember", "The Navigator": "ocean", "The Timekeeper": "violet", "The Sky Painter": "dusk", "The Voice": "green", "The Night Shift": "night",
}
ALL_TITLES = list(TITLES)
SHOWN = 6  # everybody gets this many cards; the other titles are only counted


def local_time(flight, airports, end="dep"):
    """The moment of take-off (or landing) in the local time of that airport; by longitude when its time zone is unknown."""
    place = airports.get(flight[end]) or {}
    return _local(flight["when"] if end == "dep" else flight["landed"], place.get("tz") or "", place.get("lon", 0))


@lru_cache(maxsize=200000)
def _local(when, tz, lon):
    # asked for many times for every flight while the titles are worked out: once is enough
    try:
        return when.astimezone(ZoneInfo(tz))
    except Exception:
        return when + timedelta(hours=lon / 15)


def sky_of(flight, airports):
    hour = local_time(flight, airports).hour
    return "dawn" if 5 <= hour < 9 else "day" if 9 <= hour < 17 else "dusk" if 17 <= hour < 21 else "night"


def _atlantic(a, b):
    west, east = sorted((a, b), key=lambda p: p["lon"])
    return west["lat"] > 15 and east["lat"] > 30 and -130 < west["lon"] < -50 and -25 < east["lon"] < 60


def _top_latitude(a, b):
    """The highest latitude (north or south) a great circle between two airports touches."""
    (la1, lo1), (la2, lo2) = ((math.radians(p["lat"]), math.radians(p["lon"])) for p in (a, b))
    va, vb = ((math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)) for la, lo in ((la1, lo1), (la2, lo2)))
    best = 0
    for i in range(41):
        v = [x * (40 - i) + y * i for x, y in zip(va, vb)]
        best = max(best, abs(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1])))))
    return best


def _clock(t):
    return t.replace(tzinfo=None)


def titles_for(flights, wrapped, airports, until=None):
    """{"earned": [{title, reason, flights, colours}], "near": {title, left, unit} or None}. `flights` in each title are indexes into `flights`;
    an empty list means the title is about the whole year. `until`: the last day covered, for "every month so far"."""
    n, out, near = len(flights), [], []
    air, atc = wrapped["minutes"], wrapped["atc"]["minutes"]
    at = lambda f, e: airports.get(f[e]) or {}
    flown = [i for i, f in enumerate(flights) if f["nm"] > 0]
    average = sum(flights[i]["nm"] for i in flown) / len(flown) if flown else 0
    where = lambda test: [i for i, f in enumerate(flights) if test(f)]
    flew = lambda test: [i for i in flown if test(flights[i])]
    local = [local_time(f, airports) for f in flights]
    sky = {s: [i for i, f in enumerate(flights) if sky_of(f, airports) == s] for s in SKIES}
    lines = Counter(f["callsign"][:3] for f in flights if f["callsign"][3:4].isdigit())
    line, worn = lines.most_common(1)[0] if lines else ("", 0)
    kind, route, home, longest = ((wrapped[k] or [None])[0] if k != "longest" else wrapped[k] for k in ("aircraft", "routes", "topAirports", "longest"))
    visits = sum(bool(f["off"]) + bool(f["landed"]) for f in flights)
    enough = n >= 10  # a share of a handful of flights says nothing

    def add(title, fits, reason, chosen=()):
        if fits:
            out.append({"title": title, "reason": reason() if callable(reason) else reason, "flights": list(chosen), "colours": PALETTES[TITLES[title]]})

    def count(title, chosen, need, reason, unit="flights like that"):
        """a title for doing something often enough; when it was nearly enough, it becomes a promise for next year"""
        have = len(chosen)
        add(title, have >= need, reason, chosen)
        if need > have >= max(1, need * .5):
            near.append({"title": title, "left": need - have, "unit": unit, "share": have / need, "colours": PALETTES[TITLES[title]]})

    def share(title, chosen, part, reason):
        add(title, enough and len(chosen) / n >= part, reason, chosen)

    types = lambda prefixes: where(lambda f: f["ac"].startswith(prefixes))
    cargo, light, heavy = where(lambda f: f["callsign"][:3] in CARGO and f["callsign"][3:4].isdigit()), types(LIGHT), types(HEAVY)
    circuits = where(lambda f: f["dep"] and f["dep"] == f["arr"])

    add("The Controller", atc > air, lambda: f"{atc / 60:,.0f} hours on position against {air / 60:,.0f} as a pilot.")
    add("The Long Hauler", enough and average >= 2000, lambda: f"Your average flight was {average:,.0f} NM.", flew(lambda f: f["nm"] >= 2000))
    add("The Commuter", enough and route and route["n"] >= 5 and route["n"] / n >= .2, lambda: f"{route['dep']} to {route['arr']}, {route['n']} times.", flew(lambda f: (f["dep"], f["arr"]) == (route["dep"], route["arr"])))
    add("The Explorer", enough and wrapped["airports"] / n >= .5, lambda: f"{wrapped['airports']} different airports in {n} flights.")
    share("The Local", circuits, .5, lambda: f"{len(circuits)} of your {n} flights ended where they began.")
    add("The Freight Runner", len(cargo) >= 10, lambda: f"{len(cargo)} flights under a cargo callsign.", cargo)
    add("The Loyalist", enough and kind and kind["n"] / n >= .5, lambda: f"{kind['n']} of your {n} flights were in the {kind['code']}.", where(lambda f: kind and f["ac"] == kind["code"]))
    add("The Short Hopper", enough and 0 < average <= 400, lambda: f"Your average flight was just {average:,.0f} NM.")
    share("The Stick and Rudder", light, .4, lambda: f"{len(light)} flights in light aircraft.")
    share("The Night Owl", sky["night"], .35, lambda: f"{len(sky['night'])} departures in the dark.")
    share("The Sunset Chaser", sky["dusk"], .35, lambda: f"{len(sky['dusk'])} departures at dusk.")
    share("The Early Bird", sky["dawn"], .25, lambda: f"{len(sky['dawn'])} departures at dawn.")
    share("The Daywalker", sky["day"], .6, lambda: f"{len(sky['day'])} departures in full daylight.")
    share("The Heavyweight", heavy, .4, lambda: f"{len(heavy)} flights in widebodies.")

    # rare things first: they make the better cards
    fast = types(("CONC", "T144"))
    add("The Supersonic", fast, lambda: f"{len(fast)} {'flight' if len(fast) == 1 else 'flights'} in a Concorde or a Tu-144.", fast)
    polar = flew(lambda f: _top_latitude(at(f, "dep"), at(f, "arr")) >= 70)
    add("The Polar Explorer", polar, lambda: f"{len(polar)} {'route' if len(polar) == 1 else 'routes'} that passed beyond 70 degrees.", polar)
    back = flew(lambda f: f["minutes"] and f["off"] and _clock(local_time(f, airports, "arr")) < _clock(local_time(f, airports)))
    add("The Time Traveller", back, lambda: f"{len(back)} {'landing' if len(back) == 1 else 'landings'} earlier than the takeoff, on the local clocks.", back)
    top = max(flights, key=lambda f: f["minutes"], default=None)
    add("The Iron Bladder", top and top["minutes"] >= 720, lambda: f"{int(top['minutes'] // 60)}h {int(top['minutes'] % 60):02d}m in one seat.", where(lambda f: f is top))
    add("The Marathoner", longest and longest["nm"] >= 6000, lambda: f"{longest['nm']:,} NM in one go.", flew(lambda f: round(f["nm"]) == longest["nm"])[:1] if longest else ())
    count("The Ocean Regular", flew(lambda f: _atlantic(at(f, "dep"), at(f, "arr"))), 5, lambda: f"{len(flew(lambda f: _atlantic(at(f, 'dep'), at(f, 'arr'))))} Atlantic crossings.", "Atlantic crossings")
    equator = flew(lambda f: at(f, "dep")["lat"] * at(f, "arr")["lat"] < 0)
    count("The Line Crosser", equator, 3, lambda: f"{len(equator)} flights over the equator.", "flights over the equator")
    red = flew(lambda f: f["minutes"] >= 300 and sky_of(f, airports) == "night")
    count("The Red Eye", red, 3, lambda: f"{len(red)} long flights that left in the dark.", "long night departures")
    add("The World Tour", wrapped["countries"] >= 30, lambda: f"{wrapped['countries']} countries in one year.")
    add("The Passport Filler", 15 <= wrapped["countries"] < 30, lambda: f"{wrapped['countries']} countries stamped.")
    add("The Earth Lapper", wrapped["laps"] >= 3, lambda: f"{wrapped['laps']:.1f} times around the planet.")
    add("The Six Figures", wrapped["nm"] >= 100000, lambda: f"{wrapped['nm']:,} NM on the clock.")

    jumbo, supers, seven, prop, heli = types("B74"), types("A38"), types("B77"), types(PROPS), types(HELIS)
    count("The Jumbo Fan", jumbo, 3, lambda: f"{len(jumbo)} flights in a 747.", "flights in a 747")
    count("The Super Pilot", supers, 3, lambda: f"{len(supers)} flights in an A380.", "flights in an A380")
    count("The Triple Seven", seven, 7, lambda: f"{len(seven)} flights in a 777.", "flights in a 777")
    count("The Propeller Head", prop, 8, lambda: f"{len(prop)} flights behind turboprops.", "turboprop flights")
    count("The Hoverer", heli, 5, lambda: f"{len(heli)} helicopter flights.", "helicopter flights")
    share("The Sidestick", types(AIRBUS), .7, lambda: f"{len(types(AIRBUS))} of your {n} flights in an Airbus.")
    share("The Yoke", types(BOEING), .7, lambda: f"{len(types(BOEING))} of your {n} flights in a Boeing.")
    add("The Shapeshifter", wrapped["aircraftTypes"] >= 12, lambda: f"{wrapped['aircraftTypes']} aircraft types in one year.")

    high, low = flew(lambda f: max(at(f, "dep").get("elevation") or 0, at(f, "arr").get("elevation") or 0) >= 5000), flew(lambda f: min(at(f, "dep").get("elevation") or 0, at(f, "arr").get("elevation") or 0) < 0)
    count("The Mountain Goat", high, 5, lambda: f"{len(high)} flights to or from airports above 5,000 ft.", "flights to airports above 5,000 ft")
    count("The Submariner", low, 3, lambda: f"{len(low)} flights to or from airports below sea level.", "flights to airports below sea level")
    abroad = flew(lambda f: at(f, "dep").get("country") != at(f, "arr").get("country"))
    inland = [i for i in flown if i not in set(abroad) and flights[i]["dep"] != flights[i]["arr"]]
    share("The Border Crosser", abroad, .7, lambda: f"{len(abroad)} of your {n} flights crossed a border.")
    share("The Homelander", inland, .6, lambda: f"{len(inland)} of your {n} flights stayed in one country.")
    add("The Homebody", enough and home and home["n"] / visits >= .35, lambda: f"{home['n']} of your {visits} takeoffs and landings were at {home['icao']}.", flew(lambda f: home and home["icao"] in (f["dep"], f["arr"])))
    pairs = Counter(tuple(sorted((flights[i]["dep"], flights[i]["arr"]))) for i in flown if flights[i]["dep"] != flights[i]["arr"])
    pair, trips = pairs.most_common(1)[0] if pairs else (("", ""), 0)
    count("The Shuttle", flew(lambda f: tuple(sorted((f["dep"], f["arr"]))) == pair) if trips else [], 12, lambda: f"{trips} flights between {pair[0]} and {pair[1]}.", f"flights between {pair[0]} and {pair[1]}")

    nexts = list(zip(range(n), range(1, n)))
    returns = [j for i, j in nexts if flights[i]["dep"] == flights[j]["arr"] and flights[i]["arr"] == flights[j]["dep"] and flights[i]["dep"] != flights[i]["arr"]]
    turns = [j for i, j in nexts if flights[i]["landed"] and flights[j]["off"] and flights[i]["arr"] == flights[j]["dep"] and timedelta(0) <= flights[j]["off"] - flights[i]["landed"] <= timedelta(minutes=75)]
    count("The Boomerang", returns, 5, lambda: f"{len(returns)} times you flew straight back.", "return flights")
    count("The Quick Turn", turns, 5, lambda: f"{len(turns)} turnarounds in 75 minutes or less.", "quick turnarounds")
    hops, lunch = flew(lambda f: f["nm"] < 150 and f["dep"] != f["arr"]), where(lambda f: 0 < f["minutes"] <= 45)
    count("The Puddle Jumper", hops, 10, lambda: f"{len(hops)} hops of less than 150 NM.", "hops under 150 NM")
    count("The Lunch Break", lunch, 10, lambda: f"{len(lunch)} flights that took 45 minutes or less.", "flights of 45 minutes or less")
    own = where(lambda f: f["callsign"] and not f["callsign"][3:4].isdigit())
    count("The One of a Kind", own, 10, lambda: f"{len(own)} flights under a callsign of your own.", "flights under your own callsign")
    add("The Company Pilot", sum(lines.values()) >= 10 and worn / n >= .6, lambda: f"{worn} flights for {line}.", where(lambda f: f["callsign"][:3] == line))
    add("The Freelancer", len(lines) >= 8, lambda: f"{len(lines)} airlines on your logbook.")

    days = Counter(f["when"].date() for f in flights)
    busy = max(days.items(), key=lambda kv: kv[1], default=(None, 0))
    count("The Centurion", list(range(n)), 100, lambda: f"{n} flights in one year.", "flights")
    add("The Double Shift", busy[1] >= 3, lambda: f"{busy[1]} flights in a single day.", where(lambda f: f["when"].date() == busy[0]))
    add("The Unstoppable", wrapped["streak"] >= 5, lambda: f"{wrapped['streak']} days in a row.")
    last = until.month if until else 12
    add("The Season Ticket", last >= 6 and all(wrapped["months"][:last]), lambda: f"You flew in every one of {last} months." if last < 12 else "You flew in all twelve months.")
    gap = max(((b - a).days, b) for a, b in zip(sorted(days), sorted(days)[1:])) if len(days) > 1 else (0, None)
    add("The Comeback", gap[0] >= 45, lambda: f"{gap[0]} days away, and then you were back.", where(lambda f: f["when"].date() == gap[1]))
    weeks = Counter((t.isocalendar()[0], t.isocalendar()[1]) for t in local if t.weekday() >= 5)
    week = max(weeks.items(), key=lambda kv: kv[1], default=(None, 0))
    add("The Weekend Warrior", week[1] >= 5, lambda: f"{week[1]} flights in one weekend.", [i for i, t in enumerate(local) if t.weekday() >= 5 and t.isocalendar()[:2] == week[0]])
    weekend = [i for i, t in enumerate(local) if t.weekday() >= 5]
    share("The Weekender", weekend, .5, lambda: f"{len(weekend)} of your {n} flights on a weekend.")
    add("The Weekday Regular", enough and len(weekend) / n <= .15, lambda: f"Only {len(weekend)} of your {n} flights on a weekend.")
    winter, summer = (where(lambda f, m=m: f["when"].month in m) for m in ((12, 1, 2), (6, 7, 8)))
    share("The Winter Flyer", winter, .45, lambda: f"{len(winter)} flights between December and February.")
    share("The Summer Flyer", summer, .45, lambda: f"{len(summer)} flights between June and August.")
    for title, test, reason in (("The First Out", lambda t: (t.month, t.day) == (1, 1), "You were in the air on New Year's Day."), ("The Black Cat", lambda t: t.day == 13 and t.weekday() == 4, "You flew on a Friday the 13th."),
                                ("The Haunted Flight", lambda t: (t.month, t.day) == (10, 31), "You flew on Halloween.")):
        chosen = [i for i, t in enumerate(local) if test(t)]
        add(title, chosen, reason, chosen)
    landed = where(lambda f: f["landed"])
    add("The Safe Hands", n >= 20 and len(landed) / n >= .95, lambda: f"{len(landed)} of {n} flights seen all the way to the gate.")

    add("The Double Agent", enough and 600 <= atc <= air, lambda: f"{atc / 60:,.0f} hours behind the scope too.")
    roles = Counter()
    for p in wrapped["atc"]["positions"]:
        roles[p["callsign"].rsplit("_", 1)[-1]] += p["minutes"]
    for title, names, what in (("The Ground Boss", ("GND", "RMP"), "ground"), ("The Tower of Power", ("TWR",), "tower"), ("The Approach Artist", ("APP", "DEP"), "approach"), ("The Big Picture", ("CTR", "FSS"), "centre"), ("The Clearance Machine", ("DEL",), "delivery")):
        minutes = sum(roles[r] for r in names)
        add(title, minutes >= 600, lambda minutes=minutes, what=what: f"{minutes / 60:,.0f} hours on {what}.")

    if not out:
        if n == 1:
            add("The First Solo", True, "One flight, and it is on the map.", [0])
        elif enough:
            add("The All-Rounder", True, f"{n} flights and no single habit.")
        else:
            add("The Weekend Flyer", True, "A handful of flights, each one worth logging on for.")
    near.sort(key=lambda m: (-m["share"], m["left"]))
    count_ = len(out)

    # a small year still gets a full deck, made of things that are true for it
    if len(out) < SHOWN:
        first = flights[0] if flights else None
        add("The Opening Act", first and first["dep"] and first["arr"], lambda: f"{first['dep']} to {first['arr']} started your year on {first['when']:%d %B}.".replace(" 0", " "), [0])
        add("The Captain", kind and not any(t["title"] == "The Loyalist" for t in out), lambda: f"{kind['n']} {'flight' if kind['n'] == 1 else 'flights'} in the {kind['code']}, your most flown aircraft.", where(lambda f: kind and f["ac"] == kind["code"]))
        add("The Regular", home, lambda: f"{home['icao']} saw you {home['n']} {'time' if home['n'] == 1 else 'times'}, more than any other airport.", flew(lambda f: home and home["icao"] in (f["dep"], f["arr"])))
        add("The Navigator", longest, lambda: f"{longest['nm']:,} NM from {longest['dep']} to {longest['arr']}, your longest.", flew(lambda f: longest and round(f["nm"]) == longest["nm"])[:1])
        add("The Timekeeper", air >= 60, lambda: f"{air / 60:,.0f} {'hour' if round(air / 60) == 1 else 'hours'} as a pilot.")
        best = max(SKIES, key=lambda k: len(sky[k])) if flights else None
        add("The Sky Painter", best and sky[best], lambda: f"Most of your lines are the colour of {'daylight' if best == 'day' else best}.", sky[best] if best else ())
        sessions = wrapped["atc"]["sessions"]
        add("The Voice", sessions, lambda: f"{sessions} controller {'session' if sessions == 1 else 'sessions'} this year.")
        add("The Night Shift", atc >= 60, lambda: f"{atc / 60:,.0f} {'hour' if round(atc / 60) == 1 else 'hours'} on the scope.")
    return {"earned": out, "near": near[0] if near else None, "count": max(count_, min(len(out), SHOWN))}


_GROUPS = (("The Controller", "The Heavyweight"), ("The Iron Bladder", "The Lunch Break"), ("The World Tour", "The Submariner"), ("The Supersonic", "The Freelancer"), ("The Centurion", "The Safe Hands"), ("The Double Agent", "The Clearance Machine"))


def deck(earned, size=SHOWN):
    """The cards to show: the title that says most comes first, then one from each kind (distance, places, aircraft, habits, control), then the rest."""
    group = {t: g for g, (a, b) in enumerate(_GROUPS) for t in ALL_TITLES[ALL_TITLES.index(a):ALL_TITLES.index(b) + 1]}
    chosen, seen = earned[:1], {group.get(earned[0]["title"])} if earned else set()
    for t in earned[1:]:
        g = group.get(t["title"])
        if g is not None and g not in seen:
            seen.add(g)
            chosen.append(t)
    chosen += [t for t in earned if t not in chosen]
    return chosen[:size]
