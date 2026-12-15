import os
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
import streamlit as st

from member_store import MemberStore, classify_status
from security_utils import SlidingWindowLimiter
from vatsim_line import TurnLine
from visitor_limit import read_settings

VATSIM_DATA_URL = "https://data.vatsim.net/v3/vatsim-data.json"
VATSIM_RADAR_AIRLINES_URL = "https://data.vatsim-radar.com/airlines"
VATSPY_DAT_URL = "https://raw.githubusercontent.com/vatsimnetwork/vatspy-data-project/master/VATSpy.dat"
AIRPORTS_CSV = "airports.csv"
EVENTS_URL = "https://my.vatsim.net/api/v2/events/latest"


@st.cache_data(ttl=15, show_spinner=False)
def fetch_feed():
    try:
        r = requests.get(VATSIM_DATA_URL, timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


@st.cache_data(ttl=600, show_spinner=False)
def fetch_events_raw():
    r = requests.get(EVENTS_URL, timeout=15, headers={"User-Agent": "VatScoreRadar", "Accept": "application/json"})
    r.raise_for_status()  # an exception is never cached, so the next visit simply tries again
    return r.json()


@st.cache_resource(ttl=86400, show_spinner=False)
def load_airports():
    if not os.path.exists(AIRPORTS_CSV):
        return {}
    df = pd.read_csv(AIRPORTS_CSV, usecols=["icao", "name", "city", "country", "elevation", "lat", "lon", "tz"])
    df = df.dropna(subset=["icao", "lat", "lon"])
    df[["name", "city", "country", "tz"]] = df[["name", "city", "country", "tz"]].fillna("")
    airports = {}
    for icao, name, city, country, tz, elev, lat, lon in zip(
            df["icao"], df["name"], df["city"], df["country"], df["tz"], df["elevation"], df["lat"], df["lon"]):
        airports[str(icao).strip().upper()] = {
            "name": name, "city": city, "country": country, "tz": tz,
            "elevation": None if pd.isna(elev) else float(elev), "lat": float(lat), "lon": float(lon),
        }
    return airports


@st.cache_data(ttl=86400, show_spinner=False)
def _load_airport_key_map():
    # Raises on failure so a bad response is never cached for 24h.
    r = requests.get(VATSPY_DAT_URL, timeout=20)
    r.raise_for_status()
    keys, inside = {}, False
    for line in r.text.splitlines():
        text = line.strip()
        if text.startswith("["):
            inside = text == "[Airports]"
            continue
        parts = text.split("|")
        if not inside or not text or text.startswith(";") or len(parts) < 5:
            continue
        icao, code = parts[0].strip().upper(), parts[4].strip().upper()
        for k in {code, code.split("-")[0]}:
            if k:
                keys.setdefault(k, []).append(icao)
    if not keys:
        raise ValueError("no airports")
    return keys


def load_airport_key_map():
    """callsign prefix -> airport ICAOs, from the IATA/LID column of VATSpy.dat (IST_W_APP is LTFM, JFK_TWR is KJFK); {} when unavailable."""
    try:
        return _load_airport_key_map()
    except Exception:
        return {}


@st.cache_resource(ttl=86400, show_spinner=False)
def _load_airlines():
    # Raises on failure so a bad response is never cached for 24h.
    r = requests.get(VATSIM_RADAR_AIRLINES_URL, timeout=10)
    r.raise_for_status()
    airlines = {}
    for item in r.json():
        icao = str(item.get("icao") or "").strip().upper()
        if icao:
            airlines.setdefault(icao, {"name": item.get("name", ""), "callsign": item.get("callsign", ""),
                                       "virtual": bool(item.get("virtual", False))})
    return airlines


def load_airlines():
    try:
        return _load_airlines()
    except Exception:
        return {}


@st.cache_resource
def _member_store():
    # Ratings barely change, so they are kept for 7 days and survive an app restart (file), which keeps us far
    # below VATSIM's 10 requests/minute per IP. The same file remembers an active ban (Retry-After).
    return MemberStore(os.path.join(".cache", "member_ratings.json"))


@st.cache_resource
def _member_api_limiter():
    # Our own cap on top of VATSIM's limit; the CID Stats page shares that budget.
    return SlidingWindowLimiter(8, 60)


def _ident_headers():
    # Like VATSIM-Radar: identify the app. VATSIM issues an ident token to approved developers,
    # set it as VATSIM_IDENT_TOKEN in the secrets; without it a descriptive User-Agent is sent.
    try:
        token = st.secrets.get("VATSIM_IDENT_TOKEN", "")
    except Exception:
        token = ""
    return {"User-Agent": token or "VatScoreRadar/1.0 (+https://github.com/yanwela/vatscore-radar)"}


def _member_error(reason, now, seconds):
    return {"error": True, "reason": reason, "t": now, "retry_at": now + max(0, seconds)}


def fetch_member_rating(cid):
    cid = str(cid)
    now = time.time()
    if not cid.isdigit():
        return _member_error("invalid", now, 3600)
    store = _member_store()
    cached = store.get(cid, now)
    if cached:
        return cached
    if store.is_blocked(now):
        return _member_error("rate_limited", now, store.blocked_until() - now)
    if not _member_api_limiter().allow("member"):
        return _member_error("rate_limited", now, 30)
    try:
        r = requests.get(f"https://api.vatsim.net/v2/members/{cid}", headers=_ident_headers(), timeout=6)
    except requests.Timeout:
        return _member_error("timeout", now, 30)
    except requests.RequestException:
        return _member_error("network", now, 30)
    reason, seconds = classify_status(r.status_code, r.headers.get("Retry-After"))
    if reason == "ok":
        try:
            data = r.json()
        except ValueError:
            return _member_error("vatsim_error", now, 60)
        store.put(cid, data.get("rating"), data.get("pilotrating"), now)
        return {"rating": data.get("rating"), "pilotrating": data.get("pilotrating")}
    if reason == "rate_limited":
        store.block(now + seconds)
    return _member_error(reason, now, seconds)


@st.cache_resource
def turn_line():
    """Visitors who wait for VATSIM are served in the order they came (see vatsim_line.py)."""
    return TurnLine(lambda: _member_api_limiter().allow("member"))


def known_rating(cid):
    """The rating from an earlier lookup, without asking VATSIM; None when there was none."""
    return (_member_store().get(str(cid), time.time()) or {}).get("rating")


def _connections(cid, kind, since, patience=6, ticket=None):
    """[(start, end, record)] of a member's connections since a moment, or None when VATSIM cannot be asked now. `kind`: "history" for flying, "atc"
    for controlling. The newest come first, 1000 at a time, so one request nearly always covers a year. `patience`: seconds to wait for a free
    place in the shared request budget. `ticket`: wait in the fair line under this name (its place can be shown), instead of taking whatever is free."""
    cid, store, out, offset = str(cid), _member_store(), [], 0
    if not cid.isdigit():
        return None
    when = lambda text: datetime.fromisoformat(text.replace("Z", "+00:00"))
    give_up = time.time() + patience
    _member_api_limiter().resize(read_settings()["vatsim_per_minute"])  # set in the admin panel
    for _page in range(4):
        if ticket is not None:
            if not turn_line().take(ticket, max(0, give_up - time.time()), stop=lambda: store.is_blocked(time.time())):
                return None
        else:
            while not _member_api_limiter().allow("member"):
                if time.time() >= give_up:
                    return None
                time.sleep(.5)
        if store.is_blocked(time.time()):
            return None
        try:
            r = requests.get(f"https://api.vatsim.net/v2/members/{cid}/{kind}", params={"limit": 1000, "offset": offset}, headers=_ident_headers(), timeout=10)
            reason, seconds = classify_status(r.status_code, r.headers.get("Retry-After"))
            if reason == "rate_limited":
                store.block(time.time() + seconds)
            if reason != "ok":
                return None
            data = r.json()
            items = data["items"]
            for item in items:
                link = item["connection_id"] if kind == "atc" else item
                start, end = when(link["start"]), when(link["end"]) if link.get("end") else datetime.now(timezone.utc)
                if start < since and kind == "atc" or end < since:
                    return out
                out.append((start, end, {**item, **link}))
            offset += len(items)
            if not items or offset >= int(data.get("count") or 0):
                return out
        except (requests.RequestException, KeyError, TypeError, ValueError, AttributeError):
            return None
    return None


def fetch_pilot_year(cid, since, until, patience=6, ticket=None):
    """{"minutes": time online as a pilot between two moments, the way VATSIM counts pilot hours (gate time included), "months": the months with any
    connection, from the year before on, "rating": the controller rating the member had at the newest connection, or None}, or None. A day is added
    on both sides, because a flight may be filed under another day than its connection."""
    found = _connections(cid, "history", since.replace(year=since.year - 1), patience, ticket)
    if found is None:
        return None
    flying, day = [(start, end) for start, end, c in found if c.get("type") == 1], timedelta(days=1)
    months = set()
    for start, end in flying:
        at = start - day
        while at <= end + day:
            months.add(f"{at:%Y-%m}")
            at += day
        months.add(f"{end + day:%Y-%m}")
    rating = found[0][2].get("rating") if found else None
    return {"minutes": round(sum(max(0.0, (min(end, until) - max(start, since)).total_seconds() / 60) for start, end in flying), 1), "months": sorted(months),
            "rating": rating if isinstance(rating, int) else None}


def fetch_atc_sessions_of(cid, since, until, patience=6, ticket=None):
    """Controller sessions in the same form as statsim.net's, with the aircraft tracked, the squawk codes given and the member's rating in each, or
    None. The newest comes first."""
    found = _connections(cid, "atc", since, patience, ticket)
    return None if found is None else [{"id": c["id"], "callsign": c.get("callsign"), "loggedOn": start.isoformat(), "loggedOff": end.isoformat(), "tracked": c.get("aircrafttracked") or 0, "squawks": c.get("squawksassigned") or 0, "rating": c.get("rating")}
                                       for start, end, c in found if start < until]
