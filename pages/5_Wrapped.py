import error_log

error_log.install()  # first, so that an error while loading the rest is seen too

import math
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from datetime import datetime, timezone
from html import escape
from itertools import zip_longest

import streamlit as st

import wrapped_airlines
import wrapped_checkin
import wrapped_names
import wrapped_traffic
from aircraft_type_index import aircraft_info
from airport_scene import load_scene
from data_sync import WRAPPED_COUNTS_FILE, push_if_due
from redaction import is_blocked
from replay_atc_data import load_fir_index, load_fir_names, load_fir_prefixes
from ui_theme import CID_BLOCKLIST_FILE, set_browser_title, track_page_view
from visitor_limit import CheckinLimiter, DepartureQueue, PersonLimiter, counted_until, moment, preview_allowed, read_settings, season_of, state
from vatsim_data import fetch_atc_sessions_of, fetch_feed, fetch_pilot_year, known_rating, load_airlines, load_airport_key_map, load_airports, turn_line
from wrapped_atc import controller
from wrapped_atc_story import build_atc_story, home_field
from wrapped_counts import EVENTS, count
from wrapped_data import fetch_before, fetch_controlling, fetch_year, flown_months, from_vatsim, store, stored
import wrapped_share
from wrapped_stats import build_wrapped, clean_atc, clean_flights, world_dots
from wrapped_story import SITE, build_story, home_of, middle_of, story_document, three_of
from wrapped_tags import ALL_TITLES
from wrapped_view import countdown_document, fullscreen_script, pass_document, wrapped_document

VATSIM_PATIENCE_S = 600  # the longest anybody waits in VATSIM's line before being asked to come back
WAITING = ["Your stats are getting wrapped", "Asking statsim.net for your logbook", "Counting your landings, even the hard ones", "Looking for your home airport", "Sorting your flights by sunset", "Building your runway",
           "Waiting for the fuel truck", "Adding up your nautical miles", "Cabin crew, seats for takeoff"]

st.set_page_config(page_title="VatScoreRadar - Wrapped", page_icon="🎁", layout="wide", initial_sidebar_state="collapsed")
track_page_view("Wrapped")


def _tab_title():
    """Before the opening the tab (and the preview Streamlit Cloud makes of this page for chats) says when it opens."""
    try:
        soon = wrapped_share.coming()
    except Exception:
        soon = None
    if not soon:
        return "Wrapped"
    opens, year = soon
    return f"Wrapped {year}, {opens:%A} {opens.day} {opens:%B}" if opens else f"Wrapped {year}, coming soon"


set_browser_title(_tab_title())
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Anybody:wdth,wght@50..150,100..900&family=Archivo:wght@400..700&family=Unbounded:wght@400..700&display=swap');
[data-testid="stAppViewContainer"], [data-testid="stApp"], [data-testid="stHeader"] { background:#000 !important; }
[data-testid="stSidebar"], [data-testid="stSidebarNav"], [data-testid="stDecoration"], [data-testid="stHeader"], footer { display:none !important; }
[data-testid="stMainBlockContainer"] { max-width:none; padding:84px 6vw 80px; min-height:100dvh; display:flex; flex-direction:column; justify-content:center; }
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { flex:0 0 auto; height:auto; }
iframe[srcdoc*="vatsim-wrapped-plain"] { position:fixed; inset:0; width:100vw !important; height:100dvh !important; z-index:1; border:0; background:#000; }
iframe[srcdoc*="vatsim-wrapped-story"] { position:fixed; inset:0; width:100vw !important; height:100dvh !important; z-index:999990; border:0; background:#000; }
.wr-h { font:500 clamp(30px,min(8.2vw,16vh),124px)/1.06 Unbounded,sans-serif; letter-spacing:-.045em; text-align:center; color:#fff; margin:0 0 .36em; }
.wr-n { position:fixed; top:22px; left:0; right:0; text-align:center; font:600 17px/40px Archivo,sans-serif !important; color:#fff; margin:0; pointer-events:none; }
.wr-n span { display:block; margin-top:-11px; font:500 11px/16px Archivo,sans-serif; color:#ffffffb3; }
.wr-t { display:grid; text-align:center; font:500 clamp(17px,1.6vw,25px)/1.4 Archivo,sans-serif !important; color:#fff; margin:0 0 6.5vh; min-height:1.4em; }
.wr-t span { grid-area:1/1; opacity:0; }
@media (prefers-reduced-motion:reduce) { .wr-t span { animation:none !important; } .wr-t span:first-child { opacity:1; } }
.wr-e { font:600 clamp(17px,1.6vw,23px)/1.45 Archivo,sans-serif !important; color:#fff; text-align:center; margin:0 auto 5vh !important; max-width:32em; }
.wr-by { display:block; width:min(620px,88vw,57vh); margin:0 auto 3vh; border-radius:14px; }
.wr-h.by { font-size:clamp(30px,min(6vw,8vh),76px); }
.wr-h.by ~ .wr-t { margin-bottom:3vh; }
.wr-26 { position:fixed; inset:0; padding-top:.15em; overflow:hidden; display:flex; align-items:center; justify-content:center; pointer-events:none; font:900 min(78vw,125vh)/.8 Anybody,sans-serif; font-stretch:150%; letter-spacing:-.04em; color:#161616; white-space:nowrap; user-select:none; }
[data-testid="stElementContainer"]:has(iframe[srcdoc*="vatsim-wrapped-pass"]) { position:absolute; width:0; height:0; overflow:hidden; }
/* with the check-in box or the boarding pass on the screen, the line under it says what the long text said, and there is no room for both */
[data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) .wr-p:not(.wr-when) { display:none; }
[data-testid="stMainBlockContainer"]:has(.bp):has(.wr-26) .wr-when:not(.bp-under) { display:none; }  /* the pass says when boarding starts */
[data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) { justify-content:safe center; }  /* too tall for the window: it scrolls instead of being cut off at the top */
[data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) .wr-h.soon { font-size:clamp(26px,min(7.4vw,11vh),112px); }
.wr-when a, .wr-when a:visited { color:#fff !important; }
.wr-p.ci-line { margin-top:12px !important; }  /* clear of the round button above it */
@media (max-height:820px) and (min-width:701px) {  /* a laptop: the pass and its button need the room of a smaller board */
  [data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) iframe[srcdoc*="vatsim-wrapped-countdown"] { height:168px !important; }
  [data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) .wr-h.soon { font-size:10vh; }
  [data-testid="stMainBlockContainer"]:has([data-testid="stForm"]):has(.wr-26) [data-testid="stTextInput"] input { font-size:38px !important; padding-bottom:6px !important; }
  [data-testid="stMainBlockContainer"]:has(.bp):has(.wr-26) .bp-m { padding:14px 22px 16px; }
  [data-testid="stMainBlockContainer"]:has(.bp):has(.wr-26) .bp-cid { font-size:44px; margin:4px 0 10px; }
  [data-testid="stMainBlockContainer"]:has(.bp):has(.wr-26) .bp-under { margin-top:1.6vh !important; }
  [data-testid="stMainBlockContainer"]:has(.bp):has(.wr-26) .st-key-wr_soon [data-testid="stPageLink"] a { height:44px; padding:0 28px; } }
@media (max-height:740px) and (min-width:701px) {
  [data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) iframe[srcdoc*="vatsim-wrapped-countdown"] { height:146px !important; }
  [data-testid="stMainBlockContainer"]:has([data-testid="stForm"], .bp):has(.wr-26) .wr-h.soon { font-size:9vh; margin-bottom:.15em; } }
iframe[srcdoc*="vatsim-wrapped-countdown"] { position:relative; border:0; color-scheme:normal; background:transparent; }
[data-testid="stElementContainer"]:has(iframe[srcdoc*="vatsim-wrapped-countdown"]) { height:auto !important; flex:0 0 auto !important; }  /* it keeps the first height otherwise, when the board is made smaller below */
@media (max-width:700px) { iframe[srcdoc*="vatsim-wrapped-countdown"] { height:160px !important; } }
.wr-h.soon { position:relative; font-size:clamp(34px,min(7vw,13vh),92px); margin-bottom:.45em; }
.wr-p { position:relative; font:500 clamp(17px,1.5vw,22px)/1.5 Archivo,sans-serif !important; color:#ffffffd9; text-align:center; text-wrap:balance; max-width:30em; margin:0 auto 4.5vh !important; }
.st-key-wr_soon { position:relative; align-items:center; }
.st-key-wr_soon [data-testid="stPageLink"] { position:static; }
.st-key-wr_soon [data-testid="stPageLink"] a { background:#fff !important; border-radius:99px; height:58px; padding:0 38px; transition:transform .2s; }
.st-key-wr_soon [data-testid="stPageLink"] a:hover { transform:scale(1.03); }
.st-key-wr_soon [data-testid="stPageLink"] a:focus-visible { outline:2px solid #fff; outline-offset:6px; }
.st-key-wr_soon [data-testid="stPageLink"] a p { font:700 18px Archivo,sans-serif; color:#000 !important; }
@media (max-width:700px) { .wr-26 { font-size:105vw; } }
@media (prefers-reduced-motion:reduce) { .st-key-wr_soon a { transition:none !important; } }
/* the bottom of the coming soon and goodbye screens: info and sound, made like the ones in the story */
.wr-dock { position:fixed; z-index:6; left:50%; bottom:max(14px,2.4vh); transform:translateX(-50%); display:flex; gap:4px; }
.wr-dock > details > summary, .wr-dock .wr-mu, .wr-dock .wr-sh, .wr-vp button { width:40px; height:40px; padding:9px; border:0; border-radius:50%; background:none; color:#fff; opacity:.6; cursor:pointer; list-style:none; transition:opacity .2s, background .2s; display:block; }
.wr-dock > details > summary::-webkit-details-marker { display:none; }
.wr-dock > details > summary:hover, .wr-dock > details[open] > summary, .wr-dock .wr-mu:hover, .wr-dock .wr-sh:hover, .wr-dock .wr-mu[aria-expanded=true], .wr-vp button:hover { opacity:1; background:#ffffff1f; }
.wr-dock :is(summary,button):focus-visible, .wr-vp input:focus-visible { opacity:1; outline:2px solid #fff; outline-offset:2px; }
.wr-dock svg { width:22px; height:22px; display:block; fill:none; stroke:currentColor; stroke-width:1.7; stroke-linecap:round; stroke-linejoin:round; }
.wr-dock .x { display:none; } .wr-dock .off .x { display:block; } .wr-dock .off .w { display:none; }
.wr-ip { position:absolute; bottom:52px; left:50%; transform:translateX(-50%); width:min(330px,90vw); max-height:70vh; overflow:auto; padding:20px 22px; border-radius:16px; background:#0d0b18f2; border:1px solid #ffffff24; box-shadow:0 18px 50px #000a; font:400 15px/1.45 Archivo,sans-serif; color:#fff; text-align:left; }
.wr-ip h3 { font:700 16px Archivo,sans-serif; margin:20px 0 4px; color:#fff; } .wr-ip h3:first-child { margin-top:0; } .wr-ip p { margin:0; color:#ffffffcc; }
.wr-ip dl { display:grid; grid-template-columns:auto 1fr; gap:3px 18px; margin:20px 0 0; padding-top:16px; border-top:1px solid #ffffff24; font-size:13px; color:#ffffffa6; } .wr-ip dt, .wr-ip dd { margin:0; } .wr-ip dd { text-align:right; } .wr-ip a { color:inherit !important; }
.wr-vp { position:absolute; bottom:48px; right:0; width:40px; display:flex; flex-direction:column; align-items:center; gap:4px; padding:14px 0 0; border-radius:20px; background:#ffffff1f; -webkit-backdrop-filter:blur(14px) brightness(.6); backdrop-filter:blur(14px) brightness(.6); }
.wr-sh { position:relative; }
/* the share button stands out: the one thing on this screen worth doing besides waiting */
.wr-dock .wr-sh { width:44px; height:44px; margin:-2px 6px; padding:10px; opacity:1; background:#fff; color:#000; transition:transform .2s, background .2s; }
.wr-dock .wr-sh:hover, .wr-dock .wr-sh:focus-visible { background:#fff; transform:scale(1.08); }
.wr-dock .wr-sh svg { stroke-width:2.1; }
@media (prefers-reduced-motion:reduce) { .wr-dock .wr-sh { transition:none; } } .wr-tip { position:absolute; bottom:48px; left:50%; transform:translate(-50%,6px); white-space:nowrap; padding:7px 12px; border-radius:10px; background:#0d0b18f2; border:1px solid #ffffff24; font:600 14px Archivo,sans-serif; color:#fff; opacity:0; pointer-events:none; transition:opacity .25s ease, transform .25s ease; } .wr-tip.on { opacity:1; transform:translate(-50%,0); }
@media (prefers-reduced-motion:reduce) { .wr-tip { transition:none; } }
.wr-when { font-size:clamp(14px,1.1vw,17px) !important; color:#ffffffa6 !important; margin-top:-2.5vh !important; }
.wr-vp[hidden] { display:none; } .wr-vp output { font:600 14px Archivo,sans-serif; font-variant-numeric:tabular-nums; color:#ffffffcc; }
.wr-vt { position:relative; width:40px; height:150px; } .wr-vt input { position:absolute; left:50%; top:50%; width:150px; height:40px; margin:0; transform:translate(-50%,-50%) rotate(-90deg); accent-color:#fff; cursor:pointer; touch-action:none; }
@media (max-width:700px) { .wr-n { left:auto; right:6vw; text-align:right; } }
[data-testid="stForm"] { border:0; padding:0; width:min(440px,100%); margin:0 auto; }
[data-testid="stForm"] * { --primary-color:#fff; }
[data-testid="stTextInput"] div[data-baseweb="input"], [data-testid="stTextInput"] div[data-baseweb="base-input"] { background:transparent !important; border:0 !important; border-radius:0 !important; height:auto; }
[data-testid="stTextInput"] div[data-baseweb="input"] { border-bottom:3px solid #ffffff73 !important; transition:border-color .3s; }
[data-testid="stTextInput"] div[data-baseweb="input"]:focus-within { border-color:#fff !important; box-shadow:none !important; outline:0 !important; }
[data-testid="stTextInput"] input { text-align:center; font:500 clamp(30px,3.4vw,50px)/1.2 Unbounded,sans-serif !important; letter-spacing:-.02em; color:#fff !important; background:transparent !important; padding:0 0 10px !important; caret-color:#fff; }
[data-testid="stTextInput"] input::placeholder { color:#ffffff4d !important; opacity:1; }
[data-testid="InputInstructions"] { display:none; }
[data-testid="stElementContainer"]:has([data-testid="stFormSubmitButton"]), [data-testid="stFormSubmitButton"], [data-testid="stFormSubmitButton"] > div { display:flex !important; justify-content:center; width:100% !important; }
/* the button: the white pill is a layer of its own, so that it can turn into a runway while the aircraft keeps its shape */
[data-testid="stFormSubmitButton"] button, [data-testid="stFormSubmitButton"] button:is(:hover,:active,:focus) { position:relative; isolation:isolate; background:none !important; color:#000 !important; border:0 !important; box-shadow:none !important; border-radius:99px; padding:0 38px; height:58px; margin-top:22px; }
[data-testid="stFormSubmitButton"] button::after { content:""; position:absolute; inset:0; z-index:-1; border-radius:99px; background:#fff; transition:inset .45s cubic-bezier(.2,.9,.25,1); }
[data-testid="stFormSubmitButton"] button::before { content:""; position:absolute; left:20px; top:50%; width:24px; height:24px; margin-top:-12px; background:#000; opacity:0; transform:translateX(-16px) rotate(90deg); transition:transform .45s cubic-bezier(.2,.9,.25,1), opacity .25s;
  -webkit-mask:var(--plane) center/contain no-repeat; mask:var(--plane) center/contain no-repeat; --plane:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.500z'/%3E%3C/svg%3E"); }
[data-testid="stFormSubmitButton"] button p { font:700 19px Archivo,sans-serif; transition:transform .45s cubic-bezier(.2,.9,.25,1), opacity .18s; }
[data-testid="stFormSubmitButton"] button:is(:hover,:focus-visible)::after { inset:-3px -14px; }
[data-testid="stFormSubmitButton"] button:is(:hover,:focus-visible)::before { opacity:1; transform:translateX(-6px) rotate(90deg); }
[data-testid="stFormSubmitButton"] button:is(:hover,:focus-visible) p { transform:translateX(13px); }
[data-testid="stFormSubmitButton"] button:active::after { inset:2px -6px; transition-duration:.1s; }
[data-testid="stFormSubmitButton"] button:focus-visible { outline:2px solid #fff; outline-offset:9px; }
[data-testid="stFormSubmitButton"] button.go p { opacity:0; }
[data-testid="stFormSubmitButton"] button.go::after { inset:54px -60px 1px; transition:inset .3s cubic-bezier(.6,0,.2,1); }
[data-testid="stFormSubmitButton"] button.go::before { animation:wfly .95s both; background:#fff; }
@keyframes wfly { 0% { opacity:1; transform:translate(-40px,14px) rotate(90deg); animation-timing-function:cubic-bezier(.6,0,.9,.6); } 45% { opacity:1; transform:translate(90px,14px) rotate(90deg); animation-timing-function:cubic-bezier(.2,.4,.6,1); } 58% { transform:translate(160px,4px) rotate(72deg); } 100% { opacity:0; transform:translate(420px,-120px) rotate(64deg); } }
@media (prefers-reduced-motion:reduce) { [data-testid="stFormSubmitButton"] button *, [data-testid="stFormSubmitButton"] button::before, [data-testid="stFormSubmitButton"] button::after { transition:none !important; animation:none !important; } }
[data-testid="stElementContainer"]:has(input[aria-label="vs_wrapped_event"]) { display:none; }
[data-testid="stPageLink"] { position:fixed; top:22px; left:calc(6vw - 12px); z-index:2; }
.wr-load { position:fixed; inset:0; z-index:999980; background:#000; display:flex; align-items:center; justify-content:center; }
.wr-in { animation:wrin .35s .6s both; }
@media (hover:hover) and (pointer:fine) { .wr-in { animation-delay:1.25s; } }  /* on computers it appears behind the dark of the change to full screen, see _DIGITS_ONLY */
@keyframes wrin { from { opacity:0; } }
.wr-load p { position:absolute; margin:0; padding:0 5vw; text-align:center; opacity:0; color:#fff; font:800 clamp(22px,2.9vw,46px)/1.12 Anybody,sans-serif; }
.wr-slow { position:absolute; left:0; right:0; bottom:12vh; padding:0 5vw; text-align:center; color:#ffffffb3; font:500 clamp(15px,1.2vw,19px)/1.4 Archivo,sans-serif; animation:wrin .6s 20s both; }
.wr-q div { text-align:center; padding:0 5vw; color:#fff; }
.wr-q b { display:block; font:900 clamp(38px,min(7.6vw,17vh),140px)/.95 Anybody,sans-serif; }
.wr-q span { display:block; margin-top:4vh; font:500 clamp(18px,1.7vw,27px)/1.4 Archivo,sans-serif; }
/* low windows, and the screenshot Streamlit Cloud takes of this page for link previews: everything has to fit */
@media (max-height:640px) and (min-width:701px) { iframe[srcdoc*="vatsim-wrapped-countdown"] { height:172px !important; } [data-testid="stMainBlockContainer"]:has(.wr-26) { padding-top:78px; padding-bottom:62px; }
  .wr-h.soon { font-size:clamp(28px,min(6vw,10.5vh),64px); margin-bottom:.25em; } .wr-p { margin-bottom:2vh !important; } .wr-p:not(.wr-when) { display:none; } .wr-when { margin-top:0 !important; } }
@media (max-height:560px) and (min-width:701px) { iframe[srcdoc*="vatsim-wrapped-countdown"] { height:150px !important; } [data-testid="stMainBlockContainer"]:has(.wr-26) { padding-top:84px; padding-bottom:58px; }
  .wr-h.soon { font-size:clamp(26px,min(5.4vw,9.5vh),56px); } .st-key-wr_soon [data-testid="stPageLink"] a { height:46px; padding:0 30px; } .wr-p { margin-bottom:1.6vh !important; } }
</style>""", unsafe_allow_html=True)


@st.cache_resource(show_spinner=False)
def _share_links():
    try:
        return wrapped_share.install()
    except Exception as e:
        error_log.note("wrapped share", e)  # Wrapped works without the previews
        return False


@st.cache_resource
def _limiters():
    # visits of one person in an hour, and of everybody together in a minute (one visit is up to 36 statsim.net requests on the shared API key)
    return PersonLimiter(3600), DepartureQueue(60)


@st.cache_data(ttl=86400, show_spinner=False)
def _world():
    return world_dots(load_airports())


def airline_name(code):
    return wrapped_airlines.name(code, load_airlines().get(code))


@st.cache_resource(ttl=86400, show_spinner=False)
def _areas():
    """callsign prefix -> (name, lat, lon) of the airspace. Raises on failure, so a bad answer is never kept for a day."""
    middle = {f["id"].upper(): f["geometry"].representative_point() for f in load_fir_index()}
    names, out = load_fir_names(), {}
    for boundary, prefixes in load_fir_prefixes().items():
        at = middle.get(boundary)
        if at is not None:
            for prefix in [*prefixes, boundary]:
                out.setdefault(prefix, (names.get(boundary) or prefix, round(at.y, 2), round(at.x, 2)))
    return out


@st.cache_resource(ttl=86400, show_spinner=False)
def _outlines():
    return wrapped_traffic.shapes(load_fir_index(), load_fir_prefixes())


def traffic_for(story):
    """The traffic page of a controller: at once when it is known from an earlier visit, otherwise the name of the file it will appear in."""
    atc_page = story["atc"]
    if not atc_page or not atc_page["at"]:
        return
    known = stored("Traffic", cid, year, now, 3 * 86400)
    if known is not None:
        story["traffic"] = known or None
        return
    sessions, place, keys = list(atc), (tuple(atc_page["key"]), " ".join(atc_page["place"])), load_airport_key_map()
    shape_of = _outlines() if place[0][1] in ("CTR", "FSS") else None
    story["trafficFile"] = wrapped_traffic.start(cid, year, lambda: wrapped_traffic.find(sessions, place, airports, keys, shape_of, api_key), lambda data: store("Traffic", cid, year, data))


def area_of(parts):
    # the longest known prefix wins: ANK_18_CTR is sector 18 when the list has it, otherwise ANK
    try:
        known = _areas()
    except Exception:
        return None
    return next((known["_".join(parts[:k])] for k in range(len(parts), 0, -1) if "_".join(parts[:k]) in known), None)


def aircraft_name(code):
    info = aircraft_info(code)
    return f'{info["manufacturer"].title()} {info["model"]}'.replace("A-3", "A3").strip() if info else ""


def queueing(place, seconds):
    """Too many visitors at once: the same black screen with the place in the queue."""
    when = f"About {math.ceil(seconds / 10) * 10} seconds" if seconds < 55 else "About a minute" if seconds < 90 else f"About {math.ceil(seconds / 60)} minutes"
    title = "You are next<br>for departure" if place == 1 else f"Number {place}<br>for departure"
    st.markdown(f"<div class='wr-load wr-q' role='status'><div><b>{title}</b><span>{when}. Keep this page open.</span></div></div>", unsafe_allow_html=True)


def waiting(fade=False):
    """The black screen between the CID and the story: the lines take turns in plain CSS, because the server is busy meanwhile."""
    each, css = 2.4, "wr-load wr-in" if fade else "wr-load"
    total = each * len(WAITING)
    part = 100 / len(WAITING)
    lines = "".join(f'<p style="animation:wr {total}s {i * each}s infinite">{escape(t)}…</p>' for i, t in enumerate(WAITING))
    st.markdown(f"<style>@keyframes wr{{0%{{opacity:0}}{part * .14:.2f}%{{opacity:1}}{part * .9:.2f}%{{opacity:1}}{part:.2f}%{{opacity:0}}100%{{opacity:0}}}}</style><div class='{css}' role='status'>{lines}<span class='wr-slow'>statsim.net is slow right now. Hang on, it is still working.</span></div>", unsafe_allow_html=True)


# Streamlit has no number-only text box, so a small script watches the one on this page: whatever is not a digit never gets in, and a pasted
# "CID 1863530" leaves only its digits. The server checks the CID again in any case.
_DIGITS_ONLY = """<style>html,body{margin:0;background:transparent}</style><script>/*FULLSCREEN*/
const setup = () => {
  const box = window.parent.document.querySelector('[data-testid="stTextInput"] input'), button = window.parent.document.querySelector('[data-testid="stFormSubmitButton"] button');
  if (box && button && !button.dataset.go) {
    button.dataset.go = "1";
    const go = () => {
      if (!/^[0-9]{6,7}$/.test(box.value)) return;
      // the aircraft leaves first, in the normal window; then, on a computer, the page goes dark and comes back in full screen, already waiting
      button.classList.add("go"); setTimeout(() => button.classList.remove("go"), 2500);
      if (!/check in/i.test(button.innerText)) fs()?.enter(950);  // a check-in stays on this page
    };
    button.addEventListener("click", go);
    box?.addEventListener("keydown", e => { if (e.key === "Enter" && !e.repeat) go(); });
  }
  // back here with a message instead of a story: the normal page again
  const top = window.parent.document;
  if (fs()?.mine && fs().age > 3000 && top.querySelector(".wr-e") && !top.querySelector(".wr-load")) fs().exit();
  if (!box || box.dataset.digits) return;
  box.dataset.digits = "1"; box.inputMode = "numeric"; box.autocomplete = "off";
  const put = text => window.parent.document.execCommand("insertText", false, text);
  const room = () => 7 - box.value.length + (box.selectionEnd - box.selectionStart);
  box.addEventListener("beforeinput", e => { if (e.data && /[^0-9]/.test(e.data)) e.preventDefault(); });
  for (const [name, from] of [["paste", "clipboardData"], ["drop", "dataTransfer"]]) box.addEventListener(name, e => {
    e.preventDefault(); box.focus(); const digits = e[from].getData("text").replace(/[^0-9]/g, "").slice(0, Math.max(0, room())); if (digits) put(digits); });
};
setup(); setInterval(setup, 400);
</script>"""


def teasers(year):
    """Short lines for under the headline: what is inside, and what is happening on the network right now. Only things that are true at this moment."""
    out = ["Take off from the airport you used most.", f"There are {len(ALL_TITLES)} titles. Which one is yours?", "Every flight of your year, on one planet.", "How many hours did you fly? Guess first.",
           "Your longest flight is in here somewhere.", "You have a favourite aircraft. We counted."]
    try:
        feed = fetch_feed() or {}
        pilots, plans = feed.get("pilots") or [], [(p.get("flight_plan") or {}) for p in feed.get("pilots") or []]
        rated = sum(1 for c in feed.get("controllers") or [] if c.get("facility"))
        live = []
        if pilots:
            live.append(f"{len(pilots):,} pilots are connected right now.")
            fast = max(pilots, key=lambda p: p.get("groundspeed") or 0)
            if 300 < (fast.get("groundspeed") or 0) < 1400:
                live.append(f"The fastest aircraft on the network is doing {fast['groundspeed']:,} knots.")
        if rated:
            live.append(f"{rated:,} controllers are on position right now.")
        going = Counter(str(f.get("arrival") or "").upper() for f in plans if f.get("arrival"))
        if going:
            icao, n = going.most_common(1)[0]
            place = load_airports().get(icao) or {}
            live.append(f"{n} pilots are on their way to {wrapped_names.city(icao, place)}.")
        out = [line for pair in zip_longest(live, out) for line in pair if line]
    except Exception:
        pass  # the lines about the year are enough
    return out


def shared_card():
    """The picture of the friend whose link was followed: (address, title), or None. `by` is the CID, with a year when it is not the newest."""
    by = re.fullmatch(r"([0-9]{6,7})(?:-(20[0-9]{2}))?", st.query_params.get("by", ""))
    try:
        card = by and wrapped_share.picture_address(*by.groups())
    except Exception:
        card = None
    if card:
        counted("friend", by[1], int(by[2] or 0))
    return card


def info_dock(music=False):
    """The info button at the bottom of the entrance, the coming soon and the goodbye screens; the sound button joins it when there is music."""
    tune = '<dt>Music</dt><dd><a href="https://freemusicarchive.org/music/holiznacc0/winter-lofi" target="_blank" rel="noopener">2 Hour Delay, HoliznaCC0</a></dd>' if music else ""
    return f"""<div class="wr-dock"><details><summary aria-label="About this page"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.1"/></svg></summary>
<div class="wr-ip"><h3>About</h3><p>VatScore Wrapped is an unofficial fan project. The data comes from VATSIM and statsim.net.</p>
<h3>Rather not be shown?</h3><p><a href="mailto:alpqwesy1@gmail.com?subject=Please%20hide%20my%20CID" target="_blank">Send a message</a> with your CID, and your year will not be shown here.</p>
<dl>{tune}<dt>Source code</dt><dd><a href="https://github.com/yanwela/vatscore-radar" target="_blank" rel="noopener">GitHub</a></dd></dl></div></details></div>"""


PASS_CSS = """<style>
.bp { display:flex; width:min(640px,92vw); margin:.6vh auto 0; color:#fff; text-align:left; filter:drop-shadow(0 18px 40px #0009); }
.bp-m, .bp-s { background:#242424; position:relative; }
.bp-m { flex:1; border-radius:14px 0 0 14px; padding:20px 26px 22px; }
.bp-s { width:132px; border-radius:0 14px 14px 0; border:0; border-left:2px dashed #0b0b0b; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:2px; color:#fff; font:inherit; padding:0; transform-origin:0 100%; }
.bp-m::after, .bp-s::before, .bp-m::before, .bp-s::after { content:""; position:absolute; width:22px; height:22px; border-radius:50%; background:#000; }
.bp-m::after { right:-12px; top:-11px; } .bp-m::before { right:-12px; bottom:-11px; } .bp-s::before { left:-12px; top:-11px; } .bp-s::after { left:-12px; bottom:-11px; }
.bp small { display:block; font:600 11px Archivo,sans-serif; letter-spacing:.12em; text-transform:uppercase; color:#ffffff80; }
.bp-t { display:flex; justify-content:space-between; gap:12px; }
.bp-cid { font:900 clamp(40px,5.4vw,58px)/1 Anybody,sans-serif; font-stretch:75%; margin:6px 0 14px; letter-spacing:.02em; }
.bp-row { display:grid; grid-template-columns:1.2fr 1.5fr 1fr; gap:16px; }
.bp-row b { display:block; font:800 17px/1.25 Archivo,sans-serif; margin-top:3px; }
.bp-row b span { display:block; font-weight:500; font-size:13px; color:#ffffffb3; }
.bp-26 { font:900 76px/1 Anybody,sans-serif; font-stretch:75%; }
.bp-go { display:none; font:700 12px Archivo,sans-serif; letter-spacing:.08em; text-transform:uppercase; margin-top:6px; }
.bp.live .bp-s { cursor:grab; animation:bp-wiggle 2.6s ease-in-out infinite; } .bp.live .bp-go { display:block; } .bp.live .bp-y { display:none; }
.bp.live .bp-s:focus-visible { outline:2px solid #fff; outline-offset:4px; }
.bp.torn .bp-s { animation:bp-tear .9s cubic-bezier(.5,0,.75,0) forwards; pointer-events:none; }
@keyframes bp-wiggle { 0%,78%,100% { transform:none; } 84% { transform:rotate(2.2deg); } 90% { transform:rotate(-1.4deg); } 95% { transform:rotate(.8deg); } }
@keyframes bp-tear { 0% { transform:none; } 22% { transform:rotate(7deg) translate(6px,-2px); } 100% { transform:rotate(28deg) translate(60px,70vh); opacity:0; } }
@media (prefers-reduced-motion:reduce) { .bp.live .bp-s { animation:none; } .bp.torn .bp-s { animation:none; opacity:0; } }
.bp-under { margin-top:2.4vh !important; margin-bottom:18px !important; }
.bp-under button { all:unset; cursor:pointer; color:#fff; text-decoration:underline; text-underline-offset:3px; }
.bp-under a { color:#fff !important; }
.st-key-wr_board { display:none !important; }
@media (max-width:640px) { .bp { flex-direction:column; width:min(340px,90vw); } .bp-m { border-radius:14px 14px 0 0; } .bp-s { width:auto; border-left:0; border-top:2px dashed #0b0b0b; border-radius:0 0 14px 14px; flex-direction:row; gap:14px; padding:10px; transform-origin:0 0; }
  .bp-m::after, .bp-m::before, .bp-s::before, .bp-s::after { display:none; } .bp-row { grid-template-columns:1fr 1fr; gap:10px 16px; } .bp-row div:last-child { grid-column:1/-1; } .bp-26 { font-size:46px; } .bp-go { margin-top:0; }
  .bp-m { padding:16px 20px 16px; } .bp-cid { font-size:40px; margin:4px 0 10px; } .bp-s { padding:6px; } .bp-under { margin-top:1.6vh !important; } }
</style>"""


CHECKINS_PER_HOUR = 5  # per open tab; an address and browser together get twice that (visitor_limit.CheckinLimiter)


@st.cache_resource
def _checkin_limiter():
    return CheckinLimiter()


def passenger():
    """The CID that checked in on this device (the page remembers it and puts it in the address), or ""."""
    who = str(st.query_params.get("checkin", "")).strip()
    return who if re.fullmatch(r"[0-9]{6,7}", who) and not is_blocked(CID_BLOCKLIST_FILE, who) else ""


def statsim_key():
    try:
        return st.secrets.get("STATSIM_API_KEY", "")
    except Exception:
        return ""


def board(who):
    """The stub was torn: on to the story, the same way as the button of the entrance."""
    st.query_params.clear()
    st.query_params["cid"] = who
    st.session_state["_wr_pressed"] = time.time()
    counted("board", who, season)


def admit(typed):
    """"" when this CID may be checked in now (and its months are then fetched), otherwise why not. The same gate for the box and for an address
    with ?checkin=, which anybody can type: the limits must not be one click away."""
    if not re.fullmatch(r"[0-9]{6,7}", typed):
        return "A CID has 6 or 7 digits, for example 1863530."
    if is_blocked(CID_BLOCKLIST_FILE, typed):
        return "This member has asked for their VATSIM activity not to be shown here."
    if not statsim_key():
        return "Check-in is not possible right now."
    if not wrapped_checkin.known(typed):  # a CID that is already checked in costs nothing: only new ones count
        headers = st.context.headers
        left = _checkin_limiter().wait(st.context.ip_address, headers.get("X-Forwarded-For"), headers.get("User-Agent", ""),
                                       st.session_state.setdefault("_limiter_key", os.urandom(8).hex()), typed, CHECKINS_PER_HOUR, True)
        if left:
            return f"That is enough check-ins from here for now. You can check in again in {math.ceil(left / 60)} {'minute' if left <= 60 else 'minutes'}."
        if not wrapped_checkin.room():
            return "A lot of people are checking in right now. Please try again in a few minutes."
        counted("checkin", typed, season)
    wrapped_checkin.check_in(typed, season, statsim_key())
    return ""


def check_in(typed):
    problem = admit(typed)
    if problem:
        return problem
    st.query_params["checkin"] = typed
    st.rerun()


def boarding_pass(who, opens, live):
    """The pass of a member who checked in; with `live` its stub can be torn off, which opens the story. Its months are fetched beforehand only
    through the gate of check_in_box: after the opening the story fetches them itself."""
    icao = wrapped_checkin.home(who, season)
    if icao:
        place = load_airports().get(icao, {})
        start = f'{escape(icao)}<span>{escape(wrapped_names.city(icao, place))}</span>'
    elif wrapped_checkin.ready(who):
        start = "Your year<span>no flights yet</span>"
    else:
        start = "…<span>Preparing</span>"
    when = f'{opens:%a} {opens.day} {opens:%b}'.upper() + f'<span>{opens:%H:%M} UTC</span>' if opens else "Now<span>Doors are open</span>"
    st.markdown(PASS_CSS + f"""<div class="bp{' live' if live else ''}" data-cid="{who}" role="group" aria-label="Boarding pass">
<div class="bp-m"><div class="bp-t"><small>VatScore Wrapped &nbsp;·&nbsp; Boarding pass</small><small>Passenger</small></div><div class="bp-cid">{who}</div>
<div class="bp-row"><div><small>From</small><b>{start}</b></div><div><small>Boarding</small><b>{when}</b></div><div><small>Status</small><b>Checked in</b></div></div></div>
<button class="bp-s" type="button" aria-label="Tear off the stub and board"><small class="bp-y">Year</small><span class="bp-26">{season % 100:02d}</span><span class="bp-go">Tear to board</span></button></div>
<p class="wr-p wr-when bp-under">{"Tear off the stub to board." if live else "Keep flying, everything until boarding counts."} <button type="button" class="bp-share">Share my pass</button><span class="wr-tip bp-tip" role="status"></span> &nbsp;·&nbsp; <a href="?out=1" target="_self">Not you?</a></p>""", unsafe_allow_html=True)
    if not live:  # before the opening; afterwards the stub is the one thing to do
        with st.container(key="wr_soon"):
            st.page_link("pages/1_CID_Stats.py", label="See my stats")
    st.button("Board", key="wr_board", on_click=board, args=(who,))
    st.iframe(pass_document(who, (opens - datetime.now(timezone.utc)).total_seconds() if opens else 0, f"I'm checked in for VatScore Wrapped {season}"), height=1)
    if not icao and not wrapped_checkin.ready(who):
        waiting_for_home()


@st.fragment(run_every=3)
def waiting_for_home():
    """While the months are fetched: the page is drawn again once the airport is known."""
    if wrapped_checkin.ready(st.query_params.get("checkin", "")):
        st.rerun(scope="app")


def check_in_box(opens):
    who = passenger()
    problem = admit(who) if who else ""  # from the address (this device remembered it): the same limits as typing it
    if who and not problem:
        boarding_pass(who, opens, False)
        return
    with st.form("wr_checkin"):
        typed = st.text_input("VATSIM CID", placeholder="Your CID", max_chars=7, label_visibility="collapsed")
        pressed = st.form_submit_button("Check in")
    problem = check_in(typed.strip()) if pressed else problem
    st.markdown(f'<p class="wr-e" role="alert">{escape(problem)}</p>' if problem else '<p class="wr-p wr-when bp-under ci-line">Check in now and your year is ready the moment boarding starts. <a href="CID_Stats" target="_self">See my stats</a> meanwhile.</p>', unsafe_allow_html=True)
    st.iframe(_DIGITS_ONLY.replace("/*FULLSCREEN*/", fullscreen_script()), height=1)
    st.iframe(pass_document("", 0, ""), height=1)


def boarding_now(who):
    """After the opening, for somebody who checked in: the pass with a stub that can be torn off."""
    st.page_link("app.py", label="Live Radar", icon=":material/arrow_back:")
    st.markdown(f"""<div class="wr-26" aria-hidden="true">{season % 100:02d}</div><p class="wr-n">VatScore Wrapped<span>by vatscore-radar</span></p>
<div class="wr-h soon" role="heading" aria-level="1">Boarding now</div>""", unsafe_allow_html=True)
    boarding_pass(who, None, True)
    st.markdown(info_dock(), unsafe_allow_html=True)
    st.stop()


def poster_screen(number, title, text, board=None, note="", opens=None):
    """A big number, a few words and the way to the statistics. `board`: (seconds, opens, caption, at zero) for the countdown. `opens`: the
    opening is planned, so there is a check-in. Nothing is requested from anywhere, except for the months of somebody who checks in."""
    st.page_link("app.py", label="Live Radar", icon=":material/arrow_back:")
    st.markdown(f"""<div class="wr-26" aria-hidden="true">{number % 100:02d}</div><p class="wr-n">VatScore Wrapped<span>by vatscore-radar</span></p>
<div class="wr-h soon" role="heading" aria-level="1">{title}</div>""", unsafe_allow_html=True)
    counting = bool(board and board[0] > 0)
    if counting:
        st.iframe(countdown_document(*board), height=230)
    st.markdown(f'<p class="wr-p">{text}</p>' + (f'<p class="wr-p wr-when">{escape(note)}</p>' if note else ""), unsafe_allow_html=True)
    if opens:
        check_in_box(opens)
    else:
        with st.container(key="wr_soon"):
            st.page_link("pages/1_CID_Stats.py", label="See my stats")
    st.markdown(info_dock(counting), unsafe_allow_html=True)
    st.stop()


def coming_soon():
    """Before Wrapped opens: something to look forward to."""
    opens = moment(doors["opens"]) if doors["mode"] == "auto" else None
    year_end = datetime(season + 1, 1, 1, tzinfo=timezone.utc)
    # no opening time yet: the one moment that is certain is the end of the year
    planned = opens if opens and opens > now else None
    share = f"VatScore Wrapped {season}, {planned:%A} {planned.day} {planned:%B}" if planned else f"VatScore Wrapped {season} is coming"
    board = ((planned - now).total_seconds(), True, "until boarding starts", "Boarding", share) if planned else ((year_end - now).total_seconds(), False, f"left in {season}", f"{season} has landed.", share)
    note = f"Planned for {wrapped_share.when_text(planned)}. If we are ready sooner, it may open a little earlier." if planned else ""
    poster_screen(season, f"Your {season}, wrapped", "We are still boarding. " + ("Keep flying and controlling, there is still time to add to it." if now < year_end else "Your year is being packed.") + " Meanwhile, have a look at your numbers so far.", board, note, planned)


def all_over(ended):
    """After the closing day. The number behind it is already the next one."""
    poster_screen(ended + 1, f"That was {ended}", f"Wrapped has landed and the doors are closed. Thank you for flying and controlling with us. Your {ended + 1} has already started, and boarding opens again in December.")


def entrance(message=""):
    """The first screen: one question, one line that keeps changing."""
    st.page_link("app.py", label="Live Radar", icon=":material/arrow_back:")
    card = None if message else shared_card()
    lines = [f"That was {card[1]}. Now type your CID and find out what you are."] if card else teasers(season)
    each, part = 3.6, 100 / len(lines)
    heading = (f'<img class="wr-by" src="{card[0]}" alt="{escape(card[1])}, the Wrapped of the friend who sent you here"><div class="wr-h by" role="heading" aria-level="1">Now yours.</div>' if card
               else f'<div class="wr-h" role="heading" aria-level="1">Where did {season}<br>take you?</div>')
    moving = f'<span style="opacity:1">{escape(lines[0])}</span>' if len(lines) == 1 else "".join(f'<span style="animation:wt {each * len(lines):.1f}s {i * each:.1f}s infinite both">{escape(t)}</span>' for i, t in enumerate(lines))
    st.markdown(f"""<style>@keyframes wt{{0%{{opacity:0}}{part * .12:.2f}%{{opacity:1}}{part * .9:.2f}%{{opacity:1}}{part:.2f}%{{opacity:0}}100%{{opacity:0}}}}</style>
<p class="wr-n">VatScore Wrapped<span>by vatscore-radar</span></p>{heading}"""
                + (f'<p class="wr-e" role="alert">{escape(message)}</p>' if message else f'<p class="wr-t">{moving}</p>'), unsafe_allow_html=True)
    with st.form("wr_form"):
        cid = st.text_input("VATSIM CID", placeholder="Your CID", max_chars=7, value=re.sub(r"[^0-9]", "", st.query_params.get("cid", ""))[:7] if message else "", label_visibility="collapsed")
        if st.form_submit_button("Get my Wrapped"):
            st.query_params.clear()
            st.query_params["cid"] = cid.strip() or "none"
            if preview:
                st.query_params["preview"] = token
            st.session_state["_wr_pressed"] = time.time()
            st.rerun()
    st.markdown(info_dock(), unsafe_allow_html=True)
    st.iframe(_DIGITS_ONLY.replace("/*FULLSCREEN*/", fullscreen_script()), height=1)
    st.stop()


def counted(event, cid, year):
    """Once per opened story: a rerun or a second click is not another one."""
    seen = st.session_state.setdefault("_wr_counted", set())
    if event not in EVENTS or (event, cid, year) in seen or preview:
        return
    seen.add((event, cid, year))
    try:
        count(event, cid)
        push_if_due(WRAPPED_COUNTS_FILE)
    except Exception as e:
        error_log.note("wrapped counts", e)  # the story matters more than its statistics


@st.fragment
def counting(cid, year):
    """A hidden box the story writes to when something was watched, saved or copied. A fragment, so the story is left alone."""
    event = st.text_input("vs_wrapped_event", key=f"vs_wrapped_event_{cid}_{year}", label_visibility="collapsed", max_chars=12)
    shared = {"finish": wrapped_share.prepare, "link": wrapped_share.publish}.get(event)
    if shared and st.session_state.get("_wr_story", {}).get("cid") == cid and (event, cid, year) not in st.session_state.get("_wr_counted", set()):
        try:
            shared(st.session_state["_wr_story"])
        except Exception as e:
            error_log.note("wrapped share", e)
    if event not in ("open", "plain", "friend"):  # those two are counted by the server itself
        counted(event, cid, year)


_share_links()
now = datetime.now(timezone.utc)
season = season_of(now)
cid, year = st.query_params.get("cid", "").strip(), season  # only this one: the year before is just there to compare with
doors, token = read_settings(), st.query_params.get("preview", "")
preview = preview_allowed(doors, token, now)
if preview:
    pass  # the admin looks at it before it opens
elif state(doors, now) == "over":
    all_over(season_of(moment(doors["closes"])))
elif state(doors, now) == "soon":
    coming_soon()
if not cid and passenger() and not preview:
    boarding_now(passenger())
if not cid:
    entrance()
if not re.fullmatch(r"[0-9]{6,7}", cid):  # the oldest members have six digits
    entrance("A CID has 6 or 7 digits, for example 1863530.")
if is_blocked(CID_BLOCKLIST_FILE, cid):
    entrance("This member has asked for their VATSIM activity not to be shown here.")
try:
    api_key = st.secrets.get("STATSIM_API_KEY", "")
except Exception:
    api_key = ""
if not api_key:
    entrance("STATSIM_API_KEY is not set, so no flights can be loaded.")
stage = st.empty()
if st.session_state.get("_wr_last") != (cid, year):
    limits, (person, everybody) = read_settings(), _limiters()
    headers = st.context.headers
    left = person.wait(st.context.ip_address, headers.get("X-Forwarded-For"), headers.get("User-Agent", ""), st.session_state.setdefault("_limiter_key", os.urandom(8).hex()),
                       (cid, year), limits["per_hour"], limits["by_address"])
    if left:
        entrance(f"That was {limits['per_hour']} in one hour. You can open the next one in {math.ceil(left / 60)} {'minute' if left <= 60 else 'minutes'}.")
    ticket = os.urandom(8)
    while True:
        place, seconds = everybody.turn(ticket, limits["per_minute_all"], (cid, year))
        if place == DepartureQueue.FULL:
            stage.empty()
            entrance("A lot of people are looking at their year right now. Please come back in a few minutes.")
        if not place:
            break
        st.session_state.pop("_wr_pressed", None)
        with stage.container():
            queueing(place, seconds)
        time.sleep(1)
    st.session_state["_wr_last"] = (cid, year)

pressed = st.session_state.pop("_wr_pressed", 0)
with stage.container():
    waiting(fade=bool(pressed))
began = time.time()
until = counted_until(read_settings(), now)  # since Wrapped was opened nothing more is added, so everybody's numbers stay as they are
last = until or now
# VATSIM first: the hours are VATSIM's own, never a guess from statsim.net, so somebody who comes at a busy moment waits in a fair line for them (and
# sees the place in it). The answer also knows in which months there is anything to ask statsim.net for, and the member's rating, which decides
# whether VATSIM is asked for controller sessions too. What does not depend on each other runs side by side.
line_ticket = os.urandom(8).hex()
shown_place = [0]  # the waiting lines are on the screen already: only a real place in the line (2 or more) changes that


def wait_for(job):
    """The result of `job`, with the place in VATSIM's line on the screen while it waits."""
    while not job.done():
        place = turn_line().place(line_ticket)
        place = place if place > 1 else 0
        if place != shown_place[0]:
            shown_place[0] = place
            with stage.container():
                if place:
                    queueing(place, place * 60 / max(1, read_settings()["vatsim_per_minute"]))
                else:
                    waiting()
        time.sleep(.5)
    return job.result()


with ThreadPoolExecutor(max_workers=2) as pool:
    flying = wait_for(pool.submit(from_vatsim, "Online", cid, year, now, partial(fetch_pilot_year, patience=VATSIM_PATIENCE_S, ticket=line_ticket), until, False))
    if flying is None:
        st.session_state.pop("_wr_last", None)
        stage.empty()
        entrance("VATSIM's logbook is not answering right now, and without it the hours would be wrong. Please try again in a few minutes.")
    rating = flying.get("rating") if flying.get("rating") is not None else known_rating(cid)
    asked_atc = pool.submit(fetch_controlling, cid, year, api_key, now, rating, partial(fetch_atc_sessions_of, patience=VATSIM_PATIENCE_S, ticket=line_ticket), until)
    flight_rows, missing = fetch_year("Flights", cid, year, api_key, now, flown_months(year, now, flying))
    atc_rows, missing_atc = wait_for(asked_atc)
if atc_rows is None:
    st.session_state.pop("_wr_last", None)
    stage.empty()
    entrance("VATSIM did not answer for your controller sessions, and without them the numbers would be wrong. Please try again in a few minutes.")
rating = next((s["rating"] for s in atc_rows if s.get("rating")), rating)
airports = load_airports()
start, end = (datetime(y, 1, 1, tzinfo=timezone.utc) for y in (year, year + 1))
end = min(end, last) if until else end
flights, atc = clean_flights(flight_rows, airports, start, end), clean_atc(atc_rows, start, end)
if missing or missing_atc:
    # a story with missing months would state wrong numbers: better to ask for another try
    st.session_state.pop("_wr_last", None)
    stage.empty()
    entrance("statsim.net did not answer for some months, so the numbers would be wrong. Please try again in a minute.")
if not flights and not atc:
    stage.empty()
    entrance(f"statsim.net has no flights or controller sessions for CID {cid} in {year}.")

online = flying["minutes"] if flights else None
# an unfinished year is compared with the same part of the year before, never with the whole of it
same_day = last.replace(year=year - 1, day=28 if (last.month, last.day) == (2, 29) else last.day) if year == last.year else start
count_before = lambda rows: clean_flights(rows, airports, datetime(year - 1, 1, 1, tzinfo=timezone.utc), same_day)
flew = any(f["nm"] > 1 for f in flights)
plain = st.query_params.get("simple") == "1"
# the story only mentions last year when this one is at least twice as big; the plain slides compare the two years in any case
# and it is left out when statsim.net is slow: nobody should wait for a comparison
wanted = plain or flew and len(flights) >= 20 and time.time() - began < 12
rows = fetch_before(cid, year - 1, api_key, now, 10 ** 9 if plain else len(flights) // 2, lambda r: len(count_before(r)), flying) if wanted else None
before = count_before(rows) if rows else []

home = home_of(flights, airports)[0] if flew else home_field(atc, airports, load_airport_key_map())
scene = load_scene(home, airports[home]["lat"], airports[home]["lon"], wait=2) if home else None
story = build_story(cid, year, flights, atc, airports, scene, last, len(before), airline_name, aircraft_name, online, bool(until))
if story:
    story["atc"] = controller(atc, rating, airports, load_airport_key_map(), area_of, f"{cid}-{year}")
elif not plain:
    story = build_atc_story(cid, year, atc, rating, airports, load_airport_key_map(), area_of, scene, last, SITE, middle_of, three_of, bool(until))
if story:
    try:
        traffic_for(story)
    except Exception as e:
        error_log.note("wrapped traffic", e)  # the story works without that page
# a stored year is ready before the aircraft on the button has left the ground
# on a computer the page changes to full screen after the aircraft has left (see _DIGITS_ONLY): the story comes while it is dark
take_off = 1.1 if re.search(r"Mobi|Android|iPhone|iPad", st.context.headers.get("User-Agent", "")) else 1.7
time.sleep(max(0, min(take_off, pressed + take_off - time.time())))
if story and not plain:
    st.session_state["_wr_story"] = {k: v for k, v in story.items() if k not in ("scene", "log", "traffic", "copy")}  # for the card, when the link is shared
    story["share"], story["preview"] = wrapped_share.short_address(), token if preview else ""
    st.iframe(story_document(story), height=800)
else:
    # neither a completed flight nor enough time on frequency to draw, or the light version was asked for: the plain slides
    st.page_link("app.py", label="Live Radar", icon=":material/arrow_back:")
    st.iframe(wrapped_document({
        **build_wrapped(flights, atc, airports, airline_name, aircraft_name, online), "cid": cid, "year": year, "soFar": year == now.year and not until, "until": f"{last.day} {last:%B %Y}" if until else "", "world": _world(),
        "before": {"flights": len(before), "minutes": 0 if online else round(sum(f["minutes"] for f in before))} if before else None,
    }), height=780)
counting(cid, year)
counted("plain" if plain else "open", cid, year)
# Only now: until a run has ended Streamlit keeps the first screen on the page, and without the waiting screen in front it would show for a moment
stage.empty()
