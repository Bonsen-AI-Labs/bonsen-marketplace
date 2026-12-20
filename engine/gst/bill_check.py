#!/usr/bin/env python3
"""Tax mode and total check for one vendor bill, so a model never adds money itself.

Python 3.9+, standard library only. Prints one JSON object.

    bill_check.py --invoice FILE [--bill-total AMOUNT]

FILE is a JSON object: {"subtotal", "tax_amount", "total", "adjustment", "lines": [amount, ...]}.
`lines` are the billed lines' amounts as printed, without any rounding line; each must be a number.
`adjustment` is the signed rounding line (0 or missing when none). A missing `tax_amount` counts as 0.
Amounts are in the invoice's currency; the 1.00 tolerance is meant for INR-sized amounts.

Optional state check, when the object also has `vendor_gstin`, `place_of_supply` ("State (NN)" or "NN")
and `tax_kind` (`cgst_sgst` or `igst`): the first two digits of the GSTIN are the vendor's state. Same
state as the place of supply means CGST and SGST, else IGST; `tax_kind_ok` is false when the printed kind
disagrees, and so is `ok`.

TDS, when the object has `tds_rate` (percent, the TDS tax on the bill): the app works the TDS out on the subtotal and
its bill total is net of it, so `tds` is subtotal x rate / 100 and --bill-total is checked against total minus `tds`.

`tax_mode` is `exclusive` when the lines add up to the taxable value and tax is added on top,
`inclusive` when the lines already add up to the total, else `unclear`. With --bill-total, `ok`
is true only when the mode is clear and the bill's total is within 1.00 of the invoice's total.
Exit code 0 when ok, 1 when not, 2 on bad input. Tests: tests/test_bill_check.py.
"""

import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

TOLERANCE = Decimal("1.00")


def num(v):
    """A finite amount. NaN, Infinity and booleans are bad input (the sign is judged in check())."""
    if isinstance(v, bool):
        raise ValueError(f"not a number: {v!r}")
    try:
        d = Decimal(str(v if v is not None else 0))
    except InvalidOperation:
        raise ValueError(f"not a number: {v!r}")
    if not d.is_finite():
        raise ValueError(f"not a finite number: {v!r}")
    return d


def state_kind(gstin, place_of_supply):
    """cgst_sgst when the vendor's state (the GSTIN's first two digits) is the place of supply, else igst."""
    g = str(gstin).strip()
    m = re.search(r"\((\d{2})\)\s*$", str(place_of_supply)) or re.fullmatch(r"\s*(\d{2})\s*", str(place_of_supply))
    if not re.fullmatch(r"\d{2}[0-9A-Za-z]{13}", g) or not m:
        raise ValueError("vendor_gstin must be 15 characters starting with two digits and place_of_supply must be 'State (NN)' or 'NN'")
    return "cgst_sgst" if g[:2] == m.group(1) else "igst"


def check(invoice, bill_total=None):
    if not isinstance(invoice, dict):
        raise ValueError("the invoice must be a JSON object")
    if not isinstance(invoice.get("lines"), list) or any(x is None for x in invoice["lines"]):
        raise ValueError("lines must be a list of amounts")
    lines = sum((num(x) for x in invoice["lines"]), Decimal(0))
    subtotal, tax = num(invoice.get("subtotal")), num(invoice.get("tax_amount"))
    total, adjustment = num(invoice["total"]), num(invoice.get("adjustment"))  # adjustment is signed (a rounding line)
    if min(lines, subtotal, tax, total) < 0:
        raise ValueError("negative amounts: a credit note is not checked as a bill")
    close = lambda a, b: abs(a - b) <= TOLERANCE  # noqa: E731
    if close(lines, subtotal) and close(lines + tax + adjustment, total):
        mode = "exclusive"
    elif close(lines + adjustment, total):
        mode = "inclusive"
    else:
        mode = "unclear"
    out = {"tax_mode": mode, "lines_total": str(lines), "ok": mode != "unclear"}
    if all(invoice.get(k) for k in ("vendor_gstin", "place_of_supply", "tax_kind")):
        expected = state_kind(invoice["vendor_gstin"], invoice["place_of_supply"])
        out.update(expected_tax_kind=expected, tax_kind_ok=invoice["tax_kind"] == expected)
        out["ok"] = out["ok"] and out["tax_kind_ok"]
    tds = Decimal(0)
    if invoice.get("tds_rate") not in (None, "", 0):
        rate = num(invoice["tds_rate"])
        if not 0 < rate < 100:
            raise ValueError("tds_rate is a percent between 0 and 100")
        tds = (subtotal * rate / 100).quantize(Decimal("0.01"))
        out.update(tds=str(tds), expected_bill_total=str(total - tds))
    if bill_total is not None:
        diff = num(bill_total) - (total - tds)
        out.update(difference=str(diff), ok=out["ok"] and abs(diff) <= TOLERANCE)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--invoice", required=True)
    p.add_argument("--bill-total")
    a = p.parse_args(argv)
    try:
        out = check(json.loads(Path(a.invoice).read_text(encoding="utf-8")), a.bill_total)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
