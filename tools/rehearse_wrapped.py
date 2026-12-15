"""Plays Wrapped from start to end for different kinds of members, before the opening.

    py -3.12 tools/rehearse_wrapped.py                    members picked from the live network
    py -3.12 tools/rehearse_wrapped.py --cid 123 456      these members (others are added to fill the kinds)
    py -3.12 tools/rehearse_wrapped.py --phone            also every story in a phone sized window

Kinds: pilots online now, controllers online now, members who joined this year, and a number that is no member. Every scene of each story is
shown once (the story has window.shot() for that), JavaScript errors and error boxes are collected, and a contact sheet with all scenes of each
member is saved, to be looked at for text that runs out of its place. The plain slides (?simple=1) are opened as well.
Runs in a temporary copy like check_site.py, with Wrapped switched open there, so nothing is counted or saved anywhere."""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_site import make_copy, server_errors, wrapped_door  # noqa: E402

OUT = os.path.join(tempfile.gettempdir(), "vatscore-rehearsal")
STORY_LIMIT = 150  # seconds for one member: statsim.net and VATSIM can be slow, and the queue waits for VATSIM's limit


def members(given):
    import requests
    feed = requests.get("https://data.vatsim.net/v3/vatsim-data.json", timeout=20).json()
    pilots = sorted((p for p in feed["pilots"] if p.get("flight_plan")), key=lambda p: p["logon_time"])
    controllers = [c for c in feed["controllers"] if c.get("facility", 0) > 0 and c.get("rating", 0) > 1]
    newest = sorted(feed["pilots"] + feed["controllers"], key=lambda p: -p["cid"])
    out = [(str(c), "given") for c in given]
    picks = [("pilot, long online", pilots[:1]), ("pilot", pilots[len(pilots) // 2:len(pilots) // 2 + 1]), ("pilot, short online", pilots[-1:]),
             ("controller", controllers[:2]), ("newest member online", newest[:2])]
    for kind, rows in picks:
        out += [(str(r["cid"]), kind) for r in rows if str(r["cid"]) not in {c for c, _ in out}]
    return out + [("1999999", "no member")]


HARMLESS = ("/_stcore/health", "/_stcore/host-config", "status of 404")  # Streamlit's own checks under a page address; scene files asked for again until they are built


def real(messages):
    return [m for m in messages if not any(h in m for h in HARMLESS)]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def story_frame(page):
    for frame in page.frames:
        try:
            if not frame.is_detached() and frame.evaluate("typeof window.shot === 'function' && (() => { try { return S.length > 0 && typeof D === 'object' } catch (e) { return false } })()"):
                return frame
        except Exception:
            pass
    return None


def play(browser, base, cid, kind, size, sheet_name):
    """(result line, problems)"""
    from PIL import Image
    problems, js = [], []
    page = browser.new_page(viewport=size)
    page.on("pageerror", lambda e: js.append(str(e)[:200]))
    page.on("console", lambda m: m.type == "error" and js.append("console: " + m.text[:200]))
    try:
        page.goto(f"{base}/Wrapped?cid={cid}", wait_until="domcontentloaded", timeout=60000)
        end, frame, said = time.time() + STORY_LIMIT, None, ""
        while time.time() < end and frame is None:
            page.wait_for_timeout(1500)
            if page.locator("[data-testid=stException]").count():
                problems.append("error box on the page")
                break
            frame = story_frame(page)
            if frame is None:  # the plain slides, or a message of the entrance
                for f in page.frames:
                    try:
                        if f.locator("meta[name=page][content=vatsim-wrapped-plain]").count():
                            page.wait_for_timeout(3000)
                            page.screenshot(path=os.path.join(OUT, sheet_name + ".png"))
                            return f"{cid:>8}  {kind:<22} plain slides", problems + real(js)
                    except Exception:
                        pass
                said = " ".join(t.strip() for t in page.locator("[data-testid=stMarkdownContainer], [data-testid=stAlert]").all_inner_texts() if t.strip())[-200:]
                if "has no flights" in said or "6 or 7 digits" in said:
                    return f"{cid:>8}  {kind:<22} no story, as it should be: {said.split('.')[0][-90:]}", problems + real(js)
                if "did not answer" in said:
                    return f"{cid:>8}  {kind:<22} statsim.net did not answer", problems + real(js) + ["statsim.net did not answer"]
        if frame is None:
            return f"{cid:>8}  {kind:<22} no story after {STORY_LIMIT} s", problems + real(js) + ["the story never came"]
        page.wait_for_timeout(2500)
        scenes = frame.evaluate("S.map(s => s.id)")
        facts = frame.evaluate("({n: D.n, hours: D.hours, atc: !!D.atc, at: typeof AT !== 'undefined' && AT, cards: D.tags.length, traffic: !!D.traffic})")
        shots = []
        for k, name in enumerate(scenes):
            for x in (0.25, 0.9):
                try:
                    frame.evaluate(f"window.shot({k}, {x})")
                    page.wait_for_timeout(350)
                except Exception as e:
                    problems.append(f"scene {name}: {str(e)[:150]}")
            if page.locator("[data-testid=stException]").count():
                problems.append(f"error box after scene {name}")
            shots.append((name, Image.open(__import__("io").BytesIO(page.screenshot()))))
        # one sheet: all scenes side by side, small
        w, h = shots[0][1].size
        cols, scale = 4, 0.3
        sheet = Image.new("RGB", (int(w * scale) * cols, int(h * scale) * ((len(shots) + cols - 1) // cols)), "#000")
        for j, (_, im) in enumerate(shots):
            sheet.paste(im.convert("RGB").resize((int(w * scale), int(h * scale))), ((j % cols) * int(w * scale), (j // cols) * int(h * scale)))
        sheet.save(os.path.join(OUT, sheet_name + ".png"))
        who = "controller story" if facts["at"] else f"{facts['n']} flights, {facts['hours']} h"
        return f"{cid:>8}  {kind:<22} {len(scenes)} scenes, {who}, {facts['cards']} cards{', traffic page' if facts['traffic'] else ''}", problems + real(js)
    except Exception as e:
        return f"{cid:>8}  {kind:<22} could not be played", problems + real(js) + [str(e).splitlines()[0][:200]]
    finally:
        page.close()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    options = argparse.ArgumentParser()
    options.add_argument("--cid", nargs="*", default=[])
    options.add_argument("--phone", action="store_true")
    options = options.parse_args()
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    folder = tempfile.mkdtemp(prefix="vatscore-rehearsal-")
    bad = 0
    try:
        make_copy(folder)
        wrapped_door(folder, True)
        with open(os.path.join(folder, "wrapped_settings.json"), encoding="utf-8") as f:
            settings = json.load(f)
        settings.update(per_hour=500, per_minute_all=500)  # one tester opens many members: the limit per visitor must not stop that
        with open(os.path.join(folder, "wrapped_settings.json"), "w", encoding="utf-8") as f:
            json.dump(settings, f)
        port = free_port()
        log = open(os.path.join(folder, "server.log"), "w", encoding="utf-8")
        server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", str(port), "--server.address", "localhost", "--server.headless", "true",
                                   "--server.fileWatcherType", "none"], cwd=folder, stdout=log, stderr=log, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        try:
            base = f"http://localhost:{port}"
            for _ in range(60):
                try:
                    urllib.request.urlopen(base + "/_stcore/health", timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            from playwright.sync_api import sync_playwright
            sizes = [("computer", {"width": 1366, "height": 768})] + ([("phone", {"width": 390, "height": 844})] if options.phone else [])
            with sync_playwright() as p:
                browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                for cid, kind in members(options.cid):
                    for device, size in sizes:
                        began = time.time()
                        line, problems = play(browser, base, cid, kind + ("" if device == "computer" else ", phone"), size, f"{cid}-{device}")
                        print(("FAIL  " if problems else "ok    ") + line + f"  ({time.time() - began:.0f} s)", flush=True)
                        for problem in sorted(set(problems)):
                            print("        " + problem, flush=True)
                        bad += bool(problems)
                    plain = play(browser, base, cid + "&simple=1", kind + ", plain", {"width": 1366, "height": 768}, f"{cid}-plain")
                    print(("FAIL  " if plain[1] else "ok    ") + plain[0], flush=True)
                    for problem in sorted(set(plain[1])):
                        print("        " + problem, flush=True)
                    bad += bool(plain[1])
                browser.close()
            time.sleep(7)
        finally:
            server.terminate()
            server.wait(20)
            log.close()
        noted = [f"{'quiet' if e.get('handled') else 'crash'} on {e['page']}: {e['type']}: {e['message']} ({e['place']})" for k, e in server_errors(folder).items()]
        print("Server: " + ("no errors" if not noted else ""))
        for n in noted:
            print("        " + n)
        bad += len(noted)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(f"\nContact sheets of every scene: {OUT}")
    print("Everything played." if not bad else f"{bad} problem(s).")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
