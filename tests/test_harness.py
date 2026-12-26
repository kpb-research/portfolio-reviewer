"""Harness regression and hostile-input controls. All mutations are of test copies."""
from contextlib import closing, redirect_stdout
from copy import deepcopy
import http.client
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
        self.assertEqual(len(sources), 8)
        self.assertEqual([sum(s[key] for s in sources.values())
                          for key in ["files","checksumRows","rangeHashes","blobIds"]],
                         [126,102,99,15])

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

    def test_commit_swap(self):
        root = self.sources()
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


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.ref = cls.root / "reference"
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


if __name__ == "__main__":
    unittest.main()
