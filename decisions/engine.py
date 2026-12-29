"""Stateless interface. Rebuild every revision before returning any worksheet."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import sys

if __package__:
    from .checks import MAX_BYTES, MAX_VERSIONS, check, fields
    from . import process, worksheets
else:
    from checks import MAX_BYTES, MAX_VERSIONS, check, fields
    import process
    import worksheets

SCHEMA = "decision-cases/1"
READERS = {"B": worksheets.buying, "C": worksheets.credit, "D": worksheets.cash, "E": process.entry}


def distinct(pairs):
    out = {}
    for name, value in pairs:
        check(name not in out, "Duplicate JSON field.")
        out[name] = value
    return out


def decimal(raw):
    d = Decimal(raw)
    check(d.is_finite() and abs(d) <= 999999999 and d.as_tuple().exponent >= -8,
          "Use finite, ordinary decimal inputs.")
    value = float(d)
    check(Decimal(str(value)) == d, "The decimal would lose precision.")
    return int(value) if value.is_integer() else value


def unpack(raw):
    check(len(raw) <= MAX_BYTES, "File exceeds 512 KiB.")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=distinct,
                      parse_float=decimal, parse_constant=decimal)


def packed(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(packed(obj)).hexdigest()


def edit(facts, changes):
    check(type(changes) is list and 1 <= len(changes) <= 120, "Change one or more fields (up to 120).")
    revised = deepcopy(facts)
    seen = set()
    for change in changes:
        fields(change, "path value", "Edit")
        path, value = change["path"], change["value"]
        check(type(path) is str and path.startswith("/") and path not in seen, "Use one edit per path.")
        seen.add(path)
        parts = path[1:].split("/")
        row, key = revised, parts[-1]
        if len(parts) == 3 and parts[0] in ("offers", "quotes", "events"):
            rows = revised.get(parts[0], [])
            row = next((r for r in rows if r["id"] == parts[1]), {})
        else:
            check(len(parts) == 1, "Select a field by its exact row ID.")
        check(key not in ("currency", "id") and key in row and type(row[key]) not in (dict, list)
              and type(value) not in (dict, list), "Unknown or locked field. Use a new file for a new identity.")
        check(packed(row[key]) != packed(value), "Remove unchanged edits.")
        row[key] = value
    return revised


def build(lane, actions):
    check(type(lane) is str and lane in READERS, "Choose lane B, C, D or E.")
    check(1 <= len(actions) <= MAX_VERSIONS, "Use up to 32 versions per book.")
    versions = []
    previous = None
    hypothetical = False
    closing = None
    for index, action in enumerate(actions):
        check(type(action) is dict, "Invalid revision.")
        op = action.get("op")
        if not index:
            fields(action, "op facts")
            check(op == "start", "Start a new worksheet first.")
            facts = action["facts"]
        elif lane == "E":
            check(op in ("probe", "close"), "A frozen entry cannot be edited. Start a separate review.")
            fields(action, "op facts")
            if op == "probe":
                process.probe(facts, action["facts"])
            check(closing is None or result["payoff"]["state"] != "CLOSED",
                  "Closing execution already recorded.")
            check(type(action["facts"]) is dict, "Provide closing evidence.")
            if closing is not None:
                check(packed(closing) != packed(action["facts"]), "No new closing evidence.")
                check(all(closing[k] is None or packed(closing[k]) == packed(action["facts"].get(k))
                          for k in closing), "Only fill missing closing evidence.")
            closing = action["facts"]
        else:
            check(op in ("correct", "scenario"), "Choose correction or scenario.")
            fields(action, "op changes")
            facts = edit(facts, action["changes"])
            hypothetical = hypothetical or op == "scenario"
        result = READERS[lane](facts)
        if lane == "E":
            seal = digest(dict(facts=facts, assessment=result))
            result["entry_digest"] = seal
            result["payoff"] = process.payoff(facts, closing)
        result["scenario"] = hypothetical
        record = dict(action=action, previous=previous, decision=result["decision"],
                      assessment=digest(result))
        previous = digest(dict(schema=SCHEMA, lane=lane, **record))
        versions.append(dict(record, digest=previous))
    book = dict(schema=SCHEMA, lane=lane, versions=versions, facts=facts, result=result)
    check(len(packed(book)) <= MAX_BYTES - 16384, "Book full. Download the current version first.")
    return book


def replay(book):
    fields(book, "schema lane versions facts result", "Book")
    check(book["schema"] == SCHEMA and type(book["versions"]) is list
          and all(type(v) is dict for v in book["versions"]), "Unsupported or damaged book.")
    actions = [v.get("action") for v in book["versions"]]
    fresh = build(book["lane"], actions)
    check(packed(fresh) == packed(book), "Saved history or result differs from replay. Use the original file.")
    return actions


def run(request):
    request = unpack(packed(request))
    check(type(request) is dict, "Expected a JSON object.")
    op = request.get("op")
    if op == "start":
        fields(request, "op lane facts")
        lane = request.pop("lane")
        actions = [request]
    else:
        book = request.pop("book", None)
        actions = replay(book)
        lane = book["lane"]
        if op == "reopen":
            fields(request, "op")
        elif op == "version":
            fields(request, "op version")
            index = request["version"]
            check(type(index) is int and 1 <= index <= len(actions), "Select an existing version.")
            actions = actions[:index]
        else:
            actions.append(request)
    book = build(lane, actions)
    return dict(book=book, result=deepcopy(book["result"]))


def execute(raw):
    try:
        return 200, packed(run(unpack(raw)))
    except (ValueError, RecursionError, OverflowError, ArithmeticError) as error:
        return 400, packed({"error": str(error)[:350] or "Invalid numeric input."})


if __name__ == "__main__":
    status, body = execute(sys.stdin.buffer.read(MAX_BYTES + 1))
    sys.stdout.buffer.write(body + b"\n")
    sys.exit(0 if status == 200 else 2)
