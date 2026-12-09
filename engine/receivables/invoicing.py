#!/usr/bin/env python3
"""Sales invoices and receivables: build an invoice, number it, age what is unpaid, match receipts.

Python 3.9+, standard library only. JSON in, JSON out. Every rate, rule and pattern comes from
the input (the company's profile), so nothing about any one company is built in.

    invoicing.py build    --in input.json     lines, quantities, tax, adjustments, totals, dates, number
    invoicing.py aging    --in input.json     unpaid invoices by age, with the reminder stage of each
    invoicing.py receipts --in input.json     match money received to unpaid invoices

`build` input:
  {
    "date": "2026-11-30", "terms_days": 30, "currency": "USD",
    "lines": [{"description": "...", "quantity": 10, "rate": 120, "tax_percent": 0,
               "quantity_rule": {"base": 160, "deduct": [{"name": "day off", "per_unit": 7.5, "units": 2}],
                                 "check": {"stated": 140, "base": 150, "deduct": [{"name": "day off", "per_unit": 5, "units": 2}]}}}],
    "adjustments": [{"description": "...", "amount": -30, "apply": true}],
    "numbering": {"pattern": "{prefix}{fy2}{seq:03d}", "prefix": "INV", "year_start_month": 4,
                  "last_number": "INV26041", "last_date": "2026-10-31"},
    "round_total": "none" | "unit"
  }

A line takes `quantity`, or a `quantity_rule`: quantity = base less each deduction. The optional
`check` works out a second figure the same way and compares it with `stated` (what the user
reported). When they differ, the build stops: the inputs disagree and a person must say which is right.

Numbering tokens: {prefix} {fy2} {fy4} {yyyy} {mm} {seq} {seq:0Nd}. The sequence restarts when
any date token changes. Leave `numbering` out when the accounting app numbers the invoice.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_invoicing.py.
"""

import argparse
import itertools
import json
import re
import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)


class BadInput(Exception):
    pass


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def q2(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(x):
    x = q2(x)
    return int(x) if x == x.to_integral_value() else float(x)


def qty(x):
    return int(x) if x == x.to_integral_value() else float(x)


# ---------------------------------------------------------------- build

def by_rule(rule):
    return D(rule["base"]) - sum((D(d["per_unit"]) * D(d["units"]) for d in rule.get("deduct") or []), ZERO)


def line_quantity(line, i):
    rule = line.get("quantity_rule")
    if rule is None:
        if "quantity" not in line:
            raise BadInput(f"line {i}: needs quantity or quantity_rule")
        return D(line["quantity"]), None
    q = by_rule(rule)
    if q < 0:
        raise BadInput(f"line {i}: deductions are more than the base quantity")
    check = rule.get("check")
    if check is not None:
        expected = by_rule(check)
        if D(check["stated"]) != expected:
            raise BadInput(f"line {i}: inputs disagree. The stated figure is {check['stated']}, the deductions give {qty(expected)}. Ask which is right.")
    work = {"base": qty(D(rule["base"])), "deduct": [{"name": d["name"], "amount": qty(D(d["per_unit"]) * D(d["units"]))} for d in rule.get("deduct") or []]}
    return q, work


def period_tokens(d, start_month):
    fy = d.year if d.month >= start_month else d.year - 1
    return {"fy2": f"{fy % 100:02d}", "fy4": f"{fy:04d}", "yyyy": f"{d.year:04d}", "mm": f"{d.month:02d}"}


def next_number(n, on):
    pattern = n["pattern"]
    start = int(n.get("year_start_month", 1))
    m = re.search(r"\{seq(?::0(\d+)d)?\}", pattern)
    if not m:
        raise BadInput("numbering pattern needs {seq}")
    width = int(m.group(1) or 1)

    def render(tokens, seq):
        s = pattern.replace(m.group(0), f"{seq:0{width}d}")
        return s.format(prefix=n.get("prefix", ""), **tokens)

    now = period_tokens(on, start)
    seq = 1
    if n.get("last_number"):
        if not n.get("last_date"):
            raise BadInput("numbering needs last_date with last_number")
        then = period_tokens(date.fromisoformat(n["last_date"]), start)
        rx = re.escape(pattern.replace(m.group(0), "\0")).replace("\0", r"(\d+)")
        for key in ("prefix", "fy2", "fy4", "yyyy", "mm"):
            rx = rx.replace(re.escape("{" + key + "}"), re.escape(n.get("prefix", "") if key == "prefix" else then[key]))
        found = re.fullmatch(rx, n["last_number"])
        if not found:
            raise BadInput(f"last number {n['last_number']!r} does not fit the pattern {pattern!r} for its date")
        used = [k for k in now if "{" + k + "}" in pattern]
        if all(now[k] == then[k] for k in used):
            seq = int(found.group(1)) + 1
    return render(now, seq), seq


def build(data):
    on = date.fromisoformat(data["date"])
    lines, sub, tax = [], ZERO, ZERO
    for i, line in enumerate(data.get("lines") or [], 1):
        q, work = line_quantity(line, i)
        amount = q2(q * D(line["rate"]))
        t = q2(amount * D(line.get("tax_percent")) / 100)
        sub += amount
        tax += t
        lines.append({"description": line.get("description", ""), "quantity": qty(q), "rate": num(D(line["rate"])),
                      "amount": num(amount), "tax_percent": float(D(line.get("tax_percent"))), "tax": num(t),
                      **({"quantity_working": work} if work else {})})
    if not lines:
        raise BadInput("an invoice needs at least one line")
    adjustments = [{"description": a.get("description", ""), "amount": num(D(a["amount"]))}
                   for a in data.get("adjustments") or [] if a.get("apply", True)]
    adj = sum((D(a["amount"]) for a in adjustments), ZERO)
    total = sub + tax + adj
    rounding = ZERO
    if data.get("round_total") == "unit":
        rounded = total.quantize(Decimal(1), rounding=ROUND_HALF_UP)
        rounding, total = rounded - total, rounded
    if total < 0:
        raise BadInput("invoice total is below 0")
    out = {"date": on.isoformat(), "due_date": (on + timedelta(days=int(data.get("terms_days", 0)))).isoformat(),
           "currency": data.get("currency"), "lines": lines, "subtotal": num(sub), "tax": num(tax),
           "adjustments": adjustments, "adjustment_total": num(adj), "rounding": num(rounding), "total": num(total)}
    if data.get("numbering"):
        out["number"], out["sequence"] = next_number(data["numbering"], on)
    return out


# ---------------------------------------------------------------- aging

BUCKETS = [("current", None, 0), ("1-30", 1, 30), ("31-60", 31, 60), ("61-90", 61, 90), ("90+", 91, None)]


def aging(data):
    as_of = date.fromisoformat(data["as_of"])
    stages = sorted(data.get("reminder_stages") or [], key=lambda s: s["from_days_overdue"])
    rows, by_customer = [], {}
    for inv in data["invoices"]:
        bal = D(inv["balance"])
        if bal <= 0:
            continue
        overdue = (as_of - date.fromisoformat(inv["due_date"])).days
        bucket = next(name for name, lo, hi in BUCKETS if (lo is None or overdue >= lo) and (hi is None or overdue <= hi))
        stage = None
        for s in stages:
            if overdue >= s["from_days_overdue"]:
                stage = s["name"]
        due_reminder = bool(stage) and stage != inv.get("last_reminder_stage")
        rows.append({"id": inv["id"], "customer": inv["customer"], "number": inv.get("number", ""), "date": inv.get("date"),
                     "due_date": inv["due_date"], "currency": inv.get("currency"), "balance": num(bal),
                     "days_overdue": max(0, overdue), "bucket": bucket, "reminder_stage": stage, "send_reminder": due_reminder})
        c = by_customer.setdefault((inv["customer"], inv.get("currency")), {b[0]: ZERO for b in BUCKETS})
        c[bucket] += bal
    rows.sort(key=lambda r: (-r["days_overdue"], r["customer"]))
    customers = [{"customer": k[0], "currency": k[1], **{b: num(v) for b, v in c.items()}, "total": num(sum(c.values(), ZERO))}
                 for k, c in sorted(by_customer.items(), key=lambda kv: -sum(kv[1].values(), ZERO))]
    totals = {}
    for c in customers:
        t = totals.setdefault(c["currency"], {b[0]: ZERO for b in BUCKETS})
        for b in BUCKETS:
            t[b[0]] += D(c[b[0]])
    return {"as_of": data["as_of"], "rows": rows, "customers": customers,
            "totals": {cur: {**{b: num(v) for b, v in t.items()}, "total": num(sum(t.values(), ZERO)),
                             "overdue": num(sum((v for b, v in t.items() if b != "current"), ZERO))} for cur, t in totals.items()},
            "reminders": [r["id"] for r in rows if r["send_reminder"]]}


# ---------------------------------------------------------------- receipts

def receipts(data):
    """Match each receipt to one invoice, or to a set of up to `max_invoices` of one customer.

    `amount` is in the invoice's currency. `settled_amount` (optional) is what reached the bank in the
    books' currency: the row then carries the exchange rate between the two.
    A receipt may be short by a known deduction: tax the customer withheld (a percent of the
    invoice) or a bank charge (up to an amount). Anything else is left for a person.
    """
    tol = D(data.get("tolerance", "0.01"))
    withheld = [D(p) for p in data.get("withheld_percents") or []]
    max_charge = D(data.get("max_bank_charge"))
    max_n = int(data.get("max_invoices", 3))
    open_inv = {i["id"]: i for i in data["invoices"] if D(i["balance"]) > 0}
    out, used = [], set()

    def explain(amount, invs):
        total = sum((D(i["balance"]) for i in invs), ZERO)
        gap = total - amount
        if abs(gap) <= tol:
            return "exact", ZERO, None
        for p in withheld:
            if abs(gap - q2(total * p / 100)) <= tol:
                return "less tax withheld", gap, float(p)
        if 0 < gap <= max_charge:
            return "less bank charge", gap, None
        return None, gap, None

    for r in data["receipts"]:
        amount = D(r["amount"])
        pool = [i for i in open_inv.values() if i["id"] not in used
                and (not r.get("currency") or not i.get("currency") or r["currency"] == i["currency"])]
        hint = (r.get("customer") or r.get("narration") or "").lower()
        named = [i for i in pool if i["customer"].lower() in hint or any(a.lower() in hint for a in i.get("aliases") or [])
                 or (i.get("number") and i["number"].lower() in hint)]
        found = []
        for cands in ([named] if named else []) + [pool]:
            for n in range(1, max_n + 1):
                for combo in itertools.combinations(sorted(cands, key=lambda i: i["due_date"]), n):
                    if n > 1 and len({i["customer"] for i in combo}) > 1:
                        continue
                    how, gap, pct = explain(amount, combo)
                    if how:
                        found.append((combo, how, gap, pct))
                if found:
                    break
            if found:
                break
        row = {"receipt": r["id"], "date": r.get("date"), "amount": num(amount), "narration": r.get("narration", "")}
        if r.get("settled_amount") is not None and amount:
            # the receipt in the books' currency: the rate that makes the books agree with the bank
            row.update(settled_amount=num(D(r["settled_amount"])), rate=float((D(r["settled_amount"]) / amount).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)))
        if len(found) == 1:
            combo, how, gap, pct = found[0]
            used.update(i["id"] for i in combo)
            row.update(status="matched", invoices=[i["id"] for i in combo], customer=combo[0]["customer"], how=how,
                       difference=num(gap), withheld_percent=pct, named_in_narration=bool(named))
        elif found:
            row.update(status="review", why="more than one invoice or set fits",
                       candidates=[[i["id"] for i in c[0]] for c in found[:5]])
        else:
            row.update(status="unmatched", why="no unpaid invoice fits this amount")
        out.append(row)
    return {"rows": out, "matched": sum(1 for r in out if r["status"] == "matched"),
            "review": sum(1 for r in out if r["status"] == "review"),
            "unmatched": sum(1 for r in out if r["status"] == "unmatched"),
            "still_open": [i for i in open_inv if i not in used]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["build", "aging", "receipts"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = {"build": build, "aging": aging, "receipts": receipts}[a.command](data)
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
