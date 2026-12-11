#!/usr/bin/env python3
"""Monthly payroll: leave cut, tax withheld, statutory deductions, net pay, journal.

Python 3.9+, standard library only. JSON in, JSON out. No knowledge of any app, host or model.
Every rate, slab and rule comes from the input (a country table plus the company's policy), so
the same script serves any company. Nothing is rounded or summed by a model.

    payroll.py run    --in payroll_input.json [--out result.json]
    payroll.py record --in posted.json [--history history.json] [--csv payout.csv] [--replace]
                      [--result result.json --confirmed]
    payroll.py payslips --in posted.json --month YYYY-MM [--result result.json --confirmed]
    payroll.py withheld --in posted.json --month YYYY-MM [--result result.json --confirmed]

The result's `posting` (journal, payments, history line) is what the user approves when the month is
posted. Two pay sheets can give the same journal and pay different people, so the payout list and the
history are always made from the approved `posting`, never from a result worked out again later.

A proposal approved before the posting held the pay sheet has the journal alone as its payload. For
it, `record` takes the pay sheet from `--result` only when that result's journal equals the approved
one, and only with `--confirmed`: the user saw the payments (the refusal prints them) and said they
are the ones approved. The journal alone cannot tell who was paid what.

Everything that describes a payroll already posted reads the approved posting (`posted.json`), never
the working result, which a later run may have replaced. `posted.json` is written by
`finance_state.py check --save` from the approval log of the written journal, and `--month` must be its month:
  payslips  each employee's row and year to date, with the approved payment. The posting holds them as
            `pay_sheet`. A posting saved without it takes the rows from `--result` only when that result's
            payments and history line (and journal) equal the approved ones, and only with `--confirmed`:
            equal totals do not prove the components or the year to date. If they differ, the rows of the
            posted payroll are not on file and the command stops.
  withheld  the tax withheld on salaries in the posted month, for the tax deposit.

`record` saves what follows a posted journal, from that approved `posting` (`--in`): the month's line in the
payroll history, and the payout list (employee id, name, amount, reference; never bank details). It is
safe to run again after a run that stopped: the same month with the same figures changes nothing, and
the payout file is written again from the same result. A month already in the history with other
figures is refused unless `--replace` is given (only when the user says this run replaces the earlier one).

Input:
  {
    "month": "2026-10",
    "tax_table": { ... },          # one regime from the country pack (see engine/packs/)
    "policy": {
      "leave": {"day_rate": {"basis": "fixed" | "calendar" | "working", "days": 30}},
      "tax": {"method": "level_with_leave_saving" | "remaining_months"},
      "professional_tax": {"min_earned": 25000, "amount": 200, "month_amounts": {"2": 300}},
      "statutory": [{"name": "PF", "base": "Basic" | "gross", "employee_rate": 12, "employer_rate": 12,
                     "base_ceiling": 15000, "only_if_gross_at_most": null, "round": "rupee" | "rupee_up"}],
      "payment_reference": "SALARY {YYYY}-{MM} {emp_id}",        # tokens: {MON} {YY} {YYYY} {MM} {emp_id} {name}
      "accounts": {"salary_expense": "...", "salary_payable": "Salary Payable - {name}", "tax_payable": "...", ...}
    },
    "employees": [{"id", "name", "monthly_gross", "extra_annual_income", "joined", "left",
                   "components": [{"name": "Basic", "percent_of_gross": 50},
                                  {"name": "HRA", "percent_of": "Basic", "percent": 80},
                                  {"name": "Allowance", "remainder": true}]}],
    "inputs": {"<emp id>": {"unpaid_leave_days": 1, "reimbursement": 0, "advance": 0, "arrear": 0, "working_days": 22,
                            "claims": [{"id": "C00012", "amount": 100, "payable_account": "Employee Claims Payable"}]}},
    "history": {"2026-04": {"<emp id>": {"leave_cut": 0, "tax": 9000, "earned": 100000}}},   # earlier months, as `month_entry` gave them
    "ytd": {"<emp id>": {"leave_cut": 0, "tax": 0, "earned": 0, "months": 6}}   # or the totals of the earlier months of this tax year
  }

Two ways to pay an employee back with the salary, never both for the same money:
  claims         expense claims already posted to the books (expense, owed to the employee). The journal
                 debits the payable account the claim was posted to, so the amount owed is cleared and the
                 expense is not booked a second time. Each has the claim's id; an id is paid once.
  reimbursement  an amount that is not in the books yet. The journal books it as an expense.

`history` may hold any months: only those of this tax year before `month` are added up. The
result's `month_entry` is this month's line to add to it. An account name in `accounts` may
carry {name} or {emp_id}, for books that keep one account per employee.

Tax methods:
  level_with_leave_saving  Standard monthly tax = yearly tax on the full projected income / months in
                           service this tax year. When unpaid leave cuts pay, the whole yearly tax
                           saving of that cut comes off the same month's tax.
  remaining_months         (Yearly tax on income earned so far plus income still expected, less tax
                           already withheld) / months left, this month included.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_payroll.py.
"""

import argparse
import calendar
import csv
import json
import sys
from collections import Counter
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from pathlib import Path

ZERO = Decimal(0)
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


class BadInput(Exception):
    pass


def D(x):
    if x is None or x == "":
        return ZERO
    return Decimal(str(x))


def paise(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def rupee(x, mode="rupee"):
    return x.quantize(Decimal(1), rounding=ROUND_CEILING if mode == "rupee_up" else ROUND_HALF_UP)


def num(x):
    x = paise(x)
    return int(x) if x == x.to_integral_value() else float(x)


# ---------------------------------------------------------------- yearly tax

def slab_tax(taxable, slabs):
    """slabs: [{"up_to": 400000, "rate": 0}, ..., {"up_to": null, "rate": 30}] in rising order."""
    tax, floor = ZERO, ZERO
    for s in slabs:
        top = None if s.get("up_to") is None else D(s["up_to"])
        if taxable > floor:
            part = (taxable if top is None else min(taxable, top)) - floor
            tax += part * D(s["rate"]) / 100
        if top is None:
            break
        floor = top
    return tax


def yearly_tax(income, table):
    """Tax for a year on salary income, by one regime table. Returns an unrounded Decimal."""
    taxable = max(ZERO, income - D(table.get("standard_deduction")))
    tax = slab_tax(taxable, table["slabs"])
    rebate = table.get("rebate") or {}
    if rebate:
        limit = D(rebate["income_up_to"])
        if taxable <= limit:
            tax = ZERO
        elif rebate.get("marginal_relief"):
            tax = min(tax, taxable - limit)
    with_surcharge = tax
    prev_rate = ZERO
    for s in table.get("surcharge") or []:      # [{"above": 5000000, "rate": 10}, ...] rising
        edge, rate = D(s["above"]), D(s["rate"])
        if taxable > edge:
            at_edge = slab_tax(edge, table["slabs"]) * (1 + prev_rate / 100)
            with_surcharge = min(tax * (1 + rate / 100), at_edge + (taxable - edge))
        prev_rate = rate
    return with_surcharge * (1 + D(table.get("cess_percent")) / 100)


# ---------------------------------------------------------------- one employee

def months_in_service(emp, month, table):
    """How many months of this tax year the employee is paid for, and how many are left from this month on."""
    start_m = int(table.get("year_start_month", 4))
    y, m = (int(p) for p in month.split("-"))
    first = (y if m >= start_m else y - 1, start_m)
    months = [((first[0] + (first[1] - 1 + i) // 12), (first[1] - 1 + i) % 12 + 1) for i in range(12)]

    def ym(s):
        return (int(s[:4]), int(s[5:7])) if s else None

    joined, left = ym(emp.get("joined")), ym(emp.get("left"))
    served = [x for x in months if (not joined or x >= joined) and (not left or x <= left)]
    remaining = [x for x in served if x >= (y, m)]
    if (y, m) not in served:
        raise BadInput(f"employee {emp['id']} is not in service in {month}")
    return len(served), len(remaining)


def split_components(emp, gross):
    out, used = {}, ZERO
    for c in emp.get("components") or []:
        if c.get("remainder"):
            continue
        if "amount" in c:
            v = D(c["amount"])
        elif "percent_of_gross" in c:
            v = gross * D(c["percent_of_gross"]) / 100
        elif "percent_of" in c:
            if c["percent_of"] not in out:
                raise BadInput(f"component {c['name']}: {c['percent_of']} must come before it")
            v = out[c["percent_of"]] * D(c["percent"]) / 100
        else:
            raise BadInput(f"component {c.get('name')}: needs amount, percent_of_gross, percent_of or remainder")
        out[c["name"]] = paise(v)
        used += out[c["name"]]
    for c in emp.get("components") or []:
        if c.get("remainder"):
            out[c["name"]] = paise(gross - used)
            used = gross
    if out and paise(used) != paise(gross):
        raise BadInput(f"employee {emp['id']}: components add up to {used}, gross is {gross}")
    return out


def day_rate_days(policy, month, inp):
    rule = (policy.get("leave") or {}).get("day_rate") or {"basis": "fixed", "days": 30}
    basis = rule.get("basis", "fixed")
    if basis == "fixed":
        return D(rule.get("days", 30))
    if basis == "calendar":
        y, m = (int(p) for p in month.split("-"))
        return D(calendar.monthrange(y, m)[1])
    if basis == "working":
        if not inp.get("working_days"):
            raise BadInput("day rate basis 'working' needs working_days in the month's inputs")
        return D(inp["working_days"])
    raise BadInput(f"unknown day rate basis {basis!r}")


def professional_tax(policy, month, earned):
    pt = policy.get("professional_tax")
    if not pt:
        return ZERO
    m = str(int(month[5:7]))
    for slab in sorted(pt.get("slabs") or [pt], key=lambda s: -D(s.get("min_earned"))):
        if earned >= D(slab.get("min_earned")):
            return D((slab.get("month_amounts") or {}).get(m, slab.get("amount")))
    return ZERO


def pay_one(emp, inp, ytd, month, policy, table):
    gross = D(emp["monthly_gross"])
    leave_days = D(inp.get("unpaid_leave_days"))
    if leave_days < 0:
        raise BadInput(f"employee {emp['id']}: unpaid leave days below 0")
    days = day_rate_days(policy, month, inp)
    leave_cut = paise(gross / days * leave_days)
    if leave_cut > gross:
        raise BadInput(f"employee {emp['id']}: leave cut is more than the gross")
    earned = gross - leave_cut
    arrear, reimb, advance = D(inp.get("arrear")), D(inp.get("reimbursement")), D(inp.get("advance"))
    claims = []
    for c in inp.get("claims") or []:
        if not str(c.get("id") or "").strip() or D(c.get("amount")) <= 0:
            raise BadInput(f"employee {emp['id']}: a claim needs its id and an amount above 0")
        claims.append({"id": str(c["id"]).strip(), "amount": num(D(c["amount"])), "payable_account": c.get("payable_account") or ""})
    claims_paid = sum((D(c["amount"]) for c in claims), ZERO)
    served, remaining = months_in_service(emp, month, table)
    extra = D(emp.get("extra_annual_income"))
    method = (policy.get("tax") or {}).get("method", "remaining_months")
    earlier_cut = D(ytd.get("leave_cut"))
    work = {}
    if method == "level_with_leave_saving":
        full_income = gross * served + extra
        standard = rupee(yearly_tax(full_income, table) / served)
        before = yearly_tax(full_income - earlier_cut, table)
        after = yearly_tax(full_income - earlier_cut - leave_cut, table)
        saving = paise(before - after)
        tax = max(ZERO, rupee(standard - saving))
        work = {"projected_income": num(full_income), "standard_monthly_tax": num(standard),
                "yearly_tax_before_leave": num(before), "yearly_tax_after_leave": num(after), "tax_saving": num(saving)}
    elif method == "remaining_months":
        projected = D(ytd.get("earned")) + earned + arrear + gross * (remaining - 1) + extra
        year_tax = yearly_tax(projected, table)
        tax = max(ZERO, rupee((year_tax - D(ytd.get("tax"))) / remaining))
        work = {"projected_income": num(projected), "yearly_tax": num(year_tax),
                "tax_withheld_before": num(D(ytd.get("tax"))), "months_left": remaining}
    else:
        raise BadInput(f"unknown tax method {method!r}")

    comps = split_components(emp, gross)
    ratio = earned / gross if gross else ZERO
    statutory = []
    for s in policy.get("statutory") or []:
        limit = s.get("only_if_gross_at_most")
        if limit is not None and gross > D(limit):
            continue
        if s.get("base", "gross") == "gross":
            base = earned
        elif s["base"] in comps:
            base = comps[s["base"]] * ratio
        else:
            raise BadInput(f"{s['name']}: employee {emp['id']} has no component {s['base']!r}")
        if s.get("base_ceiling") is not None:
            base = min(base, D(s["base_ceiling"]))
        mode = s.get("round", "rupee")
        statutory.append({"name": s["name"], "base": num(base),
                          "employee": num(rupee(base * D(s.get("employee_rate")) / 100, mode)),
                          "employer": num(rupee(base * D(s.get("employer_rate")) / 100, mode))})
    pt = professional_tax(policy, month, earned)
    stat_emp = sum((D(s["employee"]) for s in statutory), ZERO)
    net_exact = earned + arrear + reimb + claims_paid - advance - tax - pt - stat_emp
    net = rupee(net_exact)
    if net < 0:
        raise BadInput(f"employee {emp['id']}: net pay is below 0")
    y, m = month.split("-")
    ref = (policy.get("payment_reference") or "SALARY {YYYY}-{MM} {emp_id}").format(
        MON=MONTHS[int(m) - 1], YY=y[2:], YYYY=y, MM=m, emp_id=emp["id"], name=emp.get("name", ""))
    return {
        "emp_id": emp["id"], "name": emp.get("name", ""), "monthly_gross": num(gross), "components": {k: num(v) for k, v in comps.items()},
        "unpaid_leave_days": num(leave_days), "day_rate_days": num(days), "leave_cut": num(leave_cut), "earned": num(earned),
        "arrear": num(arrear), "reimbursement": num(reimb), "claims": claims, "claims_settled": num(claims_paid), "advance": num(advance),
        "tax": num(tax), "tax_working": work, "professional_tax": num(pt), "statutory": statutory,
        "net_pay": num(net), "rounding": num(net - net_exact), "payment_reference": ref,
        "leave_assumed": "unpaid_leave_days" not in inp,
    }


# ---------------------------------------------------------------- the month

def journal(rows, month, policy):
    acc = {"salary_expense": "Salaries and Wages", "reimbursement_expense": "Employee Reimbursements",
           "claim_payable": "Employee Claims Payable",
           "employer_contribution_expense": "Employer Contributions", "tax_payable": "Tax Withheld on Salary Payable",
           "professional_tax_payable": "Professional Tax Payable", "advance": "Employee Advances",
           "salary_payable": "Salaries Payable", "rounding": "Rounding Off", **(policy.get("accounts") or {})}
    stat_acc = acc.get("statutory_payable") or {}
    dr, cr = {}, {}

    def add(side, account, amount):
        if amount:
            side[account] = side.get(account, ZERO) + D(amount)

    for r in rows:
        def name(key):          # an account name may carry {name} or {emp_id}: one account per employee
            return acc[key].format(name=r["name"], emp_id=r["emp_id"])

        add(dr, name("salary_expense"), D(r["earned"]) + D(r["arrear"]))
        add(dr, name("reimbursement_expense"), r["reimbursement"])
        for c in r.get("claims") or []:   # already an expense in the books: clear what is owed, book no expense
            add(dr, (c.get("payable_account") or acc["claim_payable"]).format(name=r["name"], emp_id=r["emp_id"]), c["amount"])
        add(cr, acc["tax_payable"], r["tax"])
        add(cr, acc["professional_tax_payable"], r["professional_tax"])
        add(cr, name("advance"), r["advance"])
        add(cr, name("salary_payable"), r["net_pay"])
        for s in r["statutory"]:
            add(dr, acc["employer_contribution_expense"], s["employer"])
            add(cr, stat_acc.get(s["name"], f"{s['name']} Payable"), D(s["employee"]) + D(s["employer"]))
        rounding = D(r["rounding"])
        add(dr if rounding > 0 else cr, acc["rounding"], abs(rounding))
    y, m = (int(p) for p in month.split("-"))
    lines = [{"account": a, "debit": num(v), "credit": 0} for a, v in dr.items()]
    lines += [{"account": a, "debit": 0, "credit": num(v)} for a, v in cr.items()]
    total_dr, total_cr = sum(dr.values(), ZERO), sum(cr.values(), ZERO)
    if paise(total_dr) != paise(total_cr):
        raise BadInput(f"journal does not balance: {total_dr} against {total_cr}")
    return {"date": f"{y:04d}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}", "reference": f"PAYROLL-{month}",
            "narration": f"Payroll for {month}", "lines": lines, "total": num(total_dr)}


def ytd_from_history(history, month, table):
    """Add up the months of this tax year that come before `month`."""
    start_m = int(table.get("year_start_month", 4))
    y, m = (int(p) for p in month.split("-"))
    first = f"{y if m >= start_m else y - 1:04d}-{start_m:02d}"
    out = {}
    for when in sorted(history):
        if not first <= when < month:
            continue
        for emp, row in history[when].items():
            t = out.setdefault(emp, {"leave_cut": ZERO, "tax": ZERO, "earned": ZERO, "months": 0})
            for k in ("leave_cut", "tax", "earned"):
                t[k] += D(row.get(k))
            t["months"] += 1
    return {emp: {**{k: num(t[k]) for k in ("leave_cut", "tax", "earned")}, "months": t["months"]} for emp, t in out.items()}


def run(data):
    for key in ("month", "tax_table", "policy", "employees"):
        if key not in data:
            raise BadInput(f"input needs {key!r}")
    month, policy, table = data["month"], data["policy"], data["tax_table"]
    inputs, ytd_in = data.get("inputs") or {}, data.get("ytd") or {}
    if data.get("history") is not None:
        if data.get("ytd"):
            raise BadInput("give history or ytd, not both")
        ytd_in = ytd_from_history(data["history"], month, table)
    ids = [e["id"] for e in data["employees"]]
    if len(set(ids)) != len(ids):
        raise BadInput("employee ids must be unique")
    unknown = sorted(set(inputs) - set(ids))
    if unknown:
        raise BadInput(f"inputs name unknown employees: {unknown}")
    seen = Counter(str(c.get("id") or "").strip() for i in inputs.values() for c in i.get("claims") or [])
    twice = sorted(c for c, n in seen.items() if c and n > 1)
    if twice:
        raise BadInput(f"a claim is paid once: {twice} listed more than once")
    rows = [pay_one(e, inputs.get(e["id"]) or {}, ytd_in.get(e["id"]) or {}, month, policy, table) for e in data["employees"]]
    ytd_out = {}
    for r in rows:
        old = ytd_in.get(r["emp_id"]) or {}
        ytd_out[r["emp_id"]] = {"leave_cut": num(D(old.get("leave_cut")) + D(r["leave_cut"])),
                                "tax": num(D(old.get("tax")) + D(r["tax"])),
                                "earned": num(D(old.get("earned")) + D(r["earned"]) + D(r["arrear"])),
                                "months": int(old.get("months", 0)) + 1}

    def total(key):
        return num(sum((D(r[key]) for r in rows), ZERO))

    stat_totals = {}
    for r in rows:
        for s in r["statutory"]:
            t = stat_totals.setdefault(s["name"], {"employee": ZERO, "employer": ZERO})
            t["employee"] += D(s["employee"])
            t["employer"] += D(s["employer"])
    warnings = []
    assumed = [r["emp_id"] for r in rows if r["leave_assumed"]]
    if assumed:
        warnings.append(f"no leave input for {', '.join(assumed)}: no unpaid leave was assumed. Confirm with the user.")
    if any(D(r["arrear"]) for r in rows) and (policy.get("tax") or {}).get("method") == "level_with_leave_saving":
        warnings.append("arrears are paid but are not in the tax projection of the level method. Check the tax on them.")
    payments = [{"emp_id": r["emp_id"], "name": r["name"], "amount": r["net_pay"], "reference": r["payment_reference"]} for r in rows]
    month_entry = {r["emp_id"]: {"leave_cut": r["leave_cut"], "tax": r["tax"], "earned": num(D(r["earned"]) + D(r["arrear"]))} for r in rows}
    the_journal = journal(rows, month, policy)
    totals = {k: total(k) for k in ("monthly_gross", "leave_cut", "earned", "arrear", "reimbursement", "claims_settled", "advance", "tax", "professional_tax", "net_pay")} \
        | {"statutory": {k: {"employee": num(v["employee"]), "employer": num(v["employer"])} for k, v in stat_totals.items()}}
    return {
        "month": month, "rows": rows, "totals": totals,
        "payments": payments, "journal": the_journal, "ytd": ytd_out, "month_entry": month_entry,
        # What the user approves when the month is posted: the journal with who is paid what, the history line,
        # and the pay sheet behind them (each employee's row and year to date), for the payslips.
        "posting": {"month": month, "journal": the_journal, "payments": payments, "month_entry": month_entry,
                    "pay_sheet": {"rows": rows, "ytd": ytd_out, "totals": totals}},
        "warnings": warnings,
    }


def canon(v):
    """One text for one value, so 100 and 100.0 or a different key order are not a change."""
    def norm(x):
        if isinstance(x, dict):
            return {k: norm(y) for k, y in x.items()}
        if isinstance(x, list):
            return [norm(y) for y in x]
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return "n:" + format(Decimal(str(x)).normalize(), "f")
        return x
    return json.dumps(norm(v), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def approved_posting(posted, result=None, confirmed=False):
    """The approved posting to record from. `posted` is the payload `check` printed for the written item."""
    if "posting" in posted or "rows" in posted:
        raise BadInput("this is a run result, not the approved posting: --in is posted.json, the payload STATE check "
                       "printed for the written journal")
    if "payments" in posted:
        if result is not None or confirmed:
            raise BadInput("the approved posting holds the pay sheet: drop --result and --confirmed")
        for key in ("month", "payments", "month_entry"):
            if key not in posted:
                raise BadInput(f"the approved posting has no {key!r}")
        return posted
    if "lines" not in posted:
        raise BadInput("--in is not an approved payroll posting")
    # Approved before the posting held the pay sheet: the payload is the journal alone.
    if result is None:
        raise BadInput("this journal was approved without its pay sheet. Give --result with the run's result.json")
    if canon(result.get("journal")) != canon(posted):
        raise BadInput("result.json's journal is not the approved one: it is not the pay sheet that was posted. Nothing was saved")
    if not confirmed:
        raise BadInput("the approved journal alone cannot tell who was paid what. Show the user these payments and add "
                       "--confirmed only when they say these are the amounts they approved: "
                       + json.dumps(result["payments"], ensure_ascii=False))
    return {"month": result["month"], "payments": result["payments"], "month_entry": result["month_entry"]}


def posted_of(posted, result, confirmed):
    """The approved posting behind `posted.json`. A journal approved alone needs --result and --confirmed."""
    alone = "payments" not in posted and "lines" in posted
    return approved_posting(posted, result if alone else None, confirmed if alone else False)


def payslips(posted, result=None, confirmed=False, month=None):
    """Each employee's payslip figures, from the payroll that was posted."""
    alone = "payments" not in posted and "lines" in posted
    if not alone and posted.get("pay_sheet"):
        posting = posted_of(posted, None, False)
        sheet, source = posting["pay_sheet"], "approved posting"
    else:
        if result is None:
            raise BadInput("this posting was saved without the employees' rows. Give --result with the run's result.json: "
                           "it is used only when it equals what was approved, and only with the user's word")
        same = canon(result.get("journal")) == canon(posted if alone else posted.get("journal"))
        if not alone:
            same = same and all(canon(result.get(k)) == canon(posted.get(k)) for k in ("month", "payments", "month_entry"))
        if not same:
            raise BadInput("result.json is not the payroll that was posted: its payments or its history line differ from the "
                           "approved ones. The rows of the posted payroll were not saved, so payslips cannot be made from "
                           "these files. Nothing was made: ask the user for the pay sheet they approved")
        if not confirmed:   # equal totals do not prove the components, statutory lines or year to date behind them
            raise BadInput("the approved posting holds no employee rows or year to date, and equal payments do not prove them. "
                           "Show the user these figures from result.json and add --confirmed only when they say they are the "
                           "payroll that was posted: " + json.dumps({"rows": result["rows"], "ytd": result["ytd"]}, ensure_ascii=False))
        posting = posted_of(posted, result, True)
        sheet, source = {"rows": result["rows"], "ytd": result["ytd"]}, "result.json, equal to the approved figures, confirmed by the user"
    if month and posting["month"] != month:
        raise BadInput(f"posted.json is the payroll of {posting['month']}, not {month}")
    pay = {x["emp_id"]: x for x in posting["payments"]}
    rows = {r["emp_id"]: r for r in sheet["rows"]}
    if set(pay) != set(rows) or any(D(rows[e]["net_pay"]) != D(pay[e]["amount"]) for e in pay):
        raise BadInput("the pay sheet does not agree with the approved payments. Nothing was made")
    return {"month": posting["month"], "source": source,
            "payslips": [{**rows[e], "month": posting["month"], "ytd": (sheet.get("ytd") or {}).get(e),
                          "payment": {"amount": pay[e]["amount"], "reference": pay[e]["reference"]}} for e in pay]}


def withheld(posted, result=None, confirmed=False, month=None):
    """Tax withheld on salaries in the posted month: the figure the tax deposit uses."""
    posting = posted_of(posted, result, confirmed)
    if month and posting["month"] != month:
        raise BadInput(f"posted.json is the payroll of {posting['month']}, not {month}")
    entry = posting["month_entry"]
    return {"month": posting["month"], "employees": len(entry), "tax_withheld": num(sum((D(e.get("tax")) for e in entry.values()), ZERO))}


def record(result, history_path=None, csv_path=None, replace=False):
    """Save the month's history line and the payout list from the approved posting. Safe to repeat."""
    if not history_path and not csv_path:
        raise BadInput("give --history, --csv or both")
    month, entry = result["month"], result["month_entry"]
    out = {"month": month}
    if history_path:
        path = Path(history_path)
        history = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if month not in history:
            out["history"] = "added"
        elif json.dumps(history[month], sort_keys=True) == json.dumps(entry, sort_keys=True):
            out["history"] = "unchanged"
        elif replace:
            out["history"] = "replaced"
        else:
            raise BadInput(f"{month} is in the payroll history with other figures. Nothing was changed: "
                           "use --replace only when the user says this run replaces the earlier one")
        if out["history"] != "unchanged":
            history[month] = entry
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(dict(sorted(history.items())), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            tmp.replace(path)
    if csv_path:
        path = Path(csv_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Employee id", "Name", "Amount", "Reference"])
            for pay in result["payments"]:
                w.writerow([pay["emp_id"], pay["name"], f"{D(pay['amount']):.2f}", pay["reference"]])
        out.update(payout=str(path), payments=len(result["payments"]), total=num(sum((D(x["amount"]) for x in result["payments"]), ZERO)))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["run", "record", "payslips", "withheld"])
    p.add_argument("--in", dest="src", required=True, help="input JSON file, or - for stdin")
    p.add_argument("--out", help="also write the result to this file")
    p.add_argument("--history", help="record only: the entity's payroll history file")
    p.add_argument("--csv", help="record only: where to write the payout list")
    p.add_argument("--replace", action="store_true", help="record only: replace a month that is in the history with other figures")
    p.add_argument("--result", help="not for run: the run's result.json, for a posting saved without its pay sheet")
    p.add_argument("--confirmed", action="store_true", help="with --result: the user said the figures it gives are the ones posted")
    p.add_argument("--month", help="payslips, withheld: the month asked for; posted.json must be its payroll")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        if a.command == "run":
            if a.history or a.csv or a.replace or a.result or a.confirmed:
                raise BadInput("--history, --csv, --replace, --result and --confirmed do not go with `run`")
            out = run(data)
        else:
            result = json.loads(Path(a.result).read_text(encoding="utf-8")) if a.result else None
            if a.command == "record":
                out = record(approved_posting(data, result, a.confirmed), a.history, a.csv, a.replace)
            elif a.history or a.csv or a.replace:
                raise BadInput("--history, --csv and --replace go with `record` only")
            elif not a.month:
                raise BadInput("give --month: the month whose posted payroll this is")
            else:
                out = (payslips if a.command == "payslips" else withheld)(data, result, a.confirmed, a.month)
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
