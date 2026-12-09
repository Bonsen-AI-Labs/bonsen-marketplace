#!/usr/bin/env python3
"""Month-end adjusting entries from schedules: prepaid costs, depreciation, accruals, unbilled and
deferred revenue, and foreign currency revaluation.

Python 3.9+, standard library only. JSON in, JSON out. The schedules live in the company's
profile; this script works out one month from them and returns balanced journals to propose.

    schedules.py run --in input.json [--out result.json]

Input (every list is optional):
  {
    "month": "2026-11", "year_start_month": 4,
    "accounts": {"prepaid": "Prepaid Expenses", "depreciation": "Depreciation Expense", ...},   # defaults for the lists below
    "prepaids": [{"id", "description", "amount": 120000, "start": "2026-10-01", "end": "2027-09-30",
                  "method": "days" | "months", "expense_account": "...", "asset_account": "..."}],
    "deferred_revenue": [{"id", "description", "amount", "start", "end", "method", "revenue_account", "liability_account"}],
    "fixed_assets": [{"id", "description", "cost": 90000, "salvage": 0, "in_use_from": "2026-05-12",
                      "method": "straight_line" | "written_down", "life_months": 36, "rate_percent": 40,
                      "first_month": "prorata" | "full", "disposed_on": null, "accumulated_in_books": 12345.67,
                      "expense_account": "...", "accumulated_account": "..."}],
    "accruals": [{"id", "description", "amount", "expense_account", "liability_account", "reverse": true}],
    "unbilled_revenue": [{"id", "description", "amount", "revenue_account", "asset_account", "reverse": true}],
    "fx": {"rates": {"USD": 84.25}, "gain_loss_account": "...", "reverse": false,
           "balances": [{"id", "account", "currency": "USD", "kind": "asset" | "liability",
                         "foreign_balance": 1000, "book_balance": 83100}]}
  }

Methods:
  days / months     A prepaid or deferred amount is spread over its days, or equally over the months it touches.
  straight_line     (cost - salvage) / life_months each month, or cost x rate_percent / 12 when no life is given.
  written_down      rate_percent a year on the value at the start of each financial year, one twelfth each month.
  first_month       prorata (default): the first month is charged for the days the asset was in use.

Each month's charge is the rounded total to date less the rounded total to the month before, so
a schedule always ends on its exact amount. Exit code 0 on success, 1 on wrong input.
Tests: tests/test_schedules.py.
"""

import argparse
import calendar
import json
import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)
ACCOUNTS = {"prepaid": "Prepaid Expenses", "prepaid_expense": "Prepaid Expense Charge", "depreciation": "Depreciation Expense",
            "accumulated_depreciation": "Accumulated Depreciation", "accrued": "Accrued Expenses", "accrual_expense": "Accrued Expense Charge",
            "unbilled": "Unbilled Revenue", "revenue": "Sales", "deferred": "Deferred Revenue", "fx": "Exchange Gain or Loss"}


class BadInput(Exception):
    pass


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def q2(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(x):
    x = q2(x)
    return int(x) if x == x.to_integral_value() else float(x)


def month_end(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def step(y, m, n=1):
    i = y * 12 + (m - 1) + n
    return i // 12, i % 12 + 1


def months_between(a, b):
    """Whole months touched from date a to date b, both included."""
    return (b.year - a.year) * 12 + (b.month - a.month) + 1


# ---------------------------------------------------------------- spreading

def spread_to(item, upto):
    """Rounded amount recognised from the start up to and including `upto`."""
    amount, start, end = D(item["amount"]), date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
    if end < start:
        raise BadInput(f"{item['id']}: end is before start")
    if upto < start:
        return ZERO
    if upto >= end:
        return q2(amount)
    if item.get("method", "days") == "months":
        return q2(amount * months_between(start, upto) / months_between(start, end))
    return q2(amount * ((upto - start).days + 1) / ((end - start).days + 1))


def spread_rows(items, this_end, prev_end):
    rows = []
    for it in items or []:
        to_date, before = spread_to(it, this_end), spread_to(it, prev_end)
        rows.append({"id": it["id"], "description": it.get("description", ""), "amount": num(D(it["amount"])), "start": it["start"], "end": it["end"],
                     "month_charge": num(to_date - before), "recognised_to_date": num(to_date), "remaining": num(q2(D(it["amount"])) - to_date)})
    return rows


# ---------------------------------------------------------------- depreciation

def depreciation_to(asset, upto, year_start_month):
    """Unrounded depreciation from the first day of use up to and including `upto`."""
    cost, salvage = D(asset["cost"]), D(asset.get("salvage"))
    start = date.fromisoformat(asset["in_use_from"])
    stop = date.fromisoformat(asset["disposed_on"]) if asset.get("disposed_on") else None
    if stop and stop < upto:
        upto = stop
    if upto < start:
        return ZERO
    method = asset.get("method", "straight_line")
    limit = cost - salvage
    if method == "straight_line":
        if asset.get("life_months"):
            monthly = limit / D(asset["life_months"])
        elif asset.get("rate_percent") is not None:
            monthly = cost * D(asset["rate_percent"]) / 100 / 12
        else:
            raise BadInput(f"{asset['id']}: straight_line needs life_months or rate_percent")
    elif method == "written_down":
        if asset.get("rate_percent") is None:
            raise BadInput(f"{asset['id']}: written_down needs rate_percent")
    else:
        raise BadInput(f"{asset['id']}: unknown method {method!r}")
    total, year_open = ZERO, cost
    y, m = start.year, start.month
    while (y, m) <= (upto.year, upto.month):
        first, last = date(y, m, 1), month_end(y, m)
        if m == year_start_month or (y, m) == (start.year, start.month):
            year_open = cost - total
        a = max(first, start) if asset.get("first_month", "prorata") == "prorata" else first
        b = min(last, upto)
        part = Decimal((b - a).days + 1) / Decimal(last.day)
        charge = (monthly if method == "straight_line" else year_open * D(asset["rate_percent"]) / 100 / 12) * part
        total = min(limit, total + charge)
        y, m = step(y, m)
    return total


def asset_rows(assets, this_end, prev_end, year_start_month, warnings):
    rows = []
    for a in assets or []:
        to_date, before = q2(depreciation_to(a, this_end, year_start_month)), q2(depreciation_to(a, prev_end, year_start_month))
        cost = D(a["cost"])
        if a.get("accumulated_in_books") is not None and abs(D(a["accumulated_in_books"]) - before) > 1:
            warnings.append(f"asset {a['id']}: the books show {num(D(a['accumulated_in_books']))} of depreciation before this month, the schedule says {num(before)}")
        rows.append({"id": a["id"], "description": a.get("description", ""), "cost": num(cost), "month_charge": num(to_date - before),
                     "accumulated": num(to_date), "book_value": num(cost - to_date),
                     "fully_depreciated": to_date >= q2(cost - D(a.get("salvage"))), "disposed_on": a.get("disposed_on")})
    return rows


# ---------------------------------------------------------------- journals

def make_journal(reference, on, narration, pairs):
    """pairs: [(debit account, credit account, amount, description)]. Lines on one account and side are merged."""
    merged = {}
    for dr, cr, amount, text in pairs:
        amount = q2(D(amount))
        if amount == 0:
            continue
        if amount < 0:
            dr, cr, amount = cr, dr, -amount
        for side, account in (("debit", dr), ("credit", cr)):
            slot = merged.setdefault((account, side), {"amount": ZERO, "texts": []})
            slot["amount"] += amount
            if text:
                slot["texts"].append(text)
    if not merged:
        return None
    lines = []
    for (account, side), slot in merged.items():
        texts = slot["texts"]
        lines.append({"account": account, "debit": num(slot["amount"]) if side == "debit" else 0,
                      "credit": num(slot["amount"]) if side == "credit" else 0,
                      "description": "; ".join(texts) if len(texts) <= 3 else f"{len(texts)} items"})
    lines.sort(key=lambda x: (x["credit"] > 0, x["account"]))
    return {"date": on, "reference": reference, "narration": narration, "lines": lines,
            "total": num(sum((D(x["debit"]) for x in lines), ZERO))}


def reversal(journal, on):
    return {"date": on, "reference": journal["reference"] + "-REV", "narration": "Reversal of " + journal["reference"], "reverses": journal["reference"],
            "lines": [{**x, "debit": x["credit"], "credit": x["debit"]} for x in journal["lines"]], "total": journal["total"]}


def run(data):
    month = data["month"]
    y, m = (int(p) for p in month.split("-"))
    this_end = month_end(y, m)
    prev_end = date(y, m, 1) - timedelta(days=1)
    next_first = (this_end + timedelta(days=1)).isoformat()
    on = this_end.isoformat()
    acc = {**ACCOUNTS, **(data.get("accounts") or {})}
    ysm = int(data.get("year_start_month", 4))
    warnings, journals, reversals = [], [], []

    def add(journal, reverse=False):
        if journal:
            journals.append(journal)
            if reverse:
                reversals.append(reversal(journal, next_first))

    prepaid_items = {p["id"]: p for p in data.get("prepaids") or []}
    prepaids = spread_rows(data.get("prepaids"), this_end, prev_end)
    add(make_journal(f"PREPAID-{month}", on, f"Prepaid costs for {month}",
                     [(prepaid_items[r["id"]].get("expense_account", acc["prepaid_expense"]), prepaid_items[r["id"]].get("asset_account", acc["prepaid"]),
                       r["month_charge"], r["description"] or r["id"]) for r in prepaids]))

    deferred_items = {p["id"]: p for p in data.get("deferred_revenue") or []}
    deferred = spread_rows(data.get("deferred_revenue"), this_end, prev_end)
    add(make_journal(f"DEFREV-{month}", on, f"Deferred revenue earned in {month}",
                     [(deferred_items[r["id"]].get("liability_account", acc["deferred"]), deferred_items[r["id"]].get("revenue_account", acc["revenue"]),
                       r["month_charge"], r["description"] or r["id"]) for r in deferred]))

    asset_items = {a["id"]: a for a in data.get("fixed_assets") or []}
    assets = asset_rows(data.get("fixed_assets"), this_end, prev_end, ysm, warnings)
    add(make_journal(f"DEPR-{month}", on, f"Depreciation for {month}",
                     [(asset_items[r["id"]].get("expense_account", acc["depreciation"]), asset_items[r["id"]].get("accumulated_account", acc["accumulated_depreciation"]),
                       r["month_charge"], r["description"] or r["id"]) for r in assets]))

    for group, do_reverse in ((True, True), (False, False)):
        chosen = [a for a in data.get("accruals") or [] if bool(a.get("reverse", True)) == group]
        add(make_journal(f"ACCR-{month}" + ("" if group else "-KEEP"), on, f"Accrued costs for {month}",
                         [(a.get("expense_account", acc["accrual_expense"]), a.get("liability_account", acc["accrued"]), a["amount"], a.get("description") or a["id"]) for a in chosen]), do_reverse)
        chosen = [u for u in data.get("unbilled_revenue") or [] if bool(u.get("reverse", True)) == group]
        add(make_journal(f"UNBILLED-{month}" + ("" if group else "-KEEP"), on, f"Work done in {month}, not yet invoiced",
                         [(u.get("asset_account", acc["unbilled"]), u.get("revenue_account", acc["revenue"]), u["amount"], u.get("description") or u["id"]) for u in chosen]), do_reverse)

    fx = data.get("fx") or {}
    fx_rows, fx_pairs = [], []
    for b in fx.get("balances") or []:
        if b["currency"] not in (fx.get("rates") or {}):
            raise BadInput(f"fx balance {b['id']}: no rate for {b['currency']}")
        if b.get("kind") not in ("asset", "liability"):
            raise BadInput(f"fx balance {b['id']}: kind must be asset or liability")
        rate = D(fx["rates"][b["currency"]])
        revalued = q2(D(b["foreign_balance"]) * rate)
        change = revalued - q2(D(b["book_balance"]))
        gain = change if b["kind"] == "asset" else -change
        fx_rows.append({"id": b["id"], "account": b["account"], "currency": b["currency"], "rate": float(rate),
                        "foreign_balance": num(D(b["foreign_balance"])), "book_balance": num(D(b["book_balance"])),
                        "revalued": num(revalued), "gain": num(gain)})
        gl = fx.get("gain_loss_account", acc["fx"])
        # asset up or liability down: debit the account, credit gain. make_journal swaps the sides for a loss.
        fx_pairs.append((b["account"], gl, gain, f"{b['currency']} at {rate}") if b["kind"] == "asset" else (gl, b["account"], -gain, f"{b['currency']} at {rate}"))
    add(make_journal(f"FXREVAL-{month}", on, f"Foreign currency balances at the {month} closing rate", fx_pairs), bool(fx.get("reverse")))

    for j in journals + reversals:
        dr, cr = sum((D(x["debit"]) for x in j["lines"]), ZERO), sum((D(x["credit"]) for x in j["lines"]), ZERO)
        if dr != cr:
            raise BadInput(f"journal {j['reference']} does not balance")
    ending = [r["id"] for r in prepaids + deferred if r["remaining"] == 0 and r["month_charge"]]
    if ending:
        warnings.append(f"ends this month: {', '.join(ending)}. Ask whether it renews.")
    return {
        "month": month, "journals": journals, "reversals": reversals,
        "schedules": {"prepaids": prepaids, "deferred_revenue": deferred, "fixed_assets": assets, "fx": fx_rows},
        "totals": {"prepaid_charge": num(sum((D(r["month_charge"]) for r in prepaids), ZERO)),
                   "prepaid_remaining": num(sum((D(r["remaining"]) for r in prepaids), ZERO)),
                   "deferred_revenue_earned": num(sum((D(r["month_charge"]) for r in deferred), ZERO)),
                   "depreciation": num(sum((D(r["month_charge"]) for r in assets), ZERO)),
                   "accruals": num(sum((D(a["amount"]) for a in data.get("accruals") or []), ZERO)),
                   "unbilled_revenue": num(sum((D(u["amount"]) for u in data.get("unbilled_revenue") or []), ZERO)),
                   "fx_gain": num(sum((D(r["gain"]) for r in fx_rows), ZERO))},
        "warnings": warnings,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["run"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = run(data)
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
