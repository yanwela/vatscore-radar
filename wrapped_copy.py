"""What Wrapped says. Every line has several versions; the year decides which ones fit, the CID decides between those, so a member always
sees the same words for the same year. Lines that answer a guess are sent as lists by outcome and picked in the browser."""
import random

# a headline is a list of lines; everything else is one sentence. {name} is filled from `facts`.
REACTION = [
    (lambda f: f["before"] and f["n"] >= f["before"] * 2 and f["n"] >= 20, [["Last year it", "was only {before}."], ["That's twice", "last year."]]),
    (lambda f: f["n"] >= 365, [["That's one for", "every single day."], ["Do you ever", "touch the ground?"]]),
    (lambda f: f["n"] >= 200, [["Wow, that's", "a full time job."], ["Wow, do you", "ever land?"], ["Your chair", "deserves miles."]]),
    (lambda f: f["n"] >= 75, [["Wow, that's", "amazing."], ["Wow, you were", "busy up there."], ["Wow, that's", "a proper logbook."]]),
    (lambda f: f["n"] >= 25, [["That's a", "great year."], ["That's one every", "{every} days."], ["You really did", "get around."]]),
    (lambda f: f["n"] >= 8, [["You picked", "your moments."], ["Every one of", "them counts."]]),
    (lambda f: f["n"] >= 2, [["Short list,", "good stories."], ["Every one of", "them counts."]]),
    (lambda f: True, [["One is all", "it takes."]]),
]
READY = [(lambda f: True, [["Ready for", "one more?"], ["Got time for", "one more?"], ["Shall we", "go again?"]])]
ASK_HOURS = [(lambda f: True, ["How many pilot hours did you log this year? Drag to guess.", "All those flights add up. Drag to guess your hours.", "Your chair knows the answer. How many hours? Drag to guess."])]
ASK_AIRCRAFT = [(lambda f: f["types"] >= 10, ["You flew {types} types. Only one of them was the favourite.", "{types} different cockpits, and one you could not leave alone."]),
                (lambda f: True, ["One of these took you up more than the others.", "You had a favourite. Do you know which?"])]
ASK_HOME = [(lambda f: f["airports"] >= 40, ["{airports} airports, and one that kept pulling you back.", "You have been to {airports} airports. One of them knows you by name."]),
            (lambda f: True, ["One airport saw you more than any other this year.", "There is one place you always end up."])]
AIRCRAFT = [(lambda f: f["acN"] == 1 and f["n"] == 1, ["Your one flight was in the {acName}.", "One flight, and the {acName} got it."]),
            (lambda f: f["acN"] == 1, ["The {acName}, for one of your {n} flights."]),
            (lambda f: f["acShare"] >= .6, ["The {acName} was on {acN} of your {n} flights. You two should talk.", "{acN} of {n} flights in the {acName}. That is commitment."]),
            (lambda f: f["acShare"] >= .3, ["You kept coming back to the {acName}, for {acN} of your {n} flights.", "You flew the {acName} {acN} times, {acPct}% of your year."]),
            (lambda f: True, ["The {acName} won with {acN} flights, but you were looking around.", "{acN} flights in the {acName}, just ahead of everything else you tried."])]
AIRLINE = [(lambda f: f["alN"] == 1 and f["n"] == 1, ["Your one flight was as {alCode}. The uniform suits you."]),
           (lambda f: f["alN"] == 1, ["{alCode} got one of your {n} flights."]),
           (lambda f: f["alShare"] >= .6, ["{alN} of your {n} flights as {alCode}. They should put you on the payroll.", "You wore the {alCode} callsign {alN} times. The uniform suits you."]),
           (lambda f: f["lines"] >= 8, ["You flew for {lines} airlines, but {alCode} got you {alN} times.", "{lines} airlines on your logbook, and {alCode} leads with {alN} flights."]),
           (lambda f: True, ["You wore the {alCode} callsign {alN} times, more than any other.", "{alN} flights as {alCode}, more than for anyone else."])]
SKY = [(lambda f: f["sky"] == "night", ["{skyPct}% of your departures. Mostly around {hour}, when the runway lights know you well.", "{skyPct}% of your departures left in the dark, so your map is blue. Most often around {hour}."]),
       (lambda f: f["sky"] == "dusk", ["{skyPct}% of your departures. You chased the sun and painted the map orange, mostly around {hour}.", "{skyPct}% of your departures, mostly around {hour}, right when the sky looks best."]),
       (lambda f: f["sky"] == "dawn", ["{skyPct}% of your departures. Coffee first, then pushback around {hour}.", "{skyPct}% of your departures, mostly around {hour}, before most people were awake."]),
       (lambda f: True, ["{skyPct}% of your departures, so that is the colour of your year. Most often around {hour}.", "{skyPct}% of your departures had the sun up, most often around {hour}."])]
LONGEST = [(lambda f: not f["longTime"], ["Your longest flight: {longRoute} on {longDate} in the {longAc}.", "{longRoute} on {longDate} in the {longAc} was as far as you went."]),
           (lambda f: f["longNm"] >= 7000, ["{longRoute} on {longDate}. {longTime} in the {longAc}, and the snacks ran out long before landing.", "{longRoute} on {longDate}, {longTime} in the {longAc}. There is not much further to go on this planet."]),
           (lambda f: f["longNm"] >= 4000, ["Your longest flight: {longRoute} on {longDate}, {longTime} in the {longAc} as {longCs}.", "{longRoute} on {longDate}. {longTime} in the {longAc}, and you stayed for the landing."]),
           (lambda f: f["longNm"] >= 1200, ["Your longest flight: {longRoute} on {longDate}, {longTime} in the {longAc}.", "{longRoute} on {longDate} was as far as you went, {longTime} in the {longAc}."]),
           (lambda f: True, ["{longRoute} on {longDate}. You like to keep things close.", "Your longest flight: {longRoute} on {longDate}. The long hauls can wait."])]
HOME = [(lambda f: f["homeN"] == 1, ["One takeoff or landing at {homeName}, and the tower still remembers you."]),
        (lambda f: f["homeShare"] >= .35, ["{homeName} saw {homeN} of your takeoffs and landings. You could park there for free.", "{homeN} takeoffs and landings at {homeName}. The tower knows your voice."]),
        (lambda f: True, ["{homeName} saw {homeN} of your takeoffs and landings, more than any other airport.", "You kept finding your way back to {homeName}, {homeN} times."])]
TITLES = [(lambda f: f["titles"] > f["shown"], ["{titles} titles, here are {shown}", "{shown} of your {titles} titles"]),
          (lambda f: f["titles"] == 1, ["1 title earned"]), (lambda f: True, ["{titles} titles earned", "{titles} windows opened"])]
# the last line of the story looks at what is still missing
NEXT = [(lambda f: f["soFar"] and 0 < f["toRound"] <= max(3, f["n"] * .12), ["{toRound} more and this year reaches {round} flights.", "You are {toRound} short of {round} flights, and the year is not over."]),
        (lambda f: 0 < f["toRound"] <= max(3, f["n"] * .12), ["{toRound} more and it would have been {round} flights. See you up there.", "You are {toRound} short of {round} flights. Next year knows."]),
        (lambda f: f["missingSky"], ["You never took off {missingSky} this year. There is always the next one.", "Not one departure {missingSky}. Something to try next year."]),
        (lambda f: f["equator"] == 0, ["The other half of the planet is still waiting. You never crossed the equator.", "You stayed on one side of the equator. Next year, maybe."]),
        (lambda f: True, ["Next year starts with an empty map again.", "The map goes blank on 1 January. Bring a pen."])]
# answers to the guesses: {g} is the guess, {a} the answer with its unit ("121 hours"), both filled in the browser
# a reply is about the guess only: nothing here may sound like a fact about the flying (we have no data on go-arounds, for one)
REPLIES = {
    "spot": ["{a}, and you said {g}. Have you been keeping a logbook?", "{g}, exactly where you put it.", "{a}, and you said {g}. You know yourself too well."],
    "close": ["You said {g}, so close. It was {a}.", "{g} was a very good guess, it was {a}.", "You said {g}, only a short taxi away from {a}."],
    "over": ["You said {g}, but it was {a}. It only felt longer.", "You said {g}, but it was {a}.", "{g} would have been a lot of coffee. It was {a}."],
    "wayOver": ["You said {g}, it was {a}. Somebody has plans for next year.", "{g}? We like the confidence. It was {a}."],
    "under": ["You said {g} and flew right past it, to {a}.", "You said {g}, but it was {a}. Time flies, and so do you.", "More than the {g} you thought: it was {a}."],
    "wayUnder": ["You said {g}, but it was {a}. Are you sitting down? You were.", "{g}? Not even half of it. It was {a}.", "You said {g}, it was {a}. Nobody tell your family."],
    "right": ["You got it.", "That was never in doubt.", "You know yourself.", "Right on the first try."],
    "wrong": ["Not quite.", "Good guess, but it was another one.", "Close, but no.", "The logbook disagrees."],
}


def _pick(rules, facts, seed):
    for fits, lines in rules:
        if fits(facts):
            line = random.Random(seed).choice(lines)
            facts = {**facts, "acName": str(facts.get("acName", "")).replace("-", "\u2011")}  # a type name never breaks over two lines
            return [part.format(**facts) for part in line] if isinstance(line, list) else line.format(**facts)
    raise ValueError("every list of rules ends with one that always fits")


def lines_for(facts, seed):
    """All lines for one member. `facts` needs the names used above; `seed` keeps the choice stable, e.g. "1863530-2026"."""
    slots = {"reaction": REACTION, "ready": READY, "askHours": ASK_HOURS, "titles": TITLES, "next": NEXT}
    if facts.get("sky"):
        slots["sky"] = SKY
    if facts.get("acN"):
        slots.update(askAircraft=ASK_AIRCRAFT, aircraft=AIRCRAFT)
    if facts.get("alN"):
        slots["airline"] = AIRLINE
    if facts.get("longNm"):
        slots["longest"] = LONGEST
    if facts.get("homeN"):
        slots.update(askHome=ASK_HOME, home=HOME)
    return {**{name: _pick(rules, facts, f"{seed}-{name}") for name, rules in slots.items()}, "replies": REPLIES}


def next_round(n):
    """The next milestone a flight count is heading for."""
    return next(m for m in (10, 25, 50, 75, 100, 150, 200, 250, 300, 365, 500, 750, 1000, 1500, 2000, 10 ** 6) if m > n)


# the same page for somebody who only controlled: what it says then
ATC = {
    "reaction": [(lambda f: f["n"] >= 250, [["Wow, do you", "ever unplug?"], ["Wow, that's", "a full time job."]]), (lambda f: f["n"] >= 75, [["Wow, you were", "busy down there."], ["That's one every", "{every} days."]]),
                 (lambda f: f["n"] >= 15, [["That's a", "great year."], ["Somebody has", "to do it."]]), (lambda f: f["n"] >= 2, [["Every one of", "them counts."]]), (lambda f: True, [["One is all", "it takes."]])],
    "ready": [(lambda f: True, [["This time,", "you fly."], ["Today you get", "the window seat."]])],
    "askHours": [(lambda f: True, ["How long were you on frequency this year? Drag to guess.", "All those sessions add up. Drag to guess your hours.", "Your headset knows the answer. How many hours? Drag to guess."])],
    "askHome": [(lambda f: f["places"] >= 6, ["{places} positions, and one that kept pulling you back."]), (lambda f: True, ["One position saw you more than any other this year.", "There is one position you always end up on."])],
    "sky": [(lambda f: f["n"] < 5, ["Around {hour}, local time."]), (lambda f: f["sky"] == "night", ["{skyPct}% of your sessions started in the dark. Mostly around {hour}.", "{skyPct}% of your sessions, most often from {hour}, when the scope is the only light in the room."]),
            (lambda f: f["sky"] == "dusk", ["{skyPct}% of your sessions, mostly from {hour}, right when everybody comes home to fly.", "{skyPct}% of your sessions started at dusk, most often around {hour}."]),
            (lambda f: f["sky"] == "dawn", ["{skyPct}% of your sessions. Coffee first, then the headset around {hour}."]), (lambda f: True, ["{skyPct}% of your sessions started in daylight, most often around {hour}."])],
    "titles": TITLES,
    "next": [(lambda f: f["places"] == 1, ["One position so far. There are a few more in the world."]), (lambda f: True, ["Next year starts with a quiet frequency again.", "The scope goes blank on 1 January. Bring a headset."])],
}


def atc_lines_for(facts, seed):
    return {**{name: _pick(rules, facts, f"{seed}-{name}") for name, rules in ATC.items()}, "replies": REPLIES}
