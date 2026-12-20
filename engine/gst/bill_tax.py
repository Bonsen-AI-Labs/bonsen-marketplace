#!/usr/bin/env python3
"""The GST rate, the untaxed part and the round-off for one Indian vendor bill, so a model never works them out itself.

Python 3.9+, standard library only. Prints one JSON object.

    bill_tax.py [FILE]        (reads stdin when FILE is not given)

In:  {"gstin", "company_state": "NN", "subtotal", "tax_amount", "total"}   (the invoice's printed figures)
Out: {"overseas": false, "tax_kind": "cgst_sgst" | "igst", "rate", "source_state", "source_state_short",
      "remainder", "adjustment"}
  or {"overseas": true, "tax_kind": null}  for no GSTIN or one starting 99 (a supplier abroad): post untaxed.

- `tax_kind`: the GSTIN's state is the company's state: cgst_sgst, else igst. `source_state` is that 2-digit code
  (the invoice's own GSTIN: one supplier can bill from many states), `source_state_short` its 2-letter code.
- `rate`: the GST rate (0, 5, 12, 18, 28 or 40) whose tax on the subtotal is the printed tax, within 1.00 (0.1% on large bills).
- `remainder`: the part of the total with no GST (fees, charges): post it as a second line at the 0% tax of the same
  kind. 0 when there is none.
- `adjustment`: the round-off that makes the app's total equal the invoice's. The app works the tax out to the paisa
  on the subtotal (CGST and SGST each rounded, IGST once), while an invoice prints its own rounding. Always under 1.
Exit code 0, 1 when the figures fit no GST rate, 2 on bad input. Tests: tests/test_bill_tax.py.
"""

import argparse
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

CENT = Decimal("0.01")
RATES = (0, 5, 12, 18, 28, 40)
STATES = {"01": "JK", "02": "HP", "03": "PB", "04": "CH", "05": "UK", "06": "HR", "07": "DL", "08": "RJ", "09": "UP", "10": "BR",
          "11": "SK", "12": "AR", "13": "NL", "14": "MN", "15": "MZ", "16": "TR", "17": "ML", "18": "AS", "19": "WB", "20": "JH",
          "21": "OD", "22": "CG", "23": "MP", "24": "GJ", "26": "DN", "27": "MH", "29": "KA", "30": "GA", "31": "LD", "32": "KL",
          "33": "TN", "34": "PY", "35": "AN", "36": "TS", "37": "AP", "38": "LA"}


def money(v, what):
    if isinstance(v, bool) or v in (None, ""):
        raise ValueError(f"{what}: not an amount: {v!r}")
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise ValueError(f"{what}: not an amount: {v!r}")
    if not d.is_finite() or d < 0:
        raise ValueError(f"{what}: not a positive amount: {v!r}")
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def app_tax(subtotal, rate, kind):
    if kind == "cgst_sgst":
        return 2 * (subtotal * rate / 200).quantize(CENT, rounding=ROUND_HALF_UP)
    return (subtotal * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def pick(data):
    if not isinstance(data, dict):
        raise ValueError("the input must be a JSON object")
    gstin = str(data.get("gstin") or "").strip().upper()
    if not gstin or gstin.startswith("99"):
        return {"overseas": True, "tax_kind": None}
    if not re.fullmatch(r"\d{2}[0-9A-Z]{13}", gstin):
        raise ValueError(f"gstin must be 15 characters starting with two digits: {gstin!r}")
    home = str(data.get("company_state") or "")
    if not re.fullmatch(r"\d{2}", home):
        raise ValueError("company_state must be the 2-digit state code")
    subtotal, total = money(data.get("subtotal"), "subtotal"), money(data.get("total"), "total")
    if data.get("tax_amount") in (None, "") and abs(total - subtotal) > 1:
        raise ValueError("tax_amount is missing and the total is not the subtotal")
    tax = money(data.get("tax_amount") or 0, "tax_amount")
    rate = next((r for r in RATES if abs(subtotal * r / 100 - tax) <= max(1, subtotal / 1000)), None)
    if subtotal == 0 or rate is None:
        return {"ok": False, "reason": "no_rate", "detail": f"tax {tax} on {subtotal} is not a GST rate"}
    kind = "cgst_sgst" if gstin[:2] == home else "igst"
    remainder = total - subtotal - tax
    if remainder < -1:
        return {"ok": False, "reason": "total_short", "detail": f"total {total} is less than subtotal plus tax"}
    if remainder <= 1:
        remainder = Decimal("0.00")
    adjustment = total - subtotal - app_tax(subtotal, rate, kind) - remainder
    if abs(adjustment) >= 1:
        return {"ok": False, "reason": "no_rate", "detail": f"the app's total would be {abs(adjustment)} away from {total}"}
    return {"overseas": False, "tax_kind": kind, "rate": rate, "source_state": gstin[:2], "source_state_short": STATES.get(gstin[:2]),
            "remainder": str(remainder), "adjustment": str(adjustment)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", nargs="?")
    a = p.parse_args(argv)
    try:
        out = pick(json.loads(Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()))
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 1 if out.get("ok") is False else 0


if __name__ == "__main__":
    sys.exit(main())
