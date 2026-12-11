#!/usr/bin/env python3
"""Sales invoices and receivables: build an invoice, number it, age what is unpaid, match receipts.

Python 3.9+, standard library only. JSON in, JSON out. Every rate, rule and pattern comes from
the input (the company's profile), so nothing about any one company is built in.

    invoicing.py build    --in input.json     lines, quantities, tax, adjustments, totals, dates, number
    invoicing.py spec     --in input.json     everything a PDF invoice prints, as one snapshot to approve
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
    "round_total": "none" | "unit",
    "amount_decimals": 2               # decimals of the currency (0 or 3 for some currencies). Default 2.
  }

A unit `rate` is kept exactly as given (0.0125 stays 0.0125). Only the line amount, the tax and the
totals are rounded, to the decimals of the currency. So quantity times the printed rate gives the amount.

`spec` input: {"invoice": <the result of build>, "title", "currency_symbol", "date_format",
               "seller": {"name", "lines", "ids"}, "buyer": {"name", "lines", "ids"}, "notes": [],
               "payment": {"title", "lines"}, "footer", "labels": {"subtotal", "tax", "rounding", "total"}}
It returns the full spec for render_invoice.py: the built figures, copied and never worked out again,
with every block the PDF prints. That one object is what the user approves and what is rendered,
so a later change of the profile cannot change an approved invoice.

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
SHOWN = 5  # how many ways to explain a receipt a person is shown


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
    places = int(data.get("amount_decimals", 2))
    if not 0 <= places <= 4:
        raise BadInput("amount_decimals is the currency's decimals: 0 to 4")

    def q2(x):  # an amount in the currency's own decimals
        return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)

    def num(x):
        return qty(q2(x))

    lines, sub, tax = [], ZERO, ZERO
    for i, line in enumerate(data.get("lines") or [], 1):
        q, work = line_quantity(line, i)
        amount = q2(q * D(line["rate"]))
        t = q2(amount * D(line.get("tax_percent")) / 100)
        sub += amount
        tax += t
        lines.append({"description": line.get("description", ""), "quantity": qty(q), "rate": qty(D(line["rate"])),   # the rate as quoted
                      "amount": num(amount), "tax_percent": float(D(line.get("tax_percent"))), "tax": num(t),
                      **({"unit": line["unit"]} if line.get("unit") else {}),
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
           "currency": data.get("currency"), "amount_decimals": places, "lines": lines, "subtotal": num(sub), "tax": num(tax),
           "adjustments": adjustments, "adjustment_total": num(adj), "rounding": num(rounding), "total": num(total)}
    if data.get("numbering"):
        out["number"], out["sequence"] = next_number(data["numbering"], on)
    return out


def spec(data):
    """The whole PDF invoice as one object: the built figures plus every block that is printed."""
    inv = data["invoice"]
    if not inv.get("number"):
        raise BadInput("a PDF invoice needs its number: build it with `numbering`")
    for block in ("seller", "buyer"):
        if not (data.get(block) or {}).get("name"):
            raise BadInput(f"the spec needs the {block} block with its name")
    labels = {"subtotal": "Sub total", "tax": "Tax", "rounding": "Rounding", "total": "Total", **(data.get("labels") or {})}
    totals = [{"label": labels["subtotal"], "amount": inv["subtotal"]}]
    if D(inv.get("tax")):
        totals.append({"label": labels["tax"], "amount": inv["tax"]})
    totals += [{"label": a["description"], "amount": a["amount"]} for a in inv.get("adjustments") or []]
    if D(inv.get("rounding")):
        totals.append({"label": labels["rounding"], "amount": inv["rounding"]})
    totals.append({"label": labels["total"], "amount": inv["total"], "bold": True})
    out = {"title": data.get("title", "INVOICE"), "number": inv["number"], "date": inv["date"], "due_date": inv.get("due_date"),
           "currency": inv.get("currency"), "currency_symbol": data.get("currency_symbol", ""),
           "seller": data["seller"], "buyer": data["buyer"],
           "lines": [{k: line[k] for k in ("description", "quantity", "unit", "rate", "amount") if k in line} for line in inv["lines"]],
           "totals": totals, "notes": list(data.get("notes") or []), "total": inv["total"]}
    for key in ("date_format", "payment", "footer"):
        if data.get(key):
            out[key] = data[key]
    if inv.get("amount_decimals") is not None:
        out["amount_decimals"] = inv["amount_decimals"]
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

    `amount` is in the invoice's currency, named by the receipt's `currency` (from the bank line or
    the payment advice). `settled_amount` (optional) is what reached the bank in the books'
    currency: the row then carries the exchange rate between the two.
    `currency` at the top is the books' currency: a receipt or an invoice that names none is in it.

    A match is always in one known currency. A receipt whose currency is not known, while the
    unpaid invoices are in more than one, goes to review. A receipt that names its `customer` is
    matched to that customer's invoices only. A customer named only in the narration is a hint:
    when its invoices do not explain the amount, the receipt goes to review, never to another customer.

    A receipt may be short by a known deduction: tax the customer withheld (a percent of the
    invoice) or a bank charge (up to an amount). Anything else is left for a person.
    """
    tol = D(data.get("tolerance", "0.01"))
    withheld = [D(p) for p in data.get("withheld_percents") or []]
    max_charge = D(data.get("max_bank_charge"))
    max_n = int(data.get("max_invoices", 3))
    books = data.get("currency")
    open_inv = {i["id"]: i for i in data["invoices"] if D(i["balance"]) > 0}
    out, used = [], set()

    def cur(x):
        return x.get("currency") or books

    def names(inv):
        return [n.lower() for n in [inv["customer"], *(inv.get("aliases") or [])] if n]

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

    def fits(amount, cands):
        """Every invoice, or set of one customer's invoices in one currency, that explains the amount.

        All set sizes are searched: one invoice that fits is the answer only when no other invoice
        and no other set fits too. The search stops once there are more ways than a person is shown.
        """
        found = []
        ordered = sorted(cands, key=lambda i: (i["due_date"], str(i["id"])))
        for n in range(1, max_n + 1):
            for combo in itertools.combinations(ordered, n):
                if len({i["customer"] for i in combo}) > 1 or len({cur(i) for i in combo}) > 1:
                    continue
                how, gap, pct = explain(amount, combo)
                if how:
                    found.append((combo, how, gap, pct))
                    if len(found) > SHOWN:
                        return found
        return found

    for r in data["receipts"]:
        amount = D(r["amount"])
        row = {"receipt": r["id"], "date": r.get("date"), "amount": num(amount), "currency": cur(r), "narration": r.get("narration", "")}
        if r.get("settled_amount") is not None and amount:
            # the receipt in the books' currency: the rate that makes the books agree with the bank
            row.update(settled_amount=num(D(r["settled_amount"])), rate=float((D(r["settled_amount"]) / amount).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)))
        out.append(row)
        free = [i for i in open_inv.values() if i["id"] not in used]
        unit = cur(r)
        if unit is None:
            units = {cur(i) for i in free}
            if len(units) > 1:
                row.update(status="review", why="the receipt names no currency and the unpaid invoices are in more than one: "
                           "take the currency from the bank line or the payment advice", candidates=[])
                continue
            pool = free          # one unit for everything that is open, or no invoice at all
        else:
            pool = [i for i in free if cur(i) == unit]
        payer = (r.get("customer") or "").strip().lower()
        narration = (r.get("narration") or "").lower()
        if payer:
            cands, basis = [i for i in pool if payer in names(i)], "customer on the receipt"
            if not cands:
                row.update(status="review", customer=r["customer"],
                           why="the receipt names a customer with no unpaid invoice in this currency", candidates=[])
                continue
        else:
            hinted = [i for i in pool if any(n in narration for n in names(i)) or (i.get("number") and i["number"].lower() in narration)]
            cands, basis = (hinted, "named in the narration") if hinted else (pool, "amount only")
        found = fits(amount, cands)
        if len(found) == 1:
            combo, how, gap, pct = found[0]
            used.update(i["id"] for i in combo)
            row.update(status="matched", invoices=[i["id"] for i in combo], customer=combo[0]["customer"], how=how,
                       difference=num(gap), withheld_percent=pct, matched_on=basis, named_in_narration=basis == "named in the narration")
        elif found:
            row.update(status="review", why="more than one invoice or set of invoices explains this amount",
                       candidates=[[i["id"] for i in c[0]] for c in found[:SHOWN]])
        elif basis != "amount only":
            # The payer is known and its invoices do not explain the amount. Another customer's
            # invoice of the same amount is shown as a lead, and never matched.
            others = fits(amount, [i for i in pool if i not in cands])
            row.update(status="review", customer=r.get("customer") or cands[0]["customer"],
                       why=f"the payer is known ({basis}) and its unpaid invoices do not explain this amount",
                       candidates=[[i["id"] for i in c[0]] for c in others[:SHOWN]])
        else:
            row.update(status="unmatched", why="no unpaid invoice fits this amount")
    return {"rows": out, "matched": sum(1 for r in out if r["status"] == "matched"),
            "review": sum(1 for r in out if r["status"] == "review"),
            "unmatched": sum(1 for r in out if r["status"] == "unmatched"),
            "still_open": [i for i in open_inv if i not in used]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["build", "spec", "aging", "receipts"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = {"build": build, "spec": spec, "aging": aging, "receipts": receipts}[a.command](data)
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
