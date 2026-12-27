"""Local adapters. Each run uses one verified tree and one empty working directory."""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def buying(x):
    from examples.buying import model, snapshots
    case = model.template()
    case["buyer"].update(mode="Quant", goal="Least spend", minimum_ram_gb=16, budget=x["budget"])
    case["offers"]["B"]["inspection"]["ram_gb"] = 32
    a = case["offers"]["A"]
    a["listing"]["price"] = x["price"]
    a["delivery"].update(item=x["price"], shipping=x["shipping"], tax=0,
                         fees=x["fees"], total=x["total"])
    a["inspection"].update(ram_gb=16, repair=x["repair"])
    case["ram_edit"] = dict(offer=x["offer"], target=x["target"], text=x["words"],
                            quote=x["quote"], value=x["amount"], predicate="gte")
    store = snapshots.Store()
    doc = store.review(case)
    receipt = snapshots.encode(doc)
    restored = snapshots.Store().open_receipt(receipt)
    require(snapshots.encode(restored) == receipt, "Buyer receipt did not reopen.")
    Path("case.json").write_bytes(snapshots.editable(doc["payload"]["case"]))
    Path("receipt.json").write_bytes(receipt)
    return dict(revision=doc["revision"], **doc["payload"]["result"])


def funding(x):
    from preparation import fields, sheet
    draft = fields.blank()
    day = "2032-06-18"
    draft["plan"].update(as_of=day, goal="loan", use="single", bank="A", channel="branch",
                         when=day, choice="clarify")
    draft["filing"]["stage"] = "no"
    draft["budget"].update(costs=x["costs"], cash=x["cash"], on=day if x["cash"] is not None else None)
    for key, value, source in (("income", x["income"], "pay_record"),
                               ("obligations", x["olddebt"], "bills")):
        if value is not None:
            draft[key].update(observed=value, source=source, on=day)
    evidence = x["evidence"]
    draft["quote"].update(bank="B" if evidence == "mismatch" else "A", on="2032-06-01",
                         until="2032-06-17" if evidence == "expired" else "2032-06-30",
                         basis="estimate" if evidence == "estimate" else "document",
                         need=x["need"], principal=x["principal"], fees=x["oldfee"],
                         mode=x["mode"], payment=x["payment"], months=8)
    original = sheet.prepare(draft)
    edits = {"quote.fees": x["fee"], "obligations.observed": x["debt"],
             "obligations.source": "bills" if x["debt"] is not None else None,
             "obligations.on": day if x["debt"] is not None else None}
    updated = sheet.correct(original, original["versions"][-1]["digest"], edits)
    data = sheet.encode(updated)
    require(sheet.encode(sheet.reopen(sheet.read_json(data))) == data, "Sheet did not reopen.")
    Path("sheet.json").write_bytes(data)
    return dict(original=original["result"]["cash"], result=updated["result"],
                changes=updated["changes"], versions=len(updated["versions"]),
                revision=updated["versions"][-1]["digest"])


def choice(x):
    ids = [key.strip() for key in x["basis"].split(",")]
    return dict(reading=x["reading"], action=x["action"], confidence=x["confidence"],
                reason=x["reason"], basis=ids)


def timeline(lane, x):
    from desk import decision, packed, TERMS
    from timeline import Timeline, OPENING
    from p5lab.matching import Fault
    engine = Timeline(Path.cwd())
    stages = ("timeline", "context", "entry", "reveal")
    chain = json.loads(x.pop("trail", "[]"))
    require(len(chain) == stages.index(lane), "Wrong timeline stage.")
    steps = [row["input"] for row in chain] + [x]
    output = {}

    def write(name, value):
        data = packed(value)
        Path(name).write_bytes(data)
        output[name] = sha256(data).hexdigest()
        return data

    def boundary(i):
        tag = sha256(canonical(output).encode()).hexdigest()
        if i < len(chain):
            require(tag == chain[i]["seal"], "Earlier evidence changed. Reopen the preceding saved run.")
        else:
            chain.append(dict(input=steps[i], seal=tag))
        return tag

    op = steps[0]
    plan = dict(schema="synthetic/1", label=op["label"], revision=1,
                terms={k: op[k] for k in TERMS}, rows=[[k,t,t,op[k.lower()]] for k,t in OPENING])
    write("plan.json", plan)
    intent = engine.draft("request")
    intent["intent"] = choice(op)
    view = engine.plan(intent["plan"])
    # Validate intent now, with no context file in the directory. The exact same
    # source operation must be reproduced when the next piece of evidence arrives.
    first = decision(view, intent["intent"], op["units"], 1, intent["plan"]["source"])
    write("intent.json", intent)
    tag = boundary(0)
    observed = view["observations"]
    next_step = "context"
    pre = final = None
    if len(steps) >= 2:
        context = engine.draft("context")
        point = steps[1]["c3"]
        if point is not None:
            context["c3"] = ["C3", 11, 12, point]
        write("context.json", context)
        form = engine.advance(intent)
        require(form["pending"]["initial"]["first"] == first, "Intent changed.")
        observed = form["pending"]["view"]["observations"]
        engine.replay(write("decision.json", form))
        tag = boundary(1)
        next_step = "entry"
    if len(steps) >= 3:
        form["decision"] = dict(choice(steps[2]), risk_call=steps[2]["call"])
        locked = engine.advance(form)
        engine.replay(write("entry.json", locked))
        pre = locked["pre"]
        tag = boundary(2)
        next_step = "reveal"
    if len(steps) == 4:
        close = engine.draft("close")
        close["marks"] = [[f"M{t}", t, t, x[f"m{t}"]] for t in range(13, 17)]
        if x["late"] is not None:
            require(steps[1]["c3"] is None, "C3 was already known at t12.")
            close["late"] = ["C3", 11, 13, x["late"]]
        if x["fill"] is not None:
            require(steps[2]["action"] == "act", "A fill requires an Act decision.")
            close["receipt"] = ["FILL", 16, 16, x["fill"]]
        write("close.json", close)
        review = engine.advance(locked)
        engine.replay(write("review.json", review))
        final = review["final"]
        require(final["entry"] == pre["entry"], "Entry changed on reveal.")
        tag = boundary(3)
        next_step = None
    return dict(stage=lane, revision=tag, label=op["label"], intent=op["action"], plan=view["plan"],
                observations=observed, entry=pre["entry"] if pre else None,
                entrySeal=pre["seal"] if pre else None,
                outcome=(final or pre)["result"] if pre else None,
                next=next_step, continuation=canonical(chain) if next_step else None)


if __name__ == "__main__":
    lane = sys.argv[2]
    inputs = json.load(sys.stdin)
    try:
        if lane == "buying":
            result = buying(inputs)
        elif lane == "funding":
            result = funding(inputs)
        else:
            from p5lab.matching import Fault
            try:
                result = timeline(lane, inputs)
            except Fault as exc:
                sys.exit("Timeline refused the stage. Check cited IDs, terms and order. " + str(exc)[:120])
        print(canonical(result))
    except ValueError as error:
        sys.exit(str(error)[:240])
