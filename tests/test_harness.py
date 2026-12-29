"""Harness regression and hostile-input controls. All mutations are of test copies."""
from contextlib import closing, redirect_stdout
from copy import deepcopy
import http.client
import os
from io import StringIO
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desk.catalog import LANES, defaults, validate
from desk.core import (ROOT, SOURCES, Refused, canonical, decode, pretty, read, runtime,
                       same, sha)
from desk.evidence import assess, plan, smoke, verify
from desk.pins import pins, verify_sources
from desk.runner import envelope, invoke, reopen, run, save, unpack, verify_folder
from desk.server import Handler, ThreadingHTTPServer


def reseal(packet):
    copy = deepcopy(packet)
    copy.pop("revision")
    copy["revision"] = sha(canonical(copy))
    return pretty(copy)


class Inputs(unittest.TestCase):
    def test_required_names_and_strict_types(self):
        for lane in LANES:
            base = defaults(lane)
            validate(lane, base)
            with self.assertRaises(Refused):
                validate(lane, base | {"otherField": "value"})
            for key in base:
                with self.subTest(lane=lane, key=key), self.assertRaises(Refused):
                    validate(lane, base | {key: True})

    def test_invalid_inputs_do_not_reach_process(self):
        pairs = [("outcome", {"corrected":17}), ("buyer", {"amount":0}),
                 ("applicant", {"fee":8000}), ("sme", {"due":"2031-05-01"}),
                 ("trading", {"units":13}), ("studio", {"checkedFee":""}),
                 ("receipt", {"expected":"K731-a\n"})]
        with patch("desk.runner.process") as process:
            for key, changes in pairs:
                with self.subTest(lane=key), self.assertRaises(Refused):
                    invoke(key, defaults(key) | changes)
            process.assert_not_called()

    def test_strict_json(self):
        for invalid in (b'{"x":1,"x":1}', b'{"x":NaN}', b'{"x":2.0}',
                        b'{"x":"\\udc00"}', b'{"x":Infinity}', b'\xff'):
            with self.assertRaises(ValueError):
                decode(invalid)
        for value in (False, None, "0"):
            with self.assertRaises(Refused):
                same(value, 0, "Expected distinct JSON types")

    def test_cli_negative_exits_with_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "bad.json"
            path.write_bytes(b'{"fee":0,"fee":10}')
            out = folder / "results"
            p = subprocess.run([sys.executable, ROOT/"review.py", "run", "applicant", "--input",
                                path, "--out", out], capture_output=True, timeout=12)
            self.assertNotEqual(p.returncode, 0)
            self.assertEqual(p.stdout, b"")
            self.assertIn(b"Duplicate JSON key", p.stderr)
            self.assertFalse(out.exists())

    def test_runtime_gate(self):
        with patch("desk.core.shutil.which", return_value=None), self.assertRaises(Refused):
            runtime()
        with patch("desk.core.process", return_value=subprocess.CompletedProcess([], 0, b"v23.8.9\n")):
            with self.assertRaises(Refused):
                runtime()
        p = subprocess.run([sys.executable, "-O", ROOT/"review.py", "doctor"],
                           capture_output=True, timeout=10)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(b"optimization", p.stderr)


class Integrity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def sources(self):
        return shutil.copytree(SOURCES, self.root / "copy")

    def test_exact_tree_and_mapped_bytes(self):
        sources = verify_sources()
        self.assertEqual(len(sources), 10)
        # The preparation worksheet adds its own documented files.
        self.assertEqual(sources["applicant-cash-reviewer"]["files"], 33)
        self.assertEqual(sources["applicant-cash-reviewer"]["checksumRows"], 32)
        self.assertEqual([sum(s[key] for s in sources.values())
                          for key in ["files","checksumRows","rangeHashes","blobIds"]],
                         [223,180,99,15])

    def test_changed_or_missing_browser_assets(self):
        from desk.core import build_id
        target = self.root / "copy"
        for directory in ("web", "contracts", "bridges", "desk"):
            shutil.copytree(ROOT / directory, target / directory)
        for name in ("RUNTIME.sha256", "review.py"):
            shutil.copyfile(ROOT / name, target / name)
        reference = build_id()
        with patch("desk.core.ROOT", target):
            self.assertEqual(build_id(), reference)
            page = target / "web" / "app.js"
            page.write_bytes(page.read_bytes() + b"\n")
            with self.assertRaisesRegex(Refused, "Runtime files changed"):
                build_id()
            page.unlink()
            with self.assertRaisesRegex(Refused, "Runtime files changed"):
                build_id()

    def test_offline_pin_receipt(self):
        root = self.sources()
        verified = verify_sources(root)
        receipt = root / "verified-trees.json"
        if (root / "objects").exists():
            receipt.write_bytes(canonical(verified))
            with self.assertRaises(Refused):  # two authorities at once
                verify_sources(root)
            shutil.rmtree(root / "objects")
        self.assertEqual(verify_sources(root), verified)
        receipt.write_bytes(canonical({**verified, "unexpected": {}}))
        with self.assertRaisesRegex(Refused, "Offline pin receipt"):
            verify_sources(root)
        receipt.write_bytes(canonical(verified))
        (root / "showcase" / "README.md").write_bytes(b"changed")
        with self.assertRaisesRegex(Refused, "Source tree differs"):
            verify_sources(root)

    def test_commit_swap(self):
        root = self.sources()
        if not (root / "objects").exists():
            (root / "verified-trees.json").unlink()
            (root / "objects").mkdir()
            for repo in pins():
                (root / "objects" / repo).write_bytes(b"not the original object")
        shutil.copyfile(root/"objects"/"showcase", root/"objects"/"buyer-constraints-reviewer")
        with self.assertRaisesRegex(Refused, "Commit differs"):
            verify_sources(root)

    def test_modified_source_and_missing_source(self):
        root = self.sources()
        path = root/"outcome-os-a-reviewer"/"kernel.js"
        path.write_bytes(path.read_bytes() + b"\n")
        with self.assertRaisesRegex(Refused, "tree differs"):
            verify_sources(root)
        path.unlink()
        with self.assertRaisesRegex(Refused, "tree differs"):
            verify_sources(root)

    def test_extra_unlisted_source(self):
        root = self.sources()
        (root/"showcase"/"extra.py").write_text("pass\n")
        with self.assertRaisesRegex(Refused, "tree differs"):
            verify_sources(root)

    def test_symlink_rejected(self):
        root = self.sources()
        path = root/"showcase"/"README.md"
        path.unlink()
        path.symlink_to(SOURCES/"showcase"/"README.md")
        with self.assertRaisesRegex(Refused, "link"):
            verify_sources(root)

    def test_replacement_output_and_no_overwrite(self):
        dest = self.root / "run"
        packet = run("sme", defaults("sme"))
        save(packet, dest)
        with self.assertRaises(FileExistsError):
            save(packet, dest)
        (dest/"order-ledger.json").write_bytes(b"{}")
        with self.assertRaisesRegex(Refused, "Saved file"):
            verify_folder(dest)

    def test_rehashed_lie_is_not_replay(self):
        p = run("trading", defaults("trading") | {"fill":None})
        p["result"]["outcome"]["net"] = 0
        with self.assertRaisesRegex(Refused, "verdict"):
            reopen(reseal(p))

    def test_artifact_swap_even_with_new_digest(self):
        a = run("applicant", defaults("applicant"))
        b = run("applicant", defaults("applicant") | {"debt":3910})
        a["artifacts"] = b["artifacts"]
        with self.assertRaisesRegex(Refused, "Artifacts differ"):
            reopen(reseal(a))

    def test_rehashed_pin_or_runtime_rejected(self):
        p = run("receipt", defaults("receipt"))
        for key, value in (("runtime", {"python":"3.12.0","node":"v24.0.0"}),
                           ("source", pins()["showcase"]), ("harness", "0"*64)):
            with self.assertRaisesRegex(Refused, "Runtime"):
                reopen(reseal(p | {key:value}))

    def test_noncanonical_and_unexpected_artifacts(self):
        packet = run("studio", defaults("studio"))
        with self.assertRaisesRegex(Refused, "bytes changed"):
            reopen(canonical(packet))
        for mistake in ({}, {"../../extra.json":{}}, {"comparison.json":{}}):
            with self.assertRaises(Refused):
                reopen(reseal(packet | {"artifacts":mistake}))

    def test_first_word_cannot_be_swapped_across_jobs(self):
        inputs = defaults("outcome")
        a, b = run("outcome", inputs), run("outcome", inputs)
        self.assertNotEqual(a["revision"], b["revision"])
        a["artifacts"]["handoff.docx"] = b["artifacts"]["handoff.docx"]
        with self.assertRaisesRegex(Refused, "Word bytes differ"):
            reopen(reseal(a))

    def test_damaged_state_never_unlocks_approval(self):
        a = run("outcome", defaults("outcome"))
        files = unpack(a)
        state = decode(files["state.json"])
        state["job"]["approvalBinding"]["files"]["Word"] = "7"*64
        files["state.json"] = pretty(state)
        damaged = envelope(a["lane"], a["inputs"], a["result"], files, runtime())
        with self.assertRaises(Refused):
            reopen(pretty(damaged))


class NewData(unittest.TestCase):
    """Additional post-inspection probes. These do not count as pre-locked cases."""
    def test_non_fixture_money_and_timing(self):
        rng = random.Random(493613)
        for _ in range(5):
            cash = rng.randrange(100,7500)
            gap = rng.randrange(5,1800)
            amount = rng.randrange(gap + 1,3000)
            x = defaults("sme") | dict(cash=cash, receipt=amount, cost=cash+gap,
                                       advance="2031-04-03", due="2031-04-21")
            early = invoke("sme", x)[0]["make"]["cash"]
            late = invoke("sme", x | {"advance":"2031-04-25"})[0]["make"]["cash"]
            self.assertEqual(early["end"], late["end"])
            self.assertEqual(early["at_cost"], f"{amount-gap}.00")
            self.assertEqual(late["gap"], f"{gap}.00")

    def test_new_amounts_scope_and_exact_boundary(self):
        for amount in (11,12,13,37):
            quote = f"RAM at least {amount} GB"
            data = defaults("buyer") | dict(words="I require " + quote, amount=amount, quote=quote,
                                             offer="A", target="A")
            result = invoke("buyer", data)[0]["proposal"]
            self.assertEqual(result["status"], "APPLIED")
            a,b = result["offers"]
            self.assertEqual(a["eligible_after"], amount <= 12)
            self.assertEqual(b["minimum_ram_gb_after"], b["minimum_ram_gb_before"])

    def test_additional_costs_and_monthly_residual(self):
        base = defaults("applicant") | dict(income=9853, living=4890, payment=1383,
                                           fee=560, principal=9170, need=8610)
        for debt, expected in ((3579,1), (3580,0), (3581,-1)):
            review = invoke("applicant", base | {"debt":debt})[0]["review"]
            self.assertEqual(review["arithmetic"]["monthly_cash_after_stated_costs_idr"], expected)
            self.assertEqual(review["arithmetic"]["cash_gap_after_upfront_fees_idr"], 0)
            self.assertEqual(review["credit_approval"], "NOT_EVALUATED")

    def test_escaped_instruction_and_unrelated_row(self):
        fields = defaults("outcome") | dict(corrected=44, limit=107, other=63,
                                            note="Noor & Juniper <blue> — line B.")
        response = run("outcome", fields)
        self.assertEqual(response["result"]["after"]["total"], 107)
        self.assertIn(fields["note"], response["result"]["wordReadback"]["paragraphs"])
        self.assertEqual(reopen(pretty(response)), response)

    def test_infeasible_studio_threshold_is_not_zero(self):
        data = defaults("studio") | dict(checkedFee="534.32", rate="19.81", draftReview=11)
        result, _ = invoke("studio", data)
        self.assertIsNone(result["result"]["threshold"])
        self.assertEqual(result["result"]["a"]["time"], 363)

    def test_altered_fill_cannot_undo_an_entry_breach(self):
        fields = defaults("trading") | dict(cap=9, units=10, risk=72, fee=11)
        values = [invoke("trading", fields | {"fill":n})[0] for n in [None, 7321, 7322, 7320]]
        self.assertEqual([v["outcome"]["net"] for v in values],[None,0,10,-10])
        for row in values:
            self.assertEqual(row["entry"], values[0]["entry"])
            self.assertEqual(row["entry"]["excess"], 83)


class LocalServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_port
        cls.host = "127.0.0.1:" + str(cls.port)
        cls.server.authority = cls.host
        cls.server.slots = threading.BoundedSemaphore(1)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def send(self, path, body=None, **headers):
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        with closing(client):
            client.request("GET" if body is None else "POST", path, body,
                           {"Origin":"http://"+self.host,"Content-Type":"application/json", **headers})
            res = client.getresponse()
            self.assertEqual(res.getheader("Cache-Control"), "no-store")
            return res.status, res.read()

    def test_host_and_origin_guards(self):
        self.assertEqual(self.send("/api/catalog", Host="invalid.test")[0], 403)
        self.assertEqual(self.send("/api/run", b"{}", Origin="https://example.invalid")[0], 403)
        self.assertEqual(self.send("/api/run", b"{}", **{"Content-Type":"text/plain"})[0], 415)

    def test_no_directory_or_object_exposure(self):
        for path in ["/.sources/objects/showcase","/source/showcase/../review.py",
                     "/original/studio/../../review.py", "/original/trading/review.py", "/.git/config"]:
            self.assertEqual(self.send(path)[0], 404)

    def test_load_editor_input_strictly_without_running_source(self):
        with patch("desk.server.run") as invoke_mock:
            for lane in LANES:
                raw = canonical(defaults(lane))
                status, response = self.send("/api/inputs/" + lane, raw)
                self.assertEqual(status, 200)
                self.assertEqual(decode(response), {"lane":lane, "inputs":defaults(lane)})
            for body in (b'{"scope":"full","scope":"first"}', canonical(defaults("buyer")),
                         canonical(defaults("ledger") | {"posting":"-5.708"}), b" " * 16385):
                self.assertEqual(self.send("/api/inputs/ledger",body)[0],422)
            invoke_mock.assert_not_called()

    def test_no_execution_on_bad_http(self):
        for body in (b'{"lane":"buyer","lane":"applicant","inputs":{}}', b'[]', b'{"bad":true}',
                     b" " * 16385, b'{"lane":"quant","inputs":{}}'):
            status, response = self.send("/api/run", body)
            self.assertEqual(status, 422)
            self.assertEqual(set(decode(response)), {"error"})

    def test_slot_released_before_delivery(self):
        data = canonical(dict(lane="buyer", inputs=defaults("buyer")))
        original = Handler.respond
        free = []
        def observed(handler, *a, **kw):
            available = handler.server.slots.acquire(blocking=False)
            free.append(available)
            if available:
                handler.server.slots.release()
            return original(handler, *a, **kw)
        with patch.object(Handler, "respond", observed):
            status, raw = self.send("/api/run", data)
            self.assertEqual(status, 200)
            self.assertEqual(self.send("/api/reopen", raw)[0], 200)
        self.assertEqual(free, [True, True])
        with self.server.slots:
            status, body = self.send("/api/run", data)
            self.assertEqual(status, 429)
            self.assertEqual(set(decode(body)), {"error"})

    def test_fresh_http_and_reopen(self):
        data = canonical(dict(lane="applicant", inputs=defaults("applicant") | {"debt":None}))
        status, body = self.send("/api/run",data)
        self.assertEqual(status, 200)
        self.assertEqual(self.send("/api/reopen",body),(200,body))
        self.assertEqual(self.send("/api/reopen",body.replace(b"REVIEW_REQUIRED", b"APPROVED"))[0],422)


class Ledger(unittest.TestCase):
    def test_strict_cash_and_scope(self):
        for override in ({"scope":"all"}, {"coverage":"inferred"}, {"posting":"0.00"},
                         {"posting":"-0.00"}, {"posting":-23}, {"posting":"-499.501"},
                         {"closing":None}, {"f2Units":True}, {"f1Entry":"1e2"},
                         {"opening":"01.00"}, {"currency":"EUR"}, {"account":"B"}):
            with self.subTest(override=override), self.assertRaises(Refused):
                validate("ledger", defaults("ledger") | override)

    def test_invalid_funding_refuses_archive(self):
        for override in ({"posting":"-20000.00"}, {"opening":"1.00"}, {"f3Entry":"0.00"}):
            with self.assertRaises(Refused):
                invoke("ledger", defaults("ledger") | override)

    def test_factor_with_exact_and_null_exports(self):
        for delta, exact, display in [
            ({}, "568/85", "6.68×"),
            ({"scope": "first"}, None, "UNKNOWN · no closed loss"),
            ({"f1Exit": "1.11", "scope": "first"}, "0", "0.00×"),
        ]:
            # Keep the ledger arithmetic even when a changed input prevents a packet.
            result, files = invoke("ledger", defaults("ledger") | delta)
            self.assertEqual(result["selection"]["pf"], exact)
            self.assertEqual(result["profit_factor_display"], display)
            self.assertEqual(decode(files["calculation.json"]), result)

    def test_scope_is_independent_of_cash(self):
        base = defaults("ledger") | {"f1Exit":"57.03","posting":"-778.05"}
        full, a = invoke("ledger", base)
        narrow, b = invoke("ledger", base | {"scope":"first"})
        self.assertEqual(full["period"]["full"]["net_cents"],48405)
        self.assertEqual(narrow["selection"]["net_cents"],42105)
        self.assertIsNone(narrow["selection"]["pf"])
        self.assertEqual(full["period"],narrow["period"])
        self.assertNotEqual(full["receipt"]["revision"],narrow["receipt"]["revision"])
        for file in ("review.zip","ledger.json","replay.json","pin.txt","withdrawal.pdf"):
            self.assertEqual(a[file],b[file])
        self.assertNotEqual(a["inputs.json"],b["inputs.json"])
        opened, files = invoke("ledger",base | {"scope":"first","coverage":"partial"})
        self.assertEqual(set(files),{"calculation.json","inputs.json","ledger.json"})
        self.assertEqual(opened["selection"],narrow["selection"])
        self.assertEqual(opened["period"]["trades"],full["period"]["trades"])
        self.assertIsNone(opened["period"]["flow_cents"])
        self.assertEqual(opened["period"]["observation_cents"],-77805)

    def test_resealed_receipt_swap_fails_fresh_replay(self):
        a = run("ledger",defaults("ledger"))
        b = run("ledger",defaults("ledger") | {"posting":"-799.02","closing":"9010.98"})
        for name in ("review.zip","replay.json","withdrawal.pdf","pin.txt"):
            a["artifacts"][name] = b["artifacts"][name]
        with self.assertRaisesRegex(Refused,"Artifacts differ"):
            reopen(reseal(a))

    def test_consistent_reclassification_with_no_observation(self):
        base = defaults("ledger") | {"posting":None}
        known, files = invoke("ledger",base)
        unknown, _ = invoke("ledger",base | {"coverage":"partial"})
        self.assertEqual(known["period"]["residual_cents"],-77700)
        self.assertEqual(known["period"]["flow_cents"],0)
        self.assertIsNone(unknown["period"]["flow_cents"])
        self.assertIsNone(unknown["period"]["residual_cents"])
        self.assertNotIn("review.zip",files)


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.ref = Path(os.environ.get("KPB_KEEP_SMOKE", cls.root / "reference"))
        with redirect_stdout(StringIO()):
            smoke(cls.ref)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def copy(self):
        return shutil.copytree(self.ref, self.root / self._testMethodName)

    def test_changed_verdict(self):
        folder = self.copy()
        path = folder / "manifest.json"
        m = decode(read(path))
        path.write_bytes(pretty(m | {"verdict":"PASS"}))
        with self.assertRaisesRegex(Refused,"Wrong verdict"):
            verify(folder)

    def test_evidence_cannot_skip_a_control(self):
        folder = self.copy()
        (folder/"cash-unknown").rename(folder/"not-checked")
        with self.assertRaisesRegex(Refused,"inventory"):
            verify(folder)

    def test_missing_file_fails_closed(self):
        folder = self.copy()
        (folder/"handoff-locator"/"refusal.txt").unlink()
        with self.assertRaisesRegex(Refused,"contents"):
            verify(folder)

    def test_valid_but_wrong_case(self):
        folder = self.copy()
        (folder/"handoff-locator").rename(self.root/"original-locator")
        shutil.copytree(folder/"handoff-stale", folder/"handoff-locator")
        with self.assertRaisesRegex(Refused,"Wrong inputs"):
            verify(folder)

    def test_wrong_economic_result(self):
        plan_data = plan()
        records = {c["id"]:decode(read(self.ref/c["id"]/"run.kpb.json")) for c in plan_data["cases"]}
        records["cash-debt"]["result"]["review"]["arithmetic"]["monthly_cash_after_stated_costs_idr"] = 260
        with self.assertRaisesRegex(Refused,"unexpected"):
            assess(plan_data, records)

    def test_altered_unchanged_fact(self):
        plan_data = plan()
        records = {c["id"]:decode(read(self.ref/c["id"]/"run.kpb.json")) for c in plan_data["cases"]}
        records["gain"]["result"]["entry"]["unit"] += 1
        with self.assertRaisesRegex(Refused,"unexpected change"):
            assess(plan_data, records)


class Decisions(unittest.TestCase):
    def roundtrip(self, lane, **changes):
        packet = run(lane, defaults(lane) | changes)
        self.assertEqual(reopen(pretty(packet)), packet)
        return packet, unpack(packet)

    def test_offer_guard_and_verifiable_first_file(self):
        doc, files = self.roundtrip("buying")
        receipt = decode(files["receipt.json"])
        self.assertIsNone(receipt["proof"])
        self.assertEqual(receipt["payload"]["case"], decode(files["case.json"]))
        self.assertEqual(receipt["payload"]["result"]["answer"], doc["result"]["answer"])
        self.assertEqual(receipt["revision"], doc["result"]["revision"])
        self.assertFalse(doc["result"]["answer"]["purchase_authorized"])
        for edits in (dict(target="B"), dict(quote="RAM at least 26 GB"),
                      dict(words=doc["inputs"]["words"] + ". No longer needed.")):
            other = run("buying", doc["inputs"] | edits)
            self.assertEqual(other["result"]["ram_edit"]["status"], "HELD")
            self.assertEqual(doc["result"]["offers"]["B"], other["result"]["offers"]["B"])
            self.assertEqual(other["result"]["offers"]["A"]["minimum_ram_gb"], 16)
        other["artifacts"] = doc["artifacts"]
        with self.assertRaises(Refused):
            reopen(reseal(other))

    def test_worksheet_evidence_and_native_lineage(self):
        doc, files = self.roundtrip("funding")
        sheet = decode(files["sheet.json"])
        first, last = sheet["versions"]
        self.assertEqual(first["digest"], last["previous"])
        self.assertEqual(doc["result"]["revision"], last["digest"])
        self.assertEqual(sheet["result"]["cash"]["monthly_remaining_idr"], -50000)
        self.assertEqual(sheet["result"]["cash"]["funding_margin_idr"], 60000)
        self.assertEqual({c["field"] for c in sheet["changes"]}, {"quote.fees", "obligations.observed"})
        for field in ("debt", "fee"):
            for invalid in (-1, True, "0"):
                with self.assertRaises(Refused):
                    run("funding", doc["inputs"] | {field:invalid})
            missing = run("funding", doc["inputs"] | {field:None})
            zero = run("funding", doc["inputs"] | {field:0})
            self.assertIsNone(missing["result"]["result"]["cash"]["funding_margin_idr"])
            self.assertIsNotNone(zero["result"]["result"]["cash"]["funding_margin_idr"])
        for evidence in ("mismatch", "estimate", "expired"):
            r = run("funding", doc["inputs"] | dict(evidence=evidence))
            self.assertIsNone(r["result"]["result"]["cash"]["funding_margin_idr"])
        doc["inputs"]["fee"] = 0
        with self.assertRaises(Refused):
            reopen(reseal(doc))

    def test_actual_sheet_refuses_stale_and_rewritten_versions(self):
        _, files = self.roundtrip("funding")
        command = """import sys
sys.path.insert(0,sys.argv[1])
from preparation.sheet import read_json, reopen, correct
from p2slice.wire import Invalid
s = read_json(sys.stdin.buffer.read())
reopen(s)
try: correct(s,s["versions"][0]["digest"],{"quote.fees":1})
except Invalid as e: print(e.code)
s["versions"][0]["draft"]["quote"]["fees"] = 4
try: reopen(s)
except Invalid as e: print(e.code)
"""
        p = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", command,
                            SOURCES / "applicant-cash-reviewer"], capture_output=True,
                           check=True, input=files["sheet.json"])
        self.assertEqual(p.stdout.splitlines(), [b"STALE_REVISION", b"BROKEN_LINK"])

    def test_only_ordered_stages_and_executable_replay(self):
        p, initial = self.roundtrip("timeline")
        self.assertEqual(set(initial), {"intent.json", "plan.json"})
        self.assertNotIn("C3", [v["id"] for v in p["result"]["observations"]])
        with self.assertRaises(Refused):
            run("timeline", p["inputs"] | {"basis":"C3"})
        with self.assertRaises(Refused):
            run("timeline", p["inputs"] | {"fill":7})
        c, context = self.roundtrip("context", trail=p["result"]["continuation"])
        with self.assertRaises(Refused):
            run("entry", defaults("entry") | dict(trail=c["result"]["continuation"], basis="C3"))
        e, entry = self.roundtrip("entry", trail=c["result"]["continuation"])
        self.assertNotIn("close.json", entry)
        self.assertIsNone(e["result"]["outcome"]["net"])
        self.assertEqual(e["result"]["entry"]["used"], 170)
        trail = e["result"]["continuation"]
        z, final = self.roundtrip("reveal", trail=trail, fill=2166, late=332)
        self.assertEqual(z["result"]["outcome"]["net"], 0)
        self.assertEqual(z["result"]["entry"], e["result"]["entry"])
        self.assertEqual(entry["entry.json"], final["entry.json"])
        self.assertEqual(initial["plan.json"], context["plan.json"])
        for layer in (0,1,2):
            bad = decode(trail.encode())
            bad[layer]["seal"] = "0" * 64
            with self.assertRaises(Refused):
                run("reveal", z["inputs"] | dict(trail=canonical(bad).decode()))
        with self.assertRaises(Refused):
            run("reveal", z["inputs"] | dict(trail=c["result"]["continuation"]))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name,data in final.items():
                (root/name).write_bytes(data)
            script = SOURCES / "trading-process-reviewer" / "review.py"
            for name in ("entry.json", "review.json"):
                cmd = [sys.executable, "-I", "-B", script, "replay", root/name, "--source", root]
                self.assertEqual(subprocess.check_output(cmd), final[name])
            ending = decode(final["close.json"])
            ending["marks"].reverse()
            (root/"close.json").write_bytes(pretty(ending))
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def test_late_fact_and_fill_conflict(self):
        p = run("timeline", defaults("timeline"))
        c = run("context", dict(trail=p["result"]["continuation"], c3=333))
        e = run("entry", defaults("entry") | dict(action="pass", trail=c["result"]["continuation"]))
        x = defaults("reveal") | dict(trail=e["result"]["continuation"])
        for forbidden in (dict(late=350), dict(fill=2170)):
            with self.assertRaises(Refused):
                run("reveal", x | forbidden)
        self.assertEqual(run("reveal", x)["result"]["outcome"]["state"], "NO_POSITION")


class CurrentPublic(unittest.TestCase):
    def first(self, lane, **changes):
        packet = run(lane, defaults(lane) | changes)
        self.assertEqual(reopen(pretty(packet)), packet)
        return packet["result"], decode(next(iter(unpack(packet).values())))

    def test_whole_instruction(self):
        words = "For offer B, I need RAM at least 31 GB"
        for suffix, status, minimum in [("", "APPLIED", 31), (". Cancel that request.", "HELD", 8)]:
            result, file = self.first("buyer", words=words + suffix, quote="RAM at least 31 GB", amount=31)
            self.assertEqual(file["input"]["words"], words + suffix)
            self.assertEqual(file["proposal"], result["proposal"])
            self.assertEqual(file["proposal"]["status"], status)
            a, b = file["proposal"]["offers"]
            self.assertEqual([o["minimum_ram_gb_after"] for o in (a, b)], [8, minimum])
            self.assertEqual([o["reported_ram_gb"] for o in (a, b)], [12, 24])
            self.assertEqual([a["eligible_after"], b["eligible_after"]], [True, minimum == 8])
            self.assertIsNone(file["quote"]["other_required"])
            self.assertEqual(file["quote"]["quoted_total"], 7120)

    def test_opposing_cash(self):
        for fee, debt, net, gap, left, status in [
            (480, 1320, 6830, 200, 2330, "FUNDING_SHORTFALL"),
            (80, 3990, 7230, -200, -340, "MONTHLY_SHORTFALL")]:
            result, file = self.first("applicant", fee=fee, debt=debt)
            review = file["review"]
            self.assertEqual(result["review"], review)
            self.assertEqual(result["staleFee"], "STALE_REVIEWER_REVISION")
            self.assertEqual((review["status"], review["credit_approval"]), (status, "NOT_EVALUATED"))
            a = review["arithmetic"]
            self.assertEqual([a[k + "_idr"] for k in ("net_cash_after_upfront_fees",
                "cash_gap_after_upfront_fees", "monthly_cash_after_stated_costs",
                "monthly_income", "monthly_living_costs", "quoted_monthly_payment",
                "quoted_principal", "cash_needed")], [net, gap, left, 8370, 3140, 1580, 7310, 7030])

    def test_blank(self):
        with self.assertRaises(Refused):
            run("applicant", defaults("applicant") | {"fee": None})
        _, file = self.first("applicant", debt=None)
        self.assertEqual(file["review"]["status"], "REVIEW_REQUIRED")
        self.assertEqual(file["review"]["arithmetic"], {})


if __name__ == "__main__":
    unittest.main()
