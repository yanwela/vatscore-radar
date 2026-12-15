"""The wide picture of a shared Wrapped (1200 x 630), drawn on the server in the style of the poster in wrapped_story.html. Only numbers and
titles that the story itself worked out go in, so nobody can put a picture of their own on this site."""
import html
import io
import json
import math
import os
import threading
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_DIR = os.path.dirname(os.path.abspath(__file__))
W, H, Z = 1200, 630, 2  # everything is drawn at twice the size and scaled down
CX, CY, RR = 880, 315, 262
RAINBOW = ("#ff5fa8", "#ffd36b", "#7dffcf", "#62b5ff", "#c38bff", "#ff5fa8")
_lock = threading.Lock()  # one picture at a time: the server is small


def card_data(story):
    """The few things the picture needs, from the data of a story."""
    title, colours, at = story["tags"][0][0], story["tags"][0][6], story["tags"][0][3:5]
    number = lambda key: float(story.get(key) or 0)
    if story.get("onlyAtc"):
        facts = [(number("hours"), "hours"), (number("n"), "sessions"), (number("places"), "positions")]
    elif number("atcHours") > number("hours"):
        facts = [(number("atcHours"), "hours on ATC"), (number("n"), "flights"), (number("hours"), "hours flying")]
    else:
        facts = [(number("hours"), "hours"), (number("n"), "flights"), (number("nm"), "NM")]
    whole = lambda v: math.floor(v + .5)  # like the story: 438.5 is 439
    facts = [[f"{whole(v):,}", name[:-1] if whole(v) == 1 and name.endswith("s") else name] for v, name in facts]
    lines = [[*f["a"], *f["b"], round(f.get("nm") or 0), *([f["ring"], *f["arc"], round(f.get("min") or 0)] if f.get("ring") else [])] for f in story["flights"][:1500]]
    return {"v": 1, "cid": str(story["cid"]), "year": int(story["year"]), "title": html.unescape(title), "colours": list(colours), "at": list(at), "facts": facts, "lines": lines}


@lru_cache(maxsize=64)
def _font(name, size, *axes):
    font = ImageFont.truetype(os.path.join(_DIR, "fonts", name + ".ttf"), size)
    wanted = dict(zip((b"Weight", b"Width"), axes))
    font.set_variation_by_axes([wanted.get(a["name"], a["default"]) for a in font.get_variation_axes()])
    return font


def _rgb(colour):
    return np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)


def _point(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.sin(lo), np.sin(la), np.cos(la) * np.cos(lo)], axis=-1)


def _unit(v):
    return v / max(1e-9, np.linalg.norm(v))


def _path(line, i, steps=90):
    """A flight as points in space, with the same little arc above the ground as in the story; a controller session is a ring."""
    t = np.linspace(0, 1, steps + 1)[:, None]
    a = _point(line[0], line[1])
    if len(line) > 5:
        east = _unit(np.cross([0, 1, 0], a))
        g, q = (line[6] + t * line[7]) * 2 * math.pi, math.radians(line[5])
        return (a * math.cos(q) + (east * np.cos(g) + np.cross(a, east) * np.sin(g)) * math.sin(q)) * 1.0025
    b = _point(line[2], line[3])
    w = math.acos(max(-1.0, min(1.0, float(a @ b))))
    if w < 1e-4 or math.pi - w < 1e-4:
        return np.repeat(a[None], steps + 1, axis=0)
    high = min(.2, .012 + w * .085) * (1 + .35 * ((i * 7919 % 100) / 100 - .5))
    return (a * np.sin((1 - t) * w) + b * np.sin(t * w)) / math.sin(w) * (1.002 + high * np.sin(np.pi * t).clip(0) ** .8)


@lru_cache(maxsize=1)
def _land():
    with open(os.path.join(_DIR, "static", "wrapped", "world.json"), encoding="utf-8") as f:
        rings = json.load(f)["land"]
    out = []
    for q in rings:
        if len(q) >= 24:
            xy = np.array(q, dtype=np.float32).reshape(-1, 2)[::2 if len(q) > 120 else 1] / 10
            out.append(_point(xy[:, 1], xy[:, 0]))
    return out


def _fit(draw, text, x, y, name, size, axes, width, fill="#fff"):
    """Writes on the baseline `y`, smaller when the text would be wider than `width`."""
    while size > 14 and draw.textlength(text, font=_font(name, size * Z, *axes)) > width * Z:
        size -= 2
    draw.text((x * Z, y * Z), text, font=_font(name, size * Z, *axes), fill=fill, anchor="ls")


BLACK, TEXT = (900, 75), (500, 100)


def draw_card(data):
    with _lock:
        return _draw(data)


def _draw(data):
    w, h, c = W * Z, H * Z, [_rgb(x) for x in data["colours"]]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / Z
    img = np.empty((h, w, 3), np.float32)
    img[:] = c[0]

    def over(colour, alpha):
        a = np.asarray(alpha, np.float32)[..., None]
        img[:] = img * (1 - a) + colour * a

    def mask(fill=0):
        m = Image.new("L", (w, h), fill)
        return m, ImageDraw.Draw(m)

    for x, y, r, colour in ((1180, 0, 820, c[1]), (900, 640, 560, c[2])):
        over(colour, (1 - np.hypot(xx - x, yy - y) / r).clip(0, 1))
    # one wavy ring per flight, like the edge of a ticket stamp
    m, d = mask()
    lines, t = data["lines"], np.radians(np.arange(0, 361, 2))
    step = min(7, 420 / len(lines))
    for k, f in enumerate(lines):
        n = 5 + round(f[8] / 40 if len(f) > 5 else f[4] / 900)
        r = RR + 22 + k * step + (6 + k * .15) * np.sin(n * t + math.radians(f[1]) * 3 + math.radians(f[2]) * 5)
        d.line([(x, y) for x, y in zip((CX + r * np.cos(t)) * Z, (CY + r * np.sin(t)) * Z)], fill=round(255 * (.15 + .5 * (1 - k / len(lines)))), width=3)
    along = (((xx - 400) * (W - 400) + yy * H) / ((W - 400) ** 2 + H ** 2)).clip(0, 1)
    rainbow = np.stack([np.interp(along, np.linspace(0, 1, 6), [_rgb(x)[i] for x in RAINBOW]) for i in range(3)], axis=-1)
    over(rainbow, np.asarray(m, np.float32) / 255)
    # the globe, turned to where this year was spent
    front = _point(*data["at"])
    east = _unit(np.cross([0, 1, 0], front))
    north = np.cross(front, east)
    flat = lambda p: (np.stack([CX + RR * (p @ east), CY - RR * (p @ north)], axis=-1) * Z, p @ front)
    m, d = mask()
    d.ellipse([(CX - RR) * Z, (CY - RR) * Z, (CX + RR) * Z, (CY + RR) * Z], fill=255)
    disc = np.asarray(m, np.float32) / 255
    light = (np.hypot(xx - 800, yy - 200) / 300).clip(0, 1)[..., None]
    over(c[1] * (1 - light) + c[0] * light, disc)
    land = np.zeros((h, w), np.bool_)
    for p in _land():
        deep = p @ front
        if not (deep > 0).any():
            continue
        behind = deep < 0
        if behind.any():  # what lies behind the edge is laid along it
            q = p[behind] - front * deep[behind][:, None]
            p = p.copy()
            p[behind] = q / np.linalg.norm(q, axis=1, keepdims=True).clip(1e-6)
        xy = flat(p)[0]
        x0, y0 = np.floor(xy.min(0)).astype(int).clip(0)
        x1, y1 = np.ceil(xy.max(0)).astype(int) + 1
        x1, y1 = min(x1, w), min(y1, h)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        part = Image.new("1", (int(x1 - x0), int(y1 - y0)))
        ImageDraw.Draw(part).polygon([tuple(v) for v in xy - (x0, y0)], fill=1)
        land[y0:y1, x0:x1] ^= np.asarray(part)  # a ring inside another one is a lake
    over(c[2], land * disc * .8)
    glow, dg = mask()
    sharp, ds = mask()
    for i, f in enumerate(lines):
        xy, deep = flat(_path(f, i))
        hidden = (deep < 0) & (np.hypot(*(xy / Z - (CX, CY)).T) < RR)
        run = []
        for point, away in [*zip(map(tuple, xy), hidden), (None, True)]:
            if not away:
                run.append(point)
                continue
            if len(run) > 1:
                dg.line(run, fill=70, width=9 * Z, joint="curve")
                ds.line(run, fill=242, width=5, joint="curve")
            run = []
        if len(f) <= 5:
            ends, deep = flat(np.stack([_point(f[0], f[1]), _point(f[2], f[3])]))
            for (x, y), z in zip(ends, deep):
                if z > 0:
                    ds.ellipse([x - 8, y - 8, x + 8, y + 8], fill=255)
    for m in (glow, sharp):
        over(np.float32([255, 255, 255]), np.asarray(m, np.float32) / 255)
    over(c[0], np.interp(xx, [0, 471, 760], [1, .93, 0]) * (xx < 760))
    out = Image.fromarray(img.clip(0, 255).astype(np.uint8))
    # the year, standing on its side at the right edge
    font = _font("anybody", 235 * Z, *BLACK)
    box = font.getbbox(str(data["year"]), anchor="ls")
    year = Image.new("L", (box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(year).text((-box[0], -box[1]), str(data["year"]), font=font, fill=255, anchor="ls")
    year = year.rotate(-90, expand=True)
    out.paste((255, 255, 255), (1182 * Z - year.width, (h - year.height) // 2), year)
    d = ImageDraw.Draw(out)
    the, name = ("The", data["title"][4:]) if data["title"].startswith("The ") else ("", data["title"])
    wide = lambda text, size: d.textlength(text, font=_font("anybody", size * Z, *BLACK)) / Z
    words = data["title"].split()
    if wide(name, 120) > 590 and len(words) > 2:  # a long title takes both lines
        rows = min(((" ".join(words[:k]), " ".join(words[k:])) for k in range(1, len(words))), key=lambda pair: max(wide(t, 100) for t in pair))
        size = 130
        while max(wide(t, size) for t in rows) > 570 and size > 50:
            size -= 2
        _fit(d, rows[0], 57, 146, "anybody", size, BLACK, 590)
        _fit(d, rows[1], 57, 146 + size * 1.02, "anybody", size, BLACK, 590)
    else:
        _fit(d, the, 58, 130, "anybody", 92, BLACK, 500)
        _fit(d, name, 56, 270, "anybody", 168, BLACK, 590)
    # the three numbers share one size and stand next to each other, however long they are
    facts, gap = data["facts"], 44
    size = 84
    widths = lambda: [max(d.textlength(v, font=_font("anybody", size * Z, *BLACK)), d.textlength(n, font=_font("archivo", 32 * Z, *TEXT))) / Z for v, n in facts]
    while sum(widths()) + gap * (len(facts) - 1) > 590 and size > 40:
        size -= 2
    x = 58
    for (v, n), wide in zip(facts, widths()):
        _fit(d, v, x, 430, "anybody", size, BLACK, 590)
        _fit(d, n, x, 474, "archivo", 32, TEXT, 300)
        x += wide + gap
    d.rectangle([58 * Z, 516 * Z, 598 * Z, 519 * Z], fill="#fff")
    _fit(d, "Which one are you?", 58, 582, "anybody", 54, BLACK, 540)
    file = io.BytesIO()
    out.resize((W, H), Image.LANCZOS).save(file, "JPEG", quality=92, subsampling=0)
    return file.getvalue()


def draw_teaser(opens, season):
    """The picture of a link that is shared before Wrapped opens: the coming soon screen with the opening on a departure board. `opens`: a
    datetime, or None when no time is planned yet."""
    with _lock:
        return _teaser(opens, season)


def _teaser(opens, season):
    w, h = W * Z, H * Z
    out = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(out)
    # the year behind everything, as on the coming soon screen
    big = _font("anybody", 760 * Z, 900, 150)
    d.text((w / 2, h / 2 + 62 * Z), f"{season % 100:02d}", font=big, fill=(22, 22, 22), anchor="mm")
    d.text((w / 2, 58 * Z), "VatScore Wrapped", font=_font("archivo", 26 * Z, 600, 100), fill="#fff", anchor="ms")
    d.text((w / 2, 82 * Z), "by vatscore-radar", font=_font("archivo", 17 * Z, 500, 100), fill=(180, 180, 180), anchor="ms")
    title, size = f"Your {season}, wrapped", 92
    while d.textlength(title, font=_font("unbounded", size * Z, 500)) > 1060 * Z:
        size -= 2
    d.text((w / 2, 282 * Z), title, font=_font("unbounded", size * Z, 500), fill="#fff", anchor="ms")
    # the opening on the flaps of a departure board
    words = [f"{opens:%a} {opens.day} {opens:%b}".upper(), f"{opens:%H:%M} UTC"] if opens else ["COMING", "SOON"]
    tile, gap, space, digit = 48 * Z, 5 * Z, 30 * Z, _font("anybody", 58 * Z, 900, 75)
    cells = " ".join(words)
    total = sum(space if c == " " else tile + gap for c in cells) - gap
    x, top = (w - total) / 2, 352 * Z
    for c in cells:
        if c == " ":
            x += space
            continue
        d.rounded_rectangle([x, top, x + tile, top + 68 * Z], radius=6 * Z, fill=(36, 36, 36))
        d.rectangle([x, top + 34 * Z - Z, x + tile, top + 34 * Z + Z], fill=(0, 0, 0))
        d.text((x + tile / 2, top + 34 * Z), c, font=digit, fill="#fff", anchor="mm")
        x += tile + gap
    d.text((w / 2, 494 * Z), "Flights, hours, airports and a title of your own.", font=_font("archivo", 30 * Z, 500, 100), fill=(230, 230, 230), anchor="ms")
    file = io.BytesIO()
    out.resize((W, H), Image.LANCZOS).save(file, "JPEG", quality=92, subsampling=0)
    return file.getvalue()


def draw_pass(cid, start, city, opens, season):
    """The picture of a shared boarding pass: the pass as on the coming soon screen, on black. `start`: the airport code or None."""
    with _lock:
        return _pass(cid, start, city, opens, season)


def _pass(cid, start, city, opens, season):
    w, h = W * Z, H * Z
    out = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(out)
    d.text((w / 2, h / 2 + 62 * Z), f"{season % 100:02d}", font=_font("anybody", 760 * Z, 900, 150), fill=(22, 22, 22), anchor="mm")
    d.text((w / 2, 58 * Z), "VatScore Wrapped", font=_font("archivo", 26 * Z, 600, 100), fill="#fff", anchor="ms")
    d.text((w / 2, 82 * Z), "by vatscore-radar", font=_font("archivo", 17 * Z, 500, 100), fill=(180, 180, 180), anchor="ms")
    x0, y0, x1, y1, cut = 150 * Z, 150 * Z, 1050 * Z, 500 * Z, 860 * Z  # the pass, and where its stub begins
    panel, hole, small = (36, 36, 36), (0, 0, 0), _font("archivo", 15 * Z, 600, 100)
    d.rounded_rectangle([x0, y0, x1, y1], radius=22 * Z, fill=panel)
    for y in (y0, y1):
        d.ellipse([cut - 16 * Z, y - 16 * Z, cut + 16 * Z, y + 16 * Z], fill=hole)
    for y in range(int(y0 + 26 * Z), int(y1 - 26 * Z), 18 * Z):
        d.rectangle([cut - Z, y, cut + Z, y + 9 * Z], fill=hole)
    label = lambda x, y, text: d.text((x, y), text.upper(), font=small, fill=(140, 140, 140), anchor="ls")
    label(x0 + 42 * Z, y0 + 52 * Z, "Boarding pass")
    label(cut - 42 * Z - d.textlength("PASSENGER", font=small), y0 + 52 * Z, "Passenger")
    d.text((x0 + 40 * Z, y0 + 150 * Z), str(cid), font=_font("anybody", 104 * Z, 900, 75), fill="#fff", anchor="ls")
    big, sub = _font("archivo", 30 * Z, 800, 100), _font("archivo", 21 * Z, 500, 100)
    cols = [("From", start or "Your year", city if start else ""), ("Boarding", f"{opens:%a} {opens.day} {opens:%b}".upper() if opens else "Now", f"{opens:%H:%M} UTC" if opens else ""), ("Status", "Checked in", "")]
    for (name, value, under), x in zip(cols, (x0 + 42 * Z, x0 + 242 * Z, x0 + 472 * Z)):
        label(x, y0 + 222 * Z, name)
        d.text((x, y0 + 262 * Z), value, font=big, fill="#fff", anchor="ls")
        if under:
            d.text((x, y0 + 294 * Z), under, font=sub, fill=(190, 190, 190), anchor="ls")
    label((cut + x1) / 2 - d.textlength("YEAR", font=small) / 2, y0 + 112 * Z, "Year")
    d.text(((cut + x1) / 2, y0 + 232 * Z), f"{season % 100:02d}", font=_font("anybody", 120 * Z, 900, 75), fill="#fff", anchor="ms")
    d.text((w / 2, 570 * Z), "Check in for yours. Boarding opens " + (f"{opens:%A} {opens.day} {opens:%B}, {opens:%H:%M} UTC." if opens else "now."), font=_font("archivo", 26 * Z, 500, 100), fill=(230, 230, 230), anchor="ms")
    file = io.BytesIO()
    out.resize((W, H), Image.LANCZOS).save(file, "JPEG", quality=92, subsampling=0)
    return file.getvalue()
