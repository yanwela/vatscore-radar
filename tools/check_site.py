"""Opens every page of the site before a push and looks for errors.

    py -3.12 tools/check_site.py              everything, a few minutes
    py -3.12 tools/check_site.py --quick      only the code check and the admin panel
    py -3.12 tools/check_site.py --cid 123456 a fixed member instead of somebody who is online now

The site runs in a temporary copy made of the files git would push, so local data and the data repo are never touched, and a file that was
forgotten in the commit shows up as an error. Needs: pip install pyflakes playwright, then playwright install chromium."""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE_LIMIT = 150  # seconds: the copy starts without any cache
SERIOUS = re.compile(r"undefined name|referenced before assignment|syntax|invalid|unexpected|unterminated|redefinition of unused|return' outside|was never closed|indent", re.I)

ADMIN_TEST = r'''
import sys, time
from streamlit.testing.v1 import AppTest
at = AppTest.from_file("app.py", default_timeout=240)
at.query_params["admin"] = "true"
at.session_state["admin_authenticated"] = True
at.session_state["admin_auth_at"] = time.time()
at.run()
names = [e.label for e in at.expander]
import error_log
for e in error_log.rows():
    if e["message"] != "x":  # that one is from odd_data
        print("PROBLEM crash:", e["type"], e["message"], "at", e["place"])
if at.exception:
    print("PROBLEM error box(es) on the page:", len(at.exception))
for wanted in ("Errors", "Account security", "Site health", "announcement", "Wrapped", "Redacted CIDs", "Page views"):
    if not any(wanted in n for n in names):
        print("PROBLEM missing section:", wanted)
print("SECTIONS", len(names))
'''


def git(*args):
    return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def check_code():
    files = [f for f in git("ls-files", "-co", "--exclude-standard", "*.py").splitlines() if os.path.exists(os.path.join(ROOT, f))]
    run = subprocess.run([sys.executable, "-m", "pyflakes", *files], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if "No module named" in run.stderr:
        return ["pyflakes is not installed: pip install pyflakes"]
    return [line for line in (run.stdout + run.stderr).splitlines() if SERIOUS.search(line)]


def make_copy(folder):
    """The files as they are on the disk now, but only those git knows. Returns the new files that were not added to git yet."""
    for name in git("ls-files", "-c").splitlines():
        source, target = os.path.join(ROOT, name), os.path.join(folder, name)
        if os.path.isfile(source):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)
    try:
        with open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb") as f:
            key = tomllib.load(f).get("STATSIM_API_KEY", "")
    except (OSError, ValueError):
        key = ""
    os.makedirs(os.path.join(folder, ".streamlit"), exist_ok=True)
    with open(os.path.join(folder, ".streamlit", "secrets.toml"), "w", encoding="utf-8") as f:
        f.write(f"STATSIM_API_KEY = {json.dumps(key)}\n")  # nothing else: without the data repo token nothing can be saved there
    return [n for n in git("ls-files", "-o", "--exclude-standard").splitlines() if not n.startswith("tools/")]


def odd_data(folder):
    """Damaged and old-fashioned rows, like the ones that brought down the live admin panel once."""
    def write(name, text):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)
    write("radar_traffic_logs.csv", "Timestamp,Session_ID,OS,Browser,Device_Type,Last_Action\n"
          "2026-12-13 10:00:00,aaaa,Windows,Chrome,Desktop,Radar Dashboard Opened\nnot a time,bbbb,,,,\n,,,,,\n"
          "2026-12-13T10:00:00+00:00,cccc,Android,Firefox,Mobile,Radar Dashboard Opened\n13.12.2026 10:00,dddd,iOS,Safari,Mobile,x\n")
    write("page_views.jsonl", '{"ts": "2026-12-13T10:00:00Z", "page": "Events"}\nbroken\n{"ts": "never", "page": "Airport"}\n{"page": null}\n[]\n')
    write("admin_audit_log.jsonl", '{"ts": "2026-12-13T10:00:00Z", "event": "login_ok", "detail": ""}\nbroken\n{"ts": null, "event": 5}\n')
    write("error_log.json", json.dumps({"a": {"count": 2, "first": 1765600000, "last": 1765600000, "type": "KeyError", "message": "x", "page": "app.py", "place": "app.py:1", "trace": []}, "b": 7}))


def check_admin(folder):
    run = subprocess.run([sys.executable, "-c", ADMIN_TEST], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=400)
    problems = [line[8:] for line in run.stdout.splitlines() if line.startswith("PROBLEM ")]
    if "SECTIONS" not in run.stdout:
        problems.append("the test did not finish: " + run.stderr.strip()[-600:])
    return problems


def somebody_online():
    import requests  # like the site itself: it brings its own certificates, those of Windows can be out of date
    pilots = requests.get("https://data.vatsim.net/v3/vatsim-data.json", timeout=20).json()["pilots"]
    flying = [p for p in pilots if p.get("flight_plan") and p["groundspeed"] > 100]
    return str((flying or pilots)[0]["cid"])


def wrapped_door(folder, is_open):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    values = {"mode": "open" if is_open else "auto", "opens": (now + timedelta(days=2)).isoformat(), "closes": (now + timedelta(days=20)).isoformat(), "until": now.isoformat() if is_open else None}
    with open(os.path.join(folder, "wrapped_settings.json"), "w", encoding="utf-8") as f:
        json.dump(values, f)


def server_errors(folder):
    """What error_log.py of the copy has noted so far: {key: row}."""
    try:
        with open(os.path.join(folder, "error_log.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def open_page(browser, base, path, wanted):
    """Problems of one page. `wanted`: a text or selector that has to be there when it is finished."""
    problems, console = [], []
    page = browser.new_page(viewport={"width": 1366, "height": 850})
    page.on("pageerror", lambda e: console.append(f"JavaScript: {str(e)[:200]}"))
    try:
        page.goto(base + path, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector("[data-testid=stApp]", timeout=60000)
        end, quiet, found = time.time() + PAGE_LIMIT, 0, False
        while time.time() < end:
            page.wait_for_timeout(1000)
            if page.locator("[data-testid=stException]").count():
                break
            found = any(frame.locator(wanted).count() for frame in page.frames if not frame.is_detached())
            running = page.locator("[data-testid=stApp]").get_attribute("data-test-script-state") == "running"
            quiet = quiet + 1 if found and not running else 0
            if quiet >= 3:
                break
        crashes = page.locator("[data-testid=stException]").count()
        if crashes:
            problems.append(f"{crashes} error box(es) on the page")
        elif not found:
            problems.append(f"not finished after {PAGE_LIMIT} s, missing: {wanted}")
    except Exception as e:
        problems.append(f"could not be opened: {str(e).splitlines()[0][:200]}")
    finally:
        page.close()
    return problems + sorted(set(console))


def check_pages(folder, cid):
    from playwright.sync_api import sync_playwright
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cid = cid or somebody_online()
    pages = [("Live Radar", "/", "text=Global Stats", None), ("CID Stats, empty", "/CID_Stats", "input", None), ("CID Stats, member", f"/CID_Stats?cid={cid}", ".js-plotly-plot", None),
             ("Network Stats", "/Network_Stats", "[data-testid=stDataFrame]", None), ("Airport", "/Airport?icao=EGLL", "iframe", None), ("Events", "/Events", ".ev-card", None),
             ("Wrapped, waiting", "/Wrapped", "iframe", False), ("Wrapped, entrance", "/Wrapped", "input", True), ("Wrapped, story", f"/Wrapped?cid={cid}", "canvas", True),
             ("Admin login", "/?admin=true", "text=Admin Login", None)]
    log_path = os.path.join(folder, "server.log")
    results = {}
    with open(os.path.join(folder, ".streamlit", "secrets.toml"), "rb") as f:
        if not tomllib.load(f)["STATSIM_API_KEY"]:
            pages = [p for p in pages if "?cid=" not in p[1]]
            results["Members"] = ["no STATSIM_API_KEY in .streamlit/secrets.toml, so the pages of a member were not tested"]
            report("Members", results["Members"])
    with open(log_path, "w", encoding="utf-8") as log:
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
            with sync_playwright() as p:
                browser = p.chromium.launch()
                for name, path, wanted, door in pages:
                    if door is not None:
                        wrapped_door(folder, door)
                    began = time.time()
                    results[name] = open_page(browser, base, path, wanted)
                    report(name, results[name], time.time() - began)
                browser.close()
            time.sleep(7)  # the error list is saved a few seconds after an error
        finally:
            server.terminate()
            server.wait(20)
    with open(log_path, encoding="utf-8", errors="replace") as f:
        crashes = f.read().count("Traceback")
    noted = [f"{'quiet' if e.get('handled') else 'crash'} on {e['page']}: {e['type']}: {e['message']} ({e['place']})" for k, e in server_errors(folder).items() if k not in ("a", "b")]
    if crashes and not noted:
        noted = [f"{crashes} traceback(s) in the server log"]
    results["Server"] = noted
    report("Server log", noted)
    return results


def report(name, problems, seconds=None):
    took = f"  ({seconds:.0f} s)" if seconds is not None else ""
    print(f"{'FAIL' if problems else 'ok  '}  {name}{took}", flush=True)
    for problem in problems:
        print(f"        {problem}", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    options = argparse.ArgumentParser(description="Open every page and look for errors before a push.")
    options.add_argument("--quick", action="store_true")
    options.add_argument("--cid", default="")
    options = options.parse_args()
    bad = check_code()
    report("Code", bad)
    folder = tempfile.mkdtemp(prefix="vatscore-check-")
    try:
        forgotten = make_copy(folder)
        report("New files", [f"not added to git yet, so not in this check: {n}" for n in forgotten])
        bad += forgotten
        odd_data(folder)
        admin = check_admin(folder)
        report("Admin panel, with damaged data", admin)
        bad += admin
        if not options.quick:
            for problems in check_pages(folder, options.cid).values():
                bad += problems
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("\nEverything is fine, ready to push." if not bad else f"\n{len(bad)} problem(s): do not push yet.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
