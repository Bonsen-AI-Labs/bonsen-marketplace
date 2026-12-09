#!/usr/bin/env python3
"""Month-end close control: the task list of a month with what blocks what, and the calendar of
filing and payment dates.

Python 3.9+, standard library only. JSON in, JSON out. The task list and the calendar rules are
data (a template and a country pack), so a company can change both without changing this script.

    close.py checklist --in input.json     the month's tasks in order, what can start, what blocks the lock
    close.py calendar  --in input.json     due dates in a date range, with what is overdue or due soon

`checklist` input:
  {"template": { ... },                     # close_checklist.json, or the company's own copy
   "close": { ... },                        # <month>/close.json as finance_state.py wrote it (or {})
   "registrations": ["tds", "gst_monthly"], # a task that `needs` something not listed is left out
   "skip": ["ap-bills.gather"],             # tasks this company does not do
   "extra": [{"key": "close-month.custom.rent-review", "name": "...", "phase": "adjust", "after": []}]}

A task in the template covers every recorded task that starts with its key, so
`bank-and-recon.reconcile` is done only when every `bank-and-recon.reconcile.<account>` is done.

`calendar` input:
  {"pack": { ... },                         # calendar rules of the country pack
   "registrations": ["tds", "gst_monthly", "pf"],
   "from": "2026-12-01", "to": "2027-03-31", "as_of": "2026-12-09", "soon_days": 7,
   "done": ["tds_deposit:2026-11"],         # "<key>:<period>" already filed or paid
   "overrides": {"professional_tax": {"day": 15}},
   "extra": [{"key": "board_meeting", "name": "...", "due": "2027-01-15"}]}

Rule kinds: monthly (due on `day` of the month `months_after` the period, default 1),
quarterly (due after each quarter of the financial year), dates (fixed "MM-DD" each year).
`exceptions` replaces the due date of one period: {"3": "04-30"} for March, {"Q4": "05-31"}.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_close.py.
"""

import argparse
import calendar as cal
import json
import sys
from datetime import date
from pathlib import Path

ORDER = {"not_started": 0, "in_progress": 1, "blocked": 1, "pending_approval": 2, "done": 3}


class BadInput(Exception):
    pass


# ---------------------------------------------------------------- checklist

def task_status(key, recorded):
    """Status of a template task from the recorded tasks that are it or start with it."""
    hits = {k: v for k, v in recorded.items() if k == key or k.startswith(key + ".")}
    if not hits:
        return "not_started", "", []
    statuses = [v["status"] for v in hits.values()]
    if all(s == "done" for s in statuses):
        status = "done"
    elif "blocked" in statuses:
        status = "blocked"
    elif "pending_approval" in statuses:
        status = "pending_approval"
    else:
        status = "in_progress"
    notes = [f"{k[len(key) + 1:] or key}: {v['note']}" if len(hits) > 1 else v["note"] for k, v in sorted(hits.items()) if v.get("note")]
    return status, "; ".join(notes), sorted(hits)


def checklist(data):
    template = data["template"]
    recorded = (data.get("close") or {}).get("tasks") or {}
    have = set(data.get("registrations") or [])
    skip = set(data.get("skip") or [])
    phases = template.get("phases") or []
    tasks = [t for t in list(template["tasks"]) + list(data.get("extra") or [])
             if t["key"] not in skip and (not t.get("needs") or t["needs"] in have)]
    keys = {t["key"] for t in tasks}
    if len(keys) != len(tasks):
        raise BadInput("two tasks have the same key")
    rows, status_of = [], {}
    for t in tasks:
        status, note, parts = task_status(t["key"], recorded)
        status_of[t["key"]] = status
        rows.append({"key": t["key"], "name": t["name"], "phase": t.get("phase", ""), "required": t.get("required", True),
                     "status": status, "note": note, "recorded_as": parts,
                     "after": [a for a in t.get("after") or [] if a in keys]})
    for r in rows:
        r["waits_for"] = [a for a in r["after"] if status_of[a] != "done"]
        r["can_start"] = r["status"] != "done" and not r["waits_for"]
    rows.sort(key=lambda r: phases.index(r["phase"]) if r["phase"] in phases else len(phases))
    lock_key = template.get("lock_task")
    required = [r for r in rows if r["required"] and r["key"] != lock_key]
    open_required = [r for r in required if r["status"] != "done"]
    unknown = sorted(k for k in recorded if not any(k == r["key"] or k.startswith(r["key"] + ".") for r in rows))
    count = {}
    for r in rows:
        count[r["status"]] = count.get(r["status"], 0) + 1
    return {
        "month": (data.get("close") or {}).get("month"), "tasks": rows, "counts": count,
        "done": len(required) - len(open_required), "of": len(required),
        "next": [r["key"] for r in rows if r["can_start"] and r["status"] in ("not_started", "in_progress") and r["key"] != lock_key],
        "waiting_for_approval": [r["key"] for r in rows if r["status"] == "pending_approval"],
        "blocked": [{"key": r["key"], "note": r["note"]} for r in rows if r["status"] == "blocked"],
        "ready_to_lock": not open_required,
        "blocks_lock": [r["key"] for r in open_required],
        "locked": bool(lock_key) and status_of.get(lock_key) == "done",
        "not_in_template": unknown,
    }


# ---------------------------------------------------------------- calendar

def clamp(y, m, d):
    return date(y, m, min(d, cal.monthrange(y, m)[1]))


def step(y, m, n):
    i = y * 12 + (m - 1) + n
    return i // 12, i % 12 + 1


def exception_date(text, after):
    """The first "MM-DD" on or after the date `after`."""
    mm, dd = (int(p) for p in text.split("-"))
    d = clamp(after.year, mm, dd)
    return d if d >= after else clamp(after.year + 1, mm, dd)


def due_dates(rule, start, end, year_start_month):
    """Yield (period label, due date) for one rule, for due dates from `start` to `end`."""
    kind = rule.get("frequency")
    exceptions = rule.get("exceptions") or {}
    if kind == "dates":
        for y in range(start.year - 1, end.year + 2):
            for text in rule["dates"]:
                mm, dd = (int(p) for p in text.split("-"))
                yield str(y), clamp(y, mm, dd)
        return
    after = int(rule.get("months_after", 1))
    y, m = step(start.year, start.month, -15)
    while (y, m) <= (end.year, end.month):
        offset = (m - year_start_month) % 12
        last = date(y, m, cal.monthrange(y, m)[1])
        if kind == "monthly":
            if not (rule.get("skip_quarter_end") and offset % 3 == 2):
                dy, dm = step(y, m, after)
                due = exception_date(exceptions[str(m)], last) if str(m) in exceptions else clamp(dy, dm, int(rule["day"]))
                yield f"{y:04d}-{m:02d}", due
        elif kind == "quarterly":
            if offset % 3 == 2:
                q = f"Q{offset // 3 + 1}"
                fy = y if m >= year_start_month else y - 1
                dy, dm = step(y, m, after)
                due = exception_date(exceptions[q], last) if q in exceptions else clamp(dy, dm, int(rule["day"]))
                yield f"{fy}-{q}", due
        else:
            raise BadInput(f"rule {rule.get('key')}: unknown frequency {kind!r}")
        y, m = step(y, m, 1)


def calendar(data):
    pack = data["pack"]
    start, end = date.fromisoformat(data["from"]), date.fromisoformat(data["to"])
    if end < start:
        raise BadInput("'to' is before 'from'")
    as_of = date.fromisoformat(data["as_of"]) if data.get("as_of") else start
    soon = int(data.get("soon_days", 7))
    have = set(data.get("registrations") or [])
    done = set(data.get("done") or [])
    ysm = int(pack.get("year_start_month", 1))
    rows = []
    for rule in pack["rules"]:
        if rule.get("needs") and rule["needs"] not in have:
            continue
        rule = {**rule, **((data.get("overrides") or {}).get(rule["key"]) or {})}
        for period, due in due_dates(rule, start, end, ysm):
            if start <= due <= end:
                rows.append({"key": rule["key"], "name": rule["name"], "period": period, "due": due})
    for x in data.get("extra") or []:
        due = date.fromisoformat(x["due"])
        if start <= due <= end:
            rows.append({"key": x["key"], "name": x["name"], "period": x.get("period", ""), "due": due})
    out = []
    for r in sorted(rows, key=lambda r: (r["due"], r["key"])):
        left = (r["due"] - as_of).days
        is_done = f"{r['key']}:{r['period']}" in done
        status = "done" if is_done else "overdue" if left < 0 else "due_soon" if left <= soon else "upcoming"
        out.append({**r, "due": r["due"].isoformat(), "weekday": r["due"].strftime("%a"), "days_left": left, "status": status})
    return {"from": data["from"], "to": data["to"], "as_of": as_of.isoformat(), "rows": out,
            "overdue": [f"{r['key']}:{r['period']}" for r in out if r["status"] == "overdue"],
            "due_soon": [f"{r['key']}:{r['period']}" for r in out if r["status"] == "due_soon"],
            "pack_as_of": pack.get("as_of"), "note": pack.get("note")}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["checklist", "calendar"])
    p.add_argument("--in", dest="src", required=True)
    p.add_argument("--out")
    a = p.parse_args(argv)
    try:
        data = json.load(sys.stdin) if a.src == "-" else json.loads(Path(a.src).read_text(encoding="utf-8"))
        out = checklist(data) if a.command == "checklist" else calendar(data)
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
