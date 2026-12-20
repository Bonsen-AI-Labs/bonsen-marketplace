#!/usr/bin/env python3
"""A month's TDS workings for India: totals per section, challan rows and rate checks, so a model never sums tax itself.

Python 3.9+, standard library only. Prints one JSON object.

    workings.py [FILE]        (reads stdin when FILE is not given)

In:
    {"month": "YYYY-MM",
     "bills": [{"vendor", "pan" (optional), "section", "rate" (percent), "base", "tds", "date"}],
     "other": [{"section", "tds", "deductee", "pan" (optional)}]}      (salary under 192, journals)

Deductee type: the PAN's 4th character C is a company, any other is non_company, no PAN is unknown (192 is always
non_company). Challans (ITNS 281) are one row per section and deductee type, due the 7th of the next month, and
30 April for March. Checks flag, never fail: a rate other than the section's standard one (194C 1% for an individual
or HUF and 2% for others, 194H 2%, 194I(b) 10%, 194J(a) 2%, 194J(b) 10%, 194Q 0.1%), a TDS amount more than 1.00 away
from base x rate, a missing or malformed PAN, and a section with no standard rate here.

Out:
    {"month", "total_tds", "sections": [{"section", "count", "base", "tds"}],
     "challans": [{"form": "ITNS 281", "section", "deductee_type", "tds", "due_date"}],
     "checks": [{"who", "section", "issue", "detail"}]}
Exit code 0, or 2 on bad input. Tests: tests/test_tds_workings.py.
"""

import argparse
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

CENT = Decimal("0.01")
SECTIONS = {"194C": "194C", "194H": "194H", "194I(B)": "194I(b)", "194J(A)": "194J(a)", "194J(B)": "194J(b)", "194Q": "194Q"}
RATES = {"194H": ["2"], "194I(b)": ["10"], "194J(a)": ["2"], "194J(b)": ["10"], "194Q": ["0.1"]}
PAN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")


def money(v, what):
    if isinstance(v, bool) or v is None:
        raise ValueError(f"{what}: not an amount: {v!r}")
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise ValueError(f"{what}: not an amount: {v!r}")
    if not d.is_finite() or d < 0:
        raise ValueError(f"{what}: not a positive amount: {v!r}")
    return d


def section(v, what):
    s = re.sub(r"\s+", "", str(v or "")).upper()
    if not s:
        raise ValueError(f"{what}: needs a section")
    return SECTIONS.get(s, s)


def deductee_type(pan, sec):
    if sec == "192":
        return "non_company"
    if not pan or not PAN.fullmatch(pan):
        return "unknown"
    return "company" if pan[3] == "C" else "non_company"


def standard_rates(sec, pan):
    if sec == "194C":
        if pan and PAN.fullmatch(pan):
            return ["1"] if pan[3] in "PH" else ["2"]
        return ["1", "2"]
    return RATES.get(sec)


def due_date(month):
    y, m = month.year, month.month
    if m == 3:
        return date(y, 4, 30)
    return date(y + (m == 12), m % 12 + 1, 7)


def workings(data):
    if not isinstance(data, dict):
        raise ValueError("the input must be a JSON object")
    try:
        month = date.fromisoformat(f"{data.get('month')}-01")
    except ValueError:
        raise ValueError(f"month must be YYYY-MM: {data.get('month')!r}")
    sections, challans, checks = {}, {}, []

    def add(sec, pan, who, base, tds):
        row = sections.setdefault(sec, {"section": sec, "count": 0, "base": Decimal(0), "tds": Decimal(0)})
        row["count"] += 1
        row["base"] += base
        row["tds"] += tds
        kind = deductee_type(pan, sec)
        key = (sec, kind)
        challans[key] = challans.get(key, Decimal(0)) + tds
        if sec != "192" and not pan:
            checks.append({"who": who, "section": sec, "issue": "no_pan", "detail": "no PAN: the deductee type is unknown and 206AA may need 20%"})
        elif sec != "192" and not PAN.fullmatch(pan):
            checks.append({"who": who, "section": sec, "issue": "pan_malformed", "detail": f"PAN {pan!r} is not 5 letters, 4 digits, 1 letter"})

    for i, b in enumerate(data.get("bills") or []):
        where = f"bills[{i}]"
        if not isinstance(b, dict):
            raise ValueError(f"{where}: must be an object")
        sec, pan, who = section(b.get("section"), where), str(b.get("pan") or "").strip().upper(), str(b.get("vendor") or where)
        base, tds, rate = money(b.get("base"), where), money(b.get("tds"), where), money(b.get("rate"), where)
        add(sec, pan, who, base, tds)
        allowed = standard_rates(sec, pan)
        if allowed is None:
            checks.append({"who": who, "section": sec, "issue": "unknown_section", "detail": f"no standard rate on file for {sec}"})
        elif rate not in [Decimal(r) for r in allowed]:
            checks.append({"who": who, "section": sec, "issue": "rate_mismatch", "detail": f"rate {rate}% but {sec} is {' or '.join(allowed)}%"})
        expected = (base * rate / 100).quantize(CENT)
        if abs(expected - tds) > 1:
            checks.append({"who": who, "section": sec, "issue": "amount_mismatch", "detail": f"tds {tds} but {rate}% of {base} is {expected}"})
    for i, o in enumerate(data.get("other") or []):
        where = f"other[{i}]"
        if not isinstance(o, dict):
            raise ValueError(f"{where}: must be an object")
        sec = section(o.get("section"), where)
        add(sec, str(o.get("pan") or "").strip().upper(), str(o.get("deductee") or where), Decimal(0), money(o.get("tds"), where))

    due = due_date(month).isoformat()
    q = lambda d: str(d.quantize(CENT))  # noqa: E731
    return {
        "month": f"{month:%Y-%m}",
        "total_tds": q(sum((r["tds"] for r in sections.values()), Decimal(0))),
        "sections": [{**r, "base": q(r["base"]), "tds": q(r["tds"])} for _, r in sorted(sections.items())],
        "challans": [{"form": "ITNS 281", "section": s, "deductee_type": k, "tds": q(t), "due_date": due} for (s, k), t in sorted(challans.items())],
        "checks": checks,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", nargs="?")
    a = p.parse_args(argv)
    try:
        out = workings(json.loads(Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()))
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
