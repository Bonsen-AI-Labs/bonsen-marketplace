#!/usr/bin/env python3
"""Vendor payment list: what to pay, by when, in what order, and how much cash it takes.

Python 3.9+, standard library only. JSON in, JSON out.

    payment_list.py plan   --in input.json [--out result.json]
    payment_list.py export --in export.json --csv payout.csv [--out result.json]

`plan` only shows what could be paid. It writes no payout file: a file for the bank exists only
after a person approved the rows. `export` input:
  {"plan": { ... the saved result of `plan` ... },
   "approved": ["<bill id>", ...]}          # the rows the user said yes to
It writes exactly those rows, with the amounts of the plan. A bill that is not a "pay" row of the
plan (short of cash, later, on hold, or unknown) is refused.

`plan` input:
  {
    "as_of": "2026-11-28",
    "currency": "INR",                 # the currency of the cash and of the payout file. Required.
    "horizon_days": 7,                 # pay everything due up to as_of + horizon
    "cash_available": 900000,          # optional: stop when the cash is used
    "keep_cash": 200000,               # optional: cash that must stay in the bank
    "default_terms_days": 30,          # when a bill has no due date
    "small_supplier": {"max_days_with_agreement": 45, "days_without_agreement": 15,
                       "classes": ["micro", "small"]},     # optional legal payment limit for small suppliers
    "bills": [{"id", "vendor", "bill_number", "bill_date", "due_date", "accepted_date",
               "balance": 11800, "tax_to_withhold": 200, "hold": false, "hold_reason": "",
               "currency": "EUR", "settlement_amount": 17650}],   # only for a bill in another currency
    "vendors": {"<vendor>": {"class": "micro" | "small" | "medium" | "none", "agreed_days": 30,
                             "hold": false, "payout": {"name": "...", "account_last4": "1234"}}},
    "reference": "{vendor} {bill_number}"
  }

`balance` is what the books show as unpaid. `tax_to_withhold` is tax still to take off at payment
(0 when the bill is already net of it). Both are in the bill's currency.

Every amount of the plan and of the payout file is in `currency`. No rate is ever assumed. A bill
in another currency is planned only with `settlement_amount`: the amount in `currency` that a
person confirmed will pay it (from the bank's quote or the payment platform). Without it the bill
goes to `review`: it uses no cash in the plan and cannot be exported. Each row's `tax_to_withhold`
stays in the bill's currency, and the totals give it per currency (`{"INR": 1000, "EUR": 20}`). Order: overdue small suppliers, small suppliers due,
other overdue, then by pay-by date.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_payment_list.py.
"""

import argparse
import csv
import json
import sys
from datetime import date, timedelta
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


def day(s):
    return date.fromisoformat(s)


def withheld_by_currency(rows):
    """Tax to withhold, added up per bill currency. A settlement amount gives no rate for the tax, so
    amounts in different currencies are never added together."""
    out = {}
    for r in rows:
        if D(r["tax_to_withhold"]):
            out[r["bill_currency"]] = out.get(r["bill_currency"], ZERO) + D(r["tax_to_withhold"])
    return {k: num(v) for k, v in sorted(out.items())}


def plan(data):
    as_of = day(data["as_of"])
    horizon = as_of + timedelta(days=int(data.get("horizon_days", 7)))
    small = data.get("small_supplier") or {}
    classes = set(small.get("classes") or [])
    vendors = data.get("vendors") or {}
    unit = str(data.get("currency") or "").strip().upper()
    if not unit:
        raise BadInput("give `currency`: the currency of the cash and of the payout file")
    rows, held, review = [], [], []
    for b in data["bills"]:
        v = vendors.get(b["vendor"]) or {}
        balance = D(b["balance"])
        if balance <= 0:
            continue
        bill_date = day(b["bill_date"])
        due = day(b["due_date"]) if b.get("due_date") else bill_date + timedelta(days=int(data.get("default_terms_days", 30)))
        legal = None
        is_small = v.get("class") in classes
        if is_small:
            start = day(b.get("accepted_date") or b["bill_date"])
            if v.get("agreed_days") is not None:
                legal = start + timedelta(days=min(int(v["agreed_days"]), int(small.get("max_days_with_agreement", 45))))
            else:
                legal = start + timedelta(days=int(small.get("days_without_agreement", 15)))
        pay_by = min(due, legal) if legal else due
        net = balance - D(b.get("tax_to_withhold"))
        if net < 0:
            raise BadInput(f"bill {b['id']}: tax to withhold is more than the balance")
        bill_unit = str(b.get("currency") or unit).strip().upper()
        foreign = bill_unit != unit
        pay = net
        if foreign:
            pay = D(b["settlement_amount"]) if b.get("settlement_amount") not in (None, "") else None
            if pay is not None and pay <= 0:
                raise BadInput(f"bill {b['id']}: settlement_amount must be above 0")
        elif b.get("settlement_amount") not in (None, "") and D(b["settlement_amount"]) != net:
            raise BadInput(f"bill {b['id']}: settlement_amount is only for a bill in another currency than {unit}")
        row = {"id": b["id"], "vendor": b["vendor"], "bill_number": b.get("bill_number", ""), "bill_date": b["bill_date"],
               "due_date": due.isoformat(), "legal_limit": legal.isoformat() if legal else None, "pay_by": pay_by.isoformat(),
               "days_overdue": max(0, (as_of - pay_by).days), "small_supplier": is_small,
               "bill_currency": bill_unit, "balance": num(balance), "tax_to_withhold": num(D(b.get("tax_to_withhold"))),
               "net_in_bill_currency": num(net), "pay": None if pay is None else num(pay), "currency": unit,
               "reference": (data.get("reference") or "{vendor} {bill_number}").format(
                   vendor=b["vendor"], bill_number=b.get("bill_number", ""), id=b["id"]).strip(),
               "payout": v.get("payout")}
        if b.get("hold") or v.get("hold"):
            held.append({**row, "decision": "hold", "why": b.get("hold_reason") or "on hold"})
            continue
        if pay is None:
            review.append({**row, "decision": "review", "why": f"the bill is in {bill_unit}: give the confirmed amount in {unit} "
                           "that pays it (settlement_amount), or pay it outside this list"})
            continue
        overdue = pay_by < as_of
        row["rank"] = 0 if (is_small and overdue) else 1 if (is_small and pay_by <= horizon) else 2 if overdue else 3
        row["status"] = "overdue" if overdue else "due" if pay_by <= horizon else "later"
        rows.append(row)
    rows.sort(key=lambda r: (r["rank"], r["pay_by"], r["vendor"], str(r["id"])))
    cash = max(ZERO, D(data["cash_available"]) - D(data.get("keep_cash"))) if data.get("cash_available") is not None else None
    spent = ZERO
    for r in rows:
        if r["status"] == "later":
            r["decision"], r["why"] = "later", f"not due until {r['pay_by']}"
        elif cash is not None and spent + D(r["pay"]) > cash:
            r["decision"], r["why"] = "short", "not enough cash after the bills ranked above"
        else:
            r["decision"] = "pay"
            r["why"] = ("small supplier past the legal limit" if r["rank"] == 0 else "small supplier, legal limit in the window"
                        if r["rank"] == 1 else "overdue" if r["rank"] == 2 else "due in the window")
            spent += D(r["pay"])
        del r["rank"]

    def total(sel, key="pay"):
        return num(sum((D(r[key]) for r in rows if sel(r)), ZERO))

    return {
        "as_of": data["as_of"], "window_end": horizon.isoformat(), "currency": unit, "rows": rows, "held": held, "review": review,
        "totals": {"pay_now": total(lambda r: r["decision"] == "pay"), "tax_to_withhold": withheld_by_currency([r for r in rows if r["decision"] == "pay"]),
                   "short": total(lambda r: r["decision"] == "short"), "later": total(lambda r: r["decision"] == "later"),
                   "held": num(sum((D(r["pay"]) for r in held), ZERO)),   # bills with an amount in `currency`
                   "cash_left": None if cash is None else num(cash - spent)},
        "alerts": [f"{r['vendor']} {r['bill_number']}: small supplier, {r['days_overdue']} days past the legal limit"
                   for r in rows if r["small_supplier"] and r["days_overdue"] > 0]
                  + [f"{r['vendor']} {r['bill_number']}: cannot be paid from the cash given" for r in rows if r["decision"] == "short"]
                  + [f"{r['vendor']} {r['bill_number']}: {r['net_in_bill_currency']} {r['bill_currency']} is not in the plan, "
                     f"no confirmed amount in {unit}" for r in review],
    }


def export(data):
    """The approved rows of a saved plan, and nothing else."""
    unit = data["plan"].get("currency")
    if not unit:
        raise BadInput("the plan names no currency: build the plan again")
    rows = {str(r["id"]): r for r in data["plan"]["rows"]}
    approved = [str(i) for i in data.get("approved") or []]
    if not approved:
        raise BadInput("no approved rows: nothing to export")
    if len(set(approved)) != len(approved):
        raise BadInput("a bill id is listed twice in `approved`")
    bad = [i for i in approved if i not in rows or rows[i]["decision"] != "pay"]
    if bad:
        raise BadInput(f"not a pay row of the plan: {', '.join(bad)}. Build the plan again before these are paid.")
    chosen = [rows[i] for i in approved]
    if any(r.get("currency") != unit or r.get("pay") is None for r in chosen):
        raise BadInput(f"a row has no amount in {unit}: build the plan again")
    return {"as_of": data["plan"]["as_of"], "currency": unit, "rows": chosen, "count": len(chosen),
            "total": num(sum((D(r["pay"]) for r in chosen), ZERO)),
            "tax_to_withhold": withheld_by_currency(chosen)}


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Vendor", "Beneficiary name", "Account ending", "Amount", "Currency", "Reference", "Bill", "Pay by"])
        for r in rows:
            p = r.get("payout") or {}
            w.writerow([r["vendor"], p.get("name", ""), p.get("account_last4", ""), f"{D(r['pay']):.2f}", r["currency"], r["reference"], r["bill_number"], r["pay_by"]])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["plan", "export"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    p.add_argument("--csv", help="export only: where to write the approved rows for the bank")
    a = p.parse_args(argv)
    try:
        if (a.command == "export") != bool(a.csv):
            raise BadInput("--csv goes with `export` only: the payout file is written after approval, from the approved rows")
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        if a.command == "plan":
            out = plan(data)
        else:
            out = export(data)
            write_csv(a.csv, out["rows"])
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
