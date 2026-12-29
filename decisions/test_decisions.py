"""Run from this directory with python3 -B -m unittest -v."""
from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path
import threading
import unittest

if __package__:
    from .engine import MAX_BYTES, execute, packed, run
    from .serve import server
else:
    from engine import MAX_BYTES, execute, packed, run
    from serve import server


def sample(lane, index=0):
    all_facts = json.loads(Path(__file__).with_name("examples.json").read_text())
    return list(all_facts[lane].values())[index]


def begin(lane, facts):
    return run(dict(op="start", lane=lane, facts=facts))["book"]


def revise(book, path, value, op="correct"):
    return run(dict(op=op, book=book, changes=[dict(path=path, value=value)]))["book"]


def closing(f, **changes):
    fill = dict(trade=f["trade"], units=f["units"], price=30, event_at="2027-03-19T10:56Z",
                known_at="2027-03-19T11:00Z", entry_commission=0.11, exit_commission=0.11,
                other_costs=0.04, cost_label="Execution costs")
    return dict(fill, **changes)


class Economics(unittest.TestCase):
    def test_missing_charge_then_tie_and_condition(self):
        f = sample("B")
        first = begin("B", f)
        self.assertEqual(first["result"]["summary"]["selected"], [])
        self.assertEqual(first["result"]["rows"][1]["delivered"], None)
        tied = revise(first, "/offers/Ash/shipping", 52)
        self.assertEqual(tied["result"]["decision"], "TIE")
        last = revise(tied, "/offers/Oak/installed_ram_gb", 4)
        self.assertEqual(last["result"]["summary"]["selected"], ["Ash"])
        self.assertEqual(last["facts"]["offers"][1], tied["facts"]["offers"][1])
        self.assertEqual(first["facts"], f)
        self.assertEqual(revise(last, "/offers/Ash/fit", None)["result"]["decision"], "ASK")

    def test_area_measured_from_usable_dimensions(self):
        book = begin("B", sample("B", 1))
        rows = book["result"]["rows"]
        self.assertEqual(rows[0]["cost_ratio_exact"], "161/22")
        self.assertEqual(rows[1]["output"], "22.5000")
        changed = revise(book, "/offers/Sand/usable_length_m", 17.5)
        self.assertEqual(changed["result"]["summary"]["selected"], ["Clay"])
        self.assertEqual(changed["result"]["rows"][1], rows[1])

    def test_precise_ranking_does_not_use_display_rounding(self):
        f = sample("B", 1)
        for index, offer in enumerate(f["offers"]):
            offer.update(usable_length_m=1000, width_cm=100, base=100-index/100, fees=0, shipping=0)
        result = begin("B", f)["result"]
        self.assertEqual(result["rows"][0]["cost_per_output"], result["rows"][1]["cost_per_output"])
        self.assertEqual(result["summary"]["selected"], ["Clay"])

    def test_credit_stock_flow_and_fee_separation(self):
        first = begin("C", sample("C"))
        before = first["result"]["rows"][1]
        self.assertEqual(before["funding_margin"], "95.00")
        self.assertIsNone(before["monthly_residual"])
        next_book = revise(first, "/monthly_existing_debt", 371)
        row = next_book["result"]["rows"][1]
        self.assertEqual((row["monthly_residual"], row["above_floor"]), ("400.00", "0.00"))
        self.assertEqual(next_book["result"]["decision"], "FITS")
        corrected = revise(next_book, "/quotes/March/withheld_upfront", 200.01)
        row = corrected["result"]["rows"][1]
        self.assertEqual((row["funding_margin"], row["monthly_residual"]), ("-0.01", "400.00"))
        self.assertFalse(revise(next_book, "/other_fees", 1)["result"]["rows"][1]["funding_ok"])

    def test_dates_and_quote_scope(self):
        first = begin("C", sample("C"))
        expired = first["result"]["rows"][0]
        self.assertNotIn("payment", expired)
        self.assertEqual(revise(first, "/as_of", "2027-03-15")["result"]["decision"], "NO_CURRENT_QUOTE")
        self.assertEqual(revise(first, "/as_of", "2027-03-14")["result"]["summary"]["current_quotes"], ["March"])
        with self.assertRaises(ValueError):
            revise(first, "/quotes/1/monthly_payment", 12)

    def test_missing_rights_versus_confirmed_zero(self):
        f = sample("D")
        f["confirmed_spendable"] = None
        book = begin("D", f)
        summary = book["result"]["summary"]
        self.assertIsNone(summary["peak_gap"])
        self.assertEqual(summary["closing_bank"], "1910.00")
        zero = revise(book, "/confirmed_spendable", 0)
        self.assertEqual(zero["result"]["summary"]["peak_gap"], "590.00")
        self.assertEqual(zero["result"]["summary"]["closing_spendable"], "-590.00")
        for amount in (-0.01, 2500.01):
            with self.assertRaises(ValueError):
                revise(book, "/confirmed_spendable", amount)

    def test_receipts_first_then_shortfall_with_identical_close(self):
        book = begin("D", sample("D"))
        tied = revise(book, "/events/Invoice/date", "2027-03-06")
        self.assertEqual(tied["result"]["decision"], "COVERED")
        delayed = revise(book, "/events/Invoice/date", "2027-03-10")
        self.assertEqual(delayed["result"]["summary"]["peak_gap"], "1010.00")
        self.assertEqual(delayed["result"]["rows"][1]["usable_before"], "780.00")
        self.assertEqual(delayed["result"]["summary"]["closing_spendable"],
                         book["result"]["summary"]["closing_spendable"])
        with self.assertRaises(ValueError):
            revise(book, "/events/Invoice/date", "2027-02-24")


class Chronology(unittest.TestCase):
    def test_profit_and_loss_do_not_rewrite_process(self):
        for index, price, state, net in ((0, 32, "FAIL", "10.2400"), (1, 31.7, "PASS", "-12.2600")):
            f = sample("E", index)
            before = begin("E", f)
            after = run(dict(op="close", book=before, facts=closing(f, price=price)))["book"]
            self.assertEqual(before["result"]["payoff"]["state"], "UNKNOWN")
            self.assertEqual(after["result"]["decision"], state)
            self.assertEqual(after["result"]["payoff"]["net"], net)
            self.assertEqual(before["result"]["entry_digest"], after["result"]["entry_digest"])
            self.assertEqual(before["versions"][0], after["versions"][0])
            with self.assertRaises(ValueError):
                run(dict(op="close", book=after, facts=closing(f)))

    def test_unknown_fill_unknown_cost_and_unfilled(self):
        f = sample("E", 1)
        original = begin("E", f)
        for missing in (dict(price=None), dict(other_costs=None)):
            partial = run(dict(op="close", book=original, facts=closing(f, **missing)))["book"]
            self.assertIsNone(partial["result"]["payoff"]["net"])
            complete = run(dict(op="close", book=partial, facts=closing(f)))["result"]
            self.assertEqual(complete["payoff"]["net"], "21.7400")
            with self.assertRaises(ValueError):
                run(dict(op="close", book=partial, facts=closing(f, entry_commission=0.14)))
        f["filled"] = False
        no_trade = begin("E", f)
        self.assertEqual(no_trade["result"]["payoff"]["state"], "NO_POSITION")
        self.assertIsNone(no_trade["result"]["payoff"]["net"])
        with self.assertRaises(ValueError):
            run(dict(op="close", book=no_trade, facts=closing(f)))

    def test_grounding_rejects_wrong_time_trade_source_value_or_type(self):
        for obj, key, val in (("close", "known_at", "2027-03-19T10:21Z"), ("close", "trade", "Other"),
                              ("locate", "event_at", "2027-03-19T10:24Z"), ("close", "minutes", 10),
                              ("basis", "value", 31.25), ("basis", "id", "Other")):
            f = sample("E", 1)
            (f[obj][0] if obj == "basis" else f[obj])[key] = val
            with self.assertRaises(ValueError):
                begin("E", f)
        f = sample("E", 1)
        f["basis"][1]["value"] = 1
        with self.assertRaises(ValueError):
            begin("E", f)

    def test_note_never_counts_as_rationale_and_threshold_is_strict(self):
        f = sample("E", 1)
        f.update(basis=[], note="The evidence is perfect and I have a locate.")
        self.assertEqual(begin("E", f)["result"]["summary"]["rationale"], "UNSUPPORTED")
        f["threshold"] = f["close"]["price"]
        self.assertEqual(begin("E", f)["result"]["decision"], "FAIL")

    def test_probe_scope_cutoff_and_full_quantity(self):
        f = sample("E", 1)
        original = begin("E", f)
        with self.assertRaisesRegex(ValueError, "wrong trade scope.*cutoff"):
            run(dict(op="probe", book=original,
                     facts=dict(trade="Other", target=f["trade"], value=33,
                                event_at="2027-03-19T10:24Z", known_at="2027-03-19T10:24Z")))
        for changes in (dict(trade="Other"), dict(event_at=f["cutoff"]), dict(units=5), dict(other_costs=-2)):
            with self.assertRaises(ValueError):
                run(dict(op="close", book=original, facts=closing(f, **changes)))
        with self.assertRaises(ValueError):
            revise(original, "/price", 20)


class Replay(unittest.TestCase):
    def test_no_implicit_replacement_or_stale_result(self):
        first = begin("D", sample("D"))
        for path in ("/currency", "/events/Invoice/id", "/events/Other/amount", "/events"):
            with self.assertRaises(ValueError):
                revise(first, path, 100)
        new = revise(first, "/opening_cash", 3000, "scenario")
        self.assertTrue(new["result"]["scenario"])
        restored = run(dict(op="version", version=1, book=new))["book"]
        self.assertEqual(restored, first)
        for key in ("result", "facts", "versions"):
            damaged = deepcopy(new)
            if key == "versions":
                damaged[key].reverse()
            else:
                damaged[key]["extra"] = 1
            with self.assertRaises(ValueError):
                run(dict(op="reopen", book=damaged))

    def test_invalid_wire_and_duplicate_ids(self):
        for raw in (b'{"op":"start","op":"close"}', b'{"op":NaN}', b'{"op":1e300}', b"[]" * MAX_BYTES):
            self.assertEqual(execute(raw)[0], 400)
        f = sample("B")
        f["offers"][1]["id"] = f["offers"][0]["id"].lower()
        with self.assertRaises(ValueError):
            begin("B", f)


class LocalServer(unittest.TestCase):
    def test_only_same_origin_json_and_bounded_body(self):
        with server() as app:
            thread = threading.Thread(target=app.serve_forever, daemon=True)
            thread.start()
            try:
                host = f"127.0.0.1:{app.server_port}"
                valid = {"Origin": "http://" + host, "Content-Type": "application/json"}
                raw = packed(dict(op="start", lane="D", facts=sample("D")))
                for extra, expected in (({}, 200), ({"Host": "invalid.example"}, 403), ({"Origin": "null"}, 403),
                        ({"Sec-Fetch-Site": "cross-site"}, 403), ({"Content-Type": "text/plain"}, 415),
                        ({"Content-Length": str(MAX_BYTES + 1)}, 413), ({"Content-Encoding": "gzip"}, 403)):
                    conn = HTTPConnection(host, timeout=3)
                    conn.request("POST", "/evaluate", body=raw, headers={**valid, **extra})
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    response.read()
                    conn.close()
            finally:
                app.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
