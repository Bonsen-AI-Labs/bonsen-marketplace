#!/usr/bin/env python3
"""Journals: check them before they are posted, write the import file, build reversals.

Python 3.9+, standard library only. JSON in, JSON or CSV out. No knowledge of any accounting app:
the CSV column names come from the input, with plain defaults.

    journals.py check   --in input.json                     every journal balanced, dated, on known accounts
    journals.py csv     --in input.json --csv journals.csv  the same check, then one import file
    journals.py reverse --in input.json                     the opposite journals, dated the day they reverse

Input:
  {
    "journals": [{"date": "2026-11-30", "reference": "ACCR-2026-11-1", "narration": "...",
                  "lines": [{"account": "Rent Expense", "debit": 1000, "credit": 0, "description": ""}]}],
    "accounts": ["Rent Expense", "Accrued Expenses"],     # optional chart: a line on another name is a problem
    "period": "2026-11",                                  # optional: every date must be in this month
    "lock_date": "2026-10-31",                            # optional: no date on or before the books' lock date
    "posted_references": ["ACCR-2026-10-1"],              # optional: references already in the books
    "columns": {"reference": "Journal Number", "date": "Journal Date", "narration": "Notes",
                "account": "Account", "debit": "Debit", "credit": "Credit", "description": "Description"},
    "date_format": "%Y-%m-%d",
    "reverse_on": "2026-12-01"                            # reverse only; default: the day after each journal
  }

Exit code 0 on success, 1 on wrong input or (for `csv`) when a journal has a problem.
Tests: tests/test_journals.py.
"""

import argparse
import csv
import json
import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)
COLUMNS = {"reference": "Journal Number", "date": "Journal Date", "narration": "Notes", "account": "Account",
           "debit": "Debit", "credit": "Credit", "description": "Description"}


class BadInput(Exception):
    pass


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def q2(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(x):
    x = q2(x)
    return int(x) if x == x.to_integral_value() else float(x)


def check(data):
    chart = {a.strip().lower() for a in data.get("accounts") or []}
    posted = set(data.get("posted_references") or [])
    seen, rows, bad = set(), [], 0
    for i, j in enumerate(data["journals"], 1):
        problems = []
        ref = j.get("reference") or ""
        if not ref:
            problems.append("no reference")
        elif ref in seen:
            problems.append("the same reference is used twice in this file")
        elif ref in posted:
            problems.append("a journal with this reference is already in the books")
        seen.add(ref)
        try:
            on = date.fromisoformat(j.get("date") or "")
        except ValueError:
            on = None
            problems.append("no valid date")
        if on and data.get("period") and on.isoformat()[:7] != data["period"]:
            problems.append(f"date is outside {data['period']}")
        if on and data.get("lock_date") and on <= date.fromisoformat(data["lock_date"]):
            problems.append(f"date is in the locked period (locked to {data['lock_date']})")
        lines = j.get("lines") or []
        if len(lines) < 2:
            problems.append("fewer than two lines")
        dr = cr = ZERO
        for n, line in enumerate(lines, 1):
            d, c = D(line.get("debit")), D(line.get("credit"))
            if not (line.get("account") or "").strip():
                problems.append(f"line {n}: no account")
            elif chart and line["account"].strip().lower() not in chart:
                problems.append(f"line {n}: account {line['account']!r} is not in the chart of accounts")
            if d < 0 or c < 0:
                problems.append(f"line {n}: amount below 0")
            if d and c:
                problems.append(f"line {n}: has a debit and a credit")
            if not d and not c:
                problems.append(f"line {n}: no amount")
            if d != q2(d) or c != q2(c):
                problems.append(f"line {n}: more than two decimals")
            dr += d
            cr += c
        if dr != cr:
            problems.append(f"does not balance: debit {num(dr)}, credit {num(cr)}")
        bad += bool(problems)
        rows.append({"reference": ref or f"(journal {i})", "date": j.get("date"), "lines": len(lines),
                     "total": num(dr), "problems": problems})
    return {"ok": bad == 0, "journals": rows, "count": len(rows), "with_problems": bad,
            "total": num(sum((D(r["total"]) for r in rows), ZERO))}


def write_csv(path, data):
    cols = {**COLUMNS, **(data.get("columns") or {})}
    fmt = data.get("date_format", "%Y-%m-%d")
    order = ["reference", "date", "narration", "account", "debit", "credit", "description"]
    n = 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([cols[k] for k in order])
        for j in data["journals"]:
            on = date.fromisoformat(j["date"]).strftime(fmt)
            for line in j["lines"]:
                d, c = D(line.get("debit")), D(line.get("credit"))
                w.writerow([j["reference"], on, j.get("narration", ""), line["account"].strip(),
                            f"{d:.2f}" if d else "", f"{c:.2f}" if c else "", line.get("description", "")])
                n += 1
    return n


def reverse(data):
    out = []
    for j in data["journals"]:
        on = data.get("reverse_on") or (date.fromisoformat(j["date"]) + timedelta(days=1)).isoformat()
        out.append({"date": on, "reference": f"{j['reference']}-REV", "narration": f"Reversal of {j['reference']}: {j.get('narration', '')}".strip(": "),
                    "reverses": j["reference"],
                    "lines": [{"account": line["account"], "debit": num(D(line.get("credit"))), "credit": num(D(line.get("debit"))),
                               **({"description": line["description"]} if line.get("description") else {})} for line in j["lines"]]})
    return {"journals": out}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["check", "csv", "reverse"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    p.add_argument("--csv", help="csv: the import file to write")
    a = p.parse_args(argv)
    code = 0
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        if a.command == "reverse":
            out = reverse(data)
        else:
            out = check(data)
            if a.command == "csv":
                if not a.csv:
                    raise BadInput("csv needs --csv <file>")
                if out["ok"]:
                    out["rows_written"] = write_csv(a.csv, data)
                    out["file"] = a.csv
                else:
                    out["error"] = "no file written: fix the problems first"
                    code = 1
    except (BadInput, KeyError, ValueError, ArithmeticError, OSError) as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
        return 1
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
