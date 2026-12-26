"""Each invocation gets one pinned source root and a disposable output directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

SOURCE = Path(sys.argv[1])
sys.path.insert(0, str(SOURCE))


def write(name, obj):
    data = (json.dumps(obj, sort_keys=True, ensure_ascii=False,
                       allow_nan=False, indent=2) + "\n").encode()
    Path(name).write_bytes(data)
    return data


def check(condition, message):
    if not condition:
        raise ValueError(message)


def buyer(x):
    from examples.reviewer_exercise import exercise
    from rd1.order_cost import parse
    proposal = exercise(offer=x["offer"], text=x["words"], quote=x["quote"],
                        value=x["amount"], predicate="gte", target=x["target"])
    rows = {"tujuan": "Juniper", "jumlah": "1", "harga barang": f"IDR {x['price']}",
            "ongkir": f"IDR {x['shipping']}", "pajak tambahan": "IDR 0",
            "total": f"IDR {x['printed']}"}
    if x["other"] is not None:
        rows["biaya wajib lain"] = f"IDR {x['other']}"
    try:
        quote = parse(rows, {"currency": "IDR", "price": x["price"]})
        error = None
    except ValueError as exc:
        # A cost parsing failure does not silently revoke a separate RAM proposal.
        quote, error = None, str(exc)
    result = dict(proposal=proposal, quote=quote, quoteError=error)
    write("buyer-check.json", dict(input=x, quoteRows=rows, **result))
    return result


def applicant(x):
    from examples.reviewer import correct_fee, known, review
    from p2slice.wire import digest
    target = dict(issuer="KESTREL", product="TERM_LOAN")
    terms = known(dict(principal=x["principal"], fees=x["fee"], monthly_payment=x["payment"],
                       tenor_months=8, fee_treatment="DEDUCTED"))
    scope = dict(target, as_of="2031-04-01", effective_from="2031-04-01", effective_to="2031-04-30")
    if x["evidence"] == "expired":
        scope["effective_to"] = "2031-04-08"
    if x["evidence"] == "mismatch":
        scope["issuer"] = "OTHER"
    if x["evidence"] == "unsupported":
        terms["source"] = "UNSUPPORTED"
    evidence = dict(monthly_income=known(x["income"]), household_monthly_costs=known(x["living"]),
                    irregular_monthly_reserve=known(0), cash_need=known(x["need"]), loan_terms=terms)
    if x["debt"] is not None:
        evidence["monthly_obligations"] = known(x["debt"])
    record = dict(decision_time="2031-04-09T12:00:00+07:00", scope=target,
                  assertion=dict(field="loan_terms", scope=scope), evidence=evidence,
                  revision=1, prior_digest=None)
    prior = digest(record)
    result = review(record)
    try:
        correct_fee(record, x["fee"], "0" * 64)
    except ValueError as exc:
        check(str(exc) == "STALE_REVIEWER_REVISION", "Unexpected fee guard")
        status = str(exc)
    else:
        raise ValueError("Stale fee correction accepted")
    check(digest(record) == prior == result["digest"], "Reviewer mutated its input")
    write("worksheet.json", {"record": record, "review": result})
    return {"review": result, "staleFee": status}


def sme(x):
    from smecash.order import compute
    data = dict(units="1", stock=str(x["cost"]), extras="0", partner=str(x["cost"] + 800),
                spend=x["due"], terms="upfront", cash=str(x["cash"]), net="0",
                paid="2031-04-30", order_proof="basis", cash_proof=x["rights"],
                open="2031-04", loan="0")
    if x["receipt"] is not None:
        data.update(advance=str(x["receipt"]), revenue=str(x["receipt"]))
        if x["receipt"]:
            data["advance_on"] = x["advance"]
    if x["rights"] == "limited":
        data["cash_limit"] = "0"
    before = data.copy()
    result = compute(data)
    check(data == before and result["credit_approval_issued"] is False, "Order scope drifted")
    write("order-ledger.json", {"order": before, "calculation": result})
    return {key: result[key] for key in ["decision", "selection", "issues", "missing", "liquidity",
                                          "credit_approval_issued"]} | {"make": result["paths"]["make"]}


def trading(x):
    from desk import Desk, packed
    from p5lab.matching import Fault
    # These are our own observations. Never modify or repin the packaged episodes.
    label = "SYN-KST731"
    common = dict(label=label, revision=1)
    plan = dict(common, p7=6991, p9=7030, p10=7180, p11=7310, c1=219, c2=221,
                **{k: x[k] for k in ("risk", "fee", "units", "cap")})
    context = dict(common, entry=7310, event=11, known=12, c3=229)
    marks = [[13, 13, 7271], [14, 14, 7344], [15, 15, 7392], [16, 16, 7526]]
    close = dict(common, entry=7310, marks=marks,
                 receipt=None if x["fill"] is None else [16, 16, x["fill"]])
    hashes = {}
    for stage, data in (("plan", plan), ("context", context), ("close", close)):
        hashes[stage] = hashlib.sha256(write(stage + ".json", {label: data})).hexdigest()
    desk = Desk(Path.cwd(), hashes)
    request = desk.template(label)
    request["intent"] = dict(reading="insufficient", action="wait", confidence="low",
                             reason="Wait for the last context observation.", basis=["S2"])
    request["decision"] = dict(reading="candidate", action=x["action"], confidence="medium",
                               reason=x["reason"], basis=["C3"], risk_call="within")
    try:
        desk.prepare(dict(request, intent=dict(request["intent"], basis=["C3"])))
    except Fault as error:
        check(error.code == "STALE", "Unexpected chronology refusal")
    else:
        raise ValueError("Future context was admitted at intent")
    locked = desk.prepare(request)
    check(locked["pre"]["result"]["net"] is None, "Premature net")
    result = desk.reveal(locked)
    record = packed(result)
    Path("synthetic-replay.json").write_bytes(record)
    check(packed(Desk(Path.cwd(), hashes).replay(record)) == record, "Desk replay mismatch")
    entry = locked["pre"]["entry"]
    check(entry == result["final"]["entry"], "Later evidence changed the entry")
    return dict(entry=entry, before=locked["pre"]["result"], outcome=result["final"]["result"],
                earlyCitation="STALE", stageHashes=hashes)


def receipt(x):
    def fictional(name):
        return hashlib.sha1(("fictional-" + name).encode()).hexdigest()

    def invoke(index, expected):
        return subprocess.run([sys.executable, "-ISB", str(SOURCE / "continuation/update.py"),
                               "--index", index, "juniper", "--expected", expected,
                               "--receipt", "proposal.json"], capture_output=True, timeout=5)

    row = dict(receipt="K731-a", head=fictional("a"), tree=fictional("tree"),
               evidence="https://github.com/example/note-fern-641", stage="BUILDER_CHECKED",
               next="Verify tray M-64 against note-fern-641")
    current = {"juniper": {"owner": "Noor", "done": "Counted 17 cobalt latches", "record": row},
               "calibration": {"owner": "Inez", "record": None}}
    proposal = dict(row, receipt=x["receipt"], next=x["next"], stage="KIMI_CHECKED",
                    tree=row["tree"] if x["tree"] == "same" else fictional("other"),
                    evidence="https://github.com/example/note-fern-903"
                    if x["locator"] == "valid" else "missing-urn-721")
    original = write("index.json", current)
    write("proposal.json", proposal)
    answer = invoke("index.json", x["expected"])
    check(Path("index.json").read_bytes() == original, "CLI wrote to its input")
    if answer.returncode:
        msg = answer.stderr.decode().strip()
        check(answer.returncode == 1 and not answer.stdout and msg.startswith("HOLD: "),
              "Unexpected continuation process failure")
        Path("refusal.txt").write_bytes(answer.stderr)
        return dict(status="HOLD", reason=msg, indexUnchanged=True)
    check(not answer.stderr, "Unexpected CLI diagnostic")
    after = json.loads(answer.stdout)
    check(after == dict(current, juniper=dict(current["juniper"], record=proposal)),
          "Proposed update changed unrelated work")
    Path("proposed-index.json").write_bytes(answer.stdout)
    replay = invoke("proposed-index.json", x["receipt"])
    check(replay.returncode == 0 and not replay.stdout and replay.stderr == b"NO_CHANGE\n",
          "Identical continuation replay did not hold")
    return dict(status="PROPOSED", replay="NO_CHANGE", indexUnchanged=True, lane=after["juniper"])


if __name__ == "__main__":
    run = {"buyer": buyer, "applicant": applicant, "sme": sme, "trading": trading, "receipt": receipt}
    output = run[sys.argv[2]](json.load(sys.stdin))
    sys.stdout.buffer.write(json.dumps(output, ensure_ascii=False, allow_nan=False).encode())
