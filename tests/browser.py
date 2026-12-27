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
    "ledger": {"posting":"-777.19","closing":"9032.81"},
    "buyer": {"words": "I require RAM at least 17 GB", "quote": "RAM at least 17 GB", "amount": "17"},
    "applicant": {"debt": "3910"},
    "sme": {"advance": "2031-04-16"},
    "trading": {"fill": ""},
    "studio": {"checkedReview": "17"},
    "receipt": {"next": "Verify tray M-64 against note-fern-641"},
}
PRIMARY = dict(ledger="review.zip", outcome="handoff.docx", buyer="buyer-check.json", applicant="worksheet.json",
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
    elif key == "ledger":
        result = packet["result"]
        check(result["period"]["full"]["net_cents"] == 48300 and
              result["period"]["flow_cents"] == -77719 and result["period"]["residual_cents"] == 0,
              "Ledger calculation mismatch")
        with ZipFile(folder / PRIMARY[key]) as archive:
            pdf = archive.read("Cases/withdrawal.pdf")
            check(archive.testzip() is None and b"-777.19 USD" in pdf and b"9032.81" in pdf,
                  "Old ledger PDF")
        checked = subprocess.check_output([sys.executable, "-ISB", "verify.py",
            str((folder / PRIMARY[key]).resolve()), "--sha256", sha256(first).hexdigest(), "--json"],
            cwd=ROOT / ".sources/ledger-reconciliation-reviewer", timeout=15)
        check(checked == b64decode(packet["artifacts"]["replay.json"]["base64"]),
              "Original CLI disagrees with the first download")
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
    inputs = download(page, '#result a[download$="-inputs.json"]', folder / "cli-inputs.json")
    check(json.loads(inputs) == packet["inputs"], "Browser and CLI inputs differ")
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
    if key == "ledger":
        check(changed["result"]["receipt"] is None and
              changed["result"]["period"]["flow_cents"] is None and
              changed["result"]["period"]["full"]["net_cents"] == 48300, "Unknown flow lost profit")
        expect(page.locator('#result a[download$=".zip"]')).to_have_count(0)
        expect(page.locator("#result")).to_contain_text("UNKNOWN")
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
        header = "Capacity: 60 latches\nItem | Status | Count\nCobalt | booked | "
        long_list = header + " " * (3001 - len(header) - 2) + "90"
        app.locator("#list").fill(long_list)
        app.locator('[data-action="create"]').click()
        expect(app.locator("#error")).to_contain_text("Nothing was saved")
        expect(app.locator("#list")).to_have_value(long_list)
        app.locator("#list").fill(
            "Capacity: 60 latches\nItem | Status | Count\nCobalt | booked | 17\n"
            "Juniper | confirmed | unknown\nSable | delivered | 11")
        def action(name):
            return app.locator(f'[data-action="{name}"]')
        action("create").click()
        expect(app.locator(".bar")).to_contain_text("Hold")
        expect(action("permit")).to_have_count(0)
        if not app.locator("#capacitySource").is_visible():
            app.locator(".capacitySource summary").click()
        app.locator("#capacitySource").fill(long_list)
        action("capacityReplace").click()
        expect(app.locator("#error")).to_contain_text("Nothing was saved")
        expect(app.locator("#capacitySource")).to_have_value(long_list)
        app.locator(".capacitySource .discard").click()
        app.get_by_label("Final count for Juniper in latches", exact=True).fill("39")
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
        expect(action("file")).to_be_disabled()
        action("contribute").click()
        expect(action("file")).not_to_be_visible()
        action("old").click()
        expect(app.locator("#message")).to_contain_text("409")
        action("workRevoke").click()
        expect(app.locator(".capacityAccess")).to_contain_text("Access revoked")
        action("capacityReview").click()
        action("permit").click()
        expect(action("file")).to_be_visible()
        expect(app.locator("#workspace")).to_contain_text("62/60 latches")
        (folder / "approved.txt").write_text(app.locator(".bar").inner_text(), encoding="utf-8")
    elif key == "ledger":
        expect(app.locator("#status")).to_have_text("MATCH")
        app.locator('[data-key="unclassified"]').click()
        expect(app.locator("#status")).to_have_text("UNKNOWN")
        app.locator("#coverage").select_option("complete")
        app.locator("#movement").fill("-241.03")
        app.locator("#closing").fill("3838.97")
        app.locator("#run").click()
        expect(app.locator("#status")).to_have_text("MATCH")
        download(app, 'a[download="review.zip"]',folder / "original.zip")
        with ZipFile(folder / "original.zip") as archive:
            check(b"-241.03 USD" in archive.read("Cases/withdrawal.pdf"), "Stale W1")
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


def ordering(page, root):
    """Hold real responses, release them out of order, then inject one wrong response."""
    choose(page, "ledger")
    page.locator("#reset").click()
    run = page.locator("#run")
    downloads = page.locator('#result a[download]')
    held = []
    def delay(route):
        held.append((route, route.fetch()))
    def release():
        # Pump Playwright events until the real upstream response has arrived.
        for _ in range(600):
            if held:
                break
            page.wait_for_timeout(25)
        check(len(held) == 1, "No delayed result to release")
        route, old = held.pop()
        check(old.ok, "Delayed request did not succeed")
        with page.expect_response(lambda r: r.url.endswith(route.request.url.split("/")[-1])):
            route.fulfill(response=old)
        # Wait through the digest and rendering turns before inspecting the selected revision.
        page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    def first(expected, name):
        expect(page.locator("#status")).to_have_text("Fresh run")
        target = page.locator('#result a[download$="review.zip"]')
        with page.expect_download() as event:
            target.press("Enter")
        file = event.value
        file.save_as(root / (name + ".zip"))
        raw = download(page,'#result a[download$=".kpb.json"]',root / (name + ".kpb.json"))
        packet = json.loads(raw)
        check(file.suggested_filename == "ledger-" + packet["revision"][:12] + "-review.zip",
              "Wrong first filename")
        check(packet["inputs"]["closing"] == expected and
              (root / (name+".zip")).read_bytes() == b64decode(packet["artifacts"]["review.zip"]["base64"]),
              "Wrong first ZIP or revision")
        with ZipFile(root / (name + ".zip")) as archive:
            check(("T8   Closing   " + expected + " ").encode() in archive.read("Cases/withdrawal.pdf"), "Stale PDF in first ZIP")
        return packet["revision"]
    page.route("**/api/run",delay,times=1)
    with page.expect_request("**/api/run"):
        run.press("Enter")
    expect(run).to_be_disabled()
    page.locator("#example").select_option("open")
    expect(downloads).to_have_count(0)
    page.locator("#input-coverage").select_option("complete")
    page.locator("#input-posting").fill("-776.00")
    page.locator("#input-closing").fill("9034.00")
    run.press("Enter")
    expect(page.locator("#status")).to_have_text("Fresh run")
    release()
    initial = first("9034.00","rapid")
    page.route("**/api/reopen",delay,times=1)
    with page.expect_request("**/api/reopen"):
        with page.expect_file_chooser() as opener:
            page.locator("#open-file").press("Enter")
        opener.value.set_files(root / "outcome" / "saved.kpb.json")
    expect(downloads).to_have_count(0)
    choose(page, "buyer")
    choose(page, "ledger")
    with page.expect_file_chooser() as picker:
        page.locator("#import").press("Enter")
    picker.value.set_files(root / "ledger" / "cli-inputs.json")
    expect(page.locator("#input-closing")).to_have_value("9032.81")
    expect(downloads).to_have_count(0)
    run.press("Enter")
    expect(page.locator("#status")).to_have_text("Fresh run")
    release()
    latest = first("9032.81","after-import")
    check(latest != initial and latest == json.loads((root / "ledger/saved.kpb.json").read_bytes())["revision"],
          "CLI inputs failed to reproduce the saved ledger")
    # Open the chooser a second time while an earlier selection is still checking.
    page.route("**/api/reopen",delay,times=1)
    page.locator("#recent").press("Enter")
    with page.expect_request("**/api/reopen"):
        page.locator(".recent-item").filter(has_text=initial[:12]).press("Enter")
    page.locator("#recent").press("Enter")
    expect(page.locator("#dialog")).to_be_visible()
    release()
    expect(page.locator("#dialog")).to_be_visible()
    expect(downloads).to_have_count(0)
    expect(page.locator("#input-closing")).to_have_value("9032.81")
    page.locator(".recent-item").filter(has_text=initial[:12]).press("Enter")
    expect(page.locator("#status")).to_have_text("Reopened & verified")
    expect(page.locator("#input-closing")).to_have_value("9034.00")
    old = (root / "ledger/saved.kpb.json").read_bytes()
    def substitute(route):
        response = route.fetch()
        route.fulfill(response=response,body=old)
    page.route("**/api/run",substitute,times=1)
    run.press("Enter")
    expect(page.locator("#result")).to_contain_text("response does not match")
    expect(downloads).to_have_count(0)
    page.locator("#result button").filter(has_text="Reopen last").press("Enter")
    expect(page.locator("#status")).to_have_text("Reopened & verified")
    expect(page.locator("#input-closing")).to_have_value("9034.00")
    # A long paste must stay visible and invalid, never silently become a valid prefix.
    page.locator("#input-posting").fill("-12345678.999")
    expect(page.locator("#input-posting")).to_have_value("-12345678.999")
    check(not page.locator("#input-posting").evaluate("el=>el.checkValidity()"), "Long posting accepted")
    expect(downloads).to_have_count(0)
    page.locator(".skip").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#inputs")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator("#reset")).to_be_focused()
    page.keyboard.press("Enter")
    within(page)
    print("delayed run + reopen, exact first ZIP, CLI import, mismatched response, keyboard recovery passed",
          flush=True)


DECISIONS = dict(buying="receipt.json", funding="sheet.json", timeline="intent.json",
                 context="decision.json", entry="entry.json", reveal="review.json")


def decisions(page, root):
    run = page.locator("#run")
    links = page.locator("#result a[download]")

    def open_path(key, original_selector):
        choose(page, "outcome")
        page.locator(f'#paths a[href="#{key}"]').press("Enter")
        expect(page.locator(f'#paths a[href="#{key}"]')).to_have_attribute("aria-current", "page")
        within(page)
        with page.context.expect_page() as event:
            page.locator("#original").click()
        app = event.value
        expect(app.locator(original_selector)).to_be_visible()
        check(urlsplit(app.url).hostname == "127.0.0.1", "Original left loopback")
        app.close()

    def edit(**fields):
        for k, v in fields.items():
            page.locator("#input-" + k).fill(str(v))
            expect(links).to_have_count(0)

    def submit():
        with page.expect_response("**/api/run") as response:
            run.press("Enter")
        expect(page.locator("#status")).to_have_text("Fresh run")
        return response.value.json()["result"]

    def save(key):
        dest = root / key
        dest.mkdir()
        within(page)
        filename = DECISIONS[key]
        with page.expect_download() as event:
            links.first.press("Enter")
        event.value.save_as(dest / filename)
        raw = download(page, '#result a[download$=".kpb.json"]', dest / "saved.kpb.json")
        packet = json.loads(raw)
        first = (dest / filename).read_bytes()
        artifact = packet["artifacts"][filename]
        check(packet["lane"] == key and first == b64decode(artifact["base64"]) and
              sha256(first).hexdigest() == artifact["sha256"] and event.value.suggested_filename ==
              key + "-" + packet["revision"][:12] + "-" + filename, "Stale first file " + key)
        inputs = download(page, '#result a[download$="-inputs.json"]', dest / "cli-inputs.json")
        check(json.loads(inputs) == packet["inputs"], "Input mismatch " + key)
        page.screenshot(path=dest / "result.png", full_page=True)
        page.locator("#result .inspect").click()
        expect(page.locator("#dialog")).to_contain_text(packet["revision"])
        page.keyboard.press("Escape")
        print(key, packet["revision"][:12], "first file, inputs and revision checked", flush=True)
        return packet

    def advance(field):
        page.locator("#result .continue").press("Enter")
        expect(page.locator("#input-" + field)).to_be_focused()
        expect(page.locator("#prior-stage")).to_contain_text("Elm-42")
        expect(links).to_have_count(0)

    open_path("buying", "#editor #evaluate")
    request = "For offer A, I require RAM at least 29 GB"
    edit(words=request, quote="RAM at least 29 GB", amount=29)
    applied = submit()
    check(applied["offers"]["A"]["fit"] == "FAIL" and applied["offers"]["A"]["minimum_ram_gb"] == 29,
          "RAM floor missed")
    page.locator("#input-target").select_option("B")
    expect(links).to_have_count(0)
    check(submit()["ram_edit"]["status"] == "HELD", "Mismatched offer applied")
    page.locator("#input-target").select_option("A")
    edit(words=request + ". Withdraw my request.")
    held = submit()
    check(held["ram_edit"]["status"] == "HELD" and held["offers"]["B"] == applied["offers"]["B"]
          and held["offers"]["A"]["all_in"] == 8035000 and held["offers"]["A"]["minimum_ram_gb"] == 16,
          "Withdrawal changed unrelated facts")
    check(save("buying")["result"] == held, "Stale receipt")

    open_path("funding", "#example")
    edit(fee=270001, debt=2050000)
    def margins():
        cash = submit()["result"]["cash"]
        return cash["funding_margin_idr"], cash["monthly_remaining_idr"]
    check(margins() == (-1, 0), "Payout shortfall")
    edit(fee=270000)
    check(margins() == (0, 0), "Exact coverage")
    edit(debt="")
    check(margins()[1] is None, "Missing obligations became zero")
    edit(debt=-1)
    run.press("Enter")
    expect(links).to_have_count(0)
    check(not page.locator("#input-debt").evaluate("el=>el.checkValidity()"), "Negative obligations accepted")
    edit(debt=0)
    check(margins() == (0, 2050000), "Zero obligations")
    check(save("funding")["inputs"]["debt"] == 0, "Stale sheet")

    open_path("timeline", "h1:text-is('Read the setup')")
    expect(page.locator("#input-fill,#input-c3,#input-m13")).to_have_count(0)
    edit(label="Elm-42", units=4, basis="C3")
    run.press("Enter")
    expect(page.locator("#status")).to_have_text("No download")
    expect(links).to_have_count(0)
    edit(basis="F3,S3,C2")
    submit()
    check(set(save("timeline")["artifacts"]) == {"plan.json", "intent.json"}, "Early context")
    advance("c3")
    edit(c3=327)
    submit()
    check(save("context")["result"]["observations"][-1]["known"] == 12, "Wrong observation order")
    advance("reading")
    expect(page.locator("#input-fill,#input-m13")).to_have_count(0)
    edit(basis="F3,S3,C3")
    submit()
    entry = save("entry")
    check(entry["result"]["entry"]["used"] == 136 and "close.json" not in entry["artifacts"],
          "Risk or disclosure at entry")
    advance("late")
    check(submit()["outcome"]["net"] is None, "Unproved payoff")
    edit(fill=2194)
    check(submit()["outcome"]["net"] == 112, "Fill calculation")
    closed = save("reveal")
    check(closed["artifacts"]["entry.json"] == entry["artifacts"]["entry.json"], "Rewritten entry")


def resume_decisions(page, root):
    for key, name in reversed(DECISIONS.items()):
        folder = root / key
        with page.expect_file_chooser() as file:
            page.locator("#open-file").press("Enter")
        file.value.set_files(folder / "saved.kpb.json")
        expect(page.locator("#status")).to_have_text("Reopened & verified")
        expect(page.locator('#paths a[aria-current="page"]')).to_have_count(1)
        first = download(page, f'#result a[download$="-{name}"]', folder / ("reopened-" + name))
        raw = download(page, '#result a[download$=".kpb.json"]', folder / "reopened.kpb.json")
        check(first == (folder / name).read_bytes() and raw == (folder / "saved.kpb.json").read_bytes(),
              "Changed after restart " + key)
        within(page)
    print("six decision stages reopened with identical first files and records", flush=True)


def restart(page, root, url):
    page.goto(url + "launch/outcome")
    expect(page.locator('[data-action="file"]')).to_be_visible()
    before = (root / "outcome" / "approved.txt").read_text(encoding="utf-8")
    check(page.locator(".bar").inner_text() == before, "Outcome lost its approved revision")
    path = root / "outcome" / "original-first-after-restart.docx"
    download(page, '[data-action="file"]', path)
    props, text = word_text(path)
    check("REVISION " + props["Revision"] + " " in " ".join(before.upper().split()) and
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
        expected = json.loads((folder / "saved.kpb.json").read_bytes())
        name = PRIMARY[key]
        link = f'#result a[download$="-{name}"]'
        expect(page.locator(link)).to_have_attribute("download", key+"-"+expected["revision"][:12]+"-"+name)
        first = download(page, link, folder / ("reopened-" + name))
        check(first == (folder / name).read_bytes(), "First file changed on reopen: "+key)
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
    print("restarted browser and server, checked original first Word, reopened eight exact files, rejected damage",
          flush=True)


def check_browser(play, root, width, executable):
    root.mkdir()
    errors = []
    outside = []
    with tempfile.TemporaryDirectory(prefix="kpb-headless-") as temp:
        def context():
            env = {**os.environ, "HOME": temp, "XDG_CACHE_HOME": temp, "XDG_CONFIG_HOME": temp}
            excluded = ["--enable-unsafe-swiftshader", "--disable-infobars",
                        "--unsafely-disable-devtools-self-xss-warnings"]
            ctx = play.chromium.launch_persistent_context(
                str(Path(temp) / "profile"), headless=True, chromium_sandbox=True, executable_path=executable,
                args=["--enable-automation", "--disable-sync", "--disable-background-networking"],
                ignore_default_args=excluded,
                viewport=dict(width=width, height=900), locale="en-US", env=env,
                accept_downloads=True, service_workers="block")
            # Verify both launches before navigating. Keep profile paths and flags out of logs.
            try:
                session = ctx.browser.new_browser_cdp_session()
                flags = session.send("Browser.getBrowserCommandLine")["arguments"]
                session.detach()
                forbidden = ("--no-sandbox", "--disable-setuid-sandbox", "--disable-web-security",
                             "--ignore-certificate-errors", "--remote-debugging-port", *excluded)
                check("--remote-debugging-pipe" in flags and "--enable-automation" in flags
                      and not any(arg.startswith(forbidden) for arg in flags)
                      and [arg for arg in flags if arg.startswith("--user-data-dir=")]
                      == [f"--user-data-dir={Path(temp) / 'profile'}"], "Unexpected browser launch")
            except Exception:
                ctx.close()
                raise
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
            expect(page.locator("#dialog details")).to_have_count(10)
            page.keyboard.press("Escape")
            decisions(page, root)
            for key in EDITS:
                exercise(page, root / key, key)
                original(page, key, root / key)
            ordering(page, root)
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
            resume_decisions(ctx.pages[0], root)
    check(not errors and not outside, f"Page errors {errors}, unexpected network {outside}")
    return {"width":width, "chromium":version, "lanes":list(EDITS), "outsideRequests":outside,
            "decisionModes":list(DECISIONS), "firstFilePairs":len(PRIMARY)+len(DECISIONS),
            "portablePairs":len(EDITS)+len(DECISIONS),
            "controls":["target and withdrawal","invalid, missing and zero obligations",
                        "early C3 refused","entry before close","fill vs unknown","delayed run","delayed reopen","pending Recent chooser","mismatched response","oversize decimal",
                        "keyboard recovery","CLI import","damaged record","long source and replacement"],
            "pageErrors":errors, "restarted":["browser","server"], "result":"PASS_SCOPED"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New evidence directory")
    parser.add_argument("--widths", type=int, nargs="+", default=[1366,390])
    parser.add_argument("--bundled-chromium", action="store_true",
                        help="Use the full Chromium build installed by this Playwright version.")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    executable = os.environ.get("CHROMIUM_PATH") or shutil.which("chromium")
    with sync_playwright() as playwright:
        if args.bundled_chromium:
            executable = playwright.chromium.executable_path
        rows = [check_browser(playwright, args.out / str(w), w, executable) for w in args.widths]
    hashes = {p.relative_to(args.out).as_posix():sha256(p.read_bytes()).hexdigest()
              for p in args.out.rglob("*") if p.is_file()}
    report = {"checks":rows, "files":hashes}
    (args.out / "browser.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS_SCOPED", rows)
