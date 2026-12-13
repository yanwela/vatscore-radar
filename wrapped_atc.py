"""The controller's part of the story: hours by position, the position held most and the longest session."""
import random
import re
from collections import Counter, defaultdict

import wrapped_names

ROLES = {"DEL": "Delivery", "GND": "Ground", "TWR": "Tower", "APP": "Approach", "DEP": "Departure", "CTR": "Control", "FSS": "Radio"}
RATINGS = {2: "S1", 3: "S2", 4: "S3", 5: "C1", 6: "C2", 7: "C3", 8: "I1", 9: "I2", 10: "I3"}
OBSERVER = 1
MOVED = {"IST": "LTFM"}
# the light behind the page follows the rating: student 1 to 3, then the enroute ratings
LIGHT = {2: [.05, .62, .30], 3: [.03, .42, 1.15], 4: [.55, .18, 1.25], 5: [1.15, .42, .04], 6: [1.15, .42, .04], 7: [1.15, .42, .04]}
TOTAL = ["{sessions} on frequency this year.", "That is {sessions} with a headset on.", "{sessions} of other people asking you for things."]
TOTAL_RATED = ["{sessions} on frequency, with {rating} on your badge.", "That is {sessions} with a headset on, {rating}.", "{sessions} on frequency. {rating} suits you."]
PLACE = ["{n} of your {sessions} were here, more than anywhere else.", "You came back to this one {n} times out of {all}.", "{n} out of {sessions}. They know your voice by now."]
PLACE_ONLY = ["The only position you opened, and you opened it {times}.", "One position all year. Why change a good thing?"]
TRACKED = ["That many targets with your initials on them, over the whole year.", "Aircraft you tracked this year, {perHour} for every hour on radar.", "Every one of them was yours for a while."]
SQUAWKS = ["Squawk codes you gave out this year.", "Squawk codes from you. Somebody has to read them back."]
LONGEST = ["Your longest session, {position} on {date}.", "{position} on {date}, your longest session of the year.", "{position}, {date}. Nothing you opened stayed open longer."]


def parts_of(callsign):
    bits = callsign.upper().split("_")
    return bits[:-1], bits[-1]


def clock(minutes):
    h, m = divmod(round(minutes), 60)
    return f"{h} h {m} min" if h and m else f"{h} {'hour' if h == 1 else 'hours'}" if h else f"{m} min"


def _span(minutes):
    return f"{round(minutes / 60):,} h" if minutes >= 90 else f"{round(minutes)} min"


def field_of(prefix, airports, keys):
    """The airport behind a callsign prefix. VATSpy still has IST at the old Istanbul airport."""
    return prefix if prefix in airports else next((a for a in (MOVED.get(prefix), *keys.get(prefix, [])) if a in airports), None)


def usable(sessions):
    """Sessions on a real position, without the ones statsim.net never saw the end of."""
    return [s for s in sessions if parts_of(s["callsign"])[1] in ROLES and parts_of(s["callsign"])[0] and 0 < s["minutes"] <= 1440]


def spotter(known, airports, keys, area):
    """A function callsign -> (place, position, [lat, lon] or None) that names the positions of these sessions so that they can be told apart."""
    field = {p: field_of(p, airports, keys) for p, r in {(parts_of(s["callsign"])[0][0], parts_of(s["callsign"])[1]) for s in known} if r not in ("CTR", "FSS")}
    called = wrapped_names.airports(sorted({a for a in field.values() if a}), airports)

    def spot(callsign):
        bits, role = parts_of(callsign)
        if role in ("CTR", "FSS"):
            found = area(bits)
            name = re.sub(r"\b(FIR|UIR|ACC|ARTCC|Control|Center|Centre|Radio|Oceanic)\b", "", found[0]).strip(" -/") if found else ""
            word = "Center" if bits[0].startswith("K") or (found and 24 < found[1] < 50 and -126 < found[2] < -66) else ROLES[role]
            return name or bits[0], word, list(found[1:]) if found else None
        a = field.get(bits[0])
        return called.get(a, bits[0]), ROLES[role], [airports[a]["lat"], airports[a]["lon"]] if a else None

    return spot


def controller(sessions, rating, airports, keys, area, seed):
    """None for observers and for a year with less than half an hour on frequency. `keys`: callsign prefix -> airports,
    `area(parts)` -> (name, lat, lon) of an airspace, or None; both may know nothing about a position, then it goes by its callsign."""
    known = usable(sessions)
    total = sum(s["minutes"] for s in known)
    if rating is not None and rating <= OBSERVER or total < 30:
        return None
    by_role, by_place = defaultdict(float), Counter()
    for s in known:
        bits, role = parts_of(s["callsign"])
        by_role[role] += s["minutes"]
        by_place[bits[0], role] += 1
    spot = spotter(known, airports, keys, area)
    (prefix, role), _ = min(by_place.items(), key=lambda kv: (-kv[1], kv[0]))
    here = [s for s in known if (parts_of(s["callsign"])[0][0], parts_of(s["callsign"])[1]) == (prefix, role)]
    place, word, where = spot(Counter(s["callsign"] for s in here).most_common(1)[0][0])
    top = max(known, key=lambda s: s["minutes"])
    far, far_word, _ = spot(top["callsign"])
    count = lambda n: f"{n:,} {'session' if n == 1 else 'sessions'}"
    facts = {"sessions": count(len(known)), "all": f"{len(known):,}", "n": len(here), "times": "once" if len(here) == 1 else "twice" if len(here) == 2 else f"{len(here)} times",
             "rating": RATINGS.get(rating, ""), "position": f"{far} {far_word}", "date": f"{top['on'].day} {top['on']:%B}"}
    say = lambda name, lines: random.Random(f"{seed}-atc-{name}").choice(lines).format(**facts)
    tracked, squawks = sum(s.get("tracked", 0) for s in known), sum(s.get("squawks", 0) for s in known)
    radar = sum(m for r, m in by_role.items() if r in ("APP", "DEP", "CTR", "FSS")) / 60
    facts["perHour"] = f"{tracked / max(1, radar):.0f}"
    # tower and ground do not track anybody: there the codes say more
    work = [[f"{tracked:,}", "aircraft"], say("tracked", TRACKED if tracked >= 2 * radar else [TRACKED[0], TRACKED[2]])] if tracked >= 30 else [[f"{squawks:,}", "squawks"], say("squawks", SQUAWKS)] if squawks >= 20 else None
    ranked = sorted(by_role.items(), key=lambda kv: (-kv[1], kv[0]))
    hours = round(total / 60)
    return {
        "total": [f"{hours:,}", "hour" if hours == 1 else "hours"] if total >= 90 else [f"{round(total)}", "minutes"], "totalText": say("total", TOTAL_RATED if facts["rating"] else TOTAL),
        "place": [place, word], "key": [prefix, role], "at": where, "placeText": say("place", PLACE if len(by_place) > 1 else PLACE_ONLY),
        "work": work[0] if work else None, "workText": work[1] if work else "", "longest": [clock(top["minutes"])], "longestText": say("longest", LONGEST),
        "roles": [[r, ROLES[r], round(m, 1), _span(m)] for r, m in ranked[:5]], "light": LIGHT.get(rating, LIGHT[5] if rating else [.05, .50, .62]),
    }
