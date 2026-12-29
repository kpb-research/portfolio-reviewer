"""Whole-offer comparison, applicant preparation and dated operating cash."""
if __package__:
    from .checks import check, day, fields, fmt, integer, number, positive, records, result, text
else:
    from checks import check, day, fields, fmt, integer, number, positive, records, result, text


def buying(f):
    fields(f, "currency budget basis minimum minimum_ram_gb other_costs comparison offers")
    check(f["basis"] in ("unit", "m2"), "Select unit or m2 for a matched comparison.")
    area = f["basis"] == "m2"
    text(f["comparison"], "the matched performance or grade")
    budget = number(f["budget"], "budget")
    minimum = positive(f["minimum"], "minimum usable output", places=4)
    ram = positive(f["minimum_ram_gb"], "minimum installed RAM", optional=True)
    other = number(f["other_costs"], "other costs", optional=True)
    records(f["offers"], "offers", least=2)
    rows, candidates, pending = [], [], []
    for offer in f["offers"]:
        fields(offer, "id model condition checks fit installed_ram_gb width_cm usable_length_m "
                      "base fees repair shipping", "Offer")
        name = offer["id"]
        text(offer["condition"], "condition")
        text(offer["model"], "model", optional=True)
        text(offer["checks"], "checks", optional=True)
        check(offer["fit"] in ("verified", "service_required", "failed", None),
              "Use verified, service_required, failed or unknown for fit.")
        width = positive(offer["width_cm"], "width in cm", optional=True, places=4)
        length = positive(offer["usable_length_m"], "usable length", optional=True, places=4)
        installed = positive(offer["installed_ram_gb"], "installed RAM", optional=True)
        output = (width * length / 100 if None not in (width, length) else None) if area else 1
        charges = {k: number(offer[k], k, optional=True) for k in ("base", "fees", "shipping", "repair")}
        charges["other_costs"] = other
        gaps = [k.replace("_", " ") for k, v in charges.items() if v is None]
        subtotal = sum(v for v in charges.values() if v is not None)
        delivered = None if gaps else subtotal
        score = delivered / output if output and delivered is not None else None
        fails = []
        if subtotal > budget:
            fails.append("over budget")
        if output is None:
            gaps.append("usable dimensions")
        elif output < minimum:
            fails.append("insufficient usable output")
        if ram is not None:
            if installed is None:
                gaps.append("installed RAM")
            elif installed < ram:
                fails.append("below installed RAM minimum")
        if offer["fit"] == "failed":
            fails.append("condition check failed")
        elif offer["fit"] is None or offer["checks"] is None:
            gaps.append("condition checks")
        status = "EXCLUDED" if fails else "UNKNOWN" if gaps else "ELIGIBLE"
        if status == "ELIGIBLE":
            candidates.append((score, name, output, delivered))
        elif status == "UNKNOWN":
            pending.append(f"{name} needs " + ", ".join(gaps))
        reasons = fails + (["verify " + ", ".join(gaps)] if gaps else [])
        if offer["fit"] == "service_required":
            reasons.append("conditional on service and successful testing before delivery")
        rows.append(dict(id=name, condition=offer["condition"], eligibility=status, delivered=fmt(delivered),
                         output=fmt(output, 4), cost_per_output=fmt(score, 4),
                         cost_ratio_exact=str(score) if score is not None else None,
                         reason=", ".join(reasons) or "Meets stated checks", model=offer["model"],
                         installed_ram_gb=offer["installed_ram_gb"], checks=offer["checks"],
                         **{k: fmt(v) for k, v in charges.items()}, known_subtotal=fmt(subtotal)))
    candidates.sort()
    best = [i[1] for i in candidates if i[0] == candidates[0][0]]
    selected = [] if pending else best
    summary = dict(basis="Delivered cost per usable m²" if area else "Delivered cost per whole unit",
                   minimum=fmt(minimum, 4), budget=fmt(budget), comparison=f["comparison"],
                   selected=selected, eligible_with_known_cost=[i[1] for i in candidates])
    if pending:
        state, reason = "ASK", ". ".join(pending) + ". The least expensive eligible option is unresolved."
    elif not selected:
        state, reason = "NO_FIT", "No complete offer clears the requirements and the total budget."
    elif len(selected) > 1:
        state, reason = "TIE", "Equal exact cost on this basis for " + ", ".join(selected) + "."
    else:
        state = "LEAD"
        score, name, output, amount = candidates[0]
        reason = f"{name} leads at {fmt(amount)} delivered"
        if area:
            reason += f", or {fmt(score, 4)} per usable m²"
        reason += "."
        if any(o["id"] == name and o["fit"] == "service_required" for o in f["offers"]):
            reason += " Confirm the included service and successful test before delivery."
        if len(candidates) > 1:
            tie = output * candidates[1][0]
            summary.update(leader_cost_at_parity=fmt(tie), parity_exact=str(tie),
                           compared_with=candidates[1][1], parity_within_budget=tie <= budget)
    return result(f, state, reason, summary, rows,
                  "One complete offer per row. Add base, fees, shipping, mandatory repair and other costs. "
                  "Usable m² = width in cm × usable length in m ÷ 100. Compare only eligible offers on the stated basis. "
                  "Parity is the leader’s delivered total that would tie the next eligible offer. "
                  "Checks are reported by the reviewer. No market, seller or purchase verification.")


def credit(f):
    fields(f, "currency as_of quotes monthly_existing_debt monthly_non_debt_costs monthly_take_home "
              "need reserve minimum_monthly outside_cash other_fees")
    as_of = day(f["as_of"])
    records(f["quotes"], "quotes")
    need = positive(f["need"], "purchase need")
    reserve = number(f["reserve"], "reserve")
    minimum = number(f["minimum_monthly"], "monthly floor")
    external = number(f["outside_cash"], "outside cash")
    fees = number(f["other_fees"], "separate upfront fees")
    income = positive(f["monthly_take_home"], "take-home pay", optional=True)
    costs = number(f["monthly_non_debt_costs"], "non-debt costs", optional=True)
    debt = number(f["monthly_existing_debt"], "existing debt", optional=True)
    missing = [k for k, n in (("take-home pay", income), ("non-debt costs", costs), ("existing debt", debt))
               if n is None]
    room = None if missing else income - costs - debt
    rows, active = [], []
    for q in f["quotes"]:
        fields(q, "id issued valid_through principal months monthly_payment withheld_upfront", "Quote")
        issued, end = day(q["issued"]), day(q["valid_through"])
        check(issued <= end, "The quote cannot expire before issue.")
        principal = positive(q["principal"], "principal")
        withheld = number(q["withheld_upfront"], "withheld upfront", optional=True)
        payment = positive(q["monthly_payment"], "payment", optional=True)
        months = integer(q["months"], "tenor in months", 1200)
        check(withheld is None or withheld <= principal, "Withheld fees exceed the principal.")
        freshness = "EXPIRED" if as_of > end else "FUTURE" if as_of < issued else "CURRENT"
        row = dict(id=q["id"], freshness=freshness, issued=issued, valid_through=end)
        if freshness != "CURRENT":
            rows.append(dict(row, decision="EXCLUDED", reason="Outside the quote window."))
            continue
        payout = principal - withheld if withheld is not None else None
        usable = payout - reserve if payout is not None else None
        funding = usable + external - fees - need if usable is not None else None
        funding_ok = (None if funding is None else funding >= 0 and usable >= 0 and external >= fees)
        monthly = None if room is None or payment is None else room - payment
        margin = None if monthly is None else monthly - minimum
        monthly_ok = None if margin is None else margin >= 0
        debt_pct = None if None in (income, debt, payment) else (debt + payment) * 100 / income
        gaps = missing.copy()
        if payment is None:
            gaps.append("monthly payment")
        if withheld is None:
            gaps.append("withheld fees")
        notes = ["confirm " + ", ".join(gaps)] if gaps else []
        if external < fees:
            notes.append("insufficient outside cash for separate upfront fees")
        if usable is not None and usable < 0:
            notes.append("payout below required reserve")
        if funding is not None and funding < 0:
            notes.append(f"funding short by {fmt(-funding)}")
        if margin is not None and margin < 0:
            notes.append(f"monthly cash below floor by {fmt(-margin)}")
        state = "SHORT" if False in (funding_ok, monthly_ok) or external < fees else "ASK" if gaps else "FITS"
        row.update(decision=state, reason=", ".join(notes) or "Both tests met",
                   principal=fmt(principal), withheld_upfront=fmt(withheld), payout=fmt(payout),
                   after_reserve=fmt(usable), funding_margin=fmt(funding), funding_ok=funding_ok,
                   payment=fmt(payment), monthly_residual=fmt(monthly), above_floor=fmt(margin),
                   monthly_ok=monthly_ok, months=months, debt_service_pct=fmt(debt_pct),
                   total_payments=fmt(payment * months) if payment is not None else None)
        rows.append(row)
        active.append(row)
    state = active[0]["decision"] if len(active) == 1 else "COMPARE" if active else "NO_CURRENT_QUOTE"
    reason = ". ".join(f"{r['id']} · {r['reason']}" for r in active) or "Obtain an in-date quote"
    summary = dict(as_of=as_of, current_quotes=[r["id"] for r in active], purchase_need=fmt(need),
                   reserve=fmt(reserve), outside_cash=fmt(external), separate_fees=fmt(fees),
                   take_home=fmt(income), non_debt_costs=fmt(costs), existing_debt=fmt(debt),
                   before_new_payment=fmt(room), minimum_monthly=fmt(minimum),
                   maximum_payment=fmt(room - minimum) if room is not None else None)
    return result(f, state, reason + ".", summary, rows,
                  "Payout = principal less withheld fees. Set the reserve aside from payout. "
                  "Outside cash must cover separate upfront fees. Compare the remainder plus usable proceeds to need. "
                  "Monthly residual deducts non-debt costs, existing debt and the quoted payment from take-home pay. "
                  "Debt service % uses both payments ÷ take-home pay. Total payments assume constant instalments. "
                  "Quote dates are inclusive. No approval, verified payout date or credit score.")


def cash(f):
    fields(f, "currency date opening_cash confirmed_spendable events")
    opened = day(f["date"])
    opening = number(f["opening_cash"], "opening cash")
    free = number(f["confirmed_spendable"], "confirmed spendable cash", optional=True)
    check(free is None or free <= opening, "Spending rights cannot exceed opening cash.")
    records(f["events"], "events", count=100)
    events = []
    for index, event in enumerate(f["events"]):
        fields(event, "id date amount", "Event")
        at = day(event["date"])
        check(at >= opened, "An event predates the opening balance.")
        amount = number(event["amount"], "signed amount", minimum=-999999999)
        check(amount != 0, "Each event needs a nonzero amount.")
        events.append((at, amount < 0, index, event["id"], amount))
    book = opening
    restricted = None if free is None else opening - free
    low, first, tight = free, None, opened
    rows = []
    for at, debit, _, name, amount in sorted(events):
        previous, before = book, free
        book += amount
        if free is not None:
            free += amount
            if free < low:
                low, tight = free, at
            if first is None and free < 0:
                first = at
        gap = None if free is None else max(0, -free)
        rows.append(dict(date=at, id=name, type="Payment" if debit else "Receipt", amount=fmt(amount),
                         usable_before=fmt(before), usable_after=fmt(free), gap=fmt(gap),
                         bank_before=fmt(previous), bank_after=fmt(book), restricted=fmt(restricted)))
    peak = None if low is None else max(0, -low)
    if peak is None:
        state, why = "ASK", "Confirm how much of the opening balance may be spent. The bank schedule alone cannot establish feasibility or a bridge amount."
    elif peak:
        state = "GAP"
        why = f"Payments need a bridge from {first}. The largest projected shortfall is {fmt(peak)} on {tight}."
    else:
        state, why = "COVERED", "Confirmed operating cash covers every dated payment without borrowing."
    summary = dict(opening_date=opened, opening_bank=fmt(opening),
                   opening_spendable=fmt(opening - restricted) if restricted is not None else None,
                   restricted=fmt(restricted), closing_bank=fmt(book), closing_spendable=fmt(free),
                   lowest_spendable=fmt(low), peak_gap=fmt(peak), first_gap=first,
                   peak_gap_date=tight if peak else None)
    return result(f, state, why, summary, rows,
                  "Same-day unrestricted receipts settle before payments. Preserve input order within each group. "
                  "Opening restrictions stay locked. Every row projects the full schedule without inserting borrowing. "
                  "A negative usable balance is a shortfall. Peak gap is the largest deficit, never the sum of deficits. "
                  "Use a scenario to move a receipt and inspect every obligation. No financing approval.")
