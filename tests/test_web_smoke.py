"""Smoke test for the published website (PROTOCOL.md section 3, ARCHITECTURE.md section 5).

Builds the site exactly as Cloudflare does (scripts/build_site.sh), opens it in headless Chromium
with CDN scripts stubbed (no network), and checks:
  - the page loads with no JavaScript errors, for customers and for /admin/
  - customer page hides the owner's watchlist; admin page shows it
  - the star (personal watchlist) works
  - the page shows the tags/confirmed that pipeline wrote into data.json (no formula of its own)
  - the admin trial formula (threshold sliders) still agrees with Python's classify()
  - shared/common.js and the disclaimer footer load; _template.html works as a starting page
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
    shutil.copy(os.path.join(ROOT, "_template.html"), os.path.join(out, "_template.html"))  # test only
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
        assert "ผู้จัดทำอาจมีสถานะในหลักทรัพย์ที่กล่าวถึง" in page.inner_text("footer"), "disclaimer footer missing"
        assert not errors, errors
        browser.close()


def test_page_uses_pipeline_tags(site):
    """Step F: the page must show exactly the tags/confirmed in data.json (the same result LINE used)."""
    data = json.load(open(os.path.join(ROOT, "data.json"), encoding="utf-8"))
    want = {s["symbol"]: sorted(s.get("tags", [])) for s in data["stocks"]}
    want_ok = {s["symbol"]: bool(s.get("confirmed")) for s in data["stocks"]}
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/")
        got = page.evaluate("Object.fromEntries(state.stocks.map(s => [s.symbol, [...s._tags].sort()]))")
        got_ok = page.evaluate("Object.fromEntries(state.stocks.map(s => [s.symbol, confirmed(s, state.thresholds)]))")
        browser.close()
    diffs = [f"{k}: json={want[k]} web={got.get(k)}" for k in want if want[k] != got.get(k)]
    diffs += [f"{k}: confirmed json={want_ok[k]} web={got_ok.get(k)}" for k in want_ok if want_ok[k] != got_ok.get(k)]
    assert not diffs, f"{len(diffs)} differ, first 20:\n" + "\n".join(diffs[:20])


def test_template_page(site):
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/_template.html")
        assert page.locator("footer").count() == 1
        assert page.locator("#siteNav a").count() >= 1
        assert not errors, errors
        browser.close()
        browser.close()


def test_admin_page(site):
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/admin/")
        assert page.evaluate("IS_ADMIN") is True
        assert page.locator("#watchCard").count() == 1
        assert not errors, errors
        browser.close()


def test_web_formula_matches_python(site):
    """Admin trial mode re-implements classify(); it must agree with scanner.classify() on today's data."""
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
        js = page.evaluate("Object.fromEntries(state.stocks.map(s => [s.symbol, trialClassify(s, state.thresholds).sort()]))")
        browser.close()
    diffs = [f"{k}: python={py[k]} web={js.get(k)}" for k in py if py[k] != js.get(k)]
    assert not diffs, f"{len(diffs)} stocks differ, first 20:\n" + "\n".join(diffs[:20])


def test_dashboard_text_size_preference(site):
    """The reader can enlarge text, return to compact and persist a local preference."""
    with playwright.sync_playwright() as p:
        browser, page, errors = _open(p, site + "/")
        assert page.locator("#textSizeSelect").input_value() == "comfortable"
        size = lambda: page.locator("#searchInput").evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
        medium = size()
        page.locator("#textSizeSelect").select_option("large")
        assert size() > medium
        assert page.evaluate("localStorage.getItem('lo_text_size')") == "large"
        page.reload()
        page.wait_for_function("() => typeof state !== 'undefined' && state.stocks.length > 0", timeout=15000)
        assert page.locator("#textSizeSelect").input_value() == "large"
        assert size() > medium
        page.locator("#textSizeSelect").select_option("compact")
        assert size() < medium
        assert not errors, errors
        browser.close()
