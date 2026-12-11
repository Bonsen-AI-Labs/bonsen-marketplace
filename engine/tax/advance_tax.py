#!/usr/bin/env python3
"""Income tax of the business for the year, estimated from the books, and the advance tax instalments.

Python 3.9+, standard library only. JSON in, JSON out. Rates, surcharge and instalment dates
come from the table in the input (a country pack, or the company's own).

    advance_tax.py estimate --in input.json [--out result.json]

Input:
  {
    "table": { ... },                    # engine/packs/<country>/..._entity_tax.json
    "entity_type": "llp", "rate": null,  # rate: the company's own rate when the table has none
    "tax_year_start": "2026-04-01", "as_of": "2026-12-09",
    "profit_to_date": 1200000, "months_to_date": 8,
    "projected_profit": null,            # the user's own figure for the full year; else profit to date is annualised
    "adjustments": [{"description": "Depreciation in the books", "amount": 150000},
                    {"description": "Depreciation by the tax rules", "amount": -180000}],
    "losses_brought_forward": 0,
    "credits": [{"description": "Tax withheld by customers", "amount": 30000}],
    "paid": [{"date": "2026-06-14", "amount": 20000}]     # only payments from tax_year_start to as_of are counted
  }

Surcharge has marginal relief: the tax with surcharge is never more than the tax at the
threshold plus the income above it. Exit code 0 on success, 1 on wrong input.
Tests: tests/test_advance_tax.py.
"""

import argparse
import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)


class BadInput(Exception):
    pass


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def num(x):
    x = x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(x) if x == x.to_integral_value() else float(x)


def rupee(x):
    return x.quantize(Decimal(1), rounding=ROUND_HALF_UP)


def tax_on(taxable, rate, surcharges, cess):
    base = taxable * rate / 100
    with_surcharge, prev, relief = base, ZERO, False
    for s in sorted(surcharges or [], key=lambda s: D(s["above"])):
        edge, pct = D(s["above"]), D(s["rate"])
        if taxable > edge:
            full = base * (1 + pct / 100)
            cap = edge * rate / 100 * (1 + prev / 100) + (taxable - edge)
            with_surcharge, relief = min(full, cap), cap < full
        prev = pct
    cess_amount = with_surcharge * cess / 100
    return base, with_surcharge - base, cess_amount, relief


def estimate(data):
    table = data["table"]
    kind = (table.get("entity_types") or {}).get(data.get("entity_type"))
    if not kind:
        raise BadInput(f"entity type {data.get('entity_type')!r} is not in the table")
    rate = data.get("rate") if data.get("rate") is not None else kind.get("rate")
    if rate is None:
        raise BadInput("no tax rate: the table has none for this entity type, so give `rate`")
    rate = D(rate)
    start = date.fromisoformat(data["tax_year_start"])
    as_of = date.fromisoformat(data["as_of"])
    notes = []
    if data.get("projected_profit") is not None:
        profit = D(data["projected_profit"])
    else:
        months = D(data.get("months_to_date"))
        if months <= 0:
            raise BadInput("give projected_profit, or profit_to_date with months_to_date")
        profit = D(data["profit_to_date"]) / months * 12
        notes.append(f"full-year profit is the profit of {num(months)} months scaled to 12. Give a forecast for a better figure.")
    adjustments = [{"description": a.get("description", ""), "amount": num(D(a["amount"]))} for a in data.get("adjustments") or []]
    adjusted = profit + sum((D(a["amount"]) for a in adjustments), ZERO)
    losses = min(max(adjusted, ZERO), D(data.get("losses_brought_forward")))
    taxable = max(ZERO, adjusted - losses)
    base, surcharge, cess, relief = tax_on(taxable, rate, kind.get("surcharge"), D(kind.get("cess_percent")))
    total = rupee(base + surcharge + cess)
    if relief:
        notes.append("surcharge is limited by marginal relief")
    credits = sum((D(c["amount"]) for c in data.get("credits") or []), ZERO)
    net = max(ZERO, total - credits)
    rules = table.get("advance_tax") or {}
    needed = net >= D(rules.get("min_liability"))
    every = sorted(data.get("paid") or [], key=lambda p: p["date"])
    paid = [p for p in every if start <= date.fromisoformat(p["date"]) <= as_of]   # an estimate as of a day never counts a later payment
    left_out = [p for p in every if p not in paid]
    if left_out:
        notes.append(f"{len(left_out)} payment(s) are dated outside {start.isoformat()} to {as_of.isoformat()} and are not counted")
    paid_total = sum((D(p["amount"]) for p in paid), ZERO)
    rows = []
    for inst in rules.get("instalments") or []:
        mm, dd = (int(p) for p in inst["due"].split("-"))
        due = date(start.year if (mm, dd) >= (start.month, start.day) else start.year + 1, mm, dd)
        must = rupee(net * D(inst["cumulative_percent"]) / 100) if needed else ZERO
        by_due = sum((D(p["amount"]) for p in paid if date.fromisoformat(p["date"]) <= due), ZERO)
        rows.append({"due": due.isoformat(), "cumulative_percent": float(D(inst["cumulative_percent"])), "cumulative_due": num(must),
                     "paid_by_due": num(by_due), "shortfall": num(max(ZERO, must - by_due)) if due < as_of else None,
                     "status": "past" if due < as_of else "next" if not any(r["status"] == "next" for r in rows) else "later"})
    nxt = next((r for r in rows if r["status"] == "next"), None)
    late = [r for r in rows if r["status"] == "past" and r["shortfall"]]
    if late:
        notes.append("an earlier instalment was short: interest can apply. A person must work it out.")
    if not needed:
        notes.append(f"tax after credits is below {num(D(rules.get('min_liability')))}: no advance tax is due")
    return {
        "as_of": as_of.isoformat(), "entity_type": data.get("entity_type"), "rate": float(rate),
        "projected_profit": num(profit), "adjustments": adjustments, "losses_used": num(losses), "taxable_income": num(taxable),
        "tax": num(base), "surcharge": num(surcharge), "cess": num(cess), "total_tax": num(total),
        "credits": num(credits), "net_tax": num(net), "advance_tax_needed": needed,
        "paid": num(paid_total), "paid_not_counted": [{"date": p["date"], "amount": num(D(p["amount"]))} for p in left_out],
        "instalments": rows,
        "pay_now": None if not nxt else {"due": nxt["due"], "amount": num(max(ZERO, D(nxt["cumulative_due"]) - paid_total))},
        "balance_for_the_year": num(max(ZERO, net - paid_total)),
        "notes": notes, "table_as_of": table.get("as_of"),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["estimate"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = estimate(data)
    except (BadInput, KeyError, ValueError, ArithmeticError, OSError) as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
        return 1
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
