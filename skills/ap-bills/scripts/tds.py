#!/usr/bin/env python3
"""Tax withheld on vendor payments (TDS and the like): per bill, and the month's deposit.

Python 3.9+, standard library only. JSON in, JSON out. Every rate, code and threshold comes
from the table in the input (a country pack, or the company's own), so no rule is built in.

    tds.py bills   --in input.json [--out result.json]
    tds.py deposit --in input.json [--out result.json]

`bills` input:
  {
    "table": { ... },                      # engine/packs/<country>/..._tds.json
    "rounding": "paise" | "rupee" | "rupee_up",        # default paise
    "bills": [{"id", "vendor", "date": "2026-11-14", "kind": "professional" | ... | "none",
               "amount": 59000, "tax_in_amount": 9000}],   # tax_in_amount: GST shown apart on the invoice
    "history": [{"vendor", "kind", "date": "2026-11-03", "amount", "tax_in_amount", "withheld": true}],
                                           # the vendor's earlier bills of this tax year. `date` counts the bill
                                           # into its month's total, so a later run gives the same tax as one run.
    "vendors": {"<vendor>": {
        "payee_type": "individual_huf" | "other", "has_tax_id": true, "resident": true,
        "paid_this_year": {"professional": 40000},     # before these bills, same tax year, before GST (in place of `history`)
        "withheld_base_this_year": {"professional": 0},   # how much of that already had tax withheld
        "lower_certificate": {"rate": 0.01, "valid_from": "2026-04-01", "valid_to": "2027-03-31",
                              "limit": 5000000, "used": 1200000, "kinds": ["rent_property"]}}}
  }

Each row gives `tax` (the exact amount to withhold on the bill), `taxable_base` (the part of the bill it
is worked out on) and `whole_bill`. When `whole_bill` is false, the rate applied to the whole bill gives
another amount: post the `tax` amount itself, never only the rate.

Thresholds (each optional, the payment is taxed when any one is passed):
  single    one bill above this amount
  annual    the vendor's total for the tax year above this amount; the first time it is passed,
            the tax on the earlier untaxed bills of the year is also due ("catch_up")
  monthly   the vendor's total for the calendar month above this amount
  on_excess_only   with annual: tax only the part above the threshold

`deposit` input: {"table", "month": "2026-11", "salary": {"code", "tax"},
                  "lines": [{"code", "base", "tax", "vendor", "rate", "tax_id", "payee_type"}],   # last four optional
  One row per code (and payee_type, when the challan is split by it). `checks` flag, never fail: a tax more than
  1.00 away from base x rate, and an empty tax_id.
                  
"books_payable": 32800}        # optional: what the books show as withheld and unpaid for the month
  `salary.tax` is the tax withheld in the payroll that was posted for the month, never a draft figure. A
  company with employees whose payroll for the month is not posted yet gives `"salary_pending": true` and no
  `salary`: the result is then `final: false`, with a note, and is not the amount to deposit.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_tds.py.
"""

import argparse
import json
import sys
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)


class BadInput(Exception):
    pass


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def num(x):
    x = x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(x) if x == x.to_integral_value() else float(x)


def round_tax(x, mode):
    if mode == "rupee":
        return x.quantize(Decimal(1), rounding=ROUND_HALF_UP)
    if mode == "rupee_up":
        return x.quantize(Decimal(1), rounding=ROUND_CEILING)
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def certificate_rate(cert, kind, when, base):
    """The lower rate, or None with the reason it does not apply."""
    if not cert:
        return None, None
    if cert.get("kinds") and kind not in cert["kinds"]:
        return None, None
    if not (cert.get("valid_from", "0000") <= when <= cert.get("valid_to", "9999")):
        return None, "lower-rate certificate is not valid on the bill date"
    if cert.get("limit") is not None and D(cert.get("used")) + base > D(cert["limit"]):
        return None, "lower-rate certificate limit is used up"
    return D(cert["rate"]), None


def bills(data):
    table = data["table"]
    kinds = table["kinds"]
    mode = data.get("rounding", "paise")
    vendors = data.get("vendors") or {}
    paid, withheld_base, month_total, cert_used = {}, {}, {}, {}
    undated = set()   # (vendor, kind) with an earlier bill that has no date: its month is not known
    for h in data.get("history") or []:
        key = (h["vendor"], h.get("kind") or "none")
        base = D(h["amount"]) - D(h.get("tax_in_amount"))
        paid[key] = paid.get(key, ZERO) + base
        withheld_base[key] = withheld_base.get(key, ZERO) + (base if h.get("withheld") else ZERO)
        if h.get("date"):
            mkey = (*key, str(h["date"])[:7])
            month_total[mkey] = month_total.get(mkey, ZERO) + base
        else:
            undated.add(key)
    rows = []
    for b in sorted(data["bills"], key=lambda x: (x["date"], str(x["id"]))):
        v = vendors.get(b["vendor"]) or {}
        kind = b.get("kind") or "none"
        base = D(b["amount"]) - D(b.get("tax_in_amount"))
        row = {"id": b["id"], "vendor": b["vendor"], "date": b["date"], "kind": kind, "base": num(base),
               "code": None, "rate": 0, "taxable_base": 0, "whole_bill": True, "tax": 0, "catch_up": 0,
               "reason": "", "review": False, "notes": []}
        rows.append(row)
        if kind == "none":
            row["reason"] = "no tax to withhold on this kind of payment"
            continue
        if kind not in kinds:
            raise BadInput(f"bill {b['id']}: kind {kind!r} is not in the table")
        if v.get("resident") is False:
            row.update(review=True, reason="payee is not resident: the rate depends on the treaty. A person must decide.")
            continue
        k = kinds[kind]
        payee = v.get("payee_type")
        if payee not in ("individual_huf", "other"):
            row.update(review=True, reason="vendor's payee type is not known (individual_huf or other)")
            continue
        key = (b["vendor"], kind)
        before = paid.get(key, D((v.get("paid_this_year") or {}).get(kind)))
        base_done = withheld_base.get(key, D((v.get("withheld_base_this_year") or {}).get(kind)))
        mkey = (b["vendor"], kind, b["date"][:7])
        m_before = month_total.get(mkey, ZERO)
        th = k.get("threshold") or {}
        passed, why = (not th or not any(t in th for t in ("single", "annual", "monthly"))), "no threshold for this kind"
        taxable = base
        catch_up_base = ZERO
        if "single" in th and base > D(th["single"]):
            passed, why = True, f"one bill above {th['single']}"
        if "monthly" in th and m_before + base > D(th["monthly"]):
            passed, why = True, f"month total above {th['monthly']}"
        if "annual" in th and before + base > D(th["annual"]):
            passed, why = True, f"year total above {th['annual']}"
            if th.get("on_excess_only"):
                taxable = min(base, before + base - D(th["annual"]))
            else:
                catch_up_base = max(ZERO, before - base_done)
        paid[key] = before + base
        month_total[mkey] = m_before + base
        if "monthly" in th and key in undated:
            row["review"] = True
            row["notes"].append("an earlier bill of this vendor has no date: the month total may be too low")
        if not passed:
            row["reason"] = "below the threshold"
            continue
        rate = D(k["rate"][payee])
        row["code"] = k["code"][payee]
        cert, cert_note = certificate_rate(v.get("lower_certificate"), kind, b["date"],
                                           cert_used.get(b["vendor"], ZERO) + taxable)
        if cert_note:
            row["notes"].append(cert_note)
            row["review"] = True
        if cert is not None:
            rate = cert
            cert_used[b["vendor"]] = cert_used.get(b["vendor"], ZERO) + taxable
            why += "; lower-rate certificate"
        elif v.get("has_tax_id") is False:
            rate = max(rate, D(k.get("no_pan_rate", 20)))
            why += "; vendor has no tax id, higher rate"
        elif "has_tax_id" not in v:
            row["notes"].append("vendor's tax id was not checked")
        row["rate"] = float(rate)
        row["tax"] = num(round_tax(taxable * rate / 100, mode))
        row["taxable_base"] = num(taxable)
        if taxable != base:
            row["whole_bill"] = False
            row["notes"].append(f"tax on {num(taxable)}, the part above the threshold: the amount to post is {row['tax']}, "
                                "not the rate on the whole bill")
        if catch_up_base > 0:
            row["catch_up"] = num(round_tax(catch_up_base * rate / 100, mode))
            row["review"] = True
            row["notes"].append(f"year threshold passed with this bill: tax on {num(catch_up_base)} of earlier bills is also due")
        # Only what this bill covers counts as covered: its own taxed part, and the earlier bills in its catch-up.
        # An earlier bill below the limits stays uncovered until the year threshold brings it in.
        withheld_base[key] = base_done + taxable + catch_up_base
        row["reason"] = why
    total = sum((D(r["tax"]) + D(r["catch_up"]) for r in rows), ZERO)
    by_code = {}
    for r in rows:
        if r["code"]:
            c = by_code.setdefault(r["code"], {"code": r["code"], "bills": 0, "base": ZERO, "tax": ZERO})
            c["bills"] += 1
            c["base"] += D(r["base"])
            c["tax"] += D(r["tax"]) + D(r["catch_up"])
    return {"rows": rows, "total_tax": num(total),
            "by_code": [{**c, "base": num(c["base"]), "tax": num(c["tax"])} for c in sorted(by_code.values(), key=lambda c: c["code"])],
            "review": [r["id"] for r in rows if r["review"]], "table_as_of": table.get("as_of")}


def deposit(data):
    table, month = data["table"], data["month"]
    y, m = (int(p) for p in month.split("-"))
    dep = table.get("deposit") or {}
    if dep.get("year_end_month") == m and dep.get("year_end_due"):
        mm, dd = (int(p) for p in dep["year_end_due"].split("-"))
        due = date(y if mm > m else y + 1, mm, dd)
    else:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        due = date(ny, nm, int(dep.get("day_next_month", 7)))
    by_code, checks = {}, []
    for line in data.get("lines") or []:
        payee = line.get("payee_type")
        c = by_code.setdefault((line["code"], payee), {"code": line["code"], **({"payee_type": payee} if payee else {}), "base": ZERO, "tax": ZERO})
        c["base"] += D(line.get("base"))
        c["tax"] += D(line["tax"])
        who = line.get("vendor") or line["code"]
        if line.get("rate") not in (None, "") and abs(D(line.get("base")) * D(line["rate"]) / 100 - D(line["tax"])) > 1:
            checks.append({"who": who, "code": line["code"], "issue": "amount_mismatch",
                           "detail": f"tax {line['tax']} but {line['rate']}% of {line.get('base')} is {num(D(line.get('base')) * D(line['rate']) / 100)}"})
        if "tax_id" in line and not line["tax_id"]:
            checks.append({"who": who, "code": line["code"], "issue": "no_tax_id", "detail": "no tax id: the higher rate may apply"})
    sal = data.get("salary")
    pending = bool(data.get("salary_pending"))
    if pending and sal:
        raise BadInput("give salary, or salary_pending, not both")
    if sal and D(sal.get("tax")):
        c = by_code.setdefault((sal["code"], None), {"code": sal["code"], "base": ZERO, "tax": ZERO})
        c["base"] += D(sal.get("base"))
        c["tax"] += D(sal["tax"])
    rows = [{**c, "base": num(c["base"]), "tax": num(c["tax"])} for c in sorted(by_code.values(), key=lambda c: (c["code"], c.get("payee_type") or ""))]
    start = int(table.get("year_start_month", 4))
    quarter = ((m - start) % 12) // 3 + 1
    total = sum((D(r["tax"]) for r in rows), ZERO)
    books = {} if data.get("books_payable") is None else {
        "books_payable": num(D(data["books_payable"])), "difference": num(D(data["books_payable"]) - total),
        "agrees_with_books": D(data["books_payable"]) == total}
    return {"month": month, "due_date": due.isoformat(), "by_code": rows, **books,
            "final": not pending, "checks": checks,
            "notes": ["the month's payroll is not posted: tax withheld on salaries is not in this total. Post the payroll, then run this again"] if pending else [],
            "total": num(total), "quarter": f"Q{quarter}",
            "return_due": (table.get("returns") or {}).get("due", {}).get(f"Q{quarter}")}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["bills", "deposit"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = bills(data) if a.command == "bills" else deposit(data)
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
