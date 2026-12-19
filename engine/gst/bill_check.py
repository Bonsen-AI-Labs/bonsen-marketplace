#!/usr/bin/env python3
"""Tax mode and total check for one vendor bill, so a model never adds money itself.

Python 3.9+, standard library only. Prints one JSON object.

    bill_check.py --invoice FILE [--bill-total AMOUNT]

FILE is JSON: {"subtotal", "tax_amount", "total", "adjustment", "lines": [amount, ...]}.
`lines` are the billed lines' amounts as printed, without any rounding line. `adjustment` is the
signed rounding line (0 or missing when none). A missing `tax_amount` counts as 0.

`tax_mode` is `exclusive` when the lines add up to the taxable value and tax is added on top,
`inclusive` when the lines already add up to the total, else `unclear`. With --bill-total, `ok`
is true only when the mode is clear and the bill's total is within 1.00 of the invoice's total.
Exit code 0 when ok, 1 when not, 2 on bad input. Tests: tests/test_bill_check.py.
"""

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

TOLERANCE = Decimal("1.00")


def num(v):
    """A finite, non-negative amount. NaN and Infinity are bad input; a negative amount is a credit note, not a bill."""
    if isinstance(v, bool):
        raise ValueError(f"not a number: {v!r}")
    try:
        d = Decimal(str(v if v is not None else 0))
    except InvalidOperation:
        raise ValueError(f"not a number: {v!r}")
    if not d.is_finite():
        raise ValueError(f"not a finite number: {v!r}")
    return d


def check(invoice, bill_total=None):
    if not isinstance(invoice.get("lines"), list):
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
    if bill_total is not None:
        diff = num(bill_total) - total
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
