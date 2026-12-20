#!/usr/bin/env python3
"""Match a month's bank lines to open bills, open invoices and coding rules, so a model never pairs amounts itself.

Python 3.9+, standard library only. Prints one JSON object.

    match.py [FILE]        (reads stdin when FILE is not given)

In:
    {"lines":    [{"id", "date": "YYYY-MM-DD", "amount" (positive), "direction": "out" | "in", "description"}],
     "bills":    [{"id", "vendor", "number", "date", "balance", "tds" (optional, the tax held back)}],
     "invoices": [{"id", "customer", "number", "date", "balance"}],
     "rules":    [{"contains", "direction" (optional), "kind", "account"}],
     "vendor_aliases": {"word the bank uses": "vendor or customer name"}}   (optional)

A line that pays a bill is matched to the bill, never coded: bills first, then invoices, then rules.
- Money out pays bills. The bill's party is named in the description (its name without company suffixes such as
  Pvt Ltd, or an alias, as whole words, case and punctuation ignored), the line is dated on or after the bill, and the
  amount equals the balance or the balance minus `tds`, within 0.01. Several bills fit: the full balance before the net
  one, then the oldest. None fits alone: the fewest bills of one party, oldest first, whose amounts add up exactly.
  A bill is used once.
- Money in pays invoices the same way (no TDS).
- Then the first rule, in order, whose `contains` is in the description and whose direction fits, unless the
  description names a party with open items: that line stays open, since coding it would book the expense twice.
Lines are taken by date, then in input order.

Out:
    {"proposals": [{"line_id", "kind": "vendor_payment" | "customer_payment" | <rule kind>,
                    "bills" | "invoices": [{"id", "amount", "tds" (when held back)}] or "account", "why"}],
     "open":      [{"line_id", "reason"}],
     "totals":    {"lines", "proposed", "open", "in", "out", "open_amount", "by_kind": {kind: {"count", "amount"}}}}
Amounts are strings with 2 decimals. Exit code 0, or 2 on bad input. Tests: tests/test_match.py.
"""

import argparse
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import combinations
from pathlib import Path

CENT = Decimal("0.01")
SUFFIXES = re.compile(r"\b(private limited|pvt ltd|pvt|limited|ltd|llp|llc|inc)\b")
MAX_BILLS_PER_PARTY = 12  # 2^12 subsets at most for one payment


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


def day(v, what):
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        raise ValueError(f"{what}: not a YYYY-MM-DD date: {v!r}")


def words(text):
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split()) + " "


def party_words(name, aliases):
    """The phrases that name a party on a bank line: its name without suffixes, and every alias for it."""
    own = words(SUFFIXES.sub(" ", words(name)))
    found = [own] if own.strip() else []
    return found + [words(w) for w, n in aliases.items() if words(n) == words(name) and words(w).strip()]


def items(raw, kind, party_key, aliases):
    out, seen = [], set()
    for i, it in enumerate(raw):
        where = f"{kind}[{i}]"
        if not isinstance(it, dict) or it.get("id") in (None, "") or not it.get(party_key):
            raise ValueError(f"{where}: needs an id and a {party_key}")
        if str(it["id"]) in seen:
            raise ValueError(f"{where}: id {it['id']} is used twice")
        seen.add(str(it["id"]))
        balance, tds = money(it.get("balance"), where), money(it.get("tds") or 0, where)
        if balance <= 0 or tds < 0 or tds >= balance:
            raise ValueError(f"{where}: balance must be positive and tds between 0 and the balance")
        out.append({"id": str(it["id"]), "party": it[party_key], "date": day(it.get("date"), where), "balance": balance,
                    "tds": tds, "names": party_words(it[party_key], aliases), "order": i})
    return out


def find(line, open_items, use_tds):
    """The bills (or invoices) one line pays, as [(item, amount, tds)], or None."""
    named = [it for it in open_items if it["date"] <= line["date"] and any(n in line["words"] for n in it["names"])]
    amounts = lambda it: [(it["balance"], Decimal(0))] + ([(it["balance"] - it["tds"], it["tds"])] if use_tds and it["tds"] else [])  # noqa: E731
    singles = [(rank, it["date"], it["order"], it, amt, tds) for it in named
               for rank, (amt, tds) in enumerate(amounts(it)) if abs(amt - line["amount"]) <= CENT]
    if singles:
        _, _, _, it, amt, tds = min(singles, key=lambda s: s[:3])
        return [(it, amt, tds)]
    parties = sorted({it["party"] for it in named}, key=lambda p: min((it["date"], it["order"]) for it in named if it["party"] == p))
    for party in parties:
        own = sorted((it for it in named if it["party"] == party), key=lambda it: (it["date"], it["order"]))[:MAX_BILLS_PER_PARTY]
        for size in range(2, len(own) + 1):
            for group in combinations(own, size):
                for net in ([False, True] if use_tds else [False]):
                    pick = [(it, it["balance"] - it["tds"], it["tds"]) if net else (it, it["balance"], Decimal(0)) for it in group]
                    if net and not any(t for _, _, t in pick):
                        continue
                    if abs(sum(a for _, a, _ in pick) - line["amount"]) <= CENT:
                        return pick
    return None


def match(data):
    if not isinstance(data, dict):
        raise ValueError("the input must be a JSON object")
    aliases = data.get("vendor_aliases") or {}
    if not isinstance(aliases, dict):
        raise ValueError("vendor_aliases must be an object")
    bills = items(data.get("bills") or [], "bills", "vendor", aliases)
    invoices = items(data.get("invoices") or [], "invoices", "customer", aliases)
    rules = data.get("rules") or []
    for i, r in enumerate(rules):
        if not isinstance(r, dict) or not words(r.get("contains")).strip() or not r.get("kind") or not r.get("account"):
            raise ValueError(f"rules[{i}]: needs contains, kind and account")
        if r.get("direction") not in (None, "in", "out"):
            raise ValueError(f"rules[{i}]: direction must be in or out")
    lines, seen = [], set()
    for i, ln in enumerate(data.get("lines") or []):
        where = f"lines[{i}]"
        if not isinstance(ln, dict) or ln.get("id") in (None, "") or str(ln["id"]) in seen:
            raise ValueError(f"{where}: needs an id used once")
        seen.add(str(ln["id"]))
        if ln.get("direction") not in ("in", "out"):
            raise ValueError(f"{where}: direction must be in or out")
        amount = money(ln.get("amount"), where)
        if amount <= 0:
            raise ValueError(f"{where}: amount must be positive")
        lines.append({"id": str(ln["id"]), "date": day(ln.get("date"), where), "amount": amount, "direction": ln["direction"],
                      "words": words(ln.get("description")), "order": i})

    proposals, still_open = [], []
    open_by_side = {"out": bills, "in": invoices}
    for line in sorted(lines, key=lambda x: (x["date"], x["order"])):
        side = open_by_side[line["direction"]]
        found = find(line, side, use_tds=line["direction"] == "out")
        if found:
            key, kind = ("bills", "vendor_payment") if line["direction"] == "out" else ("invoices", "customer_payment")
            for it, _, _ in found:
                side.remove(it)
            applied = [{"id": it["id"], "amount": str(a), **({"tds": str(t)} if t else {})} for it, a, t in found]
            why = f"pays {found[0][0]['party']} " + ", ".join(it["id"] for it, _, _ in found)
            proposals.append({"line_id": line["id"], "kind": kind, key: applied, "why": why, "_amount": line["amount"]})
            continue
        named = sorted({it["party"] for it in side if any(n in line["words"] for n in it["names"])})
        if named:
            still_open.append({"line_id": line["id"], "reason": f"names {', '.join(named)} with open items, but no amount or date fits", "_amount": line["amount"]})
            continue
        rule = next((r for r in rules if words(r["contains"]) in line["words"] and r.get("direction") in (None, line["direction"])), None)
        if rule:
            proposals.append({"line_id": line["id"], "kind": rule["kind"], "account": rule["account"],
                              "why": f"rule: contains {rule['contains']!r}", "_amount": line["amount"]})
        else:
            still_open.append({"line_id": line["id"], "reason": "no bill, invoice or rule matched", "_amount": line["amount"]})

    by_kind = {}
    for p in proposals:
        k = by_kind.setdefault(p["kind"], {"count": 0, "amount": Decimal(0)})
        k["count"], k["amount"] = k["count"] + 1, k["amount"] + p["_amount"]
    totals = {
        "lines": len(lines), "proposed": len(proposals), "open": len(still_open),
        "in": str(sum((x["amount"] for x in lines if x["direction"] == "in"), Decimal("0.00"))),
        "out": str(sum((x["amount"] for x in lines if x["direction"] == "out"), Decimal("0.00"))),
        "open_amount": str(sum((o["_amount"] for o in still_open), Decimal("0.00"))),
        "by_kind": {k: {"count": v["count"], "amount": str(v["amount"])} for k, v in sorted(by_kind.items())},
    }
    for x in proposals + still_open:
        del x["_amount"]
    return {"proposals": proposals, "open": still_open, "totals": totals}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", nargs="?")
    a = p.parse_args(argv)
    try:
        data = json.loads(Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read())
        out = match(data)
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"ok": False, "reason": "bad_input", "detail": str(e)}))
        return 2
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
