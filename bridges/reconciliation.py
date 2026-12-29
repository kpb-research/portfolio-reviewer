"""Adapt the public three-fill USD exercise. All arithmetic and package code is upstream."""
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, sys.argv[1])
import ledger
import package
import replay
import verify as v


def factor_display(totals):
    """Keep upstream exact values. Round nonnegative ratios once, half-up."""
    if not totals["count"]:
        return "Not available · no closed trades"
    gain, loss = totals["positive_cents"], totals["absolute_negative_cents"]
    if not loss:
        return "UNKNOWN · no closed loss"
    rounded = (200 * gain + loss) // (2 * loss)
    return f"{rounded // 100}.{rounded % 100:02d}×"


def reconcile(x):
    rows = [{"id": f"F{i}", **{k.lower(): x[f"f{i}{k}"] for k in ("Units", "Entry", "Exit")}}
            for i in range(1, 4)]
    data = dict(currency="USD", opening=x["opening"], closing=x["closing"],
                coverage=x["coverage"], fills=rows,
                flows=[] if x["posting"] is None else [{"id": "W1", "amount": x["posting"]}])
    result = ledger.compute(data)
    narrow = x["scope"] == "first"
    selection = ledger.totals([t["net_cents"] for t in result["trades"][:1 if narrow else 3]])
    output = dict(period=result, scope=x["scope"], selection=selection, receipt=None,
                  profit_factor_display=factor_display(selection))
    if result["build_limit"] is None:
        raw = package.build(data)
        pin = v.sha(raw)
        # Launches the unchanged verifier in a fresh process and requires a byte-exact rebuild.
        report = replay.verify_package(data, raw, pin)
        cases = report["cases"]
        ledger.require(len(report["packets"]) == 5 and
                       all(c["realized_cents"] == result["full"]["net_cents"] for c in cases.values())
                       and cases["withdrawal"]["revisions"][int(narrow)] == selection,
                       "Inconsistent scope or classification")
        packet = "withdrawal-R2" if narrow else "withdrawal-R1"
        record = report["packets"][packet]
        with ZipFile(BytesIO(raw)) as z:
            pdf = z.read("Cases/withdrawal.pdf")
            doc, rev = v.unpack(z.read(f"Evidence/{packet}.html"))
            ledger.require(rev == record["revision"] and v.sha(pdf) == record["input_sha256"]
                           and all(line.encode() in pdf for line in package.page_lines(data)),
                           "Receipt and input differ")
        output["receipt"] = dict(packet=packet, revision=rev, archive=pin,
                                 cases={k:c["ledger_status"] for k,c in cases.items()})
        Path("review.zip").write_bytes(raw)
        Path("withdrawal.pdf").write_bytes(pdf)
        Path("pin.txt").write_bytes((pin + "\n").encode())
        Path("replay.json").write_bytes(v.canonical(report) + b"\n")
    Path("inputs.json").write_bytes(v.canonical(x))
    Path("ledger.json").write_bytes(v.canonical(data))
    Path("calculation.json").write_bytes(v.canonical(output))
    return output


try:
    sys.stdout.buffer.write(v.canonical(reconcile(json.load(sys.stdin))))
except (ledger.Invalid, v.Refusal) as exc:
    sys.exit(str(exc))
