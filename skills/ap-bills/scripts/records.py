#!/usr/bin/env python3
"""Append-only records for one company, as rows. Same gate as finance_state.py, over rows.

Python 3.9+, standard library only. The script knows nothing about any app, host or model:
it reads rows from a JSON file (a list, as the skill read them from the user's records store)
and prints JSON. It never writes to a store. A command that makes a record prints the new row;
the skill saves it, create only, and never edits or removes a row.

    records.py row      --kind K --id ID --entity E --detail FILE --rows FILE [--month M] [--task T]
                        [--run-id R] [--parent P] [--supersedes S] [--outcome O] [--at T]
    records.py verify   --rows FILE --entity E
    records.py plan     --rows FILE --new FILE
    records.py status   --rows FILE --entity E --month M
    records.py approve  --rows FILE --entity E --month M --proposal ID --approver NAME [--via chat] [--item KEY]...
    records.py check    --rows FILE --entity E --proposal ID --item KEY [--toolkit T] [--workspace W] [--payload FILE]
    records.py step     --rows FILE --entity E --month M --proposal ID --item KEY --step NAME [--ref R]
    records.py executed --rows FILE --entity E --month M --proposal ID --item KEY --result ok|failed [--ref R]
    records.py lesson   [--rows FILE] --entity E --task T --mistake TEXT --cause TEXT --rule TEXT [--run-id R]
    records.py lessons  --rows FILE --entity E [--task T] [--limit N]
    records.py kpis     --rows FILE --entity E --month M
    records.py context  --file FILE | --text FILE   (a context document: .docx, .md, .txt or .json)

Rows are chained: each row's `hash` covers its own fields and the previous row's hash
(`prev_hash`), one chain per company. `verify` finds an edited row (`edited`), a removed
one (`missing_before`) and two rows that claim the same place (`fork`). Every command that
writes or approves refuses to go on while the chain has a problem. Removing the newest row
leaves no gap, so it cannot be found: that limit is why the store's own permissions matter too.

Exit code 0 on success, 1 when a check refuses or the input is wrong.
Shapes are in schemas/record.schema.json. Tests: tests/test_records.py.
"""

import argparse
import hashlib
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))  # finance_state.py sits beside this file in every skill
import finance_state as fs  # noqa: E402

KINDS = ("run", "file", "proposal", "approval", "step", "executed", "summary", "kpi", "lesson")
SEGMENT = 1900  # a Notion text segment holds at most 2000 characters
GENESIS = ""
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,127}$")
FIELDS = ("id", "kind", "entity", "month", "task", "run_id", "parent", "supersedes", "outcome", "at", "prev_hash", "detail")


def digest(row):
    """The hash of a row: its fields and the previous hash, never the hash itself."""
    body = {k: row.get(k) if row.get(k) not in (None,) else ("" if k != "detail" else {}) for k in FIELDS}
    return hashlib.sha256(fs.canon(body).encode("utf-8")).hexdigest()


def load_rows(path):
    rows = fs.read_json(path)
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise fs.Refused("rows_must_be_a_list_of_objects")
    return rows


def mine(rows, entity):
    return [r for r in rows if r.get("entity") == entity]


def audit(rows):
    """Problems in one company's chain, and the hash the next row must carry."""
    problems = []
    hashes = {r.get("hash") for r in rows}
    seen = Counter()
    for r in rows:
        if r.get("hash") != digest(r):
            problems.append({"problem": "edited", "id": r.get("id"), "kind": r.get("kind")})
        prev = r.get("prev_hash") or GENESIS
        seen[prev] += 1
        if prev != GENESIS and prev not in hashes:
            problems.append({"problem": "missing_before", "id": r.get("id"), "kind": r.get("kind")})
    for prev, n in seen.items():
        if n > 1:
            who = [r.get("id") for r in rows if (r.get("prev_hash") or GENESIS) == prev]
            problems.append({"problem": "fork", "ids": who})
    referenced = {r.get("prev_hash") for r in rows}
    heads = [r for r in rows if r.get("hash") not in referenced]
    head = heads[0].get("hash") if len(heads) == 1 else (GENESIS if not rows else None)
    return problems, head


def clean_chain(rows, entity):
    """The company's rows and the head hash, or a refusal when the chain has a problem."""
    own = mine(rows, entity)
    problems, head = audit(own)
    if problems:
        raise fs.Refused("chain_broken", problems=problems,
                         hint="a record was changed, removed or written twice. Stop and tell the user which; never repair it by editing a row")
    return own, head


def make_row(rows, kind, rid, entity, detail, *, month="", task="", run_id="", parent="", supersedes="", outcome="", at=None):
    if kind not in KINDS:
        raise fs.Refused("bad_kind", allowed=list(KINDS))
    if not ID.match(rid or ""):
        raise fs.Refused("bad_id", hint="letters, digits and . _ : @ - only, at most 128")
    if not fs.ENTITY_ID.match(entity or ""):
        raise fs.Refused("bad_entity")
    if month and not fs.MONTH.match(month):
        raise fs.Refused("bad_month")
    if outcome and outcome not in fs.STATUSES:
        raise fs.Refused("bad_outcome", allowed=list(fs.STATUSES))
    if outcome == "blocked" and not (detail.get("note") if isinstance(detail, dict) else ""):
        raise fs.Refused("blocked_needs_note", hint="detail.note says what blocks it")
    own, head = clean_chain(rows, entity)
    if any(r.get("id") == rid and r.get("kind") == kind for r in own):
        raise fs.Refused("id_exists", id=rid, kind=kind, hint="a record is never rewritten: make a new id, or use supersedes to correct one")
    if supersedes and not any(r.get("id") == supersedes for r in own):
        raise fs.Refused("supersedes_unknown", id=supersedes)
    row = {"id": rid, "kind": kind, "entity": entity, "month": month, "task": task, "run_id": run_id,
           "parent": parent, "supersedes": supersedes, "outcome": outcome, "at": fs.now(at),
           "prev_hash": head, "detail": detail}
    row["hash"] = digest(row)
    return row


def segments(detail):
    """The detail as text for the row's page body, split to fit a text segment."""
    text = json.dumps(detail, indent=2, sort_keys=True, ensure_ascii=False)
    return [text[i:i + SEGMENT] for i in range(0, len(text), SEGMENT)] or ["{}"]


def emit(rows, kind, rid, a, detail, **kw):
    row = make_row(rows, kind, rid, a.entity, detail, **kw)
    return {"ok": True, "row": row, "segments": segments(row["detail"])}


# ---------------------------------------------------------------- commands

def cmd_row(a):
    rows = load_rows(a.rows)
    return emit(rows, a.kind, a.id, a, fs.read_json(a.detail), month=a.month or "", task=a.task or "",
                run_id=a.run_id or "", parent=a.parent or "", supersedes=a.supersedes or "",
                outcome=a.outcome or "", at=a.at)


def cmd_verify(a):
    problems, head = audit(mine(load_rows(a.rows), a.entity))
    return {"ok": not problems, "problems": problems, "head": head}


def cmd_plan(a):
    """Which new rows to create. A row already saved with the same hash is skipped."""
    have = {(r.get("kind"), r.get("id")): r for r in load_rows(a.rows)}
    create, skip, clash = [], [], []
    for r in load_rows(a.new):
        old = have.get((r.get("kind"), r.get("id")))
        if old is None:
            create.append(r["id"])
        elif old.get("detail") == r.get("detail"):
            skip.append(r["id"])
        else:
            clash.append(r["id"])
    if clash:
        raise fs.Refused("id_exists_with_other_detail", ids=clash,
                         hint="never overwrite: correct it with a new row that supersedes the old one")
    return {"ok": True, "create": create, "skip": skip}


def latest_by(rows, key):
    out = {}
    for r in rows:  # rows come in chain order when sorted by `at`; the later one wins
        out[key(r)] = r
    return out


def ordered(rows):
    """Rows in the order they were written: follow the chain. Only called on a clean chain."""
    by_prev = {r.get("prev_hash") or GENESIS: r for r in rows}
    out, prev = [], GENESIS
    while prev in by_prev and len(out) < len(rows):
        out.append(by_prev[prev])
        prev = by_prev[prev].get("hash")
    return out if len(out) == len(rows) else sorted(rows, key=lambda r: (r.get("at") or "", r.get("id") or ""))


def cmd_status(a):
    own, _ = clean_chain(load_rows(a.rows), a.entity)
    runs = [r for r in ordered(own) if r.get("kind") == "run" and r.get("month") == a.month]
    tasks = {t: {"status": r.get("outcome") or "not_started", "note": (r.get("detail") or {}).get("note", ""),
                 "updated_at": r.get("at"), "run_id": r.get("run_id") or r.get("id")}
             for t, r in latest_by(runs, lambda r: r.get("task")).items()}
    open_tasks = sorted(t for t, v in tasks.items() if v["status"] != "done")
    log = proposal_log(own, a.month)
    unfinished = [{"proposal": pid, "item": key, **fs.progress(log, pid, h, key)} for key, pid, h in fs.open_writes(log)]
    return {"schema": 1, "month": a.month, "tasks": tasks, "open": open_tasks,
            "ready_to_close": bool(tasks) and not open_tasks, "unfinished": unfinished}


def proposal_log(own, month):
    """The approval, step and executed rows of a month, in the shape finance_state.py reads."""
    out = []
    for r in ordered(own):
        if r.get("kind") in ("approval", "step", "executed") and r.get("month") == month:
            d = dict(r.get("detail") or {})
            d.setdefault("event", {"approval": "approved"}.get(r["kind"], r["kind"]))
            out.append(d)
    return out


def find_proposal(own, pid):
    found = [r for r in own if r.get("kind") == "proposal" and r.get("id") == pid]
    if not found:
        raise fs.Refused("proposal_not_found", proposal=pid)
    return fs.parse_proposal(found[0]["detail"]), found[0]


def month_of(own, pid):
    return find_proposal(own, pid)[1].get("month", "")


def cmd_approve(a):
    rows = load_rows(a.rows)
    own, _ = clean_chain(rows, a.entity)
    (_, keys, h), prow = find_proposal(own, a.proposal)
    if not (a.approver or "").strip():
        raise fs.Refused("approver_required")
    items = list(dict.fromkeys(a.items)) if a.items else keys
    unknown = [k for k in items if k not in keys]
    if unknown:
        raise fs.Refused("unknown_items", items=unknown)
    event = {"event": "approved", "proposal": a.proposal, "hash": h, "items": items,
             "approver": a.approver.strip(), "via": a.via, "at": fs.now(a.at)}
    return emit(rows, "approval", f"approval:{a.proposal}:{h[:8]}:{len(own)}", a, event,
                month=prow.get("month", ""), task=prow.get("task", ""), run_id=prow.get("run_id", ""),
                parent=a.proposal, at=a.at)


def gate(a):
    own, _ = clean_chain(load_rows(a.rows), a.entity)
    (prop, keys, h), prow = find_proposal(own, a.proposal)
    log = proposal_log(own, prow.get("month", ""))
    prop, h, log = fs.decide(prop, keys, h, log, a.proposal, a.item)
    return own, prop, h, log, prow


def cmd_check(a):
    _, prop, h, log, _ = gate(a)
    item = next(i for i in prop["items"] if i["key"] == a.item)
    target = fs.target_of(prop, a.item)
    given = {"toolkit": a.toolkit, "workspace": a.workspace}
    missing = [k for k in target if not given[k]]
    if missing:
        raise fs.Refused("target_required", item=a.item, missing=missing, hint="pass the app and workspace this run writes to")
    if any(given[k] != target.get(k) for k in given):
        raise fs.Refused("target_changed", item=a.item, approved=target, now={k: v for k, v in given.items() if v})
    if a.payload and fs.canon(fs.read_json(a.payload)) != fs.canon(item.get("payload") or {}):
        raise fs.Refused("payload_changed", item=a.item, hint="save a new proposal and ask again")
    return {"ok": True, "proposal": a.proposal, "item": a.item, "hash": h, "action": item.get("action"),
            "payload": item.get("payload") or {}, "target": target, "progress": fs.progress(log, a.proposal, h, a.item)}


def cmd_step(a):
    if not re.match(r"^[a-z0-9]+([_-][a-z0-9]+)*$", a.step or ""):
        raise fs.Refused("bad_step", hint="lower case, for example started, created, draft")
    own, prop, h, _, prow = gate(a)
    fs.target_of(prop, a.item)
    event = {"event": "step", "proposal": a.proposal, "hash": h, "item": a.item, "step": a.step,
             "ref": a.ref or "", "at": fs.now(a.at)}
    return emit(load_rows(a.rows), "step", f"step:{a.proposal}:{len(own)}", a, event,
                month=prow.get("month", ""), task=prow.get("task", ""), run_id=prow.get("run_id", ""),
                parent=a.proposal, at=a.at)


def cmd_executed(a):
    own, _, h, _, prow = gate(a)
    event = {"event": "executed", "proposal": a.proposal, "hash": h, "item": a.item, "result": a.result,
             "ref": a.ref or "", "at": fs.now(a.at)}
    return emit(load_rows(a.rows), "executed", f"executed:{a.proposal}:{len(own)}", a, event,
                month=prow.get("month", ""), task=prow.get("task", ""), run_id=prow.get("run_id", ""),
                parent=a.proposal, at=a.at)


# ---------------------------------------------------------------- lessons

def norm_text(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def active_lessons(own):
    lessons = [r for r in ordered(own) if r.get("kind") == "lesson"]
    replaced = {r.get("supersedes") for r in lessons if r.get("supersedes")}
    return [r for r in lessons if r.get("id") not in replaced and not (r.get("detail") or {}).get("retired")]


def cmd_lesson(a):
    """Record a mistake. A mistake already on file becomes a new row that supersedes it, count one higher."""
    rows = load_rows(a.rows) if a.rows else []  # no rows file: lessons kept in a file, not a store
    own, _ = clean_chain(rows, a.entity)
    for f in ("mistake", "cause", "rule"):
        if not (getattr(a, f) or "").strip():
            raise fs.Refused(f"{f}_required")
    key = (a.task, norm_text(a.mistake))
    old = next((r for r in active_lessons(own) if (r.get("task"), norm_text((r.get("detail") or {}).get("mistake"))) == key), None)
    n = (old["detail"].get("occurrences", 1) + 1) if old else 1
    detail = {"mistake": a.mistake.strip(), "cause": a.cause.strip(), "rule": a.rule.strip(), "occurrences": n}
    rid = f"lesson:{a.task}:{hashlib.sha256(key[1].encode()).hexdigest()[:8]}:{n}"
    out = emit(rows, "lesson", rid, a, detail, task=a.task, run_id=a.run_id or "",
               supersedes=old["id"] if old else "", at=a.at)
    out["line"] = f"- [{a.task}] x{n} {detail['mistake']} | cause: {detail['cause']} | rule: {detail['rule']}"
    out["repeat"] = bool(old)
    return out


def cmd_lessons(a):
    own, _ = clean_chain(load_rows(a.rows), a.entity)
    mine_ = [r for r in active_lessons(own) if not a.task or r.get("task") == a.task]
    mine_.sort(key=lambda r: (-(r.get("detail") or {}).get("occurrences", 1), r.get("at") or ""))
    return {"ok": True, "lessons": [{"task": r.get("task"), **(r.get("detail") or {})} for r in mine_[: a.limit]]}


# ---------------------------------------------------------------- numbers for the dashboard

def parse_time(s):
    from datetime import datetime
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def cmd_kpis(a):
    own, _ = clean_chain(load_rows(a.rows), a.entity)
    month = [r for r in ordered(own) if r.get("month") == a.month]
    runs = latest_by([r for r in month if r["kind"] == "run"], lambda r: r.get("task"))
    outcomes = Counter(r.get("outcome") or "not_started" for r in runs.values())
    files = [r for r in month if r["kind"] == "file"]
    blocked_by_task = Counter(r.get("task") for r in runs.values() if r.get("outcome") == "blocked")
    log = proposal_log(own, a.month)
    approved_at = {}
    waits = []
    for e in log:
        if e["event"] == "approved":
            approved_at.setdefault(e["proposal"], e["at"])
    for r in month:
        if r["kind"] == "proposal" and r["id"] in approved_at:
            waits.append((parse_time(approved_at[r["id"]]) - parse_time(r["at"])).total_seconds())
    executed = [e for e in log if e["event"] == "executed"]
    tiers = Counter((r.get("detail") or {}).get("model_tier", "unknown") for r in month if r["kind"] == "run")
    out = {"ok": True, "month": a.month,
           "tasks": dict(outcomes), "tasks_total": len(runs),
           "files": len(files),
           "files_needing_review": sum(1 for r in files if (r.get("detail") or {}).get("needs_review")),
           "proposals": sum(1 for r in month if r["kind"] == "proposal"),
           "proposals_approved": len(approved_at),
           "median_seconds_to_approval": sorted(waits)[len(waits) // 2] if waits else None,
           "writes_ok": sum(1 for e in executed if e["result"] == "ok"),
           "writes_failed": sum(1 for e in executed if e["result"] == "failed"),
           "writes_unfinished": len(fs.open_writes(log)),
           "blocked_by_task": dict(blocked_by_task),
           "runs_by_model_tier": dict(tiers),
           "lessons_active": len(active_lessons(own)),
           "lesson_repeats": sum(1 for r in active_lessons(own) if (r.get("detail") or {}).get("occurrences", 1) > 1)}
    out["callout"] = callout(out)
    return out


def hours(seconds):
    return "none yet" if seconds is None else f"{seconds / 3600:.1f} h"


def callout(k):
    """The text for the dashboard's Key numbers callout, written here so no model retypes a figure."""
    return "\n".join([
        f"{k['month']}",
        f"Tasks done: {k['tasks'].get('done', 0)} of {k['tasks_total']}; blocked: {k['tasks'].get('blocked', 0)}",
        f"Files read: {k['files']}; needing review: {k['files_needing_review']}",
        f"Proposals approved: {k['proposals_approved']} of {k['proposals']}; median wait: {hours(k['median_seconds_to_approval'])}",
        f"Writes ok: {k['writes_ok']}; failed: {k['writes_failed']}; unfinished: {k['writes_unfinished']}",
        f"Lessons active: {k['lessons_active']}; repeated: {k['lesson_repeats']}",
    ])


# ---------------------------------------------------------------- context document (no records store)

HEADINGS = ("settings", "rules", "preferences", "lessons")


def docx_text(path):
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("word/document.xml"))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines = []
    for p in root.iter(ns + "p"):
        lines.append("".join(t.text or "" for t in p.iter(ns + "t")))
    return "\n".join(lines)


def cmd_context(a):
    """Settings, rules, preferences and lessons from a context document, as plain text sections."""
    if a.file and a.file.lower().endswith(".docx"):
        text = docx_text(a.file)
    else:
        text = Path(a.file or a.text).read_text(encoding="utf-8")
    sections, cur = {}, None
    for line in text.splitlines():
        head = re.sub(r"^[#\s]+|\s+$", "", line).lower()
        if head in HEADINGS and len(line.strip()) < 40:
            cur = head
            sections[cur] = []
        elif cur:
            sections[cur].append(line)
    out = {k: "\n".join(v).strip() for k, v in sections.items()}
    raw = re.sub(r"^```[a-z]*\s*|\s*```$", "", out.get("settings", ""), flags=re.M).strip()
    try:
        settings = json.loads(raw) if raw else None
    except ValueError as e:
        raise fs.Refused("settings_not_json", detail=str(e), hint="the Settings section must hold one JSON object")
    missing = [h for h in HEADINGS if h not in out]
    return {"ok": settings is not None, "settings": settings, "rules": out.get("rules", ""),
            "preferences": out.get("preferences", ""), "lessons": out.get("lessons", ""), "missing_sections": missing}


# ---------------------------------------------------------------- command line

def parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        for flags, kw in args:
            s.add_argument(*flags, **kw)

    rows = (("--rows",), {"required": True})
    ent = (("--entity",), {"required": True})
    month = (("--month",), {"required": True})
    prop = (("--proposal",), {"required": True})
    item = (("--item",), {"required": True})
    at = (("--at",), {"default": None})
    ref = (("--ref",), {})
    add("row", cmd_row, rows, ent, (("--kind",), {"required": True}), (("--id",), {"required": True}),
        (("--detail",), {"required": True}), (("--month",), {}), (("--task",), {}), (("--run-id",), {}),
        (("--parent",), {}), (("--supersedes",), {}), (("--outcome",), {}), at)
    add("verify", cmd_verify, rows, ent)
    add("plan", cmd_plan, rows, (("--new",), {"required": True}))
    add("status", cmd_status, rows, ent, month)
    add("approve", cmd_approve, rows, ent, month, prop, at, (("--approver",), {"required": True}),
        (("--via",), {"default": "chat"}), (("--item",), {"action": "append", "dest": "items"}))
    add("check", cmd_check, rows, ent, prop, item, (("--toolkit",), {}), (("--workspace",), {}), (("--payload",), {}))
    add("step", cmd_step, rows, ent, month, prop, item, at, ref, (("--step",), {"required": True}))
    add("executed", cmd_executed, rows, ent, month, prop, item, at, ref,
        (("--result",), {"required": True, "choices": ("ok", "failed")}))
    add("lesson", cmd_lesson, (("--rows",), {}), ent, at, (("--task",), {"required": True}), (("--mistake",), {}),
        (("--cause",), {}), (("--rule",), {}), (("--run-id",), {}))
    add("lessons", cmd_lessons, rows, ent, (("--task",), {}), (("--limit",), {"type": int, "default": 10}))
    add("kpis", cmd_kpis, rows, ent, month)
    s = sub.add_parser("context")
    s.set_defaults(fn=cmd_context)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--text")
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        out = a.fn(a)
    except fs.Refused as r:
        print(json.dumps(r.out, ensure_ascii=False))
        return 1
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as e:
        print(json.dumps({"ok": False, "reason": "error", "detail": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
