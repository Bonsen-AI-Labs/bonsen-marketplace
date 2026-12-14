#!/usr/bin/env python3
"""Append-only records for one company, as rows. Same gate as finance_state.py, over rows.

Python 3.9+, standard library only. The script knows nothing about any app, host or model:
it reads rows from a JSON file (a list, as the skill read them from the user's records store)
and prints JSON. It never writes to a store. A command that makes a record prints the new row;
the skill saves it, create only, and never edits or removes a row.

    records.py rows     --pages FILE --bodies FILE --out FILE
    records.py row      --kind K --id ID --entity E --detail FILE --rows FILE [--month M] [--task T]
                        [--run-id R] [--parent P] [--supersedes S] [--outcome O] [--at T] [--new-chain]
    records.py verify   --rows FILE --entity E
    records.py status   --rows FILE --entity E --month M
    records.py approve  --rows FILE --entity E --proposal ID --approver NAME [--via chat] [--item KEY]...
    records.py check    --rows FILE --entity E --proposal ID --item KEY [--toolkit T] [--workspace W] [--payload FILE]
    records.py step     --rows FILE --entity E --proposal ID --item KEY --step NAME [--ref R]
    records.py executed --rows FILE --entity E --proposal ID --item KEY --result ok|failed [--ref R]
    records.py lesson   --rows FILE --entity E --task T --mistake TEXT --cause TEXT --rule TEXT [--run-id R]
    records.py lesson   --file LESSONS.md --entity E --task T --mistake TEXT --cause TEXT --rule TEXT
    records.py lesson   --rows FILE --entity E --retire ID
    records.py lessons  --rows FILE --entity E [--task T] [--limit N]
    records.py kpis     --rows FILE --entity E --month M
    records.py context  --file FILE [--local-settings FILE]   (a context document: .docx, .md, .txt)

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
import statistics
import sys
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))  # finance_state.py sits beside this file in every skill
import finance_state as fs  # noqa: E402

KINDS = ("run", "file", "proposal", "approval", "step", "executed", "summary", "kpi", "lesson")
ROW_KINDS = ("run", "file", "proposal", "summary", "kpi", "lesson")  # approval, step and executed come only from their commands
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
    """One company's rows. A row saved twice by a retried create counts once."""
    seen, out = set(), []
    for r in rows:
        if r.get("entity") == entity and r.get("hash") not in seen:
            seen.add(r.get("hash"))
            out.append(r)
    return out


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


def make_row(rows, kind, rid, entity, detail, *, month="", task="", run_id="", parent="", supersedes="", outcome="", at=None,
             new_chain=False):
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
    if not own and not new_chain:
        raise fs.Refused("unknown_company", entity=entity, known=sorted({r.get("entity") for r in rows if r.get("entity")}),
                         hint="no row of this company was read. If the read looks wrong (nothing came back, or a typo in the entity), fix that: a second chain forks the first. Only for a company with no row at all, repeat with --new-chain")
    if any(r.get("id") == rid and r.get("kind") == kind for r in own):
        raise fs.Refused("id_exists", id=rid, kind=kind, hint="a record is never rewritten: make a new id, or use supersedes to correct one")
    if supersedes and not any(r.get("id") == supersedes for r in own):
        raise fs.Refused("supersedes_unknown", id=supersedes)
    row = {"id": rid, "kind": kind, "entity": entity, "month": month, "task": task, "run_id": run_id,
           "parent": parent, "supersedes": supersedes, "outcome": outcome, "at": minute(fs.now(at)),
           "prev_hash": head, "detail": detail}
    row["hash"] = digest(row)
    return row


def minute(t):
    """A row's time to the minute: a store may keep less than seconds, and the hash covers this field."""
    return t[:17] + "00Z"


def segments(detail):
    """The detail as text for the row's page body, split to fit a text segment."""
    text = json.dumps(detail, indent=2, sort_keys=True, ensure_ascii=False)
    return [text[i:i + SEGMENT] for i in range(0, len(text), SEGMENT)] or ["{}"]


def emit(rows, kind, rid, a, detail, **kw):
    row = make_row(rows, kind, rid, a.entity, detail, **kw)
    return {"ok": True, "row": row, "segments": segments(row["detail"])}


# ---------------------------------------------------------------- commands

def cmd_row(a):
    if a.kind not in ROW_KINDS:
        raise fs.Refused("bad_kind_use_command" if a.kind in KINDS else "bad_kind", kind=a.kind, allowed=list(ROW_KINDS),
                         hint="approvals, steps and results are made only by the approve, step and executed commands")
    rows = load_rows(a.rows)
    detail = fs.read_json(a.detail)
    same = [r for r in mine(rows, a.entity) if r.get("kind") == a.kind and r.get("id") == a.id]
    if same and same[0].get("detail") == detail:  # a rerun after a stop: already saved, nothing to create
        return {"ok": True, "exists": True, "row": same[0], "segments": segments(detail)}
    return emit(rows, a.kind, a.id, a, detail, month=a.month or "", task=a.task or "",
                run_id=a.run_id or "", parent=a.parent or "", supersedes=a.supersedes or "",
                outcome=a.outcome or "", at=a.at, new_chain=a.new_chain)


def cmd_verify(a):
    problems, head = audit(mine(load_rows(a.rows), a.entity))
    return {"ok": not problems, "problems": problems, "head": head}


# ---------------------------------------------------------------- reading the store's own answers

def unwrap(x):
    while isinstance(x, dict) and "results" not in x and ("response" in x or "data" in x):
        x = x.get("response", x.get("data"))
    return x


def normal_time(s):
    """A date the store reports (any offset, with or without fractions) as the UTC form rows use."""
    t = (s or "").strip()
    if not t:
        return ""
    if len(t) == 10:
        t += "T00:00:00"
    d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def prop_text(p):
    t = (p or {}).get("type")
    v = p.get(t) if t else None
    if t in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in v or [])
    if t == "select":
        return (v or {}).get("name", "")
    if t == "date":
        return normal_time((v or {}).get("start", ""))
    return ""


def body_text(blocks):
    """The text of the first code block of a page (a second one, from a retried append, is ignored), or None."""
    for b in blocks:
        if b.get("type") == "code":
            parts = [x.get("plain_text", "") for x in (b.get("code") or {}).get("rich_text") or []]
            return "".join(parts) if parts else None
    return None


def cmd_rows(a):
    """Rows file from the store's own answers: the query pages and each row's body blocks. Nothing is retyped."""
    pages = fs.read_json(a.pages)
    pages = pages if isinstance(pages, list) else [pages]
    pages = [unwrap(p) for p in pages]
    if not pages or any(not isinstance(p, dict) or not isinstance(p.get("results"), list) for p in pages):
        raise fs.Refused("unrecognised_answer", pages=len(pages),
                         hint="the saved answer is not a list of query results: read the database again and save the answers exactly as they came back")
    if pages[-1].get("has_more"):
        raise fs.Refused("read_incomplete", hint="the query was not read to its last page: repeat it with the next cursor until has_more is false")
    bodies = fs.read_json(a.bodies)
    rows, incomplete, seen = [], [], set()
    for page in (r for p in pages for r in p.get("results", [])):
        if page.get("archived") or page.get("in_trash"):
            continue  # a trashed row is a removed row: the chain check will say so
        pid = page.get("id")
        if pid in seen:
            continue
        seen.add(pid)
        props = page.get("properties") or {}
        blocks = unwrap(bodies.get(pid) or bodies.get((pid or "").replace("-", ""))) or {}
        blocks = blocks.get("results", []) if isinstance(blocks, dict) else blocks
        text = body_text(blocks or [])
        try:
            detail = json.loads(text) if text else None
        except ValueError:
            detail = None
        name = prop_text(props.get("Name"))
        if not isinstance(detail, dict):
            incomplete.append(name or pid)
            continue
        rows.append({"id": name, "kind": prop_text(props.get("Kind")), "entity": prop_text(props.get("Entity")),
                     "month": prop_text(props.get("Month")), "task": prop_text(props.get("Task")),
                     "run_id": prop_text(props.get("Run ID")), "parent": prop_text(props.get("Parent")),
                     "supersedes": prop_text(props.get("Supersedes")), "outcome": prop_text(props.get("Outcome")),
                     "at": prop_text(props.get("At")), "prev_hash": prop_text(props.get("Prev hash")),
                     "hash": prop_text(props.get("Hash")), "detail": detail})
    fs.write_json(a.out, rows)
    out = {"ok": not incomplete, "rows": len(rows), "incomplete": incomplete, "out": a.out}
    if incomplete:
        out["reason"] = "incomplete_rows"
        out["hint"] = "these rows have no readable body: a create stopped before its body was added. If one is the newest, the user deletes that one row by hand and the run is repeated"
    return out


def latest_by(rows, key):
    out = {}
    for r in rows:  # rows come in chain order: the later one wins
        out[key(r)] = r
    return out


def ordered(rows):
    """Rows in the order they were written: follow the chain. Only called on a clean chain."""
    by_prev = {r.get("prev_hash") or GENESIS: r for r in rows}
    out, prev = [], GENESIS
    while prev in by_prev and len(out) < len(rows):
        out.append(by_prev[prev])
        prev = by_prev[prev].get("hash")
    return out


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


LINE = re.compile(r"^- \[(?P<task>[^\]]+)\] x(?P<n>\d+) (?P<mistake>.*?) \| cause: ")


def lesson_line(task, n, mistake, cause, rule):
    return f"- [{task}] x{n} {mistake} | cause: {cause} | rule: {rule}"


def lesson_in_file(a):
    """Lessons kept in a plain file: add the line, or raise the count of the line for the same mistake."""
    path = Path(a.file)
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    key = (a.task, norm_text(a.mistake))
    n = 1
    for k, line in enumerate(lines):
        m = LINE.match(line)
        if m and (m["task"], norm_text(m["mistake"])) == key:
            n = int(m["n"]) + 1
            del lines[k]
            break
    line = lesson_line(a.task, n, a.mistake.strip(), a.cause.strip(), a.rule.strip())
    lines.append(line)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"ok": True, "file": str(path), "line": line, "occurrences": n, "repeat": n > 1}


def lesson_key(mistake):
    return hashlib.sha256(norm_text(mistake).encode()).hexdigest()[:8]


def cmd_lesson(a):
    """Record a mistake. A mistake already on file becomes a new row that supersedes it, count one higher."""
    if not a.file and not a.rows:
        raise fs.Refused("rows_required", hint="pass --rows (records in a store) or --file (lessons kept in a file)")
    if a.retire:
        return retire_lesson(a)
    for f in ("mistake", "cause", "rule"):
        if not (getattr(a, f) or "").strip():
            raise fs.Refused(f"{f}_required")
    if a.file:
        return lesson_in_file(a)
    rows = load_rows(a.rows)
    own, _ = clean_chain(rows, a.entity)
    old = next((r for r in active_lessons(own) if r.get("task") == a.task
                and norm_text((r.get("detail") or {}).get("mistake")) == norm_text(a.mistake)), None)
    n = (old["detail"].get("occurrences", 1) + 1) if old else 1
    detail = {"mistake": a.mistake.strip(), "cause": a.cause.strip(), "rule": a.rule.strip(), "occurrences": n}
    out = emit(rows, "lesson", next_lesson_id(own, a.task, a.mistake), a, detail, task=a.task, run_id=a.run_id or "",
               supersedes=old["id"] if old else "", at=a.at, new_chain=a.new_chain)
    out["line"] = lesson_line(a.task, n, detail["mistake"], detail["cause"], detail["rule"])
    out["repeat"] = bool(old)
    return out


def next_lesson_id(own, task, mistake):
    """One id per row ever made for this mistake, so recording it again after a retire never collides."""
    k = lesson_key(mistake)
    seq = 1 + sum(1 for r in own if r.get("kind") == "lesson" and r.get("task") == task
                  and lesson_key((r.get("detail") or {}).get("mistake")) == k)
    return f"lesson:{task}:{k}:{seq}"


def retire_lesson(a):
    rows = load_rows(a.rows)
    own, _ = clean_chain(rows, a.entity)
    old = next((r for r in active_lessons(own) if r.get("id") == a.retire), None)
    if not old:
        raise fs.Refused("lesson_not_active", id=a.retire)
    detail = dict(old["detail"], retired=True)
    task = old.get("task") or ""
    return emit(rows, "lesson", next_lesson_id(own, task, detail["mistake"]), a, detail, task=task,
                supersedes=old["id"], at=a.at)


def cmd_lessons(a):
    own, _ = clean_chain(load_rows(a.rows), a.entity)
    mine_ = [r for r in active_lessons(own) if not a.task or r.get("task") == a.task]
    mine_.sort(key=lambda r: (-(r.get("detail") or {}).get("occurrences", 1), r.get("at") or ""))
    return {"ok": True, "lessons": [{"task": r.get("task"), **(r.get("detail") or {})} for r in mine_[: a.limit]]}


# ---------------------------------------------------------------- numbers for the dashboard

def parse_time(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def cmd_kpis(a):
    own, _ = clean_chain(load_rows(a.rows), a.entity)
    month = [r for r in ordered(own) if r.get("month") == a.month]
    runs = latest_by([r for r in month if r["kind"] == "run"], lambda r: r.get("task"))
    outcomes = Counter(r.get("outcome") or "not_started" for r in runs.values())
    replaced = {r.get("supersedes") for r in month if r.get("supersedes")}
    files = [r for r in month if r["kind"] == "file" and r["id"] not in replaced]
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
    tiers = Counter((r.get("detail") or {}).get("model_tier", "unknown") for r in runs.values())
    out = {"ok": True, "month": a.month,
           "tasks": dict(outcomes), "tasks_total": len(runs),
           "files": len(files),
           "files_needing_review": sum(1 for r in files if (r.get("detail") or {}).get("needs_review")),
           "proposals": sum(1 for r in month if r["kind"] == "proposal"),
           "proposals_approved": len(approved_at),
           "median_seconds_to_approval": statistics.median(waits) if waits else None,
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


PROTECTED = ("records", "context", "lessons")  # where records go and what may be recorded: never taken from an editable page


def cmd_context(a):
    """Settings, rules, preferences and lessons from a context document, as plain text sections."""
    if a.file.lower().endswith(".docx"):
        text = docx_text(a.file)
    else:
        text = Path(a.file).read_text(encoding="utf-8")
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
    ignored = []
    if settings is not None and a.local_settings:
        local = fs.read_json(a.local_settings) if Path(a.local_settings).is_file() else {}
        for k in PROTECTED:
            if settings.get(k) != local.get(k):
                ignored.append(k)
            if k in local:
                settings[k] = local[k]
            else:
                settings.pop(k, None)
    missing = [h for h in HEADINGS if h not in out]
    return {"ok": settings is not None, "settings": settings, "rules": out.get("rules", ""),
            "preferences": out.get("preferences", ""), "lessons": out.get("lessons", ""), "missing_sections": missing,
            "page_values_ignored": ignored}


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
    chain = (("--new-chain",), {"action": "store_true", "help": "this company has no row yet: start its chain"})
    add("rows", cmd_rows, (("--pages",), {"required": True}), (("--bodies",), {"required": True}), (("--out",), {"required": True}))
    add("row", cmd_row, rows, ent, (("--kind",), {"required": True}), (("--id",), {"required": True}),
        (("--detail",), {"required": True}), (("--month",), {}), (("--task",), {}), (("--run-id",), {}),
        (("--parent",), {}), (("--supersedes",), {}), (("--outcome",), {}), at, chain)
    add("verify", cmd_verify, rows, ent)
    add("status", cmd_status, rows, ent, month)
    add("approve", cmd_approve, rows, ent, prop, at, (("--approver",), {"required": True}),
        (("--via",), {"default": "chat"}), (("--item",), {"action": "append", "dest": "items"}))
    add("check", cmd_check, rows, ent, prop, item, (("--toolkit",), {}), (("--workspace",), {}), (("--payload",), {}))
    add("step", cmd_step, rows, ent, prop, item, at, ref, (("--step",), {"required": True}))
    add("executed", cmd_executed, rows, ent, prop, item, at, ref,
        (("--result",), {"required": True, "choices": ("ok", "failed")}))
    add("lesson", cmd_lesson, (("--rows",), {}), ent, at, chain, (("--task",), {"default": ""}), (("--mistake",), {}),
        (("--cause",), {}), (("--rule",), {}), (("--run-id",), {}), (("--file",), {}), (("--retire",), {}))
    add("lessons", cmd_lessons, rows, ent, (("--task",), {}), (("--limit",), {"type": int, "default": 10}))
    add("kpis", cmd_kpis, rows, ent, month)
    add("context", cmd_context, (("--file",), {"required": True}), (("--local-settings",), {}))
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
