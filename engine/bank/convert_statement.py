"""Convert a bank statement export into the CSV an accounting app imports. No AI involved.

Usage:
    python3 convert_statement.py STATEMENT [MORE ...] [--to FORMAT] [--bank BANK]
                                 [-o OUT.csv] [--details] [--skip-checks]

Banks (detected from the file, or forced with --bank):
    hdfc-xls     HDFC Bank (India) account statement, XLS from NetBanking. Needs xlrd==2.0.1.

Formats (--to, default zoho-books):
    zoho-books   Date, Withdrawals, Deposits, Payee, Description, Reference Number
    generic      Date, Description, Reference, Payee, Withdrawal, Deposit, Balance

Each input is written next to itself as <name>-<format>.csv unless -o is given (one input only).
Before writing, every row is reconciled against the bank's own numbers:
  - opening balance + deposits - withdrawals equals each row's closing balance
  - totals and counts equal the statement summary, when the bank gives one
  - every date falls inside the statement period, when the bank gives one
Any mismatch stops the run (exit 1) and nothing is written, unless --skip-checks is passed.

The printed summary holds counts and row numbers only: no amounts, names or account numbers.
--details adds the dates and amounts behind each mismatch.

To add a bank, write a Reader (detect + load + parse into a Statement) and add it to READERS.
To add a format, add an entry to FORMATS.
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
from typing import Callable

ZERO = Decimal("0")


# ---------------------------------------------------------------- the common shape


@dataclass
class Txn:
    date: date
    narration: str
    ref: str
    withdrawal: Decimal
    deposit: Decimal
    balance: Decimal | None  # closing balance after this line, when the bank prints one


@dataclass
class Summary:
    debits: Decimal
    credits: Decimal
    closing: Decimal
    dr_count: int
    cr_count: int


@dataclass
class Statement:
    bank: str
    txns: list[Txn]
    opening: Decimal | None = None
    summary: Summary | None = None
    account_last4: str | None = None
    period: tuple[date, date] | None = None
    payee: Callable[[str], str] = lambda narration: ""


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
        return ZERO
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("an amount column holds text that is not a number")


# ---------------------------------------------------------------- checks


def reconcile(st: Statement) -> list[Problem]:
    problems = []
    balance = st.opening
    for n, t in enumerate(st.txns, 1):
        if (t.withdrawal > 0) == (t.deposit > 0):
            problems.append(Problem(
                f"row {n}: needs exactly one of withdrawal or deposit",
                f"row {n} ({t.date}): withdrawal {t.withdrawal}, deposit {t.deposit}",
            ))
        if t.balance is not None:
            if balance is not None:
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

    s = st.summary
    if s:
        last = next((t.balance for t in reversed(st.txns) if t.balance is not None), st.opening)
        checks = [
            ("total withdrawals", sum((t.withdrawal for t in st.txns), ZERO), s.debits),
            ("total deposits", sum((t.deposit for t in st.txns), ZERO), s.credits),
            ("withdrawal count", sum(t.withdrawal > 0 for t in st.txns), s.dr_count),
            ("deposit count", sum(t.deposit > 0 for t in st.txns), s.cr_count),
            ("closing balance", last, s.closing),
        ]
        for name, got, want in checks:
            if got != want:
                problems.append(Problem(
                    f"{name} does not match the statement summary",
                    f"{name}: transactions give {got}, summary says {want}",
                ))
    return problems


# ---------------------------------------------------------------- banks


@dataclass
class Reader:
    name: str
    describe: str
    detect: Callable[[Path], bool]
    load: Callable[[Path], list[list]]
    parse: Callable[[list[list]], Statement]


def load_xls(path: Path) -> list[list]:
    try:
        import xlrd
    except ImportError:
        raise SystemExit("xlrd is not installed. Run: python3 -m pip install xlrd==2.0.1")
    try:
        sheet = xlrd.open_workbook(str(path)).sheet_by_index(0)
    except xlrd.XLRDError as e:
        raise ValueError(f"not a readable .xls file ({e})")
    return [sheet.row_values(r) for r in range(sheet.nrows)]


# HDFC Bank, India. Account statement downloaded from NetBanking as XLS.

HDFC_DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{2}|\d{4})$")
HDFC_ACCOUNT = re.compile(r"Account No\s*:\s*(\d+)")
HDFC_PERIOD = re.compile(r"Statement From\s*:\s*(\S+)\s+To\s*:\s*(\S+)")
HDFC_COLUMNS = {
    "date": "Date",
    "narration": "Narration",
    "ref": "Chq./Ref.No.",
    "withdrawal": "Withdrawal Amt.",
    "deposit": "Deposit Amt.",
    "balance": "Closing Balance",
}
HDFC_PAYEE = [
    re.compile(r"^UPI-(?P<p>[^-]+)-"),  # UPI-<NAME>-<VPA>-<IFSC>-<REF>-<NOTE>
    re.compile(r"^(?:NEFT|RTGS) (?:CR|DR)-[A-Z0-9]{11}-(?P<p>[^-]+)-"),  # NEFT CR-<IFSC>-<NAME>-...
    re.compile(r"^IMPS-\d+-(?P<p>[^-]+)-"),  # IMPS-<REF>-<NAME>-<BANK>-...
    re.compile(r"^(?:ME DC SI|POS(?: REF)?|ECOM PUR)\s+\S*X{4,}\S*\s+(?P<p>.+)$"),  # card lines
]


def hdfc_date(s: str) -> date:
    m = HDFC_DATE.match(s)
    if not m:
        raise ValueError(f"not a dd/mm/yy date: {s!r}")
    d, mo, y = (int(g) for g in m.groups())
    return date(y + 2000 if y < 100 else y, mo, d)


def hdfc_payee(narration: str) -> str:
    """The counterparty named in the narration, or "" when no rule matches. Never guessed."""
    for rule in HDFC_PAYEE:
        m = rule.match(narration)
        if m:
            return re.sub(r"^[A-Z]{2,4}\*", "", m.group("p").strip()).strip()  # IND*X -> X
    return ""


def find_row(rows: list[list], label: str) -> int:
    for i, row in enumerate(rows):
        if any(text(c) == label for c in row):
            return i
    raise ValueError(f"no {label!r} found; the file does not have the expected layout")


def hdfc_detect(path: Path) -> bool:
    if path.suffix.lower() != ".xls":
        return False
    try:
        head = " ".join(text(c) for row in load_xls(path)[:25] for c in row)
    except (ValueError, OSError):
        return False
    return "HDFC BANK" in head.upper() and "Narration" in head


def hdfc_parse(rows: list[list]) -> Statement:
    header_i = find_row(rows, HDFC_COLUMNS["narration"])
    header = [text(c) for c in rows[header_i]]
    col = {}
    for key, name in HDFC_COLUMNS.items():
        if name not in header:
            raise ValueError(f"column {name!r} missing from the statement header")
        col[key] = header.index(name)

    def is_rule(row: list) -> bool:  # HDFC separates blocks with rows of asterisks
        return all(set(text(c)) <= {"*"} for c in row)

    txns: list[Txn] = []
    for row in rows[header_i + 1 :]:
        if any(text(c).startswith(("STATEMENT SUMMARY", "Opening Balance")) for c in row):
            break
        if is_rule(row) or text(row[col["date"]]) == HDFC_COLUMNS["date"]:
            continue
        d = text(row[col["date"]])
        if d == "":  # narration wrapped onto the next line
            extra = text(row[col["narration"]])
            if not txns or not extra:
                raise ValueError("a row without a date that is not a wrapped narration")
            txns[-1].narration += " " + extra
            continue
        txns.append(Txn(
            date=hdfc_date(d),
            narration=text(row[col["narration"]]),
            ref=text(row[col["ref"]]),
            withdrawal=money(row[col["withdrawal"]]),
            deposit=money(row[col["deposit"]]),
            balance=money(row[col["balance"]]),
        ))

    def values_under(label: str) -> dict[str, object]:
        i = find_row(rows, label)
        return {l: rows[i + 1][j] for j, l in enumerate(text(c) for c in rows[i]) if l}

    totals, counts = values_under("Opening Balance"), values_under("Dr Count")
    head = " ".join(text(c) for row in rows[:header_i] for c in row)
    account, period = HDFC_ACCOUNT.search(head), HDFC_PERIOD.search(head)
    return Statement(
        bank="HDFC Bank",
        txns=txns,
        opening=money(totals["Opening Balance"]),
        summary=Summary(
            debits=money(totals["Debits"]),
            credits=money(totals["Credits"]),
            closing=money(totals["Closing Bal"]),
            dr_count=int(money(counts["Dr Count"])),
            cr_count=int(money(counts["Cr Count"])),
        ),
        account_last4=account.group(1)[-4:] if account else None,
        period=(hdfc_date(period.group(1)), hdfc_date(period.group(2))) if period else None,
        payee=hdfc_payee,
    )


READERS = {
    "hdfc-xls": Reader("hdfc-xls", "HDFC Bank account statement (XLS from NetBanking)",
                       hdfc_detect, load_xls, hdfc_parse),
}


# ---------------------------------------------------------------- formats


def amount(x: Decimal) -> str:
    return "0" if x == 0 else f"{x:.2f}"


FORMATS: dict[str, tuple[list[str], Callable[[Txn, str], list[str]]]] = {
    "zoho-books": (
        ["Date", "Withdrawals", "Deposits", "Payee", "Description", "Reference Number"],
        lambda t, p: [t.date.isoformat(), amount(t.withdrawal), amount(t.deposit), p, t.narration, t.ref],
    ),
    "generic": (
        ["Date", "Description", "Reference", "Payee", "Withdrawal", "Deposit", "Balance"],
        lambda t, p: [t.date.isoformat(), t.narration, t.ref, p, amount(t.withdrawal),
                      amount(t.deposit), "" if t.balance is None else f"{t.balance:.2f}"],
    ),
}


# ---------------------------------------------------------------- command line


def pick_reader(path: Path, bank: str | None) -> Reader:
    if bank:
        return READERS[bank]
    for r in READERS.values():
        if r.detect(path):
            return r
    supported = "; ".join(r.describe for r in READERS.values())
    raise ValueError(f"not a supported bank statement. Supported: {supported}")


def convert(src: Path, dst: Path, fmt: str, bank: str | None, details: bool, skip_checks: bool) -> bool:
    reader = pick_reader(src, bank)
    st = reader.parse(reader.load(src))
    problems = reconcile(st)
    header, to_row = FORMATS[fmt]
    payees = [st.payee(t.narration) for t in st.txns]
    wd = sum(t.withdrawal > 0 for t in st.txns)

    print(f"{src.name}:")
    acct = f"account ending {st.account_last4}" if st.account_last4 else "account not shown"
    per = f"period {st.period[0]} to {st.period[1]}" if st.period else "period not shown"
    print(f"  {st.bank}, {acct}, {per}")
    print(f"  {len(st.txns)} transactions ({wd} withdrawals, {len(st.txns) - wd} deposits), "
          f"{payees.count('')} without a payee")
    for p in problems:
        print(f"  MISMATCH {p.detail if details else p.short}")
    if not problems:
        print("  checks: all passed")
    if problems and not skip_checks:
        print("  not written")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(header)
        w.writerows(to_row(t, p) for t, p in zip(st.txns, payees))
    print(f"  wrote {dst} ({fmt})")
    return not problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("statements", nargs="+", type=Path)
    ap.add_argument("--to", choices=sorted(FORMATS), default="zoho-books", help="output format")
    ap.add_argument("--bank", choices=sorted(READERS), help="skip detection and read as this bank")
    ap.add_argument("-o", "--output", type=Path, help="output CSV (only with a single input)")
    ap.add_argument("--details", action="store_true", help="show dates and amounts behind each mismatch")
    ap.add_argument("--skip-checks", action="store_true", help="write even if reconciliation fails")
    args = ap.parse_args()
    if args.output and len(args.statements) > 1:
        ap.error("-o works with one input only")

    ok = True
    for src in args.statements:
        dst = args.output or src.with_name(f"{src.stem}-{args.to}.csv")
        try:
            ok &= convert(src, dst, args.to, args.bank, args.details, args.skip_checks)
        except (ValueError, OSError) as e:
            print(f"{src.name}: ERROR {e}")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
