"""Smoke test for the published website (PROTOCOL.md section 3, ARCHITECTURE.md section 5).

Builds the site exactly as Cloudflare does (scripts/build_site.sh), opens it in headless Chromium
with CDN scripts stubbed (no network), and checks:
  - the page loads with no JavaScript errors, for customers and for /admin/
  - customer page hides the owner's watchlist; admin page shows it
  - the star (personal watchlist) works
  - the website's copy of the formula gives the same tags as Python's classify() (formula parity)
"""
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
playwright = pytest.importorskip("playwright.sync_api")

CHART_STUB = ("window.Chart=class{constructor(){this.data={};"
              "this.options={scales:{x:{title:{}},y:{title:{}}}}} destroy(){} update(){}};")
LUCIDE_STUB = "window.lucide={createIcons(){}};"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    subprocess.run(["bash", "scripts/build_site.sh"], cwd=ROOT, check=True, capture_output=True)
    out = os.path.join(ROOT, "_site")
    os.makedirs(os.path.join(out, "admin"), exist_ok=True)          # what _redirects does on Cloudflare
    shutil.copy(os.path.join(out, "index.html"), os.path.join(out, "admin", "index.html"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=out))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    shutil.rmtree(out, ignore_errors=True)


def _open(p, url):
    launch = {"executable_path": os.environ["CHROME_PATH"]} if os.environ.get("CHROME_PATH") else {}
    browser = p.chromium.launch(args=["--no-sandbox"], **launch)
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def stub(route):
        u = route.request.url.lower()
        body = CHART_STUB if "chart" in u else LUCIDE_STUB if "lucide" in u else ""
        route.fulfill(status=200, content_type="application/javascript", body=body)

    page.route(lambda u: not u.startswith("http://127.0.0.1"), stub)
    page.goto(url)
    page.wait_for_function("() => typeof state !== 'undefined' && state.stocks.length > 0", timeout=15000)
    return browser, page, errors


def test_customer_page(site):
    data = json.load(open(os.path.join(ROOT, "data.json"), encoding="utf-8"))
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/")
        assert page.evaluate("state.stocks.length") == len(data["stocks"])
        assert page.locator("#myCard").count() == 1
        assert page.locator("#watchCard").count() == 0, "owner watchlist must be hidden from customers"
        sym = data["stocks"][0]["symbol"]
        page.locator(f'#fullTableBody [data-star="{sym}"]').first.click()
        assert sym in json.loads(page.evaluate("localStorage.getItem('lo_my_watch')") or "[]")
        assert not errors, errors
        browser.close()


def test_admin_page(site):
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/admin/")
        assert page.evaluate("IS_ADMIN") is True
        assert page.locator("#watchCard").count() == 1
        assert not errors, errors
        browser.close()


def test_web_formula_matches_python(site):
    """index.html re-implements classify(); it must agree with scanner.classify() on today's data."""
    import scanner
    data = json.load(open(os.path.join(ROOT, "data.json"), encoding="utf-8"))
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    t = dict(cfg["thresholds"])
    if data.get("basis") != "value":
        t.update(cfg.get("shareFallback", {}))
    basis = "value" if data.get("basis") == "value" else "shares"
    py = {s["symbol"]: sorted(scanner.classify({**s, "eligible": s.get("eligible", True)}, t, basis))
          for s in data["stocks"]}
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/")
        js = page.evaluate("Object.fromEntries(state.stocks.map(s => [s.symbol, [...s._tags].sort()]))")
        browser.close()
    diffs = [f"{k}: python={py[k]} web={js.get(k)}" for k in py if py[k] != js.get(k)]
    assert not diffs, f"{len(diffs)} stocks differ, first 20:\n" + "\n".join(diffs[:20])
