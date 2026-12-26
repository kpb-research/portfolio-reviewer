"""Independent controls on the public source paths not exposed as form fields."""
import json
from pathlib import Path
import subprocess
import sys

source = Path(sys.argv[1])
sys.path.insert(0, str(source))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def financed():
    from smecash.order import compute
    plan = dict(units="17", revenue="15870", stock="11760", extras="0", partner="19000",
                spend="2031-04-12", terms="upfront", cash="4690", net="0", advance="0",
                order_proof="basis", cash_proof="basis", open="2031-04", loan="11760",
                draw="2031-04-09", rate="0", tenor="2", fee="340", use="order", condition="plain")
    answers = []
    for paid in ("2031-04-29", "2031-05-01"):
        result = compute(dict(plan, paid=paid))
        ledger = result["paths"]["make"]["finance"]
        check(result["credit_approval_issued"] is False, "Unexpected approval")
        check(ledger["end"] == "8460.00" and ledger["events"][0]["reserved"] == "11760.00",
              "Wrong closing cash or reserved principal")
        answers.append([result["decision"], ledger["gap"], ledger["end"]])
    check(answers == [["PLAN", "0.00", "8460.00"], ["DEFER", "1530.00", "8460.00"]],
          f"Financed timing mismatch: {answers}")
    return {"early": answers[0], "late": answers[1]}


def packaged():
    from desk import Desk, packed

    def cli(op, data, ok=True):
        Path("request.json").write_bytes(data)
        result = subprocess.run([sys.executable, "-I", "-B", source / "review.py", op, "request.json"],
                                capture_output=True, timeout=6)
        check(result.returncode == (0 if ok else 1), f"Trading CLI {op} failed")
        if not ok:
            check(not result.stdout and result.stderr.startswith(b"Refused."), "Unexpected refusal")
        return result.stdout

    answers = {}
    for case in ("Rill", "Cinder"):
        obj = Desk().template(case)
        obj.update(terms=dict(units=3, cap=2, risk=31, fee=32),
                   intent=dict(reading="insufficient", action="wait", confidence="low",
                               reason="Await a timed context vote for Juniper.", basis=["C2"]),
                   decision=dict(reading="candidate", action="act", confidence="medium",
                                 reason="Check exposure against the declared cap.", basis=["C3"],
                                 risk_call="over"))
        raw = cli("run", packed(obj))
        check(raw == cli("replay", raw), "Canonical trading replay differed")
        report = json.loads(raw)
        check(report["pre"]["entry"] == report["final"]["entry"], "Payoff changed entry")
        result = report["final"]["result"]
        answers[case] = [result["state"], result["net"]]
        check(report["pre"]["entry"]["excess"] == 63, "Incorrect exposure excess")
        report["final"]["result"]["net"] = 1
        cli("replay", packed(report), False)
        cli("run", packed(dict(obj, source="0" * 64)), False)
    check(answers == {"Rill": ["SIMULATED", 0], "Cinder": ["UNKNOWN", None]},
          "Flat and unknown outcomes collapsed")
    return answers


def linked_fee():
    from examples.reviewer import correct_fee, review
    from p2slice.wire import digest
    record = json.load(sys.stdin)
    prior = digest(record)
    new = correct_fee(record, 340, prior)
    check(digest(record) == prior and new["prior_digest"] == prior
          and new["revision"] == record["revision"] + 1, "Fee revision identity changed")
    try:
        correct_fee(new, 90, prior)
    except ValueError as error:
        check(str(error) == "STALE_REVIEWER_REVISION", "Wrong stale-revision rejection")
    else:
        raise ValueError("Stale prior revision accepted")
    values = review(new)
    check(values["arithmetic"]["monthly_cash_after_stated_costs_idr"] == 2390
          and values["arithmetic"]["cash_gap_after_upfront_fees_idr"] == 60,
          "Fee correction changed an independent fact")
    return dict(status=values["status"], revision=values["revision"], prior=prior, digest=digest(new))


print(json.dumps({"sme": financed, "trading": packaged, "applicant": linked_fee}[sys.argv[2]]()))
