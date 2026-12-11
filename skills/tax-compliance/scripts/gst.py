#!/usr/bin/env python3
"""GST (or any invoice-credit VAT): match input credit to the tax portal, and work out the return.

Python 3.9+, standard library only. JSON in, JSON out.

    gst.py match  --in input.json    purchase register against the portal's supplier-filed data
    gst.py return --in input.json    outward tax, input credit, set-off and cash to pay

`match` input:
  {"tolerance": 1.00,
   "books":  [{"id", "supplier_tax_id", "supplier", "invoice_number", "date", "taxable", "igst", "cgst", "sgst"}],
   "portal": [{"supplier_tax_id", "supplier", "invoice_number", "date", "taxable", "igst", "cgst", "sgst"}]}

Results per invoice: matched, amount_mismatch, probable (same supplier and tax, another invoice
number), books_only (credit not yet available: the supplier has not filed), portal_only
(an invoice the books do not have).

`return` input:
  {"outward": [{"number", "customer_tax_id", "kind": "b2b" | "b2c" | "export" | "exempt",
                "hsn", "taxable", "rate", "igst", "cgst", "sgst"}],
   "credit":  {"igst": 0, "cgst": 0, "sgst": 0},               # eligible credit of the month (matched rows)
   "opening_credit": {"igst": 0, "cgst": 0, "sgst": 0},        # credit ledger brought forward
   "opening_outward_excess": {"igst": 0, "cgst": 0, "sgst": 0},   # last period's `outward_excess_carried_forward`
   "reverse_charge": {"igst": 0, "cgst": 0, "sgst": 0}}        # paid in cash, then claimed as credit

Set-off order: IGST credit pays IGST, then CGST, then SGST. CGST credit pays CGST, then IGST.
SGST credit pays SGST, then IGST. CGST and SGST credit never pay each other.

Sales credit notes can make the outward tax of a head negative. That is never input credit: the
tax due for the head is 0, the excess is carried to the next period as `outward_excess_carried_forward`
(it lowers that period's outward tax), and the period is listed in `problems` for a person to confirm.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_gst.py.
"""

import argparse
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)
HEADS = ("igst", "cgst", "sgst")


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def num(x):
    x = x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(x) if x == x.to_integral_value() else float(x)


def norm_no(s):
    """Invoice numbers differ in case, separators and leading zeros between a bill and the portal."""
    s = re.sub(r"[^A-Z0-9]", "", str(s).upper())
    return s.lstrip("0") or "0"


def tax_of(r):
    return sum((D(r.get(h)) for h in HEADS), ZERO)


def match(data):
    tol = D(data.get("tolerance", 1))
    portal = {}
    for i, r in enumerate(data["portal"]):
        portal.setdefault((str(r["supplier_tax_id"]).upper(), norm_no(r["invoice_number"])), []).append(i)
    used, rows = set(), []
    leftovers = []
    for b in data["books"]:
        key = (str(b.get("supplier_tax_id") or "").upper(), norm_no(b["invoice_number"]))
        hit = next((i for i in portal.get(key, []) if i not in used), None)
        row = {"id": b.get("id"), "supplier": b.get("supplier"), "supplier_tax_id": key[0], "invoice_number": b["invoice_number"],
               "date": b.get("date"), "books_taxable": num(D(b.get("taxable"))), "books_tax": num(tax_of(b))}
        if hit is None:
            leftovers.append((b, row))
            continue
        used.add(hit)
        p = data["portal"][hit]
        diffs = {h: num(D(b.get(h)) - D(p.get(h))) for h in HEADS if abs(D(b.get(h)) - D(p.get(h))) > tol}
        if abs(D(b.get("taxable")) - D(p.get("taxable"))) > tol:
            diffs["taxable"] = num(D(b.get("taxable")) - D(p.get("taxable")))
        row.update(portal_taxable=num(D(p.get("taxable"))), portal_tax=num(tax_of(p)),
                   status="amount_mismatch" if diffs else "matched", difference=diffs)
        rows.append(row)
    for b, row in leftovers:
        key = row["supplier_tax_id"]
        near = next((i for i, p in enumerate(data["portal"]) if i not in used and str(p["supplier_tax_id"]).upper() == key
                     and key and abs(tax_of(p) - tax_of(b)) <= tol and abs(D(p.get("taxable")) - D(b.get("taxable"))) <= tol), None)
        if near is not None:
            used.add(near)
            p = data["portal"][near]
            row.update(status="probable", portal_invoice_number=p["invoice_number"], portal_taxable=num(D(p.get("taxable"))), portal_tax=num(tax_of(p)),
                       why="same supplier and amounts, another invoice number")
        else:
            row.update(status="books_only", why="not in the portal data: the supplier has not filed it, or filed it under another tax id" if key else "the bill has no supplier tax id")
        rows.append(row)
    for i, p in enumerate(data["portal"]):
        if i not in used:
            rows.append({"id": None, "supplier": p.get("supplier"), "supplier_tax_id": str(p["supplier_tax_id"]).upper(),
                         "invoice_number": p["invoice_number"], "date": p.get("date"), "portal_taxable": num(D(p.get("taxable"))),
                         "portal_tax": num(tax_of(p)), "status": "portal_only", "why": "in the portal data, not in the books: a missing bill, or not this company's"})
    books_by_id = {b.get("id"): b for b in data["books"]}

    def credit(status):
        out = {h: ZERO for h in HEADS}
        for r in rows:
            if r["status"] == status and r.get("id") in books_by_id:
                for h in HEADS:
                    out[h] += D(books_by_id[r["id"]].get(h))
        return {h: num(v) for h, v in out.items()}

    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    mismatch, probable = credit("amount_mismatch"), credit("probable")
    return {"rows": rows, "counts": counts, "credit_matched": credit("matched"), "credit_at_risk": credit("books_only"),
            "credit_to_check": {h: num(D(mismatch[h]) + D(probable[h])) for h in HEADS},
            "portal_only_tax": num(sum((D(r["portal_tax"]) for r in rows if r["status"] == "portal_only"), ZERO))}


def gst_return(data):
    out_tax = {h: ZERO for h in HEADS}
    kinds, hsn, b2b = {}, {}, {}
    for r in data.get("outward") or []:
        kind = r.get("kind", "b2b")
        k = kinds.setdefault(kind, {"invoices": 0, "taxable": ZERO, "tax": ZERO})
        k["invoices"] += 1
        k["taxable"] += D(r.get("taxable"))
        k["tax"] += tax_of(r)
        for h in HEADS:
            out_tax[h] += D(r.get(h))
        hk = (str(r.get("hsn") or ""), str(r.get("rate") or 0))
        s = hsn.setdefault(hk, {"hsn": hk[0], "rate": float(D(r.get("rate"))), "taxable": ZERO, **{h: ZERO for h in HEADS}})
        s["taxable"] += D(r.get("taxable"))
        for h in HEADS:
            s[h] += D(r.get(h))
        if kind == "b2b":
            c = b2b.setdefault(str(r.get("customer_tax_id") or ""), {"customer_tax_id": str(r.get("customer_tax_id") or ""), "invoices": 0, "taxable": ZERO, "tax": ZERO})
            c["invoices"] += 1
            c["taxable"] += D(r.get("taxable"))
            c["tax"] += tax_of(r)
    rc = {h: D((data.get("reverse_charge") or {}).get(h)) for h in HEADS}
    credit = {h: D((data.get("opening_credit") or {}).get(h)) + D((data.get("credit") or {}).get(h)) + rc[h] for h in HEADS}
    problems = []
    opening_excess = {h: D((data.get("opening_outward_excess") or {}).get(h)) for h in HEADS}
    for name, values in (("input credit", credit), ("reverse charge", rc), ("opening outward excess", opening_excess)):
        for h in HEADS:
            if values[h] < 0:
                raise ValueError(f"{name} for {h} is negative ({num(values[h])}): a person must correct the input")
    # Outward tax after the excess brought forward. Below zero it is carried on, never used as credit.
    net_out = {h: out_tax[h] - opening_excess[h] for h in HEADS}
    due = {h: max(ZERO, v) for h, v in net_out.items()}
    excess = {h: max(ZERO, -v) for h, v in net_out.items()}
    for h in HEADS:
        if excess[h] > 0:
            problems.append(f"{h}: credit notes are {num(excess[h])} more than the sales tax of the period. "
                            f"Nothing is due for {h}, and {num(excess[h])} is carried forward to lower the next period's outward tax. "
                            "It is not input credit. A person must confirm how the portal treats it.")
    used = {h: {t: ZERO for t in HEADS} for h in HEADS}
    due_before = dict(due)
    for src, targets in (("igst", ("igst", "cgst", "sgst")), ("cgst", ("cgst", "igst")), ("sgst", ("sgst", "igst"))):
        for t in targets:
            x = min(credit[src], due[t])
            credit[src] -= x
            due[t] -= x
            used[src][t] = x
    missing = [r.get("number") for r in data.get("outward") or [] if r.get("kind", "b2b") == "b2b" and not r.get("customer_tax_id")]
    return {
        "outward_tax": {h: num(v) for h, v in out_tax.items()},
        "by_kind": {k: {"invoices": v["invoices"], "taxable": num(v["taxable"]), "tax": num(v["tax"])} for k, v in kinds.items()},
        "by_customer": [{**c, "taxable": num(c["taxable"]), "tax": num(c["tax"])} for c in b2b.values()],
        "by_hsn": [{**s, "taxable": num(s["taxable"]), **{h: num(s[h]) for h in HEADS}} for s in sorted(hsn.values(), key=lambda s: (s["hsn"], s["rate"]))],
        "credit_used": {src: {t: num(v) for t, v in row.items()} for src, row in used.items()},
        "cash_to_pay": {**{h: num(v) for h, v in due.items()}, "reverse_charge": num(sum(rc.values(), ZERO)),
                        "total": num(sum(due.values(), ZERO) + sum(rc.values(), ZERO))},
        "credit_carried_forward": {h: num(v) for h, v in credit.items()},
        "outward_tax_after_excess": {h: num(v) for h, v in due_before.items()},
        "outward_excess_carried_forward": {h: num(v) for h, v in excess.items()},
        "problems": problems + [f"b2b invoice {n} has no customer tax id" for n in missing],
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["match", "return"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = match(data) if a.command == "match" else gst_return(data)
    except (KeyError, ValueError, ArithmeticError, OSError) as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
        return 1
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
