"""How often one visitor may open a Wrapped, and the numbers the admin panel can change. Addresses are never stored: a visitor is a one-way
fingerprint that only lives in memory for an hour."""
import hashlib
import ipaddress
import json
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

SETTINGS_FILE = "wrapped_settings.json"
# by_address stays off until the admin has seen that the host passes on the address of each visitor: if it showed everybody the same one, all
# visitors would share one allowance
# mode: "closed", "open" or "auto" (from `opens` on). It stays closed until the admin opens it, also when the settings file is missing or damaged
DEFAULTS = {"mode": "closed", "opens": None, "closes": None, "per_hour": 6, "per_minute_all": 20, "vatsim_per_minute": 8, "by_address": False, "until": None, "preview": None}
BOUNDS = {"per_hour": (1, 500), "per_minute_all": (1, 500), "vatsim_per_minute": (1, 120)}


def season_of(now):
    """The year Wrapped is about: in January still the one that just ended."""
    return now.year - 1 if now.month == 1 else now.year


def moment(text):
    """A saved point in time, or None."""
    try:
        at = datetime.fromisoformat(text or "")
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else None


def state(settings, now):
    """"open", "over" (this season's Wrapped has been and is closed again) or "soon". Worked out at every visit, so it opens and closes by itself."""
    opens, closes, until = (moment(settings.get(k)) for k in ("opens", "closes", "until"))
    started = settings.get("mode") == "open" or settings.get("mode") == "auto" and opens and opens <= now
    if started and (not closes or now < closes):
        return "open"
    # until the next December, when there is something to look forward to again
    if closes and until and until < closes <= now < datetime(season_of(closes) + 1, 12, 1, tzinfo=timezone.utc):
        return "over"
    return "soon"


PREVIEW_HOURS = 2


def new_preview(now):
    """(token for the link, what to save): lets the admin see Wrapped before it opens. Only a fingerprint of the token is kept."""
    token = secrets.token_urlsafe(24)
    return token, {"key": hashlib.sha256(token.encode()).hexdigest(), "until": (now + timedelta(hours=PREVIEW_HOURS)).isoformat()}


def previewing(settings, now):
    until = moment((settings.get("preview") or {}).get("until"))
    return bool(until and now < until)


def preview_allowed(settings, token, now):
    return bool(token) and previewing(settings, now) and secrets.compare_digest(hashlib.sha256(str(token).encode()).hexdigest(), str(settings["preview"].get("key")))


def cards_visible(settings, now):
    """Cards that were shared can still be seen when the season is over, but not when the admin has switched everything off. While there is a
    preview they can be seen as well, so that the admin can try them in a chat."""
    return previewing(settings, now) or settings.get("mode") != "closed" and state(settings, now) != "soon"


def counted_until(settings, now):
    """The moment after which nothing counts any more, or None while everything still does. One from an earlier season is ignored."""
    until = moment(settings.get("until"))
    return until if until and season_of(now) <= until.year and until <= now else None


def frozen_at(settings, mode, opens, now, again=False):
    """What to save as `until`: the moment Wrapped opens, by hand or by itself, and then kept, so that everybody sees the same numbers until the
    end. `again`: the admin asked to count everything up to now."""
    until = counted_until(settings, now)
    if again:
        return now.replace(microsecond=0).isoformat()
    if mode == "auto":
        return (until if until and opens <= now and until >= opens else opens).isoformat()
    return until.isoformat() if until else now.replace(microsecond=0).isoformat() if mode == "open" else None


REFRESH_S = 120  # reloading the page right after opening it is not another try
_SALT = secrets.token_bytes(16)


def read_settings(path=SETTINGS_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    out = dict(DEFAULTS)
    for name, (low, high) in BOUNDS.items():
        value = saved.get(name) if isinstance(saved, dict) else None
        if isinstance(value, int) and not isinstance(value, bool):
            out[name] = max(low, min(high, value))
    saved = saved if isinstance(saved, dict) else {}
    out["by_address"] = saved.get("by_address") is True
    out["mode"] = saved["mode"] if saved.get("mode") in ("open", "auto") else "closed"
    for name in ("opens", "closes", "until"):
        out[name] = saved[name] if moment(saved.get(name)) else None
    out["preview"] = saved["preview"] if isinstance(saved.get("preview"), dict) else None
    return out


def write_settings(values, path=SETTINGS_FILE):
    clean = {name: max(low, min(high, int(values.get(name, DEFAULTS[name])))) for name, (low, high) in BOUNDS.items()}
    clean["by_address"] = bool(values.get("by_address"))
    clean["mode"] = values["mode"] if values.get("mode") in ("open", "auto") else "closed"
    for name in ("opens", "closes", "until"):
        clean[name] = values[name] if moment(values.get(name)) else None
    clean["preview"] = values["preview"] if isinstance(values.get("preview"), dict) else None
    part = f"{path}.part"
    with open(part, "w", encoding="utf-8") as f:
        json.dump(clean, f)
    os.replace(part, path)
    return clean


def public_address(direct, forwarded):
    """The visitor's internet address, or None. `forwarded` is the X-Forwarded-For header: every proxy adds the address it saw at the end, so the
    last public one is the one a visitor cannot make up."""
    for candidate in [*reversed(str(forwarded or "").split(",")), direct]:
        try:
            address = ipaddress.ip_address(str(candidate or "").strip())
        except ValueError:
            continue
        if address.is_global:
            # one household gets a whole block of IPv6 addresses
            return str(ipaddress.ip_network(f"{address}/64", strict=False)) if address.version == 6 else str(address)
    return None


def describe_address(direct, forwarded):
    """For the admin panel: what this server sees of the person looking at it, with the end of the address hidden."""
    address = public_address(direct, forwarded)
    if not address:
        return None
    return ".".join(address.split(".")[:2]) + ".x.x" if "." in address else ":".join(address.split(":")[:3]) + ":..."


def visitor_key(direct, forwarded, agent, session, by_address=True):
    """The same person again: address and browser together, because a mobile network or a school puts many people behind one address. Without a
    public address (a local run, or a host that hides it) only the open tab can be told apart."""
    address = public_address(direct, forwarded) if by_address else None
    return hashlib.sha256(_SALT + f"{address}|{agent}".encode() if address else _SALT + f"tab|{session}".encode()).hexdigest()


class VisitLimiter:
    def __init__(self, window=3600, clock=time.time):
        self._window, self._clock, self._visits, self._lock = window, clock, {}, threading.Lock()

    def wait(self, key, cid, limit):
        """0 and the visit is counted, or the seconds until this visitor may try again."""
        now = self._clock()
        with self._lock:
            if len(self._visits) > 20000:
                self._visits = {k: v for k, v in self._visits.items() if v and now - v[-1][0] < self._window}
            seen = [v for v in self._visits.get(key, []) if now - v[0] < self._window]
            self._visits[key] = seen
            if seen and seen[-1][1] == cid and now - seen[-1][0] < REFRESH_S:
                return 0
            if len(seen) >= limit:
                return max(1, int(seen[len(seen) - limit][0] + self._window - now) + 1)
            seen.append((now, cid))
            return 0


class PersonLimiter:
    """The allowance of one person. An open tab always has its own. With `by_address` on, all tabs of one address and browser also share a
    larger one, so that opening new tabs does not help for ever. It is larger because a mobile network puts many people with the same phone
    behind one address, and an address with many different browsers is a crowd (or a host that shows everybody the same one): it has none."""
    TIMES, CROWD = 10, 8

    def __init__(self, window=3600, clock=time.time):
        self._window, self._clock = window, clock
        self._tabs, self._places, self._browsers, self._lock = VisitLimiter(window, clock), VisitLimiter(window, clock), {}, threading.Lock()

    def _is_crowd(self, address, agent):
        now = self._clock()
        mark = lambda text: hashlib.sha256(_SALT + text.encode()).hexdigest()
        with self._lock:
            if len(self._browsers) > 20000:
                self._browsers = {k: v for k, v in self._browsers.items() if any(now - t < self._window for t in v.values())}
            seen = {k: t for k, t in self._browsers.get(mark(address), {}).items() if now - t < self._window}
            if mark(agent) in seen or len(seen) < self.CROWD:
                seen[mark(agent)] = now
            self._browsers[mark(address)] = seen
            return len(seen) >= self.CROWD

    def wait(self, direct, forwarded, agent, session, cid, per_hour, by_address):
        """0 when this visit may go on, or the seconds until it may."""
        address = public_address(direct, forwarded) if by_address else None
        if address and not self._is_crowd(address, agent):
            left = self._places.wait(visitor_key(direct, forwarded, agent, session), cid, per_hour * self.TIMES)
            if left:
                return left
        return self._tabs.wait(visitor_key(direct, forwarded, agent, session, False), cid, per_hour)


class CheckinLimiter(PersonLimiter):
    """Check-ins of one person: the same rules, but an address and browser get only twice the allowance of a tab (a check-in costs more than
    opening a story, and nobody needs many). An address with many different browsers is still a crowd and is not held back as one."""
    TIMES = 2


class DepartureQueue:
    """Lets `limit` visitors through per window, in the order they came. A waiting page asks for its turn every second; one that stops asking
    (closed, or another page opened) loses its place, so nobody waits behind somebody who has left."""
    FULL = -1

    def __init__(self, window=60, longest=80, gone=6, clock=time.time):
        self._window, self._longest, self._gone, self._clock = window, longest, gone, clock
        self._left, self._waiting, self._lock = [], {}, threading.Lock()  # times of departure; ticket -> last time it asked, in order of arrival
        self._known = {}  # what -> when it went through: its data is stored by now, so it costs next to nothing

    def turn(self, ticket, limit, what=None):
        """(0, 0) go ahead, (FULL, 0) too many people are waiting, or (place in the queue, seconds until the turn comes).
        `what` went through in the last ten minutes: no waiting, for example when a device moves on from the story to the plain slides."""
        now = self._clock()
        with self._lock:
            self._known = {k: t for k, t in self._known.items() if now - t < 600}
            if what is not None and what in self._known:
                self._waiting.pop(ticket, None)
                return 0, 0
            self._left = [t for t in self._left if now - t < self._window]
            self._waiting = {k: t for k, t in self._waiting.items() if k == ticket or now - t < self._gone}
            if ticket not in self._waiting and len(self._waiting) >= self._longest:
                return self.FULL, 0
            self._waiting[ticket] = now
            place = list(self._waiting).index(ticket) + 1
            if place <= limit - len(self._left):
                del self._waiting[ticket]
                self._left.append(now)
                if what is not None:
                    self._known[what] = now
                return 0, 0
            # the place in front opens when an earlier departure is a full window ago; beyond that every `limit` places cost one more window
            rounds, rest = divmod(place - 1 - max(0, limit - len(self._left)), limit)
            first = self._left[max(0, len(self._left) - limit):]
            return place, max(1, round((first[min(rest, len(first) - 1)] if first else now) + self._window * (rounds + 1) - now))
