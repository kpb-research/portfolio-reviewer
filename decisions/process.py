"""A typed entry record and a separate full-fill outcome for one fictional trade."""
if __package__:
    from .checks import check, fields, fmt, identifier, instant, integer, number, positive, records, result, text
else:
    from checks import check, fields, fmt, identifier, instant, integer, number, positive, records, result, text


def timing(item, trade, cutoff, *, bound_only=False):
    identifier(item["id"])
    check(item["trade"] == trade, "Evidence belongs to a different trade.")
    known = instant(item["known_at"])
    event = item["event_at"]
    if event is not None or not bound_only:
        check(instant(event) <= known, "The event occurs after its claimed knowledge time.")
    check(known <= cutoff, "Evidence known after the entry cutoff cannot justify entry.")


def entry(f):
    fields(f, "trade currency cutoff side minutes threshold risk_cap notional_cap units price stop "
              "multiplier prior_exposure filled close locate require_locate basis note")
    trade = f["trade"]
    identifier(trade)
    cutoff = instant(f["cutoff"])
    check(f["side"] in ("long", "short"), "Choose long or short.")
    check(type(f["filled"]) is bool and type(f["require_locate"]) is bool,
          "State whether the order filled and whether a locate is required.")
    text(f["note"], "the unverified journal note", optional=True)
    minutes = integer(f["minutes"], "bar interval", 1440)
    threshold = positive(f["threshold"], "threshold")
    units = integer(f["units"], "planned or filled units")
    price, stop = (positive(f[k], k) for k in ("price", "stop"))
    multiplier = positive(f["multiplier"], "cash per price point per unit")
    cap, limit = (number(f[k], k) for k in ("risk_cap", "notional_cap"))
    prior = number(f["prior_exposure"], "other gross exposure", optional=True)
    long = f["side"] == "long"
    check(stop < price if long else stop > price, "The stop is on the wrong side of the entry.")
    close, locate, claims = f["close"], f["locate"], f["basis"]
    evidence = {}
    close_ok = None
    if close is not None:
        fields(close, "id trade event_at known_at minutes price", "Last completed close")
        timing(close, trade, cutoff, bound_only=True)
        check(integer(close["minutes"], "close interval", 1440) == minutes,
              "Completed bar interval differs from the rule.")
        observed = positive(close["price"], "last completed close")
        close_ok = observed > threshold if long else observed < threshold
        evidence[close["id"]] = close["price"]
    if locate is not None:
        fields(locate, "id trade event_at known_at confirmed", "Locate")
        timing(locate, trade, cutoff)
        check(type(locate["confirmed"]) is bool, "Locate confirmation must be true or false.")
        check(locate["id"].casefold() not in {k.casefold() for k in evidence}, "Duplicate evidence ID.")
        evidence[locate["id"]] = locate["confirmed"]
    locate_ok = True if not f["require_locate"] else locate["confirmed"] if locate else None
    records(claims, "rationale claims", count=2, least=0)
    cited = set()
    for claim in claims:
        fields(claim, "id value", "Rationale claim")
        key = claim["id"]
        check(key in evidence, "Rationale cites an absent or out-of-scope observation.")
        value, source = claim["value"], evidence[key]
        if type(source) is bool:
            check(value is source, "Cited locate differs from its source.")
        else:
            check(positive(value, "cited close") == positive(source, "source close"),
                  "Cited close differs from its source.")
        cited.add(key)
    matched = close is not None and close["id"] in cited
    if f["require_locate"]:
        matched = matched and locate is not None and locate["id"] in cited
    signal = "FAIL" if False in (close_ok, locate_ok) else "UNKNOWN" if None in (close_ok, locate_ok) else "PASS"
    rationale = "SUPPORTED" if matched and signal == "PASS" else "UNSUPPORTED"
    per_unit = abs(price - stop) * multiplier
    unit_notional = price * multiplier
    risk = units * per_unit
    notional = units * unit_notional
    risk_units = cap // per_unit
    exposure_units = limit // unit_notional
    size_ok = risk <= cap and notional <= limit
    outcome = "FAIL" if signal == "FAIL" or not size_ok else "UNKNOWN" if signal != "PASS" else "PASS"
    reasons = []
    if close_ok is False:
        reasons.append("completed close did not cross the strict threshold")
    if close_ok is None:
        reasons.append("completed close missing")
    if locate_ok is not True:
        reasons.append("required locate missing or unconfirmed")
    if rationale != "SUPPORTED":
        reasons.append("reported rationale lacks the required supporting evidence")
    if risk > cap:
        reasons.append("stop risk above cap")
    if notional > limit:
        reasons.append("entry notional above cap")
    if prior is None:
        reasons.append("other gross exposure unknown")
    status = "NO_POSITION" if not f["filled"] else outcome
    why = "Entry checks met" if not reasons else ". ".join(s[:1].upper() + s[1:] for s in reasons)
    if not f["filled"]:
        why = "Unfilled order. Plan review only. " + why
    summary = dict(trade=trade, cutoff_utc=cutoff, side=f["side"], action="FILLED" if f["filled"] else "UNFILLED",
                   planned_rule=outcome, entry_rule=outcome if f["filled"] else "NOT_APPLICABLE",
                   signal=signal, rationale=rationale, size="PASS" if size_ok else "FAIL",
                   risk_to_stop=fmt(risk, 4), risk_cap=fmt(cap), risk_excess=fmt(max(0, risk-cap), 4),
                   entry_notional=fmt(notional, 4), notional_cap=fmt(limit),
                   notional_excess=fmt(max(0, notional-limit), 4), units=units, unit_risk=fmt(per_unit, 4),
                   maximum_by_risk=risk_units, maximum_by_notional=exposure_units,
                   maximum_by_both=min(risk_units, exposure_units), prior_exposure=fmt(prior),
                   actual_gross_exposure=fmt(prior + (notional if f["filled"] else 0), 4) if prior is not None else None,
                   observed_close=fmt(observed) if close else None, bar_minutes=minutes,
                   threshold=fmt(threshold), required_relation="above" if long else "below",
                   locate="NOT_REQUIRED" if not f["require_locate"] else "UNKNOWN" if not locate else
                   "CONFIRMED" if locate["confirmed"] else "DENIED",
                   basis=sorted(cited), unverified_note=f["note"])
    rows = []
    for kind, item in (("Completed close", close), ("Locate", locate)):
        if item:
            rows.append(dict(source=item["id"], trade=item["trade"], observation=kind,
                             value=evidence[item["id"]], event_at=item["event_at"],
                             known_by=item["known_at"], cited=item["id"] in cited))
    return result(f, status, why + ".", summary, rows,
                  "Entry uses the last reported completed bar, strict threshold and any required locate. "
                  "An absent bar timestamp means only the knowledge bound is supplied. Notes carry no evidentiary weight. "
                  "Stop risk excludes costs. Exposure uses absolute entry notional. Both caps are inclusive. "
                  "The entry decision and rationale are assessed separately. Unfilled size metrics describe the plan only. "
                  "Fictional full fills only. No estimate of trading edge.")


def payoff(f, fill):
    outcome = dict(state="UNKNOWN", gross=None, costs=None, net=None)
    if not f["filled"]:
        check(fill is None, "An unfilled order cannot be closed.")
        return dict(outcome, state="NO_POSITION", reason="No position was opened. Return is inapplicable.")
    if fill is None:
        return dict(outcome, reason="No closing execution yet. The entry remains frozen.")
    fields(fill, "trade event_at known_at units price entry_commission exit_commission other_costs cost_label",
           "Closing fill")
    check(fill["trade"] == f["trade"], "Closing execution belongs to a different trade.")
    check(f["cutoff"] < instant(fill["event_at"]) <= instant(fill["known_at"]),
          "Close after the entry cutoff, with knowledge at or after execution.")
    check(integer(fill["units"], "closing units") == f["units"], "Enter the exact full closing quantity.")
    text(fill["cost_label"], "other cost type", limit=60)
    price = positive(fill["price"], "closing price", optional=True)
    charges = {k: number(fill[k], k, optional=True)
               for k in ("entry_commission", "exit_commission", "other_costs")}
    outcome.update(exit_at=fill["event_at"], known_by=fill["known_at"], exit_price=fmt(price),
                   closed_units=fill["units"] if price is not None else None,
                   cost_label=fill["cost_label"], **{k: fmt(v) for k, v in charges.items()})
    if price is None:
        return dict(outcome, reason="Missing closing execution price. Neither gross nor net is established.")
    sign = 1 if f["side"] == "long" else -1
    gross = sign * (price - positive(f["price"], "entry")) * f["units"] * positive(f["multiplier"], "multiplier")
    outcome.update(gross=fmt(gross, 4))
    gaps = [k.replace("_", " ") for k, v in charges.items() if v is None]
    if gaps:
        return dict(outcome, reason="Confirm " + ", ".join(gaps) + " before reporting net.")
    costs = sum(charges.values())
    return dict(outcome, state="CLOSED", costs=fmt(costs), net=fmt(gross - costs, 4),
                reason="Directional price change × units × multiplier, less all disclosed costs.")


def probe(f, facts):
    fields(facts, "trade target event_at known_at value", "Proposed revision")
    identifier(facts["trade"])
    identifier(facts["target"])
    check(instant(facts["event_at"]) <= instant(facts["known_at"]), "Invalid knowledge chronology.")
    reasons = []
    if facts["trade"] != f["trade"] or facts["target"] != f["trade"]:
        reasons.append("wrong trade scope")
    if facts["known_at"] > f["cutoff"]:
        reasons.append("evidence unavailable at cutoff")
    reasons.append("frozen entry cannot be revised")
    raise ValueError("Rejected · " + ", ".join(reasons) + ".")
