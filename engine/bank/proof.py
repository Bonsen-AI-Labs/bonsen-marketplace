#!/usr/bin/env python3
"""The bank reconciliation proof (reconcile mode, Step 4), so a model never adds the balances itself.

Python 3.9+, standard library only. Prints one JSON object.

    proof.py [FILE]        (reads stdin when FILE is not given)

In:
    {"statement_opening", "statement_closing", "books_balance",
     "lines": [{"amount" (positive), "direction": "in" | "out"}],
     "open_items": [{"id", "type", "amount"}]}

`type` decides the side and the sign:
    deposit_in_transit   bank  +      credit_not_booked   books  +   (interest, refunds)
    outstanding_payment  bank  -      charge_not_booked   books  -   (fees, markup)
    bank_error           bank  ±      book_error          books  ±   (amount signed: + adds)
Every other amount is positive.

Out:
    {"statement": {"opening", "in", "out", "expected_closing", "closing", "difference"},
     "adjusted_bank", "adjusted_books", "difference", "ok"}
`ok` is true only when the statement's lines add up to its closing balance and the adjusted balances are equal.
Exit code 0 when ok, 1 when not, 2 on bad input. Tests: tests/test_proof.py.
"""

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

CENT = Decimal("0.01")
TYPES = {  # type: (side, sign); sign 0 means the amount carries its own sign
    "deposit_in_transit": ("bank", 1), "outstanding_payment": ("bank", -1), "bank_error": ("bank", 0),
    "credit_not_booked": ("books", 1), "charge_not_booked": ("books", -1), "book_error": ("books", 0),
}


def money(v, what):
    if isinstance(v, bool) or v is None:
        raise ValueError(f"{what}: not an amount: {v!r}")
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise ValueError(f"{what}: not an amount: {v!r}")
    if not d.is_finite():
        raise ValueError(f"{what}: not a finite amount: {v!r}")
    return d.quantize(CENT)


def prove(data):
    if not isinstance(data, dict):
        raise ValueError("the input must be a JSON object")
    opening, closing = money(data.get("statement_opening"), "statement_opening"), money(data.get("statement_closing"), "statement_closing")
    books = money(data.get("books_balance"), "books_balance")
    flows = {"in": Decimal("0.00"), "out": Decimal("0.00")}
    for i, ln in enumerate(data.get("lines") or []):
        if not isinstance(ln, dict) or ln.get("direction") not in flows:
            raise ValueError(f"lines[{i}]: direction must be in or out")
        amount = money(ln.get("amount"), f"lines[{i}]")
        if amount <= 0:
            raise ValueError(f"lines[{i}]: amount must be positive")
        flows[ln["direction"]] += amount
    adjusted = {"bank": closing, "books": books}
    for i, it in enumerate(data.get("open_items") or []):
        if not isinstance(it, dict) or it.get("type") not in TYPES:
            raise ValueError(f"open_items[{i}]: type must be one of {', '.join(TYPES)}")
        side, sign = TYPES[it["type"]]
        amount = money(it.get("amount"), f"open_items[{i}]")
        if sign and amount <= 0:
            raise ValueError(f"open_items[{i}]: amount must be positive for {it['type']}")
        adjusted[side] += amount * (sign or 1)
    expected = opening + flows["in"] - flows["out"]
    difference = adjusted["bank"] - adjusted["books"]
    return {
        "statement": {"opening": str(opening), "in": str(flows["in"]), "out": str(flows["out"]),
                      "expected_closing": str(expected), "closing": str(closing), "difference": str(closing - expected)},
        "adjusted_bank": str(adjusted["bank"]), "adjusted_books": str(adjusted["books"]), "difference": str(difference),
        "ok": closing == expected and difference == 0,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", nargs="?")
    a = p.parse_args(argv)
    try:
        out = prove(json.loads(Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()))
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
