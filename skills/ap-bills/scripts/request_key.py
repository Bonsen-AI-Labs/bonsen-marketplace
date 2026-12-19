#!/usr/bin/env python3
"""Request keys for the accounting app's writes, so a model never composes one (the key is the duplicate guard).

Python 3.9+, standard library only. Prints one JSON object.

    request_key.py --bill-number NO (--gstin GSTIN | --vendor NAME)

A bill's key is `<vendor part>-<bill number>`, at most 40 characters, lower case, with every run of other
characters turned into one "-". The vendor part is the GSTIN lower case, or for a vendor with none `n` and the
first 8 hex digits of the SHA-256 of its normalised name (lower case, punctuation and spaces reduced to one
space), so a long name never uses up the budget and two vendors never share a prefix. A bill number that does
not fit is cut and ends in the first 8 hex digits of the SHA-256 of the full number, so two long numbers never
collide. Same inputs always give the same key. The app's reference is `fo-<key>` (at most 43 characters).
A vendor's key is `vendor-<vendor part>`, a file's `<bill key>-pdf`.
Exit code 0, or 2 on bad input. Tests: tests/test_request_key.py.
"""

import argparse
import hashlib
import json
import re
import sys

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


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--bill-number", required=True)
    p.add_argument("--gstin")
    p.add_argument("--vendor")
    a = p.parse_args(argv)
    try:
        key = bill_key(a.gstin, a.vendor, a.bill_number)
        out = {"key": key, "vendor_key": f"vendor-{vendor_part(a.gstin, a.vendor)}", "pdf_key": f"{key}-pdf", "reference_number": f"fo-{key}"}
    except ValueError as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
