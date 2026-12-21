#!/usr/bin/env python3
"""One vendor bill's key, GST split and total check, so a model never composes a key or adds money.

Python 3.9+, standard library only. Each command prints one JSON object.

    bill.py key --bill-number NO (--gstin GSTIN | --vendor NAME)
    bill.py gst [FILE]                       (India; reads stdin when FILE is not given)
    bill.py check --invoice FILE [--bill-total AMOUNT]

key: the duplicate guard for every write. A bill's key is `<vendor part>-<bill number>`, at most 40 characters,
  lower case, other characters folded to "-". The vendor part is the GSTIN, or `n` + 8 hex of the SHA-256 of the
  normalised name. A long bill number is cut and ends in 8 hex of its own hash. Also prints `vendor_key`,
  `pdf_key` and `reference_number` (`fo-<key>`).
gst: in {"gstin", "company_state": "NN", "subtotal", "tax_amount", "total"} (as printed). Out: `tax_kind`
  (cgst_sgst when the GSTIN's state is the company's, else igst), `rate` (0/5/12/18/28/40, within 1.00 or 0.1%),
  `source_state`, `remainder` (untaxed part: a second line at 0%), `adjustment` (round-off, always under 1).
  No GSTIN, or one starting 99: {"overseas": true}. Exit 1 when no rate fits.
check: in {"subtotal", "tax_amount", "total", "adjustment", "lines": [amount, ...]}, optional `vendor_gstin`,
  `place_of_supply`, `tax_kind` (state check) and `tds_rate` (percent; the app's total is net of TDS on the
  subtotal). Out: `tax_mode` exclusive | inclusive | unclear, `ok`; with --bill-total, `ok` also needs the app's
  total within 1.00 of the expected one. Exit 1 when not ok.
Exit 2 on bad input. Tests: tests/test_bill.py.
"""

import argparse
import hashlib
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

MAX = 40


def _hash8(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def vendor_part(gstin=None, vendor=None):
    if gstin:
        g = gstin.strip().lower()
        if not re.fullmatch(r"[0-9a-z]{15}", g):
            raise ValueError("a GSTIN is 15 letters and digits")
        return g
    name = " ".join(re.sub(r"[^a-z0-9]+", " ", (vendor or "").lower()).split())
    if not name:
        raise ValueError("give a GSTIN or a vendor name")
    return "n" + _hash8(name)


def bill_key(gstin, vendor, bill_number):
    part, number = vendor_part(gstin, vendor), _slug(str(bill_number))
    if not number:
        raise ValueError("the bill number has no letters or digits")
    room = MAX - len(part) - 1
    if len(number) > room:
        number = number[: room - 9].rstrip("-") + "-" + _hash8(str(bill_number).strip().lower())
    return f"{part}-{number}"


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
    sub = p.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("key")
    k.add_argument("--bill-number", required=True)
    k.add_argument("--gstin")
    k.add_argument("--vendor")
    g = sub.add_parser("gst")
    g.add_argument("file", nargs="?")
    c = sub.add_parser("check")
    c.add_argument("--invoice", required=True)
    c.add_argument("--bill-total")
    a = p.parse_args(argv)
    try:
        if a.cmd == "key":
            key = bill_key(a.gstin, a.vendor, a.bill_number)
            out = {"key": key, "vendor_key": f"vendor-{vendor_part(a.gstin, a.vendor)}", "pdf_key": f"{key}-pdf",
                   "reference_number": f"fo-{key}"}
        elif a.cmd == "gst":
            out = pick(json.loads(Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()))
        else:
            out = check(json.loads(Path(a.invoice).read_text(encoding="utf-8")), a.bill_total)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 1 if out.get("ok") is False else 0


if __name__ == "__main__":
    sys.exit(main())
