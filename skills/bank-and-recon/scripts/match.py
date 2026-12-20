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

Naming. Description and names are compared squashed: lower case with everything but letters and digits removed, so
"WAKE FIT" is "wakefit" and "APOLLO.IO" contains "apollo". A party is named when the description holds its first word
of 4 or more characters once company suffixes are dropped ("Acme Widgets Private Limited": acme), any such word of a
"(dba X)" in its name, or an alias.

A line that pays a bill is matched to the bill, never coded: bills first, then invoices, then rules.
- Money out pays bills of a named vendor, dated at most 7 days after the line (a card charge can come first) and at
  most 60 days before it. The amount
  equals the balance or the balance minus `tds`, within 0.01. Several fit: the bill whose number is in the
  description, then the full balance before the net one, then the oldest. None fits alone: the fewest bills of one
  vendor, oldest first, whose amounts add up exactly. A bill is used once.
- Money in pays invoices of a named customer dated on or before the line, the same way (no TDS, no 60-day limit).
  With no exact match, a line within 2% of exactly one invoice, or of exactly one smallest set of one customer's
  invoices, is proposed with the received amount applied oldest first and `difference` (balance minus amount) left
  open as an exchange difference.
- Money out that names a vendor with open bills and matches none stays open, never coded by a rule, since coding it
  would book the expense twice. Money in that names a customer and matches no invoice goes on to the rules, and stays
  open only when no rule fits. An open line within 1.00 of exactly one bill, or naming a customer with exactly one
  open invoice, gives the difference in its reason and that item as `candidate`.
- Then the first rule, in order, whose `contains` is in the description and whose direction fits.
Lines are taken by date, then in input order.

Out:
    {"proposals": [{"line_id", "kind": "vendor_payment" | "customer_payment" | <rule kind>,
                    "bills" | "invoices": [{"id", "amount", "tds" (when held back)}] or "account",
                    "difference" (exchange difference only), "why"}],
     "open":      [{"line_id", "reason", "candidate" (optional): {"id", "number", "balance"}}],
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
ZERO = Decimal("0.00")
SUFFIXES = re.compile(r"\b(private limited|pvt ltd|pvt|limited|ltd|llp|llc|inc|corporation|corp|pbc|co)\b")
MAX_ITEMS_PER_PARTY = 12  # 2^12 subsets at most for one payment
BILL_WINDOW = (7, 60)  # a card charge can come a few days before the bill date
FX_SHARE = Decimal("0.02")
BREAK_LIMIT = Decimal("1.00")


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


def squash(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def name_keys(name, aliases):
    """The squashed words that name a party on a bank line."""
    lower = str(name).lower()
    dba = re.search(r"\(\s*dba\s+([^)]*)\)", lower)
    main = re.sub(r"\([^)]*\)", " ", lower)
    own = [w for w in re.findall(r"[a-z0-9]+", SUFFIXES.sub(" ", re.sub(r"[^a-z0-9]+", " ", main))) if len(w) >= 4]
    keys = set(own[:1])
    if dba:
        keys |= {w for w in re.findall(r"[a-z0-9]+", dba.group(1)) if len(w) >= 4}
    keys |= {squash(w) for w, n in aliases.items() if squash(n) == squash(name) and squash(w)}
    return keys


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
        out.append({"id": str(it["id"]), "number": str(it.get("number") or ""), "party": it[party_key], "date": day(it.get("date"), where),
                    "balance": balance, "tds": tds, "keys": name_keys(it[party_key], aliases), "order": i})
    return out


def named(line, open_items, window):
    """Open items whose party the line names, dated within (days before, days after) of the line, or on or before it."""
    before, after = window or (0, None)
    return [it for it in open_items if any(k in line["squashed"] for k in it["keys"])
            and -before <= (line["date"] - it["date"]).days and (after is None or (line["date"] - it["date"]).days <= after)]


def by_party(cands):
    parties = sorted({it["party"] for it in cands}, key=lambda p: min((it["date"], it["order"]) for it in cands if it["party"] == p))
    for party in parties:
        yield sorted((it for it in cands if it["party"] == party), key=lambda it: (it["date"], it["order"]))[:MAX_ITEMS_PER_PARTY]


def exact(line, cands, use_tds):
    """The bills (or invoices) one line pays exactly, as [(item, amount, tds)], or None."""
    amounts = lambda it: [(it["balance"], ZERO)] + ([(it["balance"] - it["tds"], it["tds"])] if use_tds and it["tds"] else [])  # noqa: E731
    in_text = lambda it: len(squash(it["number"])) >= 3 and squash(it["number"]) in line["squashed"]  # noqa: E731
    singles = [((not in_text(it), rank, it["date"], it["order"]), it, amt, tds) for it in cands
               for rank, (amt, tds) in enumerate(amounts(it)) if abs(amt - line["amount"]) <= CENT]
    if singles:
        _, it, amt, tds = min(singles, key=lambda s: s[0])
        return [(it, amt, tds)]
    for own in by_party(cands):
        for size in range(2, len(own) + 1):
            for group in combinations(own, size):
                for net in ([False, True] if use_tds else [False]):
                    pick = [(it, it["balance"] - it["tds"], it["tds"]) if net else (it, it["balance"], ZERO) for it in group]
                    if net and not any(t for _, _, t in pick):
                        continue
                    if abs(sum(a for _, a, _ in pick) - line["amount"]) <= CENT:
                        return pick
    return None


def near(line, cands):
    """Exactly one invoice, or one smallest set of one customer's invoices, within 2% of the line, or None."""
    close = lambda group: abs(sum(it["balance"] for it in group) - line["amount"]) <= FX_SHARE * sum(it["balance"] for it in group)  # noqa: E731
    singles = [it for it in cands if close([it])]
    if singles:
        return singles if len(singles) == 1 else None
    for size in range(2, MAX_ITEMS_PER_PARTY + 1):
        found = [list(g) for own in by_party(cands) for g in combinations(own, size) if close(g)]
        if found:
            return found[0] if len(found) == 1 else None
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
        if not isinstance(r, dict) or not squash(r.get("contains")) or not r.get("kind") or not r.get("account"):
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
                      "squashed": squash(ln.get("description")), "order": i})

    proposals, still_open = [], []
    for line in sorted(lines, key=lambda x: (x["date"], x["order"])):
        out = line["direction"] == "out"
        side = bills if out else invoices
        key, kind, noun = ("bills", "vendor_payment", "bill") if out else ("invoices", "customer_payment", "invoice")
        cands = named(line, side, BILL_WINDOW if out else None)
        found = exact(line, cands, use_tds=out)
        if found:
            for it, _, _ in found:
                side.remove(it)
            applied = [{"id": it["id"], "amount": str(a), **({"tds": str(t)} if t else {})} for it, a, t in found]
            why = f"pays {found[0][0]['party']} " + ", ".join(it["number"] or it["id"] for it, _, _ in found)
            proposals.append({"line_id": line["id"], "kind": kind, key: applied, "why": why, "_amount": line["amount"]})
            continue
        group = None if out else near(line, cands)
        if group:
            left, applied = line["amount"], []
            for it in group:
                part = min(left, it["balance"])
                left -= part
                applied.append({"id": it["id"], "amount": str(part)})
                side.remove(it)
            difference = sum(it["balance"] for it in group) - line["amount"]
            numbers = ", ".join(it["number"] or it["id"] for it in group)
            proposals.append({"line_id": line["id"], "kind": kind, key: applied, "difference": str(difference),
                              "why": f"exchange difference {difference} left open on {numbers}", "_amount": line["amount"]})
            continue
        rule = next((r for r in rules if squash(r["contains"]) in line["squashed"] and r.get("direction") in (None, line["direction"])), None)
        if cands and (out or not rule):
            gap = lambda it: min(abs(it["balance"] - line["amount"]), abs(it["balance"] - it["tds"] - line["amount"]))  # noqa: E731
            close = [it for it in cands if gap(it) <= BREAK_LIMIT] if out else (cands if len(cands) == 1 else [])
            if len(close) == 1:
                it = close[0]
                still_open.append({"line_id": line["id"], "reason": f"amount differs by {gap(it)} from {noun} {it['number'] or it['id']}",
                                   "candidate": {"id": it["id"], "number": it["number"], "balance": str(it["balance"])}, "_amount": line["amount"]})
            else:
                parties = ", ".join(sorted({it["party"] for it in cands}))
                still_open.append({"line_id": line["id"], "reason": f"names {parties} with open items, but no amount fits", "_amount": line["amount"]})
            continue
        if rule:
            proposals.append({"line_id": line["id"], "kind": rule["kind"], "account": rule["account"],
                              "why": f"rule: contains {rule['contains']!r}", "_amount": line["amount"]})
        else:
            still_open.append({"line_id": line["id"], "reason": "no bill, invoice or rule matched", "_amount": line["amount"]})

    by_kind = {}
    for p in proposals:
        k = by_kind.setdefault(p["kind"], {"count": 0, "amount": ZERO})
        k["count"], k["amount"] = k["count"] + 1, k["amount"] + p["_amount"]
    totals = {
        "lines": len(lines), "proposed": len(proposals), "open": len(still_open),
        "in": str(sum((x["amount"] for x in lines if x["direction"] == "in"), ZERO)),
        "out": str(sum((x["amount"] for x in lines if x["direction"] == "out"), ZERO)),
        "open_amount": str(sum((o["_amount"] for o in still_open), ZERO)),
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
