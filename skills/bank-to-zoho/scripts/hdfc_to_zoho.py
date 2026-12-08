"""Convert an HDFC Bank account statement (.xls) into a Zoho Books bank statement CSV.

Usage:
    python3 hdfc_to_zoho.py STATEMENT.xls [MORE.xls ...] [-o OUT.csv] [--details] [--skip-checks]

Each input is written next to itself as <name>-zoho.csv unless -o is given (one input only).
Before writing, every row is reconciled against HDFC's own numbers:
  - opening balance + deposits - withdrawals equals each row's closing balance
  - total debits, credits and their counts equal the statement summary
  - the last closing balance equals the summary's closing balance
  - every date falls inside the statement period
Any mismatch stops the run (exit 1) and nothing is written, unless --skip-checks is passed.

The printed summary holds counts only: no amounts, names or full account numbers.
--details adds the dates and amounts behind each mismatch.

Needs xlrd 2.0.1 (pip install xlrd==2.0.1). Everything else is the standard library.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ZOHO_HEADER = ["Date", "Withdrawals", "Deposits", "Payee", "Description", "Reference Number"]
DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{2}|\d{4})$")
ACCOUNT_RE = re.compile(r"Account No\s*:\s*(\d+)")
PERIOD_RE = re.compile(r"Statement From\s*:\s*(\S+)\s+To\s*:\s*(\S+)")
COLUMNS = {
    "date": "Date",
    "narration": "Narration",
    "ref": "Chq./Ref.No.",
    "withdrawal": "Withdrawal Amt.",
    "deposit": "Deposit Amt.",
    "balance": "Closing Balance",
}


@dataclass
class Txn:
    date: date
    narration: str
    ref: str
    withdrawal: Decimal
    deposit: Decimal
    balance: Decimal


@dataclass
class Summary:
    opening: Decimal
    debits: Decimal
    credits: Decimal
    closing: Decimal
    dr_count: int
    cr_count: int


@dataclass
class Statement:
    txns: list[Txn]
    summary: Summary
    account_last4: str | None
    period: tuple[date, date] | None


@dataclass
class Problem:
    short: str  # safe to show anywhere: no amounts or names
    detail: str  # adds the dates and amounts


def text(cell) -> str:
    if isinstance(cell, float):
        return str(int(cell)) if cell.is_integer() else repr(cell)
    return str(cell).strip()


def money(cell) -> Decimal:
    s = text(cell).replace(",", "")
    if s == "":
        return Decimal("0")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("an amount column holds text that is not a number")


def parse_date(s: str) -> date:
    m = DATE_RE.match(s)
    if not m:
        raise ValueError(f"not a dd/mm/yy date: {s!r}")
    d, mo, y = (int(g) for g in m.groups())
    return date(y + 2000 if y < 100 else y, mo, d)


def is_rule(row: list) -> bool:
    """A row of asterisks (or nothing) that HDFC uses as a separator."""
    return all(set(text(c)) <= {"*"} for c in row)


def find_row(rows: list[list], label: str) -> int:
    for i, row in enumerate(rows):
        if any(text(c) == label for c in row):
            return i
    raise ValueError(f"no {label!r} found; is this an HDFC account statement export?")


def parse(rows: list[list]) -> Statement:
    header_i = find_row(rows, COLUMNS["narration"])
    header = [text(c) for c in rows[header_i]]
    col = {}
    for key, name in COLUMNS.items():
        if name not in header:
            raise ValueError(f"column {name!r} missing from the statement header")
        col[key] = header.index(name)

    txns: list[Txn] = []
    for row in rows[header_i + 1 :]:
        if any(text(c).startswith(("STATEMENT SUMMARY", "Opening Balance")) for c in row):
            break
        if is_rule(row) or text(row[col["date"]]) == COLUMNS["date"]:
            continue
        d = text(row[col["date"]])
        if d == "":
            # Narration wrapped onto the next line: append it to the previous transaction.
            extra = text(row[col["narration"]])
            if not txns or not extra:
                raise ValueError("a row without a date that is not a wrapped narration")
            txns[-1].narration += " " + extra
            continue
        txns.append(
            Txn(
                date=parse_date(d),
                narration=text(row[col["narration"]]),
                ref=text(row[col["ref"]]),
                withdrawal=money(row[col["withdrawal"]]),
                deposit=money(row[col["deposit"]]),
                balance=money(row[col["balance"]]),
            )
        )

    head = " ".join(text(c) for row in rows[:header_i] for c in row)
    account = ACCOUNT_RE.search(head)
    period = PERIOD_RE.search(head)
    return Statement(
        txns=txns,
        summary=parse_summary(rows),
        account_last4=account.group(1)[-4:] if account else None,
        period=(parse_date(period.group(1)), parse_date(period.group(2))) if period else None,
    )


def parse_summary(rows: list[list]) -> Summary:
    def values_under(label: str) -> dict[str, object]:
        i = find_row(rows, label)
        labels = [text(c) for c in rows[i]]
        return {l: rows[i + 1][j] for j, l in enumerate(labels) if l}

    totals = values_under("Opening Balance")
    counts = values_under("Dr Count")
    return Summary(
        opening=money(totals["Opening Balance"]),
        debits=money(totals["Debits"]),
        credits=money(totals["Credits"]),
        closing=money(totals["Closing Bal"]),
        dr_count=int(money(counts["Dr Count"])),
        cr_count=int(money(counts["Cr Count"])),
    )


def reconcile(st: Statement) -> list[Problem]:
    s, txns = st.summary, st.txns
    problems = []
    balance = s.opening
    for n, t in enumerate(txns, 1):
        if (t.withdrawal > 0) == (t.deposit > 0):
            problems.append(Problem(
                f"row {n}: needs exactly one of withdrawal or deposit",
                f"row {n} ({t.date}): withdrawal {t.withdrawal}, deposit {t.deposit}",
            ))
        balance = balance - t.withdrawal + t.deposit
        if balance != t.balance:
            problems.append(Problem(
                f"row {n}: running balance does not match the statement's closing balance",
                f"row {n} ({t.date}): running balance {balance} but statement says {t.balance}",
            ))
            balance = t.balance  # resync so one bad row doesn't flag every row after it
        if st.period and not st.period[0] <= t.date <= st.period[1]:
            problems.append(Problem(
                f"row {n}: date outside the statement period",
                f"row {n}: {t.date} is outside {st.period[0]} to {st.period[1]}",
            ))

    checks = [
        ("total withdrawals", sum((t.withdrawal for t in txns), Decimal("0")), s.debits),
        ("total deposits", sum((t.deposit for t in txns), Decimal("0")), s.credits),
        ("withdrawal count", sum(t.withdrawal > 0 for t in txns), s.dr_count),
        ("deposit count", sum(t.deposit > 0 for t in txns), s.cr_count),
        ("closing balance", txns[-1].balance if txns else s.opening, s.closing),
    ]
    for name, got, want in checks:
        if got != want:
            problems.append(Problem(
                f"{name} does not match the statement summary",
                f"{name}: transactions give {got}, summary says {want}",
            ))
    return problems


PAYEE_RULES = [
    # UPI-<NAME>-<VPA>-<IFSC>-<REF>-<NOTE>
    re.compile(r"^UPI-(?P<p>[^-]+)-"),
    # NEFT CR-<IFSC>-<NAME>-..., RTGS DR-<IFSC>-<NAME>-...
    re.compile(r"^(?:NEFT|RTGS) (?:CR|DR)-[A-Z0-9]{11}-(?P<p>[^-]+)-"),
    # IMPS-<REF>-<NAME>-<BANK>-...
    re.compile(r"^IMPS-\d+-(?P<p>[^-]+)-"),
    # Card: "ME DC SI <card> <merchant>", "POS <card> <merchant>"
    re.compile(r"^(?:ME DC SI|POS(?: REF)?|ECOM PUR)\s+\S*X{4,}\S*\s+(?P<p>.+)$"),
]


def payee(narration: str) -> str:
    """The counterparty named in the narration, or "" when no rule matches. Never guessed."""
    for rule in PAYEE_RULES:
        m = rule.match(narration)
        if m:
            return re.sub(r"^[A-Z]{2,4}\*", "", m.group("p").strip()).strip()  # IND*X -> X
    return ""


def zoho_rows(txns: list[Txn]) -> list[list[str]]:
    def amt(x: Decimal) -> str:
        return "0" if x == 0 else f"{x:.2f}"

    return [
        [t.date.isoformat(), amt(t.withdrawal), amt(t.deposit), payee(t.narration), t.narration, t.ref]
        for t in txns
    ]


def read_xls(path: Path) -> list[list]:
    try:
        import xlrd
    except ImportError:
        raise SystemExit("xlrd is not installed. Run: python3 -m pip install xlrd==2.0.1")
    try:
        sheet = xlrd.open_workbook(str(path)).sheet_by_index(0)
    except xlrd.XLRDError as e:
        raise ValueError(f"not a readable .xls file ({e}). Download the statement from HDFC NetBanking as XLS.")
    return [sheet.row_values(r) for r in range(sheet.nrows)]


def convert(src: Path, dst: Path, details: bool, skip_checks: bool) -> bool:
    st = parse(read_xls(src))
    problems = reconcile(st)
    rows = zoho_rows(st.txns)
    wd = sum(t.withdrawal > 0 for t in st.txns)

    print(f"{src.name}:")
    if st.account_last4 or st.period:
        acct = f"account ending {st.account_last4}" if st.account_last4 else "account unknown"
        per = f"period {st.period[0]} to {st.period[1]}" if st.period else "period unknown"
        print(f"  HDFC {acct}, {per}")
    print(f"  {len(rows)} transactions ({wd} withdrawals, {len(rows) - wd} deposits), "
          f"{sum(not r[3] for r in rows)} without a payee")
    if problems:
        for p in problems:
            print(f"  MISMATCH {p.detail if details else p.short}")
    else:
        print("  checks: all passed")
    if problems and not skip_checks:
        print("  not written")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(ZOHO_HEADER)
        w.writerows(rows)
    print(f"  wrote {dst}")
    return not problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("statements", nargs="+", type=Path)
    ap.add_argument("-o", "--output", type=Path, help="output CSV (only with a single input)")
    ap.add_argument("--details", action="store_true", help="show dates and amounts behind each mismatch")
    ap.add_argument("--skip-checks", action="store_true", help="write even if reconciliation fails")
    args = ap.parse_args()
    if args.output and len(args.statements) > 1:
        ap.error("-o works with one input only")

    ok = True
    for src in args.statements:
        dst = args.output or src.with_name(src.stem + "-zoho.csv")
        try:
            ok &= convert(src, dst, args.details, args.skip_checks)
        except (ValueError, OSError) as e:
            print(f"{src.name}: ERROR {e}")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
