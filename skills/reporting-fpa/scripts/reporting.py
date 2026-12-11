#!/usr/bin/env python3
"""Management reports from the books: statements, change analysis, forecast and 13-week cash.

Python 3.9+, standard library only. JSON in, JSON out. The model reads the trial balance from
the accounting app and passes it here; every total, ratio and variance is worked out here.

    reporting.py statements --in input.json    profit and loss, balance sheet, cash flow, ratios
    reporting.py flux       --in input.json    changes against another period and a budget, with what to explain
    reporting.py forecast   --in input.json    profit and loss for the months ahead
    reporting.py cash13     --in input.json    week-by-week cash for the next 13 weeks

`statements` input:
  {"period": {"from": "2026-11-01", "to": "2026-11-30"},
   "accounts": [{"name": "Sales", "type": "income", "opening": -500000, "closing": -620000, "non_cash": false}],
   "type_map": {"<the app's account type>": "<class>"}}
  Balances are debit-positive and credit-negative. `opening` is the balance at the end of the day
  before the period, `closing` at its end. For a profit and loss account, both count from the start
  of the financial year (so `opening` is 0 in the first month). The period must be inside one financial year.
  Classes: income, other_income, cost_of_sales, expense, other_expense, tax_expense, cash, receivable,
  current_asset, fixed_asset, other_asset, payable, current_liability, long_term_liability, equity.
  `non_cash` marks an expense with no payment, like depreciation.
  Two trial balances cannot tell a purchase paid in cash from one that a loan, a supplier or new
  shares paid for directly. So the investing and financing totals are `verified` only with evidence:
   "non_cash_items": [{"description": "Machine paid for by the lender", "amount": 100,
                       "asset": "fixed_asset", "funded_by": "long_term_liability"}],
   "non_cash_reviewed": true        # a person or the run read the period's entries on these accounts
  Each item is taken out of both sections it touched and listed apart. `funded_by` is
  long_term_liability, equity, payable or current_liability.

`flux` input:
  {"labels": {"current": "2026-11", "prior": "2026-10"}, "thresholds": {"amount": 5000, "percent": 10},
   "rows": [{"account": "Software", "type": "expense", "current": 42000, "prior": 30000, "budget": 35000}],
   "detail": {"Software": {"current": [{"party": "Vendor A", "amount": 30000}], "prior": [{"party": "Vendor A", "amount": 30000}]}}}
  Amounts are positive for normal income and normal cost.

`forecast` input:
  {"history": [{"month": "2026-09", "lines": {"Sales": 500000, "Salaries": 300000}}],
   "types": {"Sales": "income"},                      # a line not listed is a cost
   "months": 6, "default": {"method": "average", "months": 3},
   "lines": {"Sales": {"method": "growth", "percent": 2}, "Hosting": {"method": "percent_of", "of": "Sales", "percent": 4},
             "Rent": {"method": "last"}, "Insurance": {"method": "fixed", "amount": 10000}},
   "known": [{"month": "2027-01", "line": "Salaries", "amount": 50000, "mode": "add" | "set", "note": "new joiner"}]}

`cash13` input:
  {"as_of": "2026-12-07", "opening_cash": 1500000, "weeks": 13, "minimum_cash": 500000, "receivable_delay_days": 0,
   "receivables": [{"name": "Customer A INV-12", "amount": 400000, "date": "2026-12-20"}],
   "payables": [{"name": "Vendor B", "amount": 90000, "date": "2026-12-10"}],
   "recurring": [{"name": "Salaries", "amount": -800000, "every": "month", "day": 31},
                 {"name": "Card settlement", "amount": -20000, "every": "week", "weekday": 0}],
   "one_off": [{"name": "Advance tax", "amount": -60000, "date": "2026-12-15"}]}
  Receivables are money in and payables money out, both given as positive amounts. Recurring and
  one-off amounts carry their own sign. An item dated before `as_of` falls in week 1.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_reporting.py.
"""

import argparse
import calendar
import json
import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)
PL = ["income", "cost_of_sales", "expense", "other_income", "other_expense", "tax_expense"]
LABEL = {"income": "Revenue", "cost_of_sales": "Cost of sales", "expense": "Operating expenses", "other_income": "Other income",
         "other_expense": "Other expenses", "tax_expense": "Tax", "cash": "Cash and bank", "receivable": "Receivables",
         "current_asset": "Other current assets", "fixed_asset": "Fixed assets", "other_asset": "Other assets", "payable": "Payables",
         "current_liability": "Other current liabilities", "long_term_liability": "Long-term liabilities", "equity": "Equity"}
ASSETS = ["cash", "receivable", "current_asset", "fixed_asset", "other_asset"]
LIABILITIES = ["payable", "current_liability", "long_term_liability"]
ALIASES = {"revenue": "income", "sales": "income", "cost_of_goods_sold": "cost_of_sales", "cogs": "cost_of_sales", "direct_cost": "cost_of_sales",
           "expenses": "expense", "operating_expense": "expense", "bank": "cash", "accounts_receivable": "receivable",
           "other_current_asset": "current_asset", "stock": "current_asset", "inventory": "current_asset", "accounts_payable": "payable",
           "other_current_liability": "current_liability", "credit_card": "current_liability", "other_liability": "long_term_liability",
           "non_current_liability": "long_term_liability", "tax": "tax_expense"}


class BadInput(Exception):
    pass


def D(x):
    return ZERO if x in (None, "") else Decimal(str(x))


def q2(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(x):
    x = q2(x)
    return int(x) if x == x.to_integral_value() else float(x)


def pct(part, whole):
    return None if not whole else float((part / whole * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def ratio(a, b):
    return None if not b else float((a / b).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------- statements

def classify(account, type_map):
    raw = str(account.get("type") or "").strip()
    key = raw.lower().replace(" ", "_").replace("-", "_")
    cls = type_map.get(raw) or type_map.get(key) or ALIASES.get(key, key)
    if cls not in LABEL:
        raise BadInput(f"account {account.get('name')!r}: type {raw!r} is not a known class. Add it to type_map.")
    return cls


def statements(data):
    start, end = date.fromisoformat(data["period"]["from"]), date.fromisoformat(data["period"]["to"])
    days = (end - start).days + 1
    if days <= 0:
        raise BadInput("the period ends before it starts")
    type_map = data.get("type_map") or {}
    by_class = {c: [] for c in LABEL}
    for a in data["accounts"]:
        by_class[classify(a, type_map)].append(a)

    def sign(cls):
        return -1 if cls in ("income", "other_income") or cls in LIABILITIES or cls == "equity" else 1

    sections, period, ytd = {}, {}, {}
    for cls in PL:
        rows = []
        for a in by_class[cls]:
            opening, closing = D(a.get("opening")), D(a.get("closing"))
            rows.append({"name": a["name"], "group": a.get("group"), "period": num(sign(cls) * (closing - opening)), "year_to_date": num(sign(cls) * closing)})
        period[cls] = sum((D(r["period"]) for r in rows), ZERO)
        ytd[cls] = sum((D(r["year_to_date"]) for r in rows), ZERO)
        sections[cls] = {"label": LABEL[cls], "rows": sorted(rows, key=lambda r: -abs(r["period"])), "period": num(period[cls]), "year_to_date": num(ytd[cls])}

    def lines(v):
        gross = v["income"] - v["cost_of_sales"]
        operating = gross - v["expense"]
        before_tax = operating + v["other_income"] - v["other_expense"]
        return {"revenue": v["income"], "gross_profit": gross, "operating_profit": operating, "profit_before_tax": before_tax,
                "net_profit": before_tax - v["tax_expense"]}

    p, y = lines(period), lines(ytd)
    profit_and_loss = {"sections": [{"class": c, **sections[c]} for c in PL if sections[c]["rows"]],
                       **{k: {"period": num(p[k]), "year_to_date": num(y[k])} for k in p},
                       "margins": {"gross_percent": pct(p["gross_profit"], p["revenue"]), "operating_percent": pct(p["operating_profit"], p["revenue"]),
                                   "net_percent": pct(p["net_profit"], p["revenue"])}}

    close, moved = {}, {}
    bs_sections = []
    for cls in ASSETS + LIABILITIES + ["equity"]:
        rows = [{"name": a["name"], "group": a.get("group"), "opening": num(sign(cls) * D(a.get("opening"))), "closing": num(sign(cls) * D(a.get("closing")))}
                for a in by_class[cls]]
        close[cls] = sum((D(r["closing"]) for r in rows), ZERO)
        moved[cls] = sum((D(a.get("closing")) - D(a.get("opening")) for a in by_class[cls]), ZERO)     # debit-positive
        if rows:
            bs_sections.append({"class": cls, "label": LABEL[cls], "rows": rows, "opening": num(sum((D(r["opening"]) for r in rows), ZERO)), "closing": num(close[cls])})
    total_assets = sum((close[c] for c in ASSETS), ZERO)
    total_liabilities = sum((close[c] for c in LIABILITIES), ZERO)
    equity = close["equity"] + y["net_profit"]
    difference = total_assets - total_liabilities - equity
    balance_sheet = {"as_at": end.isoformat(), "sections": bs_sections, "total_assets": num(total_assets), "total_liabilities": num(total_liabilities),
                     "equity_before_profit": num(close["equity"]), "profit_this_year": num(y["net_profit"]), "total_equity": num(equity),
                     "balanced": abs(difference) < Decimal("0.01"), "difference": num(difference)}

    non_cash = sum(((D(a.get("closing")) - D(a.get("opening"))) for c in ("cost_of_sales", "expense", "other_expense") for a in by_class[c] if a.get("non_cash")), ZERO)
    working = {c: -moved[c] for c in ("receivable", "current_asset", "payable", "current_liability")}
    operating = p["net_profit"] + non_cash + sum(working.values(), ZERO)
    investing = -moved["fixed_asset"] - moved["other_asset"] - non_cash
    financing = -moved["long_term_liability"] - moved["equity"]
    # What the balances alone cannot prove: a change in assets bought, loans or equity may be cash or not.
    touched = [label for label, value in (("fixed and other assets", investing), ("long-term liabilities", moved["long_term_liability"]),
                                          ("equity", moved["equity"])) if value != 0]
    non_cash_items = []
    for item in data.get("non_cash_items") or []:
        amount, asset, funded = D(item["amount"]), item.get("asset", "fixed_asset"), item.get("funded_by")
        if amount <= 0 or asset not in ("fixed_asset", "other_asset") or funded not in ("long_term_liability", "equity", "payable", "current_liability"):
            raise BadInput(f"non-cash item {item.get('description')!r}: give a positive amount, asset (fixed_asset, other_asset) and funded_by")
        investing += amount                     # no cash left for this purchase
        if funded in ("long_term_liability", "equity"):
            financing -= amount                 # and no cash came in for it
        else:
            working[funded] -= amount
            operating -= amount
        non_cash_items.append({"description": item.get("description", ""), "amount": num(amount), "asset": asset, "funded_by": funded})
    verified = not touched or bool(data.get("non_cash_reviewed")) or bool(non_cash_items)
    cash_change = moved["cash"]
    cash_opening = sum((D(a.get("opening")) for a in by_class["cash"]), ZERO)
    check = operating + investing + financing - cash_change
    cash_flow = {"net_profit": num(p["net_profit"]), "non_cash_costs": num(non_cash),
                 "non_cash_items": non_cash_items, "sections_verified": verified,
                 "working_capital": {"receivables": num(working["receivable"]), "other_current_assets": num(working["current_asset"]),
                                     "payables": num(working["payable"]), "other_current_liabilities": num(working["current_liability"])},
                 "operating": num(operating), "investing": num(investing), "financing": num(financing),
                 "net_change": num(operating + investing + financing), "cash_opening": num(cash_opening), "cash_closing": num(cash_opening + cash_change),
                 "agrees_with_cash_accounts": abs(check) < Decimal("0.01"), "difference": num(check)}

    current_assets = close["cash"] + close["receivable"] + close["current_asset"]
    current_liabilities = close["payable"] + close["current_liability"]
    costs = period["cost_of_sales"] + period["expense"]
    burn = -operating if operating < 0 else ZERO
    ratios = {"working_capital": num(current_assets - current_liabilities), "current_ratio": ratio(current_assets, current_liabilities),
              "quick_ratio": ratio(close["cash"] + close["receivable"], current_liabilities),
              "days_sales_outstanding": None if not p["revenue"] else float((close["receivable"] / p["revenue"] * days).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)),
              "days_payables_outstanding": None if not costs else float((close["payable"] / costs * days).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)),
              "cash": num(close["cash"]), "cash_burn": num(burn),
              "runway_periods": None if not burn else float((close["cash"] / burn).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))}
    problems = []
    if not balance_sheet["balanced"]:
        problems.append(f"the balance sheet is out by {num(difference)}: the trial balance given does not balance, or an account is missing")
    if not cash_flow["agrees_with_cash_accounts"]:
        problems.append(f"the cash flow is out by {num(check)} against the cash accounts: an opening balance is wrong or missing")
    if not verified:
        problems.append(f"the investing and financing totals are not verified: {', '.join(touched)} changed, and the balances alone cannot tell "
                        "a cash purchase from one paid for directly by a loan, a supplier or new shares. Read the period's entries on these "
                        "accounts, give each one with no bank line as `non_cash_items`, then set `non_cash_reviewed`.")
    return {"period": data["period"], "days": days, "profit_and_loss": profit_and_loss, "balance_sheet": balance_sheet,
            "cash_flow": cash_flow, "ratios": ratios, "problems": problems}


# ---------------------------------------------------------------- flux

def drivers(detail, top=5):
    now, was = {}, {}
    for target, rows in ((now, detail.get("current") or []), (was, detail.get("prior") or [])):
        for r in rows:
            target[r["party"]] = target.get(r["party"], ZERO) + D(r["amount"])
    out = [{"party": k, "current": num(now.get(k, ZERO)), "prior": num(was.get(k, ZERO)), "change": num(now.get(k, ZERO) - was.get(k, ZERO)),
            "what": "new" if k not in was else "stopped" if k not in now else "changed"} for k in set(now) | set(was) if now.get(k, ZERO) != was.get(k, ZERO)]
    return sorted(out, key=lambda r: -abs(r["change"]))[:top]


def flux(data):
    th = data.get("thresholds") or {}
    th_amount, th_pct = D(th.get("amount", 0)), D(th.get("percent", 0))
    income_types = ("income", "other_income")

    def big(change, base):
        if abs(change) < th_amount or change == 0:
            return False
        return base == 0 or abs(change / base * 100) >= th_pct

    rows, totals = [], {k: {"income": ZERO, "cost": ZERO} for k in ("current", "prior", "budget")}
    has_budget = any(r.get("budget") is not None for r in data["rows"])
    for r in data["rows"]:
        is_income = str(r.get("type", "expense")).lower() in income_types
        cur, prior = D(r.get("current")), D(r.get("prior"))
        change = cur - prior
        row = {"account": r["account"], "type": r.get("type", "expense"), "current": num(cur), "prior": num(prior), "change": num(change),
               "change_percent": pct(change, abs(prior)), "good": (change > 0) == is_income if change else None,
               "explain": big(change, prior), "why_flagged": []}
        if row["explain"]:
            row["why_flagged"].append("new this period" if prior == 0 else "stopped this period" if cur == 0 else "change above the thresholds")
        for k, v in (("current", cur), ("prior", prior)):
            totals[k]["income" if is_income else "cost"] += v
        if r.get("budget") is not None:
            budget = D(r["budget"])
            totals["budget"]["income" if is_income else "cost"] += budget
            over = cur - budget
            row.update(budget=num(budget), budget_variance=num(over), budget_variance_percent=pct(over, abs(budget)),
                       budget_good=(over > 0) == is_income if over else None)
            if big(over, budget):
                row["explain"] = True
                row["why_flagged"].append("away from the budget by more than the thresholds")
        if r["account"] in (data.get("detail") or {}):
            row["drivers"] = drivers(data["detail"][r["account"]])
        rows.append(row)
    rows.sort(key=lambda r: -abs(r["change"]))

    def summary(k):
        return {"income": num(totals[k]["income"]), "cost": num(totals[k]["cost"]), "profit": num(totals[k]["income"] - totals[k]["cost"])}

    return {"labels": data.get("labels") or {}, "thresholds": {"amount": num(th_amount), "percent": float(th_pct)}, "rows": rows,
            "to_explain": [r["account"] for r in rows if r["explain"]],
            "totals": {"current": summary("current"), "prior": summary("prior"), **({"budget": summary("budget")} if has_budget else {})}}


# ---------------------------------------------------------------- forecast

def next_months(last, n):
    y, m = (int(p) for p in last.split("-"))
    out = []
    for _ in range(n):
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        out.append(f"{y:04d}-{m:02d}")
    return out


def forecast(data):
    history = sorted(data["history"], key=lambda h: h["month"])
    if not history:
        raise BadInput("forecast needs at least one month of history")
    months = next_months(history[-1]["month"], int(data.get("months", 6)))
    types = data.get("types") or {}
    default = data.get("default") or {"method": "average", "months": 3}
    names = []
    for h in history:
        names += [n for n in h["lines"] if n not in names]
    names += [n for n in (data.get("lines") or {}) if n not in names]
    series, assumptions, later = {}, {}, []
    for name in names:
        rule = (data.get("lines") or {}).get(name) or default
        past = [D(h["lines"].get(name)) for h in history]
        method = rule.get("method", "average")
        if method == "percent_of":
            later.append((name, rule))
            continue
        if method == "average":
            n = min(int(rule.get("months", 3)), len(past))
            base = sum(past[-n:], ZERO) / n
            values, text = [base] * len(months), f"average of the last {n} months"
        elif method == "last":
            values, text = [past[-1]] * len(months), "same as the last month"
        elif method == "growth":
            g = 1 + D(rule.get("percent")) / 100
            values, text = [past[-1] * g ** (i + 1) for i in range(len(months))], f"last month, growing {rule.get('percent')}% a month"
        elif method == "fixed":
            values, text = [D(rule["amount"])] * len(months), f"fixed at {num(D(rule['amount']))} a month"
        else:
            raise BadInput(f"line {name!r}: unknown method {method!r}")
        series[name], assumptions[name] = values, text
    notes = []
    known = data.get("known") or []
    for k in known:
        if k["month"] not in months:
            raise BadInput(f"known change for {k['line']!r}: {k['month']} is outside the forecast months")

    def apply_known(name):
        for k in known:
            if k["line"] != name:
                continue
            i = months.index(k["month"])
            if k.get("mode", "add") == "set":
                series[name][i] = D(k["amount"])
            else:                                   # a lasting change: from that month on
                for j in range(i, len(months)):
                    series[name][j] += D(k["amount"])
            notes.append(f"{name}: {'set to' if k.get('mode') == 'set' else 'changed by'} {num(D(k['amount']))} {'in' if k.get('mode') == 'set' else 'from'} {k['month']}"
                         + (f" ({k['note']})" if k.get("note") else ""))

    percent_lines = {name for name, _ in later}
    for k in known:                             # a line that exists only as known amounts
        if k["line"] not in series and k["line"] not in percent_lines:
            series[k["line"]] = [ZERO] * len(months)
            assumptions[k["line"]] = "known amounts only"
    for name in list(series):
        apply_known(name)
    # A percentage line is worked out after the known changes of the line it follows, then takes its own.
    while later:
        ready = [(name, rule) for name, rule in later if rule.get("of") in series]
        if not ready:
            name, rule = later[0]
            raise BadInput(f"line {name!r}: percent_of needs another forecast line, got {rule.get('of')!r}")
        for name, rule in ready:
            series[name] = [v * D(rule["percent"]) / 100 for v in series[rule["of"]]]
            assumptions[name] = f"{rule['percent']}% of {rule['of']}, after its known changes"
            apply_known(name)
        later = [x for x in later if x not in ready]
    out_months = []
    for i, month in enumerate(months):
        lines = {n: num(series[n][i]) for n in series}
        income = sum((D(v) for n, v in lines.items() if types.get(n) == "income"), ZERO)
        cost = sum((D(v) for n, v in lines.items() if types.get(n) != "income"), ZERO)
        out_months.append({"month": month, "lines": lines, "income": num(income), "cost": num(cost), "profit": num(income - cost)})
    return {"months": out_months, "assumptions": assumptions, "known_changes": notes,
            "totals": {"income": num(sum((D(m["income"]) for m in out_months), ZERO)), "cost": num(sum((D(m["cost"]) for m in out_months), ZERO)),
                       "profit": num(sum((D(m["profit"]) for m in out_months), ZERO))},
            "history_months": [h["month"] for h in history]}


# ---------------------------------------------------------------- 13-week cash

def recurring_dates(item, start, end):
    first = max(start, date.fromisoformat(item["from"])) if item.get("from") else start
    last = min(end, date.fromisoformat(item["to"])) if item.get("to") else end
    out = []
    if item.get("every") == "week":
        d = first
        while d <= last:
            if d.weekday() == int(item.get("weekday", 0)):
                out.append(d)
            d += timedelta(days=1)
    elif item.get("every") == "month":
        y, m = first.year, first.month
        while (y, m) <= (last.year, last.month):
            d = date(y, m, min(int(item.get("day", 1)), calendar.monthrange(y, m)[1]))
            if first <= d <= last:
                out.append(d)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    else:
        raise BadInput(f"recurring item {item.get('name')!r}: every must be week or month")
    return out


def cash13(data):
    as_of = date.fromisoformat(data["as_of"])
    n = int(data.get("weeks", 13))
    end = as_of + timedelta(days=7 * n - 1)
    delay = timedelta(days=int(data.get("receivable_delay_days", 0)))
    items, beyond = [], ZERO
    for kind, sign, shift in (("receivables", 1, delay), ("payables", -1, timedelta(0))):
        for r in data.get(kind) or []:
            items.append({"name": r["name"], "amount": sign * D(r["amount"]), "date": date.fromisoformat(r["date"]) + shift, "kind": kind[:-1]})
    for r in data.get("one_off") or []:
        items.append({"name": r["name"], "amount": D(r["amount"]), "date": date.fromisoformat(r["date"]), "kind": "one_off"})
    for r in data.get("recurring") or []:
        for d in recurring_dates(r, as_of, end):
            items.append({"name": r["name"], "amount": D(r["amount"]), "date": d, "kind": "recurring"})
    cash = D(data["opening_cash"])
    minimum = D(data["minimum_cash"]) if data.get("minimum_cash") is not None else None
    weeks = []
    for w in range(n):
        first, last = as_of + timedelta(days=7 * w), as_of + timedelta(days=7 * w + 6)
        mine = [i for i in items if (first <= i["date"] <= last) or (w == 0 and i["date"] < first)]
        money_in = sum((i["amount"] for i in mine if i["amount"] > 0), ZERO)
        money_out = sum((-i["amount"] for i in mine if i["amount"] < 0), ZERO)
        closing = cash + money_in - money_out
        weeks.append({"week": w + 1, "from": first.isoformat(), "to": last.isoformat(), "opening": num(cash), "in": num(money_in), "out": num(money_out),
                      "closing": num(closing), "below_minimum": minimum is not None and closing < minimum,
                      "items": [{"name": i["name"], "amount": num(i["amount"]), "date": i["date"].isoformat(), "kind": i["kind"],
                                 **({"overdue": True} if i["date"] < as_of else {})} for i in sorted(mine, key=lambda i: (i["date"], i["name"]))]})
        cash = closing
    beyond = sum((i["amount"] for i in items if i["date"] > end), ZERO)
    low = min(weeks, key=lambda w: w["closing"])
    return {"as_of": data["as_of"], "weeks": weeks, "opening_cash": num(D(data["opening_cash"])), "closing_cash": num(cash),
            "total_in": num(sum((D(w["in"]) for w in weeks), ZERO)), "total_out": num(sum((D(w["out"]) for w in weeks), ZERO)),
            "lowest": {"week": low["week"], "closing": low["closing"]},
            "weeks_below_minimum": [w["week"] for w in weeks if w["below_minimum"]],
            "first_week_below_zero": next((w["week"] for w in weeks if w["closing"] < 0), None),
            "after_the_window": num(beyond)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["statements", "flux", "forecast", "cash13"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = {"statements": statements, "flux": flux, "forecast": forecast, "cash13": cash13}[a.command](data)
    except (BadInput, KeyError, ValueError, ArithmeticError, OSError) as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
        return 1
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
