#!/usr/bin/env python3
"""A month's GST return workings for India (GSTR-3B, GSTR-1 summary, cash payable), so a model never sums tax itself.

Python 3.9+, standard library only. Prints one JSON object.

    returns.py [FILE]        (reads stdin when FILE is not given)

In:
    {"month": "YYYY-MM", "company_state": "NN",
     "sales":     [{"number", "date", "customer_gstin" (may be empty), "place_of_supply" ("NN" or "State (NN)"),
                    "taxable", "igst", "cgst", "sgst", "export": bool, "lut": bool}],
     "purchases": [{"number", "date", "vendor_gstin", "taxable", "igst", "cgst", "sgst",
                    "itc_eligible": bool (default true), "reverse_charge": bool}]}

Sales: an export is zero rated, 3.1(b) (EXPWOP under LUT with no IGST, else EXPWP). Other sales with tax are 3.1(a)
(B2B by GSTIN; with no GSTIN, B2CL when inter-state and over 1,00,000, else B2CS by place of supply); with no tax,
3.1(c). Purchases: reverse charge is 3.1(d) and its credit 4(A)(2) from an overseas supplier, else 4(A)(3). An
overseas supplier (no GSTIN, or one starting 99) carries no credit otherwise. Other credit is 4(A)(5). Credit with
`itc_eligible` false is reversed in 4(B)(1); 4(C) is 4(A) minus 4(B).

Payment: reverse-charge tax is paid in cash. The rest of the liability is set off with 4(C) credit: IGST credit
against IGST, then CGST, then SGST; CGST credit against CGST, then IGST; SGST credit against SGST, then IGST; never
CGST against SGST. GSTR-1 is due the 11th and GSTR-3B the 20th of the next month (monthly filers).

Out:
    {"month", "gstr3b": {"3.1(a)", "3.1(b)", "3.1(c)", "3.1(d)", "4(A)(2)", "4(A)(3)", "4(A)(5)", "4(B)(1)", "4(C)"},
     "gstr1": {"b2b": [{"gstin", "count", ...}], "b2cl": [...], "b2cs": [...], "expwop", "expwp", "nil"},
     "payment": {"liability", "credit", "set_off": [{"credit", "against", "amount"}], "rcm_cash", "cash", "carry_forward"},
     "due": {"gstr1", "gstr3b"}, "no_itc": [{"number", "reason"}], "checks": [{"number", "issue"}]}
Every tax block is {"taxable", "igst", "cgst", "sgst"} (credit blocks without taxable). Amounts are strings with 2
decimals. Exit code 0, or 2 on bad input. Tests: tests/test_gst_returns.py.
"""

import argparse
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

CENT = Decimal("0.01")
HEADS = ("igst", "cgst", "sgst")
B2CL_LIMIT = Decimal("100000")
SET_OFF = (("igst", ("igst", "cgst", "sgst")), ("cgst", ("cgst", "igst")), ("sgst", ("sgst", "igst")))


def money(v, what):
    if isinstance(v, bool):
        raise ValueError(f"{what}: not an amount: {v!r}")
    try:
        d = Decimal(str(v if v not in (None, "") else 0))
    except InvalidOperation:
        raise ValueError(f"{what}: not an amount: {v!r}")
    if not d.is_finite() or d < 0:
        raise ValueError(f"{what}: amounts must be finite and not negative (credit notes are not handled): {v!r}")
    return d.quantize(CENT)


def state(v, what):
    m = re.fullmatch(r"\s*(\d{2})\s*", str(v or "")) or re.search(r"\((\d{2})\)\s*$", str(v or ""))
    if not m:
        raise ValueError(f"{what}: place of supply must be 'NN' or 'State (NN)': {v!r}")
    return m.group(1)


def block(taxable=True):
    zero = Decimal("0.00")
    return {**({"taxable": zero} if taxable else {}), **{h: zero for h in HEADS}}


def add(into, doc):
    for k in ("taxable", *HEADS):
        if k in into:
            into[k] += doc[k]


def out(b):
    return {k: str(v) for k, v in b.items()}


def returns(data):
    if not isinstance(data, dict):
        raise ValueError("the input must be a JSON object")
    try:
        month = date.fromisoformat(f"{data.get('month')}-01")
    except ValueError:
        raise ValueError(f"month must be YYYY-MM: {data.get('month')!r}")
    home = state(data.get("company_state"), "company_state")
    r3b = {"3.1(a)": block(), "3.1(b)": block(), "3.1(c)": block(), "3.1(d)": block(),
           "4(A)(2)": block(False), "4(A)(3)": block(False), "4(A)(5)": block(False), "4(B)(1)": block(False)}
    b2b, b2cs, b2cl, no_itc, checks = {}, {}, [], [], []
    expwop, expwp, nil = {"count": 0, **block()}, {"count": 0, **block()}, {"count": 0, **block()}

    for i, s in enumerate(data.get("sales") or []):
        where = f"sales[{i}]"
        if not isinstance(s, dict):
            raise ValueError(f"{where}: must be an object")
        doc = {k: money(s.get(k), f"{where}.{k}") for k in ("taxable", *HEADS)}
        number, tax = str(s.get("number") or where), doc["igst"] + doc["cgst"] + doc["sgst"]
        if s.get("export"):
            add(r3b["3.1(b)"], doc)
            group = expwop if s.get("lut") else expwp
            group["count"] += 1
            add(group, doc)
            if s.get("lut") and tax:
                checks.append({"number": number, "issue": "an export under LUT carries no tax"})
            continue
        pos = state(s.get("place_of_supply"), f"{where}.place_of_supply")
        if (pos == home and doc["igst"]) or (pos != home and (doc["cgst"] or doc["sgst"])):
            checks.append({"number": number, "issue": f"place of supply {pos} needs {'CGST and SGST' if pos == home else 'IGST'}"})
        if not tax:
            add(r3b["3.1(c)"], doc)
            nil["count"] += 1
            add(nil, doc)
            continue
        add(r3b["3.1(a)"], doc)
        gstin = str(s.get("customer_gstin") or "").strip().upper()
        if gstin:
            row = b2b.setdefault(gstin, {"gstin": gstin, "count": 0, **block()})
            row["count"] += 1
            add(row, doc)
        elif pos != home and doc["taxable"] + tax > B2CL_LIMIT:
            b2cl.append({"number": number, "place_of_supply": pos, **out(doc)})
        else:
            add(b2cs.setdefault(pos, {"place_of_supply": pos, **block()}), doc)

    for i, p in enumerate(data.get("purchases") or []):
        where = f"purchases[{i}]"
        if not isinstance(p, dict):
            raise ValueError(f"{where}: must be an object")
        doc = {k: money(p.get(k), f"{where}.{k}") for k in ("taxable", *HEADS)}
        number, gstin = str(p.get("number") or where), str(p.get("vendor_gstin") or "").strip().upper()
        overseas = not gstin or gstin.startswith("99")
        if p.get("reverse_charge"):
            add(r3b["3.1(d)"], doc)
            row = "4(A)(2)" if overseas else "4(A)(3)"
        elif overseas:
            no_itc.append({"number": number, "reason": "overseas supplier without reverse charge"})
            continue
        else:
            row = "4(A)(5)"
        add(r3b[row], doc)
        if p.get("itc_eligible") is False:
            add(r3b["4(B)(1)"], doc)

    net = block(False)
    for row in ("4(A)(2)", "4(A)(3)", "4(A)(5)"):
        add(net, r3b[row])
    net = {h: net[h] - r3b["4(B)(1)"][h] for h in HEADS}
    r3b["4(C)"] = net

    liability = {h: r3b["3.1(a)"][h] + r3b["3.1(b)"][h] for h in HEADS}
    left, credit, used = dict(liability), dict(net), []
    for c, targets in SET_OFF:
        for t in targets:
            amount = min(credit[c], left[t])
            if amount > 0:
                credit[c] -= amount
                left[t] -= amount
                used.append({"credit": c, "against": t, "amount": str(amount)})
    rcm = {h: r3b["3.1(d)"][h] for h in HEADS}
    cash = {h: left[h] + rcm[h] for h in HEADS}
    nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    strip = lambda d: {k: (str(v) if isinstance(v, Decimal) else v) for k, v in d.items()}  # noqa: E731
    return {
        "month": f"{month:%Y-%m}",
        "gstr3b": {k: out(v) for k, v in r3b.items()},
        "gstr1": {"b2b": [strip(v) for _, v in sorted(b2b.items())], "b2cl": b2cl, "b2cs": [strip(v) for _, v in sorted(b2cs.items())],
                  "expwop": strip(expwop), "expwp": strip(expwp), "nil": strip(nil)},
        "payment": {"liability": out(liability), "credit": out(net), "set_off": used, "rcm_cash": out(rcm),
                    "cash": {**out(cash), "total": str(sum(cash.values(), Decimal("0.00")))}, "carry_forward": out(credit)},
        "due": {"gstr1": nxt.replace(day=11).isoformat(), "gstr3b": nxt.replace(day=20).isoformat()},
        "no_itc": no_itc,
        "checks": checks,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", nargs="?")
    a = p.parse_args(argv)
    try:
        result = returns(json.loads(Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()))
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
