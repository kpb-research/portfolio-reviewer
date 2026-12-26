"""The form schema is also the CLI input contract. Business rules stay upstream."""
from datetime import date
import re

from .core import require


def number(label, value, unit="", low=0, high=999_999_999, optional=False):
    return dict(label=label, type="number", value=value, min=low, max=high,
                unit=unit, optional=optional)


def choice(label, value, **options):
    return dict(label=label, type="select", value=value, options=options)


def text(label, value, length=120, minimum=1):
    return dict(label=label, type="text", value=value, max=length, min=minimum)


def day(label, value):
    return dict(label=label, type="date", value=value, min="2031-04-01", max="2031-04-30")


def dollars(label, value):
    return dict(label=label, type="money", value=value, unit="USD", max=8)


def cash(label, value, *, debit=False, optional=False):
    return dict(label=label, type="usd", value=value, unit="USD", debit=debit,
                optional=optional, max=12 if debit else 11)


LANES = {
    "outcome": {
        "title": "Outcome OS A", "short": "Capacity handoff", "kind": "Flagship",
        "repo": "outcome-os-a-reviewer", "manifest": "SOURCES.json",
        "entry": "kernel.js", "command": "node replay.cjs",
        "original": "Open print studio",
        "question": "Does the old approval still work?",
        "intro": "Correct one job, keep the other counts intact and inspect the first editable Word handoff after restart.",
        "hint": "With the starting values, 21 fits exactly. Leave Juniper blank to test missing evidence. Sable’s 11 delivered latches are excluded.",
        "action": "Run correction",
        "source": "The published kernel handles the list, assignment, revision, approval and Word export. The harness scripts both local roles, then runs replay.cjs --resume in another Node process.",
        "limit": "Download permission covers a single revision. No real access control, scheduling, sending or human sign-off. Saved permissions expire after one day.",
        "fields": {
            "limit": number("Capacity", 60, "latches", 1),
            "other": number("Juniper · unchanged", 39, "latches", optional=True),
            "initial": number("Cobalt · original", 17, "latches"),
            "corrected": number("Cobalt · corrected", 23, "latches"),
            "note": text("Owner instruction", "Keep calibration log CB-29 with Noor", 200),
        },
    },
    "ledger": {
        "title": "Reconciliation", "short": "Trading & cash", "kind": "USD ledger",
        "repo": "ledger-reconciliation-reviewer", "manifest": "SOURCE_MANIFEST.json",
        "entry": "ledger.py", "command": "python3 -ISB reviewer.py serve",
        "original": "Open ledger editor",
        "question": "Why did cash fall after a gain?",
        "intro": "Classify one observed debit, then narrow the trade window. Track what happens to cash and full-period profit separately.",
        "action": "Reconcile & inspect",
        "hint": "Use two decimal places. Blank opening means unknown. Blank W1 means no posting was observed. Only complete coverage can establish zero external cash.",
        "source": "The public ledger computes matched trades and cash in cents. Its package writer and fresh verifier check five packets for a balanced withdrawal. The harness selects all trades or F1 independently of cash coverage.",
        "limit": "Fictional USD, three sequential long trades, no fees, one optional debit. Only a complete, balanced withdrawal can generate a new receipt. No broker, native host, performance or authenticity claim.",
        "fields": {
            "opening": cash("Opening cash", "9327.00", optional=True),
            "closing": cash("Observed close", "9033.00"),
            "posting": cash("W1 · debit", "-777.00", debit=True, optional=True),
            "coverage": choice("Cash evidence", "complete", complete="Complete", partial="Partial"),
            "scope": choice("Trade window", "full", full="All trades · T0–T8", first="F1 only · T0–T2"),
            "f1Units": number("F1 units", 35, "", 1, 10000),
            "f1Entry": cash("F1 entry", "45.00"), "f1Exit": cash("F1 exit", "57.00"),
            "f2Units": number("F2 units", 17, "", 1, 10000),
            "f2Entry": cash("F2 entry", "36.00"), "f2Exit": cash("F2 exit", "31.00"),
            "f3Units": number("F3 units", 37, "", 1, 10000),
            "f3Entry": cash("F3 entry", "18.00"), "f3Exit": cash("F3 exit", "22.00"),
        },
    },
    "buyer": {
        "title": "Buying decisions", "short": "Buyer constraints", "kind": "PoC-1",
        "repo": "buyer-constraints-reviewer", "manifest": "EVIDENCE_BOUNDARIES.md",
        "entry": "examples/reviewer_exercise.py", "command": "python3 -B -m examples.reviewer_exercise --serve",
        "original": "Open buyer exercise",
        "question": "Which offer did the buyer change?",
        "intro": "Test the words behind a proposed RAM minimum. Inspect an independent one-item quote for missing charges.",
        "hint": "Append “. Cancel that request.” to the statement, keeping the quote unchanged. Check both offers. The price check is separate.",
        "action": "Check proposal",
        "source": "The public exercise checks one complete instruction and its exact RAM limit, then uses rd1 quantity, utterance, comparator and scope guards. A separate order_cost.parse call checks a fictional one-unit IDR quote with zero additional tax.",
        "limit": "The two checks are independent. A parsed price is not an admitted cost. The full assess dependency is absent. No revision store or purchase decision.",
        "fields": {
            "offer": choice("Selected offer", "B", A="A · 12 GB", B="B · 24 GB"),
            "target": choice("Proposed target", "B", A="Offer A", B="Offer B"),
            "words": text("Buyer statement", "I require RAM at least 27 GB"),
            "quote": text("Exact words to verify", "RAM at least 27 GB"),
            "amount": number("Proposed minimum", 27, "GB", 1, 999),
            "price": number("Item price", 7030, "IDR", 1),
            "shipping": number("Shipping", 90, "IDR"),
            "other": number("Other required charge", None, "IDR", optional=True),
            "printed": number("Printed total", 7120, "IDR", 1),
        },
    },
    "applicant": {
        "title": "Applicant cash", "short": "Household residual", "kind": "PoC-2",
        "repo": "applicant-cash-reviewer", "manifest": "SOURCES.json",
        "entry": "examples/reviewer.py", "command": "python3 -B -m examples.reviewer --serve",
        "original": "Open correction comparison",
        "question": "Is there enough cash at payout and each month?",
        "intro": "Separate the cash received upfront from what remains after recurring household costs.",
        "hint": "A blank obligation here withholds evidence. Zero means no debt. The original correction comparison requires both amounts.",
        "action": "Calculate cash",
        "source": "The public reviewer calls current_scope.contradictions and the extracted loan_math functions. The harness builds a new synthetic record with an eight-month term, deducted fee and zero irregular reserve.",
        "limit": "A positive funding gap means money is missing. Arithmetic can be withheld. No lender decision, scoring or durable applicant store.",
        "fields": {
            "income": number("Monthly income", 8370, "IDR", 1),
            "living": number("Household costs", 3140, "IDR"),
            "debt": number("Existing obligations", 1260, "IDR", optional=True),
            "payment": number("Proposed payment", 1580, "IDR", 1),
            "principal": number("Principal", 7310, "IDR", 1),
            "fee": number("Upfront fee", 90, "IDR"),
            "need": number("Cash needed", 7030, "IDR", 1),
            "evidence": choice("Quote evidence", "current", current="Current", expired="Expired",
                               mismatch="Wrong issuer", unsupported="Unsupported"),
        },
    },
    "sme": {
        "title": "SME cash timing", "short": "Dated cash ledger", "kind": "PoC-3",
        "repo": "sme-cash-timing-reviewer", "manifest": "SOURCES.json",
        "entry": "smecash/order.py", "command": "python3 -B -m examples.reviewer --serve",
        "original": "Open financing exercise",
        "question": "Can the business pay on time?",
        "intro": "Move a customer advance across the cost date. Compare spendable cash at payment with closing cash.",
        "hint": "Try April 16 for the advance. The order settles April 30. If dates coincide, the source counts the advance before the cost.",
        "action": "Build ledger",
        "source": "smecash.order.compute processes a new one-unit, self-funded order. The entire price is an advance. The partner quote is 800 IDR above production cost. There is no loan or other cash flow in this case.",
        "limit": "Reported balance, rights and timing are distinct. Same-day clearance is an assumption. No bank, lender, collateral or funding verification.",
        "fields": {
            "cash": number("Opening balance", 4690, "IDR"),
            "rights": choice("Right to spend", "basis", basis="Full balance", blocked="Unverified",
                             limited="Zero limit"),
            "receipt": number("Customer advance", 3270, "IDR", optional=True),
            "advance": day("Advance clears", "2031-04-09"),
            "cost": number("Production cost", 5880, "IDR", 1),
            "due": day("Cost is due", "2031-04-12"),
        },
    },
    "trading": {
        "title": "Trading process", "short": "Entry and outcome", "kind": "PoC-5",
        "repo": "trading-process-reviewer", "manifest": "SOURCE.md",
        "entry": "desk.py", "command": "python3 -I -B review.py serve",
        "original": "Open staged exercise",
        "question": "Did the payoff change the entry?",
        "intro": "Replay a synthetic process check. Inspect the locked t12 entry separately from the later simulated fill.",
        "hint": "Entry is 7,310. With the initial fee, a fill of 7,313 is flat. Leave the fill blank to withhold closing evidence.",
        "action": "Simulate review",
        "source": "The published Desk runs on new harness-authored SYN-KST731 stage files. The synthetic intent waits at t11. The t12 reading is candidate with a within-cap judgment. The original exercise uses its own three episodes.",
        "limit": "The scripted scenario is not blind. Its replay requires this harness and custom stages. Only the original exercise uses the packaged CLI replay. No trades, real money, forecasts or claimed skill.",
        "fields": {
            "units": number("Proposed size", 1, "units", 1, 12),
            "cap": number("Size limit", 5, "units", 1, 12),
            "risk": number("Risk per unit", 31, "¢", 1, 7309),
            "fee": number("Fee per unit", 3, "¢", 0, 9999),
            "fill": number("Closing fill", 7726, "¢", 1, 999999, True),
            "action": choice("Simulated choice", "act", act="Act", abstain="Abstain", **{"pass": "Pass"}),
            "reason": text("Fictional t12 reason", "Record the observation before the amber bell.", 180, 8),
        },
    },
    "studio": {
        "title": "Decision Studio", "short": "Cost of review", "kind": "Supporting sample",
        "repo": "decision-studio-reviewer", "manifest": "SOURCE.md",
        "entry": "model.mjs", "command": "python3 -m http.server 8768 --bind 127.0.0.1",
        "original": "Open Decision Studio",
        "question": "When does the extra check pay?",
        "intro": "Compare a draft with checked work. Save a real Studio snapshot and its matching printable report.",
        "hint": "With the starting values, 1 minute of Checked review ties and 17 shifts the lead. The comparison JSON reopens in Studio.",
        "action": "Compare paths",
        "source": "The public model, snapshot and report modules calculate, reopen and render the comparison. The harness uses a reproducible scenario ID. Each run branches from the published baseline.",
        "limit": "An earlier public sample only. Usability is an assumption. A revision checksum establishes consistency, not authorship or measured AI performance.",
        "fields": {
            "value": dollars("Value if usable", "73.10"),
            "rate": dollars("Time per hour", "12.00"),
            "draftFee": dollars("Draft fee", "64.70"),
            "checkedFee": dollars("Checked fee", "70.30"),
            "draftReview": number("Draft review", 29, "min", 0, 1440),
            "checkedReview": number("Checked review", 0, "min", 0, 1440),
            "draftChance": number("Draft usable", 100, "%", 0, 100),
            "checkedChance": number("Checked usable", 100, "%", 0, 100),
            "draftDelivery": dollars("Draft delivery cost", "31.40"),
            "checkedDelivery": dollars("Checked delivery cost", "39.10"),
        },
    },
    "receipt": {
        "title": "Continuation receipt", "short": "Guarded handoff", "kind": "Supporting sample",
        "repo": "continuation-receipt-reviewer", "manifest": "SOURCE.md",
        "entry": "continuation/update.py", "command": "python3 -ISB continuation/update.py outcome-a",
        "original": "Open Field Lab",
        "question": "Can the next reviewer resume?",
        "intro": "Propose a single update to a fictional lane. Inspect the actual command output and an identical retry.",
        "hint": "The builder receipt is K731-a. Try a different predecessor or change the tree to see the proposal refused.",
        "action": "Run validator",
        "source": "The public update.py CLI reads a synthetic index and a proposed receipt. The harness checks the unrelated lane and runs a second process to retry a valid proposal. Field Lab is a separate static exhibit.",
        "limit": "Object IDs are fictional. The CLI checks syntax and selected relationships only. No dispatch, verified actor, evidence retrieval or persistent state change.",
        "fields": {
            "expected": text("Expected predecessor", "K731-a", 60),
            "receipt": text("New receipt ID", "K731-b", 60),
            "next": text("Next action", "Verify tray M-67 against note-fern-903", 180),
            "tree": choice("Review candidate", "same", same="Same tree", changed="Changed tree"),
            "locator": choice("Evidence reference", "valid", valid="Valid format", bad="Invalid"),
        },
    },
}


def defaults(lane):
    return {k: v["value"] for k, v in LANES[lane]["fields"].items()}


def validate(lane, data):
    require(type(lane) is str and lane in LANES, "Unknown public exercise.")
    fields = LANES[lane]["fields"]
    require(type(data) is dict and set(data) == set(fields), "Fields must match the selected exercise.")
    for key, field in fields.items():
        value = data[key]
        if value is None and field.get("optional"):
            continue
        message = f"Check {field['label']}."
        if field["type"] == "number":
            require(type(value) is int and field["min"] <= value <= field["max"], message)
            continue
        require(type(value) is str, message)
        if field["type"] == "select":
            require(value in field["options"], message)
        elif field["type"] == "text":
            require(value.isprintable() and value == value.strip()
                    and field["min"] <= len(value) <= field["max"], message)
        elif field["type"] == "usd":
            sign = "-" if field["debit"] else ""
            require(re.fullmatch(sign + r"(0|[1-9][0-9]{0,7})\.[0-9]{2}", value)
                    and value != "-0.00", message + " Use two decimals and a negative W1.")
        elif field["type"] == "money":
            require(re.fullmatch(r"(0|[1-9][0-9]{0,4})(\.[0-9]{1,2})?", value), message)
        elif field["type"] == "date":
            require(field["min"] <= value <= field["max"]
                    and date.fromisoformat(value).isoformat() == value, message)
    if lane == "outcome":
        require(data["initial"] != data["corrected"], "Use a different corrected count.")
    if lane == "applicant":
        require(data["fee"] <= data["principal"], "The fee cannot exceed the principal.")
