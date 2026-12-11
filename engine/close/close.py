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
   "parts": {"bank_accounts": [{"id": "hdfc-current", "ending": "1111"}, {"id": "icici-card", "ending": "1111"}]},
                                            # what a task with `per` must be done for, one by one
   "skip": ["ap-bills.gather"],             # tasks this company does not do
   "extra": [{"key": "close-month.custom.rent-review", "name": "...", "phase": "adjust", "after": []}]}

A task in the template covers every recorded task that starts with its key. A task with
`"per": "bank_accounts"` is done only when `<key>.<part>` is recorded done for every part in
`parts.bank_accounts`: an account with no entry keeps the task open. The list is required for such a task.
A part is its lasting id (text, or {"id", "ending"}): two accounts with the same last four digits are
two parts. Two parts with the same id are refused. A record made by ending only (`<key>.1111`, before
ids) counts for the one part with that ending; when several parts share it, it counts for none and is
listed in `ambiguous_records` for a person to record again by id.

Registrations are one list for both commands. A key that ends in `_monthly` or `_quarterly` also
counts as its base key, so `gst_monthly` turns on the tasks that need `gst` and the monthly dates.
The base key alone, where the calendar has dates by frequency, is refused: the frequency is not known.

`calendar` input:
  {"pack": { ... },                         # calendar rules of the country pack
   "registrations": ["tds", "gst_monthly", "pf"],
   "from": "2026-12-01", "to": "2027-03-31", "as_of": "2026-12-09", "soon_days": 7,
   "done": ["tds_deposit:2026-11"],         # the `done_key` of each row already filed or paid
   "overrides": {"professional_tax": {"day": 15}},
   "extra": [{"key": "board_meeting", "name": "...", "due": "2027-01-15"}]}

Rule kinds: monthly (due on `day` of the month `months_after` the period, default 1),
quarterly (due after each quarter of the financial year), dates (fixed "MM-DD" each year).
A `dates` rule with several dates (instalments) has one period, and so one `done_key`, per date.
`exceptions` replaces the due date of one period: {"3": "04-30"} for March, {"Q4": "05-31"}.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_close.py.
"""

import argparse
import calendar as cal
import json
import re
import sys
from datetime import date
from pathlib import Path

ORDER = {"not_started": 0, "in_progress": 1, "blocked": 1, "pending_approval": 2, "done": 3}
FREQUENCIES = ("monthly", "quarterly")


class BadInput(Exception):
    pass


# ---------------------------------------------------------------- checklist

def registered(keys):
    """The registrations as both commands read them: `gst_monthly` also means `gst`."""
    have = set(keys or [])
    for k in list(have):
        base, _, tail = k.rpartition("_")
        if base and tail in FREQUENCIES:
            have.add(base)
    return have


PART_ID = re.compile(r"^[A-Za-z0-9_-]+$")   # a part ends a task key: <skill>.<mode>.<part>


def parse_parts(name, given):
    """The parts a task is done for, each {"id", "ending"}. Ids are unique and fit a task key."""
    if not isinstance(given, list):
        raise BadInput(f"give parts.{name} (an empty list when there are none)")
    parts = []
    for p in given:
        p = {"id": p} if not isinstance(p, dict) else p
        pid, ending = str(p.get("id") or ""), str(p.get("ending") or "")
        if not PART_ID.match(pid):
            raise BadInput(f"parts.{name}: {pid!r} is not an id (letters, digits, - and _ only)")
        parts.append({"id": pid, "ending": ending})
    ids = [p["id"] for p in parts]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise BadInput(f"parts.{name}: {', '.join(dupes)} is listed twice. Each account needs its own id")
    return parts


def task_status(key, recorded, expected=None):
    """Status of a template task from the recorded tasks that are it or start with it.

    `expected` lists the parts (accounts, as parse_parts gives them) the task must be recorded for:
    one that is missing keeps it open. A record by ending only stands for a part only when no other
    part shares that ending.
    """
    hits = {k: v for k, v in recorded.items() if k == key or k.startswith(key + ".")}
    missing, ambiguous = [], []
    ids = {p["id"] for p in expected or []}
    for p in expected or []:
        if f"{key}.{p['id']}" in recorded:
            continue
        legacy = f"{key}.{p['ending']}"
        sharing = [q["id"] for q in expected if q["ending"] == p["ending"]]
        if p["ending"] and p["ending"] not in ids and legacy in recorded:
            if len(sharing) == 1:
                continue
            if legacy not in ambiguous:
                ambiguous.append(legacy)
        missing.append(p["id"])
    if not hits:
        return ("done" if expected == [] else "not_started"), "", [], missing, ambiguous
    statuses = [v["status"] for v in hits.values()]
    if all(s == "done" for s in statuses) and not missing:
        status = "done"
    elif "blocked" in statuses:
        status = "blocked"
    elif "pending_approval" in statuses:
        status = "pending_approval"
    else:
        status = "in_progress"
    notes = [f"{k[len(key) + 1:] or key}: {v['note']}" if len(hits) > 1 else v["note"] for k, v in sorted(hits.items()) if v.get("note")]
    if missing:
        notes.append("not recorded yet: " + ", ".join(missing))
    for legacy in ambiguous:
        notes.append(f"{legacy[len(key) + 1:]} was recorded by its last four digits, which more than one account has: "
                     "record each account again by its id")
    return status, "; ".join(notes), sorted(hits), missing, ambiguous


def checklist(data):
    template = data["template"]
    recorded = (data.get("close") or {}).get("tasks") or {}
    have = registered(data.get("registrations"))
    skip = set(data.get("skip") or [])
    parts = data.get("parts") or {}
    phases = template.get("phases") or []
    tasks = [t for t in list(template["tasks"]) + list(data.get("extra") or [])
             if t["key"] not in skip and (not t.get("needs") or t["needs"] in have)]
    keys = {t["key"] for t in tasks}
    if len(keys) != len(tasks):
        raise BadInput("two tasks have the same key")
    rows, status_of = [], {}
    for t in tasks:
        expected = None
        if t.get("per"):
            if not isinstance(parts.get(t["per"]), list):
                raise BadInput(f"task {t['key']} is done once for each of {t['per']}: give parts.{t['per']} (an empty list when there are none)")
            expected = parse_parts(t["per"], parts[t["per"]])
        status, note, recorded_as, missing, ambiguous = task_status(t["key"], recorded, expected)
        status_of[t["key"]] = status
        rows.append({"key": t["key"], "name": t["name"], "phase": t.get("phase", ""), "required": t.get("required", True),
                     "status": status, "note": note, "recorded_as": recorded_as, "missing_parts": missing, "ambiguous_records": ambiguous,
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
                due = clamp(y, mm, dd)
                # several dates are instalments: each one is its own period, so each is marked done on its own
                yield (due.isoformat() if len(rule["dates"]) > 1 else str(y)), due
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
    have = registered(data.get("registrations"))
    done = set(data.get("done") or [])
    ysm = int(pack.get("year_start_month", 1))
    needs = {r.get("needs") for r in pack["rules"]}
    for base in sorted(have):
        by_frequency = [f"{base}_{f}" for f in FREQUENCIES if f"{base}_{f}" in needs]
        if by_frequency and not have & set(by_frequency):
            raise BadInput(f"registration {base!r} has no filing frequency: save one of {', '.join(by_frequency)} in its place")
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
    # A completion saved by year for a rule with several dates (before each instalment had its own key)
    # does not say which instalment was paid. It marks nothing and is shown for a person to correct.
    multi = {r["key"]: r["dates"] for r in pack["rules"] if r.get("frequency") == "dates" and len(r.get("dates") or []) > 1}
    ambiguous = []
    for d in sorted(done):
        k, _, period = d.rpartition(":")
        if k in multi and re.fullmatch(r"\d{4}", period):
            ambiguous.append({"done": d, "candidates": [f"{k}:{period}-{text}" for text in multi[k]],
                              "why": "saved for the whole year: say which instalments were paid and save their done_key in its place"})
    out = []
    for r in sorted(rows, key=lambda r: (r["due"], r["key"])):
        left = (r["due"] - as_of).days
        done_key = f"{r['key']}:{r['period']}"
        status = "done" if done_key in done else "overdue" if left < 0 else "due_soon" if left <= soon else "upcoming"
        out.append({**r, "due": r["due"].isoformat(), "weekday": r["due"].strftime("%a"), "days_left": left, "status": status, "done_key": done_key})
    return {"from": data["from"], "to": data["to"], "as_of": as_of.isoformat(), "rows": out,
            "overdue": [r["done_key"] for r in out if r["status"] == "overdue"],
            "due_soon": [r["done_key"] for r in out if r["status"] == "due_soon"],
            "ambiguous_done": ambiguous, "pack_as_of": pack.get("as_of"), "note": pack.get("note")}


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
