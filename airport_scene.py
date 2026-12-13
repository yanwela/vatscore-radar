"""The 3D airport of the Wrapped take-off, built for any airport from OpenStreetMap.

build_scene() is pure: raw map elements in, a compact description in metres out (x to the right, z down the runway, the chosen threshold at 0,0).
It picks the runway, the direction and the point to start from so that the terminal comes into view during the roll and lies on the inside
of the turn after lift-off. load_scene() keeps every result on disk and in the data repo, so an airport is downloaded only once."""
import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

import data_sync
from airport_layout import MIRRORS

SCENE_DIR = "airport_scenes"
PUBLIC_DIR = "static/wrapped/scenes"  # a copy the browser can fetch: the story may already be running when the map is ready
VERSION = 1  # raise it when build_scene changes: older files are then built again
ROLL, CLIMB = 520, 900  # metres used on the ground, and from lift-off to the end of the scene
MAX_BUILDINGS, MAX_TAXI, MAX_STANDS = 700, 900, 520
_ICAO = re.compile(r"[A-Z0-9]{3,4}")
_lock, _busy = threading.Lock(), set()
_absent, _failed = {}, {}  # icao -> when the data repo had no scene, when the map servers gave none: not asked again for a while


def build_query(lat, lon):
    near, far = f"(around:3300,{lat:.5f},{lon:.5f})", f"(around:4200,{lat:.5f},{lon:.5f})"
    return (f'[out:json][timeout:60];(way["aeroway"~"^(runway|taxiway|taxilane|apron|terminal|hangar|parking_position)$"]{far};relation["aeroway"="terminal"]{near};'
            f'way["building"]{near};way["natural"~"^(wood|water)$"]{near};way["landuse"="forest"]{near};way["man_made"="tower"]{near};);out tags geom;')


def _num(text, default=None):
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(text or ""))
    return float(m.group(1)) if m else default


def _thin(points, d):
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= d:
            out.append(p)
    return out + [points[-1]]


def _area(q):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1]))) / 2


def _mid(q):
    return sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q)


def _runways(ways):
    """[(ref, width, end a, end b)] in metres; a runway mapped in several pieces is put together again."""
    groups = {}
    for tags, q in ways:
        groups.setdefault(tags.get("ref") or id(q), []).append((tags, q))
    # the ends before a displaced threshold are often mapped as pieces of their own without a name: they belong to the runway they continue
    def turn(p, q):
        (a, b), (c, d) = (p[0], p[-1]), (q[0], q[-1])
        gap = abs(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(d[1] - c[1], d[0] - c[0]))) % 180
        return min(gap, 180 - gap)
    joined = True
    while joined:
        joined = False
        for piece in [k for k in groups if not isinstance(k, str)]:
            tags, q = groups[piece][0]
            home = next((k for k, parts in groups.items() if k != piece and any(turn(q, o) < 4 and min(math.dist(m, n) for m in (q[0], q[-1]) for n in (o[0], o[-1])) < 3 for _t, o in parts)), None)
            if home is not None:
                groups[home] += groups.pop(piece)
                joined = True
                break
    out = []
    for ref, parts in groups.items():
        points = [p for _t, q in parts for p in q]
        a, b = max(((p, q) for p in points for q in points), key=lambda pq: math.dist(*pq))
        if math.dist(a, b) >= 450:
            out.append((ref if isinstance(ref, str) else "", max((_num(t.get("width"), 0) for t, _q in parts), default=0) or (45 if math.dist(a, b) > 1500 else 30), a, b))
    return out


def _name(ref, bearing):
    """The number painted on the end we start from: the half of "17L/35R" that points our way."""
    best, gap = "", 400
    for half in re.split(r"[/;-]", ref):
        m = re.match(r"\s*(\d{1,2})\s*([LRC]?)", half)
        if m:
            d = abs((int(m.group(1)) * 10 - bearing + 180) % 360 - 180)
            if d < gap:
                best, gap = f"{int(m.group(1)):02d}{m.group(2)}", d
    return best if gap <= 40 else f"{(round(bearing / 10) - 1) % 36 + 1:02d}"


def _choose(runways, sights):
    """(score, runway, start end, far end, start distance, side of the turn). `sights`: [(point, weight)] worth looking at."""
    best = None
    for rw in runways:
        for a, b in ((rw[2], rw[3]), (rw[3], rw[2])):
            length = math.dist(a, b)
            ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            seen = [((p[0] - a[0]) * uz - (p[1] - a[1]) * ux, (p[0] - a[0]) * ux + (p[1] - a[1]) * uz, w) for p, w in sights]
            last = max(0, length - ROLL - 250)
            for start in sorted({0, *(min(last, s) for s in range(150, 3000, 150))}):
                sides = {1: 0.0, -1: 0.0}
                for x, z, w in seen:
                    ahead, aside = z - start - ROLL, abs(x)
                    # best: a little ahead of the lift-off point, and a few hundred metres to the side
                    fit = math.exp(-((ahead - 650) / 700) ** 2) * math.exp(-((aside - 480) / 520) ** 2) if aside > 110 else 0
                    sides[1 if x > 0 else -1] += w * fit
                side = max(sides, key=sides.get)
                score = sides[side] * (1 if length > 1400 else .75) + length * 1e-6
                if best is None or score > best[0]:
                    best = (score, rw, a, b, start, side)
    return best


def fill_stands(out):
    """Stands without a direction go; when hardly any are left, a few aircraft are parked along the aprons."""
    out["st"] = [s for s in out["st"] if math.dist(s[:2], s[2:]) > 3]
    if len(out["st"]) < 6:  # no stands (or next to none) on the map: park a few aircraft along the aprons, nose to the edge
        for f in out["ap"]:
            q = list(zip(f[::2], f[1::2]))
            cx, cz = _mid(q)
            for p, r in zip(q, q[1:]):
                for i in range(int(math.dist(p, r) // 55)):
                    t = (i + .5) * 55 / math.dist(p, r)
                    x, z = p[0] + (r[0] - p[0]) * t, p[1] + (r[1] - p[1]) * t
                    l = math.hypot(cx - x, cz - z) or 1
                    out["st"].append([round(v, 1) for v in (x + (cx - x) / l * 45, z + (cz - z) / l * 45, x + (cx - x) / l * 8, z + (cz - z) / l * 8)])
        out["st"] = out["st"][:40]


def build_scene(elements, icao, lat, lon):
    """The scene as a dict, or None when the map has no usable runway."""
    mx, mz = 111320 * math.cos(math.radians(lat)), 111132
    flat = lambda g: [((p["lon"] - lon) * mx, (p["lat"] - lat) * mz) for p in g if p]
    ways = []
    for e in elements:
        tags = e.get("tags") or {}
        if e.get("type") == "way" and len(e.get("geometry") or []) > 1:
            ways.append((tags, flat(e["geometry"])))
        elif e.get("type") == "relation":
            ways += [(tags, flat(m["geometry"])) for m in e.get("members", []) if m.get("role") == "outer" and len(m.get("geometry") or []) > 3]
    runways = _runways([(t, q) for t, q in ways if t.get("aeroway") == "runway"])
    if not runways:
        return None
    terminals = [q for t, q in ways if t.get("aeroway") == "terminal"]
    halls = [q for t, q in ways if (t.get("aeroway") == "hangar" or "building" in t) and _area(q) > 2500]
    aprons = [q for t, q in ways if t.get("aeroway") == "apron"]
    sights = [(p, 4.0 * min(6, _area(q) / 8000) / len(q)) for q in terminals for p in q] + [(_mid(q), min(3, _area(q) / 9000)) for q in halls] + [(_mid(q), .6) for q in aprons]
    _score, (ref, width, _a, _b), a, b, start, side = _choose(runways, sights)
    length = math.dist(a, b)
    ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    bearing = math.degrees(math.atan2(ux, uz)) % 360
    place = lambda p: (round((p[0] - a[0]) * uz - (p[1] - a[1]) * ux, 1), round((p[0] - a[0]) * ux + (p[1] - a[1]) * uz, 1))
    centre = (0, start + ROLL + 500)
    near = lambda q: min(math.dist(p, centre) for p in q)
    join = lambda q: [v for p in q for v in p]
    out = {"v": VERSION, "icao": icao, "name": _name(ref, bearing), "len": round(length), "w": round(min(80, max(18, width))), "start": round(start), "side": side, "hdg": round(bearing),
           "b": [], "tx": [], "ap": [], "st": [], "fo": [], "wa": [], "rw": []}
    buildings, taxi = [], []
    for tags, q0 in ways:
        q, kind = [place(p) for p in q0], tags.get("aeroway")
        d = near(q)
        if kind in ("terminal", "hangar") or "building" in tags or tags.get("man_made") == "tower":
            area, levels = _area(q), _num(tags.get("building:levels"))
            if len(q) < 4 or area < 25 or d > 3400 or any(abs(x) < width / 2 + 35 and -50 < z < length + 50 for x, z in q):
                continue
            tower = tags.get("man_made") == "tower" or tags.get("aeroway") == "control_tower" or tags.get("tower:type") == "airport_control"
            k = "terminal" if kind == "terminal" else "tower" if tower else "tank" if tags.get("man_made") == "storage_tank" else "roof" if tags.get("building") == "roof" else "hall" if area > 3000 or kind == "hangar" else "office"
            h = _num(tags.get("height")) or (levels * 3.6 if levels else {"terminal": 24 if area > 15000 else 12, "tower": 40, "tank": 15, "roof": 7, "hall": 17, "office": 9}[k])
            buildings.append((-(area * (4 if k in ("terminal", "tower") else 1)) / (300 + d), [k, round(min(h, 160), 1), join(_thin(q, 3))]))
        elif kind in ("taxiway", "taxilane") and d < 2600:
            taxi.append((d, join(_thin(q, 6))))
        elif kind == "apron" and len(q) > 3:
            out["ap"].append(join(_thin(q, 5)))
        elif kind == "parking_position" and d < 2200 and math.dist(q[0], q[-1]) > 3:  # a single point does not say which way the nose goes
            out["st"].append([*q[0], *q[-1]])
        elif (tags.get("natural") == "wood" or tags.get("landuse") == "forest") and d < 3000 and len(q) > 3:
            out["fo"].append(join(_thin(q, 15)))
        elif tags.get("natural") == "water" and d < 3500 and len(q) > 3:
            out["wa"].append(join(_thin(q, 10)))
    out["b"] = [b_ for _s, b_ in sorted(buildings, key=lambda t: t[0])[:MAX_BUILDINGS]]
    out["tx"] = [t for _d, t in sorted(taxi, key=lambda t: t[0])[:MAX_TAXI]]
    out["st"] = sorted(out["st"], key=lambda s: math.dist(s[2:], centre))[:MAX_STANDS]
    out["rw"] = [[w, *place(p), *place(q)] for r, w, p, q in runways if (r, w, p, q) != (ref, width, _a, _b)]
    fill_stands(out)
    return out


def fetch_elements(lat, lon, timeout=45, mirrors=MIRRORS):
    """Raw map elements, from whichever public server answers first; None when none does."""
    query = build_query(lat, lon)

    def ask(url):
        r = requests.post(url, data={"data": query}, headers={"User-Agent": "VatScoreRadar"}, timeout=timeout)
        r.raise_for_status()
        found = r.json().get("elements") or []
        if not any((e.get("tags") or {}).get("aeroway") == "runway" for e in found):
            raise ValueError("no runway in the answer")  # a regional mirror answers "nothing" for airports elsewhere
        return found

    pool = ThreadPoolExecutor(max_workers=len(mirrors))
    try:
        for done in as_completed([pool.submit(ask, u) for u in mirrors], timeout=timeout + 5):
            if not done.exception():
                return done.result()
    except Exception:
        pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return None


def _path(icao):
    return f"{SCENE_DIR}/{icao}.json"


def _stored(icao):
    path = _path(icao)
    repo = lambda: None if time.time() - _absent.get(icao, 0) < 600 else data_sync.pull_one(path) or _absent.__setitem__(icao, time.time())
    for read in (lambda: open(path, encoding="utf-8").read() if os.path.exists(path) else None, repo):
        try:
            text = read()
            scene = json.loads(text) if text else None
        except Exception:
            continue
        if isinstance(scene, dict) and scene.get("v") == VERSION:
            if not os.path.exists(path):
                _write(path, text)
            return scene
    return None


def _write(path, text):
    os.makedirs(SCENE_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.makedirs(PUBLIC_DIR, exist_ok=True)
    public = f"{PUBLIC_DIR}/{os.path.basename(path)}"
    with open(public + ".part", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(public + ".part", public)  # never half a file


def _make(icao, lat, lon):
    try:
        elements = None
        for pause in (0, 20, 60, 180):  # the public servers are often busy for a moment
            time.sleep(pause)
            elements = fetch_elements(lat, lon)
            if elements:
                break
        scene = build_scene(elements, icao, lat, lon) if elements else None
        if scene:
            _write(_path(icao), json.dumps(scene, separators=(",", ":")))
            data_sync.push_background(_path(icao), f"airport scene {icao}")
            _absent.pop(icao, None)
        else:
            _failed[icao] = time.time()
    except Exception:
        pass
    finally:
        with _lock:
            _busy.discard(icao)


def load_scene(icao, lat, lon, wait=25):
    """The stored scene, or a freshly built one if the map servers answer within `wait` seconds. Otherwise None: the work goes on in the
    background and the next visitor finds it ready."""
    icao = str(icao).strip().upper()
    if not _ICAO.fullmatch(icao):
        return None
    scene = _stored(icao)
    if scene:
        return scene
    with _lock:
        if icao not in _busy and len(_busy) < 4 and time.time() - _failed.get(icao, 0) > 3600:  # the public map servers are shared: never more than a few airports at a time
            _busy.add(icao)
            threading.Thread(target=_make, args=(icao, lat, lon), daemon=True).start()
    end = time.time() + wait
    while time.time() < end:
        with _lock:
            if icao not in _busy:
                break
        time.sleep(.3)
    return _stored(icao) if os.path.exists(_path(icao)) else None
