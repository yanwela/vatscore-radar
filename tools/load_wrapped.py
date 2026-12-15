"""What the opening of Wrapped looks like when many people come at once, without asking VATSIM or statsim.net anything.

    py -3.12 tools/load_wrapped.py --visitors 30 --within 60

A fake VATSIM (10 requests a minute per address, then 429 and a ban of 180 s, like the real one) and a fake statsim.net (slow answers) run on this
machine; the site, in a temporary copy, is pointed at them. `--visitors` people arrive spread over `--within` seconds and each opens a different
CID. For every visitor: how long until the story was there, whether the queue or a "come back later" message was shown, and whether the hours came
from VATSIM (right) or only from statsim.net (too low, it misses many landings)."""
import argparse
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_site import make_copy, server_errors, wrapped_door  # noqa: E402

AIRPORTS = ["EGLL", "EDDF", "LTFM", "KJFK", "LFPG", "EHAM", "LEMD", "OMDB", "KLAX", "LIRF", "LSZH", "EKCH", "LOWW", "ESSA", "EBBR"]
TYPES = ["B738", "A320", "A20N", "B77W", "A359", "B789", "A321", "C172"]
YEAR = datetime.now(timezone.utc).year
PATCH = '''import os as _os, requests as _rq
_F = _os.environ.get("FAKE_APIS")
if _F and not getattr(_rq.Session, "_faked", False):
    _real = _rq.Session.request
    def _request(self, method, url, *a, **k):
        for host, path in (("https://api.vatsim.net", "/vatsim"), ("https://api.statsim.net", "/statsim")):
            if str(url).startswith(host):
                url = _F + path + str(url)[len(host):]
        return _real(self, method, url, *a, **k)
    _rq.Session.request, _rq.Session._faked = _request, True
'''


def flights_of(cid):
    """The same made-up year for a CID every time: (VATSIM connections, statsim.net flights)."""
    rng = random.Random(int(cid))
    start, out = datetime(YEAR, 1, 3, tzinfo=timezone.utc), []
    now = datetime.now(timezone.utc) - timedelta(days=1)
    at = start
    for k in range(rng.randint(15, 140)):
        at += timedelta(hours=rng.randint(20, 90))
        if at > now:
            break
        dep, arr = rng.sample(AIRPORTS, 2)
        minutes = rng.randint(50, 600)
        out.append({"id": f"{cid}{k}", "callsign": rng.choice(["THY", "DLH", "BAW", "AFR"]) + str(rng.randint(10, 999)), "departure": dep, "destination": arr,
                    "aircraft": rng.choice(TYPES), "loggedOn": at.isoformat(), "departed": (at + timedelta(minutes=20)).isoformat(),
                    "arrived": (at + timedelta(minutes=minutes)).isoformat() if rng.random() > .35 else None,  # statsim misses many landings
                    "loggedOff": (at + timedelta(minutes=minutes + 15)).isoformat()})
    rating = 3 if int(cid) % 7 == 0 else 2 if int(cid) % 5 == 0 else 1  # controllers, rated members who did not control this year, observers
    connections = [{"id": int(f["id"]), "type": 1, "rating": rating, "callsign": f["callsign"], "start": f["loggedOn"].replace("+00:00", "Z"), "end": f["loggedOff"].replace("+00:00", "Z")} for f in out]
    return connections[::-1], out


def sessions_of(cid):
    """Every seventh made-up member also controls: a few tower sessions."""
    if int(cid) % 7:
        return []
    rng = random.Random(int(cid) + 1)
    starts = sorted(datetime(YEAR, rng.randint(1, 11), rng.randint(1, 28), 18, tzinfo=timezone.utc) for _ in range(rng.randint(3, 9)))
    return [{"loggedOn": at.isoformat(), "loggedOff": (at + timedelta(minutes=rng.randint(45, 240))).isoformat()} for at in starts]


class Fake(BaseHTTPRequestHandler):
    lock, asks, banned_until, log = threading.Lock(), [], 0.0, []

    def log_message(self, *a):
        pass

    def answer(self, code, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        parts = url.path.strip("/").split("/")
        if parts[0] == "vatsim":
            now = time.time()
            with Fake.lock:
                Fake.asks = [t for t in Fake.asks if now - t < 60]
                if now < Fake.banned_until:
                    code = 429
                elif len(Fake.asks) >= 10:
                    Fake.banned_until, code = now + 180, 429
                else:
                    Fake.asks.append(now)
                    code = 200
                Fake.log.append((now, "vatsim", parts[-1], parts[3] if len(parts) > 3 else "", code))
            if code == 429:
                return self.answer(429, {"detail": "slow down"}, [("Retry-After", "180")])
            time.sleep(random.uniform(.3, 1.2))
            cid = parts[3]
            if parts[-1] == "history":
                return self.answer(200, {"items": flights_of(cid)[0], "count": len(flights_of(cid)[0])})
            if parts[-1] == "atc":
                items = [{"connection_id": {"start": f["loggedOn"].replace("+00:00", "Z"), "end": f["loggedOff"].replace("+00:00", "Z")}, "id": k, "callsign": "EDDF_TWR",
                          "aircrafttracked": 12, "squawksassigned": 3, "rating": 3} for k, f in enumerate(sessions_of(cid))][::-1]
                return self.answer(200, {"items": items, "count": len(items)})
            return self.answer(200, {"id": int(cid), "rating": 1, "pilotrating": 0})
        if parts[0] == "statsim":
            time.sleep(random.uniform(.4, 2.0))
            with Fake.lock:
                Fake.log.append((time.time(), "statsim", parts[2], q.get("vatsimId"), 200))
            lo, hi = (datetime.fromisoformat(q[k].replace("Z", "+00:00")) for k in ("from", "to"))
            if parts[2] == "Atcsessions":
                rows = [{"id": k, "callsign": "EDDF_TWR", "vatsimid": q["vatsimId"], "loggedOn": f["loggedOn"], "loggedOff": f["loggedOff"]}
                        for k, f in enumerate(sessions_of(q["vatsimId"])) if lo <= datetime.fromisoformat(f["loggedOn"]) < hi]
                return self.answer(200 if rows else 404, rows)
            if parts[2] != "Flights":
                return self.answer(404, {})
            rows = [f for f in flights_of(q["vatsimId"])[1] if lo <= datetime.fromisoformat(f["loggedOn"]) < hi]
            return self.answer(200 if rows else 404, rows)
        self.answer(404, {})


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def visit(browser, base, cid, delay, results):
    time.sleep(delay)
    began, seen = time.time(), set()
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    try:
        page.goto(f"{base}/Wrapped?cid={cid}", wait_until="domcontentloaded", timeout=90000)
        while time.time() - began < 420:
            page.wait_for_timeout(1000)
            text = " ".join(page.locator("[data-testid=stMarkdownContainer], [data-testid=stAlert]").all_inner_texts())
            for key, words in (("queue", "for departure"), ("full", "A lot of people"), ("statsim failed", "statsim.net did not answer"), ("VATSIM no answer", "VATSIM"), ("limit", "in one hour")):
                if words.lower() in text.lower():
                    seen.add(key)
            if page.locator("[data-testid=stException]").count():
                seen.add("ERROR BOX")
                break
            if seen & {"full", "statsim failed", "VATSIM no answer", "limit"}:
                break
            if any(not f.is_detached() and f.evaluate("typeof window.shot === 'function'") for f in page.frames[1:]):
                seen.add("story")
                break
    except Exception as e:
        seen.add("browser: " + str(e).splitlines()[0][:80])
    finally:
        results[cid] = (delay, time.time() - began, sorted(seen))
        page.close()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    options = argparse.ArgumentParser()
    options.add_argument("--visitors", type=int, default=30)
    options.add_argument("--within", type=int, default=60)
    options = options.parse_args()
    fake = ThreadingHTTPServer(("127.0.0.1", free_port()), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    folder = tempfile.mkdtemp(prefix="vatscore-load-")
    try:
        make_copy(folder)
        wrapped_door(folder, True)
        with open(os.path.join(folder, "wrapped_settings.json"), encoding="utf-8") as f:
            settings = json.load(f)
        settings.update(per_hour=500)  # all visitors come from this one machine
        cids = [str(1500000 + 7919 * k) for k in range(options.visitors)]
        with open(os.path.join(folder, "wrapped_settings.json"), "w", encoding="utf-8") as f:
            json.dump(settings, f)
        for name in ("app.py", "pages/5_Wrapped.py"):
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(PATCH + text)
        with open(os.path.join(folder, ".streamlit", "secrets.toml"), "w", encoding="utf-8") as f:
            f.write('STATSIM_API_KEY = "fake"\n')
        port = free_port()
        log = open(os.path.join(folder, "server.log"), "w", encoding="utf-8")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "FAKE_APIS": f"http://127.0.0.1:{fake.server_address[1]}"}
        server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", str(port), "--server.address", "localhost", "--server.headless", "true",
                                   "--server.fileWatcherType", "none"], cwd=folder, stdout=log, stderr=log, env=env)
        results = {}
        try:
            base = f"http://localhost:{port}"
            for _ in range(60):
                try:
                    urllib.request.urlopen(base + "/_stcore/health", timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            urllib.request.urlopen(base + "/Wrapped", timeout=60)
            from playwright.sync_api import sync_playwright
            spread = random.Random(1)
            delays = sorted(spread.uniform(0, options.within) for _ in cids)
            start = time.time()
            if True:
                # Playwright pages of one browser must be used from one thread: one browser per visitor thread
                threads = []
                for cid, delay in zip(cids, delays):
                    def run(cid=cid, delay=delay):
                        with sync_playwright() as q:
                            b = q.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                            visit(b, base, cid, delay, results)
                            b.close()
                    t = threading.Thread(target=run)
                    t.start()
                    threads.append(t)
                for t in threads:
                    t.join()
            took = time.time() - start
            time.sleep(7)
        finally:
            server.terminate()
            server.wait(20)
            log.close()
        hours_from = {}
        for _, api, what, cid, code in Fake.log:
            if api == "vatsim" and what == "history":
                hours_from[cid] = hours_from.get(cid) or code == 200
        print(f"{options.visitors} visitors within {options.within} s, all done after {took:.0f} s\n")
        print(" came at   waited  hours from   what the visitor saw")
        waits = []
        for cid in cids:
            delay, waited, seen = results.get(cid, (0, 0, ["no result"]))
            waits.append(waited)
            print(f"  {delay:5.0f} s  {waited:5.0f} s  {'VATSIM  ' if hours_from.get(cid) else 'statsim '}    {', '.join(seen)}")
        good = sum(1 for c in cids if hours_from.get(c))
        story = sum(1 for c in cids if "story" in results.get(c, (0, 0, []))[2])
        print(f"\nStory reached: {story} of {len(cids)}. Hours from VATSIM: {good} of {len(cids)}, the others only from statsim.net (too low).")
        print(f"Waiting: median {sorted(waits)[len(waits) // 2]:.0f} s, longest {max(waits):.0f} s.")
        bans = sum(1 for _, api, _, _, code in Fake.log if api == "vatsim" and code == 429)
        print(f"Requests to the fake VATSIM: {sum(1 for x in Fake.log if x[1] == 'vatsim')}, refused with 429 (ban): {bans}. To the fake statsim.net: {sum(1 for x in Fake.log if x[1] == 'statsim')}.")
        noted = [f"{e['type']}: {e['message']} ({e['place']})" for e in server_errors(folder).values()]
        print("Server errors: " + ("none" if not noted else "; ".join(noted)))
    finally:
        fake.shutdown()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
