"""The link behind "Share my stats": /w/1863530 (or /w/1863530-2026) gives chat programs such as Discord a title, a text and a picture, and sends people on to
Wrapped. A card only exists once somebody pressed that button. With WRAPPED_SHARE_URL in the secrets the copied link starts with that short
address, which only has to send /1863530 on to /w/1863530 here. On Streamlit Cloud an app is reached directly below /~/+/, also by programs."""
import base64
import gc
import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from html import escape

import streamlit as st

import data_sync
from redaction import is_blocked
from visitor_limit import cards_visible, moment, read_settings, season_of, state
from wrapped_card import card_data, draw_card, draw_pass, draw_teaser

STORE, SITE = "wrapped_cards", "vatscore-radar.streamlit.app"
NAME = "wrapped-share"
_CID, _YEAR = re.compile(r"[0-9]{6,7}"), re.compile(r"20[0-9]{2}")
_lock, _drawing = threading.Lock(), threading.Lock()
_pictures, _missing, _asked = {}, {}, []


def _path(cid, year):
    return f"{STORE}/{cid}-{year}.json"


def _valid(cid, year):
    return bool(_CID.fullmatch(str(cid)) and _YEAR.fullmatch(str(year)))


def short_address():
    """The start of the copied link, from the secrets; "" when none is set."""
    try:
        url = str(st.secrets.get("WRAPPED_SHARE_URL", "") or "").strip()
    except Exception:
        return ""
    return url.rstrip("/") + "/" if re.fullmatch(r"https://[a-z0-9.-]+(/[a-z0-9-]+)*/?", url) else ""


def _text(data):
    return json.dumps(data, separators=(",", ":"))


def _version(data):
    return hashlib.sha256(_text(data).encode()).hexdigest()[:10]


def prepare(story):
    """Draws the picture while the member still looks at the last page. Nobody can open it before the link is shared."""
    if _valid(story["cid"], story["year"]):
        threading.Thread(target=lambda: _picture(card_data(story)), daemon=True).start()


def publish(story):
    """Called when a member's link is copied: from now on the link has a card."""
    cid, year = str(story["cid"]), str(story["year"])
    if not _valid(cid, year):
        return
    path, data = _path(cid, year), card_data(story)
    os.makedirs(STORE, exist_ok=True)
    part = f"{path}.{threading.get_ident()}.part"
    with open(part, "w", encoding="utf-8") as f:
        f.write(_text(data))
    os.replace(part, path)
    with _lock:
        _missing.pop(path, None)
    prepare(story)
    data_sync.push_background(path, "wrapped card")


def forget_cards(cid):
    """Deletes the shared cards of a member, here and in the data repo (used when a CID is blocked)."""
    cid = str(cid).strip()
    if not _CID.fullmatch(cid):
        return
    with _drawing:
        for key in [k for k in _pictures if k[0] == cid]:
            del _pictures[key]
        for old in os.listdir(STORE) if os.path.isdir(STORE) else []:
            if old.startswith(f"{cid}-") and old.endswith(".jpg"):
                os.remove(f"{STORE}/{old}")
    now = time.gmtime().tm_year
    for year in range(now - 4, now + 1):
        path = _path(cid, year)
        if os.path.exists(path):
            os.remove(path)
        data_sync.push_background(path, "wrapped card removed")


def load(cid, year):
    """The data of a shared card, or None. Never asks VATSIM or statsim.net for anything."""
    if not _valid(cid, year) or not cards_visible(read_settings(), datetime.now(timezone.utc)) or is_blocked(data_sync.CID_BLOCKLIST_FILE, str(cid)):
        return None
    path = _path(cid, year)
    if not os.path.exists(path):
        now = time.time()
        with _lock:  # invented addresses must not turn into a flood of requests to the data repo
            _asked[:] = [t for t in _asked if now - t < 60]
            if now - _missing.get(path, 0) < 300 or len(_asked) >= 30:
                return None
            _asked.append(now)
            if len(_missing) > 5000:
                _missing.clear()
            _missing[path] = now
        text = data_sync.pull_one(path)
        if not text:
            return None
        os.makedirs(STORE, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        with _lock:
            _missing.pop(path, None)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if data.get("v") == 1 else None
    except (OSError, ValueError, AttributeError):
        return None


def newest(cid):
    """The card of this year, or of the last one: a link from December still works in the new year."""
    now = time.gmtime().tm_year
    return load(cid, now) or load(cid, now - 1)


def picture(cid, year):
    """The JPEG of a shared card, or None."""
    data = load(cid, year)
    return data and _picture(data)


def _picture(data):
    """The JPEG of a card: from memory, from this server's disk, or drawn once. Kept on disk, so that asking for many cards one after the other
    cannot keep the server busy drawing."""
    key = (data["cid"], _version(data))
    disk = f"{STORE}/{data['cid']}-{data['year']}-{key[1]}.jpg"
    with _drawing:  # whoever comes while it is being drawn waits for that one
        if key not in _pictures:
            while len(_pictures) >= 60:
                _pictures.pop(next(iter(_pictures)))
            try:
                with open(disk, "rb") as f:
                    _pictures[key] = f.read()
            except OSError:
                _pictures[key] = draw_card(data)
                os.makedirs(STORE, exist_ok=True)
                for old in os.listdir(STORE):  # an older picture of the same card
                    if old.startswith(f"{data['cid']}-{data['year']}-") and old.endswith(".jpg"):
                        os.remove(f"{STORE}/{old}")
                with open(disk + ".part", "wb") as f:
                    f.write(_pictures[key])
                os.replace(disk + ".part", disk)
        return _pictures[key]


def picture_address(cid, year=None):
    """The picture as a data: address for the entrance, with the title; or None."""
    data = load(cid, year) if year else newest(cid)
    return data and ("data:image/jpeg;base64," + base64.b64encode(_picture(data)).decode(), data["title"])


def coming():
    """(opening time or None, season) while Wrapped has not opened yet, otherwise None. Links shared now show the coming soon banner."""
    settings, now = read_settings(), datetime.now(timezone.utc)
    if state(settings, now) != "soon":
        return None
    opens = moment(settings["opens"]) if settings["mode"] == "auto" else None
    return (opens if opens and opens > now else None), season_of(now)


def when_text(opens):
    return f"{opens:%A} {opens.day} {opens:%B}, {opens:%H:%M} UTC"


_teasers = {}


def teaser_picture(soon):
    key = (soon[0] and soon[0].isoformat(), soon[1])
    with _lock:
        if key not in _teasers:
            _teasers.clear()  # only the current one is ever asked for
            _teasers[key] = draw_teaser(*soon)
        return _teasers[key]


def page(cid, year, root, data, version, up="../", who="", soon=None):
    """The page behind the link. Chat programs read the head; a browser goes on to the entrance of Wrapped."""
    if data:
        title = f"My {data['year']} on VATSIM: {data['title']}"
        text = ", ".join(f"{v} {n}" for v, n in data["facts"]) + ". What did your year look like?"
        image = f'<meta property="og:image" content="{escape(root)}w/{year}/{cid}.jpg?v={version}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
        colour, onward = data["colours"][1], f"Wrapped?by={who or f'{cid}-{year}'}"
    elif soon:
        opens, season = soon
        title = f"VatScore Wrapped {season} opens {when_text(opens)}" if opens else f"VatScore Wrapped {season} is coming soon"
        text, colour, onward = "Your year on VATSIM: flights, hours, airports and a title of your own.", "#ffffff", "Wrapped"
        tag = hashlib.sha256(repr(soon).encode()).hexdigest()[:8]  # a new picture when the time changes, chats keep the old one otherwise
        image = f'<meta property="og:image" content="{escape(root)}w/soon.jpg?v={tag}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
    else:
        title, text, image, colour, onward = "VatScore Wrapped", "Your year on VATSIM: flights, hours, airports and a title of your own.", "", "#ff3d8b", "Wrapped"
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="VatScore Wrapped"><meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(text)}">'
            f'<meta name="theme-color" content="{escape(colour)}">{image}<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#000;font:600 18px sans-serif}}a{{color:#fff}}</style></head>'
            f'<body><a id="on" href="{up}{onward}">Open VatScore Wrapped</a><script>const a = document.getElementById("on"); if (location.pathname.startsWith("/~/+/")) a.href = "/{onward}"; location.replace(a.href);</script></body></html>')


def _root(request):
    host = request.headers.get("host", "")
    return f"http://{host}/" if re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d{1,5})?", host) else f"https://{SITE}/~/+/"


def _page(request):  # plain functions: Starlette runs them in a thread of their own, so drawing never holds up the site
    from starlette.responses import HTMLResponse
    cid, year = request.path_params["cid"], request.path_params["year"]
    data = load(cid, year)
    return HTMLResponse(page(cid, year, _root(request), data, data and _version(data), "../../", soon=None if data else coming()), headers={"Cache-Control": "no-cache"})


def _short_page(request):
    from starlette.responses import HTMLResponse
    who = re.fullmatch(r"([0-9]{6,7})(?:-(20[0-9]{2}))?", request.path_params["who"])  # it goes into the page: nothing else gets through
    data = who and (load(*who.groups()) if who[2] else newest(who[1]))
    return HTMLResponse(page(who and who[1], data and data["year"], _root(request), data, data and _version(data), who=who and who[0], soon=None if data else coming()), headers={"Cache-Control": "no-cache"})


def _soon_page(request):
    from starlette.responses import HTMLResponse
    return HTMLResponse(page(None, None, _root(request), None, None, soon=coming()), headers={"Cache-Control": "no-cache"})


def _soon_image(request):
    from starlette.responses import Response
    soon = coming()
    return Response(teaser_picture(soon), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=600"}) if soon else Response(status_code=404)


_passes = {}


def _pass_data(cid):
    """(airport code or None, city) of a member who checked in on this server, or None. Never asks the data repo for an unknown CID: links can be
    made up, and each one would cost a request otherwise."""
    import wrapped_checkin
    import wrapped_names
    from vatsim_data import load_airports
    cid = str(cid)
    if not _CID.fullmatch(cid) or is_blocked(data_sync.CID_BLOCKLIST_FILE, cid) or not (wrapped_checkin.ready(cid) or os.path.exists(f"wrapped_years/{cid}.json")):
        return None
    season = season_of(datetime.now(timezone.utc))
    icao = wrapped_checkin.home(cid, season)
    return icao, wrapped_names.city(icao, load_airports().get(icao, {})) if icao else ""


def _pass_page(request):
    from starlette.responses import HTMLResponse
    cid, soon = request.path_params["cid"], coming()
    found = _pass_data(cid)
    if not found:
        return HTMLResponse(page(None, None, _root(request), None, None, soon=soon), headers={"Cache-Control": "no-cache"})
    opens, season = soon if soon else (None, season_of(datetime.now(timezone.utc)))
    title = f"Checked in for VatScore Wrapped {season}"
    text = f"Boarding opens {when_text(opens)}. Check in for yours." if opens else "Boarding is open. Check in for yours."
    tag = hashlib.sha256(repr((found, opens)).encode()).hexdigest()[:8]
    root = _root(request)
    return HTMLResponse(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
                        f'<meta property="og:type" content="website"><meta property="og:site_name" content="VatScore Wrapped"><meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(text)}">'
                        f'<meta name="theme-color" content="#ffffff"><meta property="og:image" content="{escape(root)}w/pass/{cid}.jpg?v={tag}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
                        f'<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#000;font:600 18px sans-serif}}a{{color:#fff}}</style></head>'
                        f'<body><a id="on" href="../../Wrapped">Open VatScore Wrapped</a><script>const a = document.getElementById("on"); if (location.pathname.startsWith("/~/+/")) a.href = "/Wrapped"; location.replace(a.href);</script></body></html>',
                        headers={"Cache-Control": "no-cache"})


def _pass_image(request):
    from starlette.responses import Response
    cid = request.path_params["cid"]
    found = _pass_data(cid)
    if not found:
        return Response(status_code=404)
    soon = coming()
    opens, season = soon if soon else (None, season_of(datetime.now(timezone.utc)))
    key = (cid, found, opens)
    with _drawing:
        if key not in _passes:
            while len(_passes) >= 60:
                _passes.pop(next(iter(_passes)))
            _passes[key] = draw_pass(cid, found[0], found[1], opens, season)
        made = _passes[key]
    return Response(made, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=600", "X-Robots-Tag": "noindex"})


def _to_wrapped(request):
    """/wrapped, typed in small letters, is the same page: Streamlit only knows /Wrapped. Relative, so that it also works below /~/+/."""
    from starlette.responses import RedirectResponse
    query = request.url.query
    return RedirectResponse("Wrapped" + (f"?{query}" if query else ""), status_code=301)


_reports = {"all": [], "by": {}}


async def _browser_error(request):
    """POST /w/err: an error in a visitor's browser (wrapped_view.error_reporter). Small and rate limited: anybody can send to this address."""
    from starlette.responses import Response
    import error_log
    now = time.time()
    who = request.client.host if request.client else "?"
    with _lock:
        _reports["all"][:] = [t for t in _reports["all"] if now - t < 60]
        mine = _reports["by"].setdefault(who, [])
        mine[:] = [t for t in mine if now - t < 60]
        if len(_reports["all"]) >= 60 or len(mine) >= 10:
            return Response(status_code=204)
        _reports["all"].append(now)
        mine.append(now)
        if len(_reports["by"]) > 2000:
            _reports["by"].clear()
    # never read more than a report can be: a huge body would fill the memory of the server before anything could be cut off
    try:
        if int(request.headers.get("content-length") or 0) > 4096:
            return Response(status_code=413)
    except ValueError:
        return Response(status_code=400)
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > 4096:
            return Response(status_code=413)
    try:
        data = json.loads(body.decode("utf-8", "replace"))
        where, message = str(data.get("where", ""))[:40], str(data.get("msg", ""))[:300]
        place = f"{str(data.get('src', ''))[:80] or 'page'}:{int(data.get('line') or 0)}" + (f" in scene {str(data.get('scene'))[:20]}" if data.get("scene") else "")
        if where.startswith("Wrapped") and message:
            error_log.report(where + (" (phone)" if data.get("phone") else ""), message, place)
    except (ValueError, TypeError, AttributeError):
        pass
    return Response(status_code=204)


def _image(request):
    from starlette.responses import Response
    made = picture(request.path_params["cid"], request.path_params["year"])
    return Response(made, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600", "X-Robots-Tag": "noindex"}) if made else Response(status_code=404)


def install():
    """Adds the two addresses to the running Streamlit server. There is no official way to do this without starting the app differently, so the
    server is looked up. If that ever stops working only the preview in chats is gone: the page itself does not depend on it."""
    from starlette.applications import Starlette
    from starlette.routing import Route
    found = False
    for app in [o for o in gc.get_objects() if type(o) is Starlette]:
        routes = app.router.routes
        if any(str(getattr(r, "path", "")).endswith("_stcore/health") for r in routes):
            mine = [Route("/wrapped", _to_wrapped, name=NAME), Route("/WRAPPED", _to_wrapped, name=NAME), Route("/w/err", _browser_error, methods=["POST"], name=NAME), Route("/w/pass/{cid}.jpg", _pass_image, name=NAME), Route("/w/pass/{cid}", _pass_page, name=NAME), Route("/w/soon.jpg", _soon_image, name=NAME), Route("/w/soon", _soon_page, name=NAME), Route("/w/{year}/{cid}.jpg", _image, name=NAME), Route("/w/{year}/{cid}", _page, name=NAME), Route("/w/{who}", _short_page, name=NAME)]
            routes[:] = mine + [r for r in routes if getattr(r, "name", "") != NAME]
            found = True
    return found
