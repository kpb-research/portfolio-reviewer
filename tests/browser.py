"""Optional browser acceptance. Run from the harness with Playwright and Chromium."""
import argparse
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from xml.etree import ElementTree
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REVISION = ROOT / "review.py"
NOTE = "Keep calibration log CB-29 with Noor"
EDITS = {
    "outcome": {"corrected": "21"},
    "buyer": {"words": "I require RAM at least 17 GB", "quote": "RAM at least 17 GB", "amount": "17"},
    "applicant": {"debt": "3910"},
    "sme": {"advance": "2031-04-16"},
    "trading": {"fill": ""},
    "studio": {"checkedReview": "17"},
    "receipt": {"next": "Verify tray M-64 against note-fern-641"},
}
PRIMARY = dict(outcome="handoff.docx", buyer="buyer-check.json", applicant="worksheet.json",
               sme="order-ledger.json", trading="synthetic-replay.json",
               studio="comparison.html", receipt="proposed-index.json")


def check(ok, message):
    if not ok:
        raise AssertionError(message)


@contextmanager
def service(port=0):
    proc = subprocess.Popen([sys.executable, "-B", REVISION, "serve", "--port", str(port)],
                            cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip()
        check(urlsplit(url).hostname == "127.0.0.1", "No loopback service")
        yield url
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        proc.wait(timeout=15)
        proc.stdout.close()


def download(page, selector, dest):
    with page.expect_download() as event:
        page.locator(selector).click()
    check(not dest.exists(), "Would overwrite a previous download")
    event.value.save_as(dest)
    check(dest.stat().st_size > 0, f"Empty download: {dest.name}")
    return dest.read_bytes()


def within(page):
    check(page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),
          f"Horizontal overflow: {page.url}")
    if page.locator("#desk").count():
        check(page.locator("button:visible,select:visible,input:visible").evaluate_all(
            "(els) => els.every(e=>e.getBoundingClientRect().right<=innerWidth+1)"),
            "An interactive control was clipped")


def word_text(path):
    with ZipFile(path) as doc:
        check(doc.testzip() is None, "Damaged DOCX")
        values = ElementTree.fromstring(doc.read("docProps/custom.xml"))
        identity = {v.attrib["name"]: v[0].text for v in values}
        body = ElementTree.fromstring(doc.read("word/document.xml"))
        text = [t.text for t in body.findall(".//{*}t")]
        check(NOTE in text and "Juniper · confirmed · 39 latches" in text,
              "Word lost the note or a retained row")
        return identity, text


def verify_first(folder, key, first, packet):
    # Read actual browser downloads. Never compare just a URL or a UI summary.
    check(packet["lane"] == key, "Wrong lane")
    artifact = packet["artifacts"][PRIMARY[key]]
    check(sha256(first).hexdigest() == artifact["sha256"]
          and first == b64decode(artifact["base64"]), "First file differed from saved run")
    if key == "outcome":
        props, text = word_text(folder / PRIMARY[key])
        state = json.loads(b64decode(packet["artifacts"]["state.json"]["base64"]))
        check(props["Revision"] == str(packet["result"]["after"]["revision"]) and
              props["WorkId"] == state["job"]["id"] and "Cobalt · booked · 21 latches" in text
              and "Capacity: 60/60 latches · spare 0" in text, "Stale Word result")
    elif key == "buyer":
        q = json.loads(first)
        check([x["minimum_ram_gb_after"] for x in q["proposal"]["offers"]] == [8, 17] and
              q["quote"]["other_required"] is None, "Wrong RAM scope or missing charge")
    elif key == "applicant":
        m = json.loads(first)["review"]["arithmetic"]
        check(m["monthly_cash_after_stated_costs_idr"] == -260 and
              m["funding_received_idr"] == 7220, "Monthly edit changed initial funding")
    elif key == "sme":
        ledger = json.loads(first)["calculation"]["paths"]["make"]["cash"]
        check(ledger["at_cost"] == "-1190.00" and ledger["end"] == "2080.00", "Ledger mismatch")
    elif key == "trading":
        replay = json.loads(first)
        check(replay["final"]["result"]["state"] == "UNKNOWN"
              and replay["final"]["result"]["net"] is None
              and replay["pre"]["entry"] == replay["final"]["entry"], "Invented closing payoff")
    elif key == "studio":
        snapshot = json.loads((folder / "comparison.json").read_bytes())
        check(snapshot["payload"]["result"]["advantage"] == -320 and
              snapshot["sha256"].encode() in first and b"Draft leads by $3.20." in first,
              "Wrong Studio file")
    elif key == "receipt":
        index = json.loads(first)
        check(index["juniper"]["record"]["next"] == EDITS[key]["next"]
              and index["juniper"]["owner"] == "Noor" and index["calibration"]["record"] is None,
              "Unexpected proposed index")


def choose(page, key):
    if page.locator("#mobile-menu").is_visible():
        page.locator("#mobile-menu").select_option(key)
    else:
        page.locator(f'#rail a[href="#{key}"]').click()
    expect(page.locator("#mobile-menu")).to_have_value(key)
    expect(page.locator("#input-" + next(iter(EDITS[key])))).to_be_visible()


def exercise(page, folder, key):
    folder.mkdir()
    choose(page, key)
    within(page)
    expect(page.locator("#result a[download]")).to_have_count(0)
    page.locator("#run").press("Enter")
    expect(page.locator("#status")).to_have_text("Fresh run")
    expect(page.locator("#result .inspect")).to_be_visible()
    for field, value in EDITS[key].items():
        page.locator("#input-" + field).fill(value)
        expect(page.locator("#result a[download]")).to_have_count(0)
    page.locator("#run").click()
    expect(page.locator("#status")).to_have_text("Fresh run")
    expect(page.locator("#result .compare")).to_be_visible()
    within(page)
    file = PRIMARY[key]
    first = download(page, f'#result a[download$="{file}"]', folder / file)
    raw = download(page, '#result a[download$=".kpb.json"]', folder / "saved.kpb.json")
    packet = json.loads(raw)
    page.locator("#result .inspect").click()
    expect(page.locator("#dialog")).to_contain_text(packet["revision"])
    expect(page.locator("#dialog")).to_contain_text(packet["source"]["commit"])
    if key == "outcome":
        expect(page.locator("#dialog .file-row details[open] pre")).to_contain_text("Capacity: 60/60 latches")
    if key == "studio":
        download(page, '#dialog a[download$="comparison.json"]', folder / "comparison.json")
    page.keyboard.press("Escape")
    verify_first(folder, key, first, packet)
    page.screenshot(path=folder / "result.png", full_page=True)
    with page.expect_response(lambda res: res.url.endswith("/api/run")) as rerun:
        page.locator("#variation").click()
    expect(page.locator("#status")).to_have_text("Fresh run")
    changed = rerun.value.json()
    check(changed["lane"] == key and sum(v != changed["inputs"][k] for k, v in packet["inputs"].items()) == 1,
          "A single-edit shortcut changed multiple fields")
    check(changed["revision"] != packet["revision"], "A new request returned the prior run")
    if key == "outcome":
        expect(page.locator("#result")).to_contain_text("A count is missing")
        expect(page.locator('#result a[download$=".docx"]')).to_have_count(0)
    if key == "trading":
        expect(page.locator("#result")).to_contain_text("0 ¢")
        check(changed["result"]["entry"] == packet["result"]["entry"], "Changed closing fill altered the entry")
    if key == "receipt":
        expect(page.locator("#result")).to_contain_text("Proposal refused")
        expect(page.locator('#result a[download$="proposed-index.json"]')).to_have_count(0)
    within(page)
    print(key, packet["revision"][:12], "download inspected and one-field rerun checked", flush=True)


def original(page, key, folder):
    with page.context.expect_page() as event:
        page.locator("#original").click()
    app = event.value
    app.wait_for_load_state()
    check(urlsplit(app.url).hostname == "127.0.0.1", "Nonlocal original")
    if key == "outcome":
        app.locator("#list").fill(
            "Capacity: 60 latches\nItem | Status | Count\nCobalt | booked | 17\n"
            "Juniper | confirmed | unknown\nSable | delivered | 11")
        def action(name):
            return app.locator(f'[data-action="{name}"]')
        action("create").click()
        expect(app.locator(".bar")).to_contain_text("Hold")
        expect(action("permit")).to_have_count(0)
        app.locator('.capacityCount input[placeholder="Count"]').fill("39")
        app.get_by_role("button", name="Save count").click()
        action("capacityReview").click()
        expect(action("permit")).to_be_visible()
        app.locator("#note").fill(NOTE)
        action("note").click()
        expect(action("note")).to_be_disabled()
        app.locator("#capacityField").select_option(index=1)
        action("capacityAssign").click()
        expect(app.locator("#correction")).to_have_attribute("placeholder", "17")
        action("permit").click()
        expect(action("file")).to_be_visible()
        app.locator("#correction").fill("23")
        action("contribute").click()
        expect(action("file")).to_have_count(0)
        action("old").click()
        expect(app.locator("#message")).to_contain_text("409")
        action("workRevoke").click()
        expect(app.locator(".capacityAccess")).to_contain_text("Access revoked")
        action("capacityReview").click()
        action("permit").click()
        expect(action("file")).to_be_visible()
        expect(app.locator("#workspace")).to_contain_text("62/60 latches")
        (folder / "approved.txt").write_text(app.locator(".bar").inner_text(), encoding="utf-8")
    elif key == "buyer":
        app.locator("#offer").select_option("B")
        app.locator("#target").select_option("B")
        app.locator("#words").fill("I require RAM at least 27 GB")
        app.locator("#quote").fill("RAM at least 27 GB")
        app.locator("#value").fill("27")
        app.locator('button[type="submit"]').click()
        expect(app.locator("#rows")).to_contain_text("8 → 27 GB")
        app.locator("#target").select_option("A")
        app.locator('button[type="submit"]').click()
        expect(app.locator("#status")).to_have_text("HELD")
    elif key == "applicant":
        result = app.locator("#results section").nth(1)
        expect(result).to_be_visible()
        app.locator("#fee").fill("257310")
        app.locator("#apply").click()
        expect(result).to_contain_text("Rp 7,310")
        expect(result).to_contain_text("Rp 450,000")
    elif key == "sme":
        result = app.locator("#results section").nth(1)
        expect(result).to_be_visible()
        app.locator("#paid").fill("2026-10-09")
        app.locator("#apply").click()
        expect(result).to_contain_text("DEFER")
        app.locator("#rights").select_option("blocked")
        app.locator("#apply").click()
        expect(result).to_contain_text("UNKNOWN")
    elif key == "trading":
        app.locator('button[name="case"][value="Rill"]').click()
        for name, value in (("units","3"), ("cap","2"), ("risk","31"), ("fee","32")):
            app.locator(f'input[name="{name}"]').fill(value)
        def choose_stage(action, reading, basis):
            app.locator(f'input[name="action"][value="{action}"]').check()
            for name, value in (("reading",reading), ("confidence","medium"), ("basis",basis)):
                app.locator(f'select[name="{name}"]').select_option(value)
            app.locator('input[name="reason"]').fill("Juniper fictional observation for " + basis)
        choose_stage("wait", "insufficient", "C2")
        app.get_by_role("button", name="Lock intent").click()
        choose_stage("act", "candidate", "C3")
        app.locator('input[name="risk_call"][value="over"]').check()
        app.get_by_role("button", name="Lock decision & risk").click()
        expect(app.get_by_role("heading", name="Payoff still hidden")).to_be_visible()
        expect(app.get_by_role("heading", name="Simulated net")).to_have_count(0)
        app.get_by_role("button", name="Reveal outcome").click()
        dest = folder / "packaged.json"
        raw = download(app, 'button:has-text("Save replay file")', dest)
        upstream = ROOT / ".sources" / "trading-process-reviewer"
        checked = subprocess.check_output([sys.executable, "-I", "-B", "review.py", "replay",
                                           str(dest.resolve())], cwd=upstream, timeout=10)
        result = json.loads(checked)["final"]
        check(raw == checked and result["result"]["net"] == 0 and result["entry"]["excess"] == 63,
              "Original CLI replay or flat result failed")
    elif key == "studio":
        app.locator("#open-file").set_input_files(folder / "comparison.json")
        app.locator("#accept").click()
        expect(app.locator("#verdict")).to_have_text("Draft leads by $3.20.")
        raw = download(app, "#json", folder / "native-import.json")
        check(raw == (folder / "comparison.json").read_bytes(), "Studio import changed bytes")
        app.locator("#x7").fill("1")
        expect(app.locator("#json")).to_be_hidden()
        app.locator("#commit").click()
        expect(app.locator("#revision")).to_contain_text("Revision 3")
        app.reload()
        r = json.loads(download(app, "#json", folder / "native-edited.json"))
        html = download(app, "#report", folder / "native-edited.html")
        check(r["payload"]["result"]["advantage"] == 0 and r["sha256"].encode() in html
              and b"The paths tie." in html, "First Studio output after reload differed")
    elif key == "receipt":
        expect(app.locator("h1")).to_have_text("AI Field Lab")
        expect(app.locator("section")).to_have_count(6)
    within(app)
    app.screenshot(path=folder / "original.png", full_page=True)
    app.close()
    print(key, "original surface checked", flush=True)


def restart(page, root, url):
    page.goto(url + "launch/outcome")
    expect(page.locator('[data-action="file"]')).to_be_visible()
    before = (root / "outcome" / "approved.txt").read_text(encoding="utf-8")
    check(page.locator(".bar").inner_text() == before, "Outcome lost its approved revision")
    path = root / "outcome" / "original-first-after-restart.docx"
    download(page, '[data-action="file"]', path)
    props, text = word_text(path)
    check("REVISION " + props["Revision"] + " " in " ".join(before.split()) and
          "Cobalt · booked · 23 latches" in text and "Capacity: 62/60 latches · over by 2" in text,
          "Original first Word file was stale")
    page.goto(url)
    expect(page.locator("#open-file")).to_be_enabled()
    for key in reversed(EDITS):
        folder = root / key
        with page.expect_file_chooser() as file:
            page.locator("#open-file").click()
        file.value.set_files(folder / "saved.kpb.json")
        expect(page.locator("#status")).to_have_text("Reopened & verified")
        expect(page.locator("#mobile-menu")).to_have_value(key)
        for name, value in EDITS[key].items():
            expect(page.locator("#input-" + name)).to_have_value(value)
        raw = download(page, '#result a[download$=".kpb.json"]', folder / "reopened.kpb.json")
        check(raw == (folder / "saved.kpb.json").read_bytes(), f"Reopened bytes changed: {key}")
        within(page)
    forged = json.loads(raw)
    forged["result"]["after"]["total"] = 777
    with page.expect_file_chooser() as file:
        page.locator("#open-file").click()
    file.value.set_files(dict(name="broken.kpb.json",
        mimeType="application/json", buffer=json.dumps(forged).encode()))
    expect(page.locator("#result")).to_contain_text("Record refused")
    expect(page.locator("#result a[download]")).to_have_count(0)
    page.screenshot(path=root / "refused.png", full_page=True)
    print("restarted browser and server, checked original first Word, reopened seven exact files, rejected damage",
          flush=True)


def check_browser(play, root, width, executable):
    root.mkdir()
    errors = []
    outside = []
    with tempfile.TemporaryDirectory(prefix="kpb-headless-") as temp:
        def context():
            env = {**os.environ, "HOME": temp, "XDG_CACHE_HOME": temp, "XDG_CONFIG_HOME": temp}
            ctx = play.chromium.launch_persistent_context(
                str(Path(temp) / "profile"), headless=True, executable_path=executable,
                viewport=dict(width=width, height=900), locale="en-US", env=env,
                accept_downloads=True, service_workers="block")
            ctx.set_default_timeout(9000)
            def restrict(route):
                url = urlsplit(route.request.url)
                if url.scheme == "http" and url.hostname == "127.0.0.1":
                    route.continue_()
                else:
                    outside.append(route.request.url)
                    route.abort()
            ctx.route("**/*", restrict)
            ctx.on("weberror", lambda event: errors.append(str(event.error)))
            return ctx

        with service() as url, context() as ctx:
            version = ctx.browser.version
            page = ctx.pages[0]
            page.goto(url)
            expect(page.locator("#run")).to_be_visible()
            page.screenshot(path=root / "index.png", full_page=True)
            page.locator("#help").click()
            expect(page.locator("#dialog")).to_contain_text("python3 review.py setup")
            page.keyboard.press("Escape")
            page.locator("#versions").click()
            expect(page.locator("#dialog details")).to_have_count(8)
            page.keyboard.press("Escape")
            for key in EDITS:
                exercise(page, root / key, key)
                original(page, key, root / key)
            choose(page, "applicant")
            expect(page.locator("#result a[download]")).to_have_count(0)
            page.locator("#result .restore").click()
            expect(page.locator("#status")).to_have_text("Reopened & verified")
            expect(page.locator("#input-debt")).to_have_value("")
            expect(page.locator("#result")).to_contain_text("UNKNOWN")
            page.locator("#input-debt").fill("0")
            page.locator("#run").click()
            expect(page.locator("#result")).to_contain_text("3,650")
            page.locator("#input-income").fill("")
            expect(page.locator("#result a[download]")).to_have_count(0)
        with service(urlsplit(url).port) as same_url, context() as ctx:
            check(url == same_url, "Restart changed origin")
            restart(ctx.pages[0], root, url)
    check(not errors and not outside, f"Page errors {errors}, unexpected network {outside}")
    return {"width":width, "chromium":version, "lanes":list(EDITS), "outsideRequests":outside,
            "pageErrors":errors, "restarted":["browser","server"], "result":"PASS_SCOPED"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New evidence directory")
    parser.add_argument("--widths", type=int, nargs="+", default=[1366,390])
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    executable = os.environ.get("CHROMIUM_PATH") or shutil.which("chromium")
    with sync_playwright() as playwright:
        rows = [check_browser(playwright, args.out / str(w), w, executable) for w in args.widths]
    hashes = {p.relative_to(args.out).as_posix():sha256(p.read_bytes()).hexdigest()
              for p in args.out.rglob("*") if p.is_file()}
    report = {"checks":rows, "files":hashes}
    (args.out / "browser.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS_SCOPED", rows)
