#!/usr/bin/env python3
"""State of the finance work folder: entities, month status, proposals and approvals.

Python 3.9+, standard library only. Every command prints one JSON object. The script knows
nothing about any app, host or model: it reads and writes files under the folder it is given.

    finance_state.py entity   --root .finance [--id ID]
    finance_state.py settings --root .finance --id ID
    finance_state.py migrate  --root .finance [--id ID] [--map CLIENT=ENTITY]... [--dry-run]
    finance_state.py status   --month-dir DIR [--task T --status S [--note N]]
    finance_state.py reopen   --month-dir DIR --approver NAME --reason TEXT
    finance_state.py claim    --root .finance --id ID --employee E [--source S] [--receipt FILE]
    finance_state.py approve  --month-dir DIR --proposal ID --approver NAME [--via chat] [--item KEY]...
    finance_state.py check    --month-dir DIR --proposal ID --item KEY [--toolkit T] [--workspace W] [--payload FILE] [--save FILE]
    finance_state.py step     --month-dir DIR --proposal ID --item KEY --step NAME [--ref R]
    finance_state.py executed --month-dir DIR --proposal ID --item KEY --result ok|failed [--ref R]

Exit code 0 on success, 1 when a check refuses or the input is wrong.
Shapes are in schemas/ at the repository root. Tests: tests/test_finance_state.py.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

STATUSES = ("not_started", "in_progress", "pending_approval", "blocked", "done")
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
ENTITY_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LEGACY_TOP = ("profile", "gather", "gather.json", "review.json", "review")
INDEXES = ("review.json", "gather.json")  # files that keep links to workbooks
LOCAL = "local"  # target.toolkit of a document made in the work folder (no app): target.workspace is the entity id
LOCK_TASK = "close-month.lock"
ENTITY_WIDE = ("claim:",)  # item keys that name one thing for the whole entity: written once, in whatever month
PLAN = "migration.json"  # the move plan, kept in the root while a migration is not finished


class Refused(Exception):
    """A check that failed. Carries the JSON to print."""

    def __init__(self, reason, **more):
        super().__init__(reason)
        self.out = {"ok": False, "reason": reason, **more}


def now(at=None):
    return at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s or "company"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- entities

def entities(root):
    root = Path(root)
    if not root.is_dir():
        return []
    return sorted(d.name for d in root.iterdir() if d.is_dir() and (d / "settings.json").is_file())


def known_names(root):
    """All entity IDs matching each normalized folder, display, or company name."""
    names = {}
    for e in entities(root):
        names.setdefault(e, set()).add(e)
        try:
            st = read_json(Path(root) / e / "settings.json")
        except (OSError, ValueError):
            continue
        for n in ((st.get("entity") or {}).get("name"), (st.get("company") or {}).get("name")):
            if n:
                names.setdefault(slug(n), set()).add(e)
    return names


def legacy_dir(root, name):
    d = Path(root) / name
    return d.is_dir() and not (d / "settings.json").is_file()


def legacy_scan(root):
    """What the older flat layout left in the root: (kind, source, month, client, rest of name)."""
    root = Path(root)
    items = []
    for n in LEGACY_TOP:
        if (root / n).is_file() or legacy_dir(root, n):
            items.append(("top", root / n, None, None, None))
    if legacy_dir(root, "invoices"):
        for m in sorted((root / "invoices").iterdir()):
            if m.is_dir() and MONTH.match(m.name):
                items.append(("invoices", m, m.name, None, None))
    for kind in ("gl", "recon"):
        if legacy_dir(root, kind):
            for f in sorted((root / kind).iterdir()):
                m = re.search(r"-(\d{4}-\d{2})(?=-|$)", f.stem)
                if f.is_file() and m and MONTH.match(m.group(1)):
                    items.append((kind, f, m.group(1), f.stem[: m.start()].strip("-"), f.stem[m.end():].strip("-")))
    if (root / "settings.json").is_file():
        items.append(("settings", root / "settings.json", None, None, None))  # always the last move
    return items


def journal_owner(client, own, maps, known):
    """The entity a legacy journal file belongs to, or None when nothing tells."""
    c = slug(client)
    if client in maps or c in maps:
        return maps.get(client) or maps[c]
    candidates = known.get(c, set())
    if c in own:
        candidates = candidates | {own[c]}
    return next(iter(candidates)) if len(candidates) == 1 else None


def build_moves(root, entity, own, maps):
    """(moves, unassigned). A journal file with no known owner stays where it is."""
    root = Path(root)
    known = known_names(root)
    moves, unassigned = [], []
    for kind, src, month, client, rest in legacy_scan(root):
        if kind == "gl":
            owner = journal_owner(client, own, maps, known)
            if not owner:
                unassigned.append({"file": str(src), "client": client, "month": month})
                continue
            dst = root / owner / month / "bank" / ((rest or "gl") + src.suffix)
        elif not entity:
            continue
        elif kind in ("top", "settings"):
            dst = root / entity / src.name
        elif kind == "invoices":
            dst = root / entity / month / "payables"
        else:
            dst = root / entity / month / "bank" / ("recon-" + "-".join(x for x in (client, rest) if x) + src.suffix)
        moves.append((src, dst))
    return moves, unassigned


def legacy_state(root):
    """(legacy, unassigned): is there anything a migrate run would move, and what waits for --map."""
    root = Path(root)
    if (root / PLAN).is_file() or (root / "settings.json").is_file():
        return True, build_moves(root, None, {}, {})[1]
    items = legacy_scan(root)
    moves, unassigned = build_moves(root, None, {}, {})
    return bool(moves) or any(i[0] != "gl" for i in items), unassigned


def cmd_entity(a):
    found = entities(a.root)
    legacy, unassigned = legacy_state(a.root)
    out = {"entity": None, "path": None, "entities": found, "legacy": legacy, "unassigned": unassigned}
    if a.id:
        if a.id not in found:
            raise Refused("unknown_entity", entities=found)
        out["entity"] = a.id
    elif len(found) == 1 and not legacy:
        out["entity"] = found[0]
    if out["entity"]:
        out["path"] = str(Path(a.root) / out["entity"])
    return out


def cmd_settings(a):
    """Which values setup still has to save before extraction and posting can run."""
    if a.id not in entities(a.root):
        raise Refused("unknown_entity", entities=entities(a.root))
    st = read_json(Path(a.root) / a.id / "settings.json")
    company, storage = st.get("company") or {}, st.get("storage") or {}
    missing = []
    if not isinstance(st.get("sources"), list):
        missing.append("sources")
    missing += [f"storage.{k}" for k in ("folder", "layout", "example") if not storage.get(k)]
    if not isinstance(st.get("gather"), dict):
        missing.append("gather")
    if not (st.get("review") or {}).get("format"):
        missing.append("review.format")
    if not company.get("name"):
        missing.append("company.name")
    if not re.match(r"^[A-Z]{3}$", company.get("currency") or ""):
        missing.append("company.currency")
    if not isinstance(company.get("gstin"), str):  # "" is the user's answer that the company has none
        missing.append("company.gstin")
    if not (st.get("compliance") or {}).get("country"):
        missing.append("compliance")
    accounting = st.get("accounting") or {}
    return {"entity": a.id, "complete": not missing, "missing": missing,
            "can_post": not missing and bool(accounting.get("toolkit"))}


# ---------------------------------------------------------------- migration

def move(src, dst):
    shutil.move(str(src), str(dst))


def same_file(x, y):
    if not (x.is_file() and y.is_file()) or x.stat().st_size != y.stat().st_size:
        return False
    return hashlib.sha256(x.read_bytes()).digest() == hashlib.sha256(y.read_bytes()).digest()


def carry(src, dst, unresolved):
    """Move src to dst. Finishes a move that stopped half way. Never overwrites a different file."""
    if not src.exists():
        if not dst.exists():
            unresolved.append({"from": str(src), "to": str(dst), "reason": "source_missing"})
        return
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        move(src, dst)
    elif src.is_dir() and dst.is_dir():
        for child in sorted(src.iterdir()):
            carry(child, dst / child.name, unresolved)
        if not any(src.iterdir()):
            src.rmdir()
    elif same_file(src, dst):
        src.unlink()
    else:
        unresolved.append({"from": str(src), "to": str(dst), "reason": "destination_differs"})


def remap_links(root, entity, moves):
    """Point the local workbook links in the moved indexes at the moved files. Web links stay."""
    root = Path(root)
    pairs = [(os.path.abspath(root / m["from"]), os.path.abspath(root / m["to"])) for m in moves]
    count = 0

    def one(text):
        if "://" in text or not text.strip():
            return text
        for base in (None, root.parent, root):
            if (base is None) != os.path.isabs(text):
                continue
            full = os.path.abspath(text if base is None else os.path.join(base, text))
            for src, dst in pairs:
                if full == src or full.startswith(src + os.sep):
                    new = dst + full[len(src):]
                    if base is not None:
                        new = os.path.relpath(new, base)
                        if "\\" not in text:
                            new = new.replace(os.sep, "/")
                    return new
        return text

    def walk(v):
        nonlocal count
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, str):
            new = one(v)
            count += new != v
            return new
        return v

    for name in INDEXES:
        p = root / entity / name
        if p.is_file():
            try:
                data = read_json(p)
            except ValueError:
                continue
            before = count
            data = walk(data)
            if count != before:
                write_json(p, data)
    return count


def new_plan(a, root):
    maps = {}
    for pair in a.map or []:
        client, sep, target = pair.partition("=")
        if not sep or not client.strip() or not target.strip():
            raise Refused("bad_map", hint="--map <client>=<entity>")
        maps[client.strip()] = target.strip()
    settings = read_json(root / "settings.json") if (root / "settings.json").is_file() else None
    found = entities(root)
    name = None
    if settings is not None:
        name = (settings.get("company") or {}).get("name") or (settings.get("entity") or {}).get("name")
        entity = a.id or (settings.get("entity") or {}).get("id") or (slug(name) if name else None)
    elif a.id:
        if a.id not in found:
            raise Refused("unknown_entity", entities=found)
        entity = a.id
    else:
        entity = found[0] if len(found) == 1 else None
    if entity and not ENTITY_ID.match(entity):
        raise Refused("bad_entity_id", entity=entity)
    allowed = set(found) | ({entity} if entity else set())
    bad = sorted(t for t in maps.values() if t not in allowed)
    if bad:
        raise Refused("unknown_entity", entities=sorted(allowed), unknown=bad)
    own = {}
    if settings is not None and entity:
        own = {slug(n): entity for n in (entity, name, (settings.get("entity") or {}).get("name")) if n}
    moves, unassigned = build_moves(root, entity, own, maps)
    if not entity and any(i[0] != "gl" for i in legacy_scan(root)):
        raise Refused("entity_required", entities=found, hint="run again with --id <entity>")
    targets = [d for _, d in moves]
    clashes = sorted({str(d) for d in targets if d.exists() or targets.count(d) > 1})
    if clashes:
        raise Refused("destination_exists", paths=clashes)
    rel = lambda p: p.relative_to(root).as_posix()  # noqa: E731
    return {"schema": 1, "entity": entity, "name": name, "started_at": now(),
            "moves": [{"from": rel(s), "to": rel(d)} for s, d in moves]}, unassigned


def cmd_migrate(a):
    root = Path(a.root)
    plan_path = root / PLAN
    resuming = plan_path.is_file()
    if resuming:
        plan = read_json(plan_path)
        if a.id and a.id != plan["entity"]:
            raise Refused("migration_in_progress", entity=plan["entity"], hint="run migrate with no --id to finish it")
        unassigned = build_moves(root, None, {}, {})[1]
    else:
        plan, unassigned = new_plan(a, root)
        if not plan["moves"]:
            return {"migrated": False, "reason": "no_legacy_layout", "moves": [], "unassigned": unassigned}
    entity = plan["entity"]
    out = {"migrated": not a.dry_run, "resumed": resuming, "entity": entity,
           "path": str(root / entity) if entity else None,
           "moves": [{"from": str(root / m["from"]), "to": str(root / m["to"])} for m in plan["moves"]],
           "unassigned": unassigned}
    if a.dry_run:
        return out
    if not resuming:
        write_json(plan_path, plan)  # saved before the first move, so a stopped run can be finished
    unresolved = []
    for m in plan["moves"]:
        carry(root / m["from"], root / m["to"], unresolved)
    if unresolved:
        raise Refused("unresolved_moves", entity=entity, unresolved=unresolved,
                      hint="nothing was overwritten; fix these paths, then run migrate again")
    for leftover in ("invoices", "gl", "recon"):
        d = root / leftover
        if legacy_dir(root, leftover) and not any(d.iterdir()):
            d.rmdir()
    if entity:
        sp = root / entity / "settings.json"
        if sp.is_file():
            settings = read_json(sp)
            if "entity" not in settings:
                settings["entity"] = {"id": entity, "name": plan.get("name") or entity}
                write_json(sp, settings)
        out["links_remapped"] = remap_links(root, entity, plan["moves"])
    plan_path.unlink()
    return out


# ---------------------------------------------------------------- month status

def month_dir(path):
    p = Path(path)
    if not MONTH.match(p.name):
        raise Refused("month_dir_must_end_in_YYYY-MM", path=str(p))
    return p


def cmd_status(a):
    d = month_dir(a.month_dir)
    path = d / "close.json"
    close = read_json(path) if path.is_file() else {"schema": 1, "month": d.name, "tasks": {}}
    if a.task:
        if a.status not in STATUSES:
            raise Refused("bad_status", allowed=list(STATUSES))
        if a.status == "blocked" and not a.note:
            raise Refused("blocked_needs_note")
        if not re.match(r"^[a-z0-9-]+(\.[A-Za-z0-9_-]+)+$", a.task):
            raise Refused("bad_task", hint="<skill>.<mode>[.<account>]")
        if not guard_lock(d, close, a.task, a.status, a.note):  # in a locked month the same status again changes nothing
            close["tasks"][a.task] = {"status": a.status, "note": a.note or "", "updated_at": now(a.at)}
            write_json(path, close)
    open_tasks = sorted(t for t, v in close["tasks"].items() if v["status"] != "done")
    log = events(d)
    unfinished = [{"proposal": pid, "item": key, **progress(log, pid, digest, key)} for key, pid, digest in open_writes(log)]
    return {**close, "open": open_tasks, "ready_to_close": bool(close["tasks"]) and not open_tasks, "unfinished": unfinished,
            "lock_cycle": lock_cycle(log)}


def guard_lock(d, close, task, status, note=None):
    """The tracker never says more, or less, than the approval log: a month is `done` locked only after the
    lock of its current cycle was written, and a locked month's tasks change only after `reopen`.

    Returns True when nothing is to be written: the month is locked and the task has this status already.
    Its note (for a lock, the reason a person gave to lock with a task open) and its time are evidence.
    """
    recorded = (close["tasks"].get(task) or {}).get("status")
    locked = (close["tasks"].get(LOCK_TASK) or {}).get("status") == "done"
    if status == recorded and not (locked and note and note != close["tasks"][task].get("note")):
        return locked  # a new note in a locked month is a change: it falls through to month_locked
    if locked:
        raise Refused("month_locked", task=task, hint="the month is locked. Reopen it first: reopen --month-dir ... --approver ... --reason ...")
    if task == LOCK_TASK and status == "done":
        log = events(d)
        cycle = lock_cycle(log)
        names = same_write(d.name, f"lock:{d.name}:{cycle}")
        if not any(e["event"] == "executed" and e["item"] in names and e["result"] == "ok" for e in log):
            raise Refused("lock_not_executed", lock_item=f"lock:{d.name}:{cycle}",
                          hint="the lock is done only after its approved item was written: approve, check, lock the period in the app, executed")
    return False


def lock_cycle(log):
    """1 for the first lock of a month, plus 1 for each time a person reopened it."""
    return 1 + sum(1 for e in log if e.get("event") == "reopened")


def cmd_reopen(a):
    """Reopen a locked month. The next lock is a new write: its item key carries the new cycle."""
    d = month_dir(a.month_dir)
    path = d / "close.json"
    close = read_json(path) if path.is_file() else {"schema": 1, "month": d.name, "tasks": {}}
    if (close["tasks"].get(a.task) or {}).get("status") != "done":
        raise Refused("not_locked", task=a.task)
    if not (a.approver or "").strip() or not (a.reason or "").strip():
        raise Refused("approver_and_reason_required")
    at = now(a.at)
    cycle = lock_cycle(events(d)) + 1
    append(d, {"event": "reopened", "task": a.task, "cycle": cycle, "approver": a.approver.strip(), "reason": a.reason.strip(), "at": at})
    close["tasks"][a.task] = {"status": "in_progress", "note": f"reopened by {a.approver.strip()}: {a.reason.strip()}", "updated_at": at}
    write_json(path, close)
    return {"reopened": True, "month": d.name, "lock_cycle": cycle, "lock_item": f"lock:{d.name}:{cycle}"}


# ---------------------------------------------------------------- expense claims

def cmd_claim(a):
    """Give an expense claim its lasting id. The same claim sent again gets the same id, so it is posted once.

    A claim is known by where it came from (`--source`: the form row, the message) or, with no source, by the
    bytes of its receipt. Two claims of one person with the same date and amount stay two claims.
    """
    if a.id not in entities(a.root):
        raise Refused("unknown_entity", entities=entities(a.root))
    employee, source = (a.employee or "").strip(), (a.source or "").strip()
    digest = hashlib.sha256(Path(a.receipt).read_bytes()).hexdigest() if a.receipt else ""
    if not employee or not (source or digest):
        raise Refused("employee_and_source_or_receipt_required")
    path = Path(a.root) / a.id / "payables" / "claims.json"
    reg = read_json(path) if path.is_file() else {"schema": 1, "claims": []}
    mine = [c for c in reg["claims"] if c["employee"] == employee]
    found = next((c for c in mine if source and c.get("source") == source), None) \
        or next((c for c in mine if not source and digest and c.get("receipt_sha256") == digest), None)
    new = found is None
    if new:
        found = {"id": f"C{len(reg['claims']) + 1:05d}", "employee": employee, "source": source,
                 "receipt_sha256": digest, "at": now(a.at)}
        reg["claims"].append(found)
        write_json(path, reg)
    same = sorted(c["id"] for c in reg["claims"] if digest and c.get("receipt_sha256") == digest and c["id"] != found["id"])
    changed = bool(digest) and bool(found.get("receipt_sha256")) and found["receipt_sha256"] != digest
    return {"id": found["id"], "key": f"claim:{found['id']}", "new": new, "same_receipt_as": same, "receipt_changed": changed}


# ---------------------------------------------------------------- proposals and approvals

def proposal_path(d, pid):
    if not re.match(r"^[A-Za-z0-9_-]+$", pid):
        raise Refused("bad_proposal_id")
    p = d / "proposals" / f"{pid}.json"
    if not p.is_file():
        raise Refused("proposal_not_found", path=str(p))
    return p


def load_proposal(d, pid):
    prop = read_json(proposal_path(d, pid))
    items = prop.get("items")
    if not isinstance(items, list) or not items:
        raise Refused("proposal_has_no_items")
    keys = [i.get("key") for i in items]
    if any(not k or not isinstance(k, str) for k in keys) or len(set(keys)) != len(keys):
        raise Refused("item_keys_must_be_unique_text")
    digest = hashlib.sha256(json.dumps(prop, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
    return prop, keys, digest


def events(d):
    log = d / "approvals.jsonl"
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(d, event):
    d.mkdir(parents=True, exist_ok=True)
    with (d / "approvals.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n")
    return event


def cmd_approve(a):
    d = month_dir(a.month_dir)
    _, keys, digest = load_proposal(d, a.proposal)
    if not (a.approver or "").strip():
        raise Refused("approver_required")
    items = list(dict.fromkeys(a.items)) if a.items else keys  # each --item is one exact key
    unknown = [k for k in items if k not in keys]
    if unknown:
        raise Refused("unknown_items", items=unknown)
    return append(d, {"event": "approved", "proposal": a.proposal, "hash": digest, "items": items,
                      "approver": a.approver.strip(), "via": a.via, "at": now(a.at)})


def same_write(month, key):
    """The item keys that name one write. A lock saved before lock cycles (`lock:<month>`) is cycle 1."""
    if key in (f"lock:{month}", f"lock:{month}:1"):
        return {f"lock:{month}", f"lock:{month}:1"}
    return {key}


def verdict(d, pid, key):
    prop, keys, digest = load_proposal(d, pid)
    if key not in keys:
        raise Refused("unknown_item", item=key)
    log = events(d)
    names = same_write(d.name, key)
    done = [e for e in log if e["event"] == "executed" and e["item"] in names and e["result"] == "ok"]
    if done:
        # The proposal that wrote the item, unchanged since: give its approved values back, so steps that
        # follow the write (a file, a register) are finished from what was approved and from nothing newer.
        mine = (done[-1]["proposal"], done[-1].get("hash"), done[-1]["item"]) == (pid, digest, key)
        raise Refused("already_executed", item=key, ref=done[-1].get("ref", ""), proposal=done[-1]["proposal"],
                      **({"payload": next(i for i in prop["items"] if i["key"] == key).get("payload") or {}} if mine else {}),
                      **({"written_as": done[-1]["item"]} if done[-1]["item"] != key else {}))
    stopped = [w for w in open_writes(log) if w[0] in names and w != (key, pid, digest)]
    if stopped:  # only the approved proposal that started a write may finish it
        other_key, other, other_digest = stopped[0]
        raise Refused("unfinished_write", item=key, proposal=other, **progress(log, other, other_digest, other_key),
                      **({"written_as": other_key} if other_key != key else {}),
                      hint=f"an earlier write of this item stopped under proposal {other}. Finish it with --proposal {other} --item {other_key}, "
                           f"its saved file unchanged, or settle it with: executed --proposal {other} --item {other_key} --result ok|failed --ref <the app's id>")
    if key.startswith(ENTITY_WIDE):
        other_months(d, key)
    cycle = re.fullmatch(rf"lock:{re.escape(d.name)}:(\d+)", key)
    if cycle and int(cycle.group(1)) != lock_cycle(log):
        raise Refused("wrong_lock_cycle", item=key, lock_cycle=lock_cycle(log),
                      hint=f"the next lock of this month is lock:{d.name}:{lock_cycle(log)}. A month is locked again only after STATE reopen")
    approvals = [e for e in log if e["event"] == "approved" and e["proposal"] == pid and key in e["items"]]
    if not approvals:
        raise Refused("not_approved", item=key)
    if approvals[-1]["hash"] != digest:
        raise Refused("changed_after_approval", item=key)
    return prop, digest, log


def other_months(d, key):
    """An item that is one thing for the whole entity (an expense claim) is written once. Refuse it here
    when another month of the entity wrote it, or started to write it and did not finish."""
    for m in sorted(p for p in d.resolve().parent.iterdir() if p.is_dir() and MONTH.match(p.name) and p.name != d.name):
        log = events(m)
        done = [e for e in log if e["event"] == "executed" and e["item"] == key and e["result"] == "ok"]
        if done:
            raise Refused("already_executed", item=key, ref=done[-1].get("ref", ""), month=m.name, proposal=done[-1]["proposal"])
        for item, pid, digest in open_writes(log):
            if item == key:
                raise Refused("unfinished_write", item=key, month=m.name, proposal=pid, **progress(log, pid, digest, key),
                              hint=f"a write of this item stopped in {m.name} under proposal {pid}. Finish or settle it there "
                                   f"(--month-dir of {m.name}, --proposal {pid}) before it is written in another month")


def open_writes(log):
    """(item, proposal, hash) of each write that logged a step and no result after it."""
    last = {}
    for e in log:
        if e.get("event") in ("step", "executed"):
            last[(e.get("item"), e.get("proposal"), e.get("hash"))] = e["event"]
    return [w for w, event in last.items() if event == "step"]


def progress(log, pid, digest, key):
    """Where the writes for one item under one approved proposal stopped: the last step and the app's id, if any."""
    steps = [e for e in log if e["event"] == "step" and (e.get("item"), e.get("proposal"), e.get("hash")) == (key, pid, digest)]
    if not steps:
        return None
    refs = [e["ref"] for e in steps if e.get("ref")]
    return {"step": steps[-1]["step"], "ref": refs[-1] if refs else "", "steps": [e["step"] for e in steps]}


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


def target_of(prop, item):
    """The app and workspace the proposal pins. A proposal that names no app pins nothing, so it cannot write."""
    t = prop.get("target") or {}
    ws = t.get("workspace")
    if isinstance(ws, dict):
        ws = ws.get("id")
    target = {k: v for k, v in (("toolkit", t.get("toolkit")), ("workspace", ws)) if v}
    if "toolkit" not in target:
        raise Refused("target_not_pinned", item=item, hint="the proposal names no app: save a new proposal with the target and ask again")
    if target["toolkit"] == LOCAL and "workspace" not in target:
        raise Refused("target_not_pinned", item=item, hint="a local document is pinned to its entity: save a new proposal with target.workspace = the entity id")
    return target


def local_output(d, item):
    """Where an approved local document is written: the item's `output`, a path inside the entity folder."""
    out = item.get("output")
    parts = Path(out).parts if isinstance(out, str) and out.strip() else ()
    if not parts or Path(out).is_absolute() or ".." in parts:
        raise Refused("output_not_pinned", item=item["key"],
                      hint="a local document names its file in the proposal: item.output, a path inside the entity folder")
    return str(d.parent / out)


def cmd_check(a):
    d = month_dir(a.month_dir)
    try:
        prop, digest, log = verdict(d, a.proposal, a.item)
    except Refused as e:
        # --save: the approved values of an item this unchanged proposal wrote, written from the log, never retyped
        if a.save and e.out.get("reason") == "already_executed" and "payload" in e.out:
            write_json(a.save, e.out["payload"])
            e.out["saved"] = str(a.save)
        raise
    item = next(i for i in prop["items"] if i["key"] == a.item)
    target = target_of(prop, a.item)
    given = {"toolkit": a.toolkit, "workspace": a.workspace}
    missing = [k for k in target if not given[k]]
    if missing:
        raise Refused("target_required", item=a.item, missing=missing, hint="pass the app and workspace this run writes to")
    if any(given[k] != target.get(k) for k in given):  # a workspace named now but not in the yes is a change too
        raise Refused("target_changed", item=a.item, approved=target, now={k: v for k, v in given.items() if v})
    entity = d.resolve().parent.name
    if target["toolkit"] == LOCAL and target["workspace"] != entity:
        raise Refused("target_changed", item=a.item, approved=target, now={"toolkit": LOCAL, "workspace": entity},
                      hint="a local document is written only in the entity the user approved it for")
    output = local_output(d, item) if target["toolkit"] == LOCAL else None
    if a.payload and canon(read_json(a.payload)) != canon(item.get("payload") or {}):
        raise Refused("payload_changed", item=a.item, hint="save a new proposal and ask again")
    return {"ok": True, "proposal": a.proposal, "item": a.item, "hash": digest, "action": item.get("action"),
            "payload": item.get("payload") or {}, "target": target, "progress": progress(log, a.proposal, digest, a.item),
            **({"output": output} if output else {})}


def cmd_step(a):
    d = month_dir(a.month_dir)
    if not re.match(r"^[a-z0-9]+([_-][a-z0-9]+)*$", a.step or ""):
        raise Refused("bad_step", hint="lower case, for example started, created, draft")
    prop, digest, _ = verdict(d, a.proposal, a.item)
    target_of(prop, a.item)
    return append(d, {"event": "step", "proposal": a.proposal, "hash": digest, "item": a.item,
                      "step": a.step, "ref": a.ref or "", "at": now(a.at)})


def cmd_executed(a):
    d = month_dir(a.month_dir)
    _, digest, _ = verdict(d, a.proposal, a.item)
    return append(d, {"event": "executed", "proposal": a.proposal, "hash": digest, "item": a.item,
                      "result": a.result, "ref": a.ref or "", "at": now(a.at)})


# ---------------------------------------------------------------- command line

def parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        for flags, kw in args:
            s.add_argument(*flags, **kw)

    root = (("--root",), {"default": ".finance"})
    eid = (("--id",), {"default": None})
    md = (("--month-dir",), {"required": True})
    prop = (("--proposal",), {"required": True})
    item = (("--item",), {"required": True})
    at = (("--at",), {"default": None, "help": "time to record, UTC ISO 8601 (default: now)"})
    ref = (("--ref",), {})
    add("entity", cmd_entity, root, eid)
    add("settings", cmd_settings, root, (("--id",), {"required": True}))
    add("migrate", cmd_migrate, root, eid, (("--dry-run",), {"action": "store_true"}),
        (("--map",), {"action": "append", "metavar": "CLIENT=ENTITY", "help": "owner of a legacy journal file; repeat"}))
    add("status", cmd_status, md, at, (("--task",), {}), (("--status",), {}), (("--note",), {}))
    add("reopen", cmd_reopen, md, at, (("--approver",), {"required": True}), (("--reason",), {"required": True}),
        (("--task",), {"default": "close-month.lock"}))
    add("claim", cmd_claim, root, (("--id",), {"required": True}), at, (("--employee",), {"required": True}),
        (("--source",), {"help": "where the claim came from: the form row or the message id"}),
        (("--receipt",), {"help": "the receipt file"}))
    add("approve", cmd_approve, md, prop, at, (("--approver",), {"required": True}),
        (("--via",), {"default": "chat"}),
        (("--item",), {"action": "append", "dest": "items", "help": "one exact item key; repeat (default: every item)"}))
    add("check", cmd_check, md, prop, item, (("--toolkit",), {}), (("--workspace",), {}),
        (("--payload",), {"help": "JSON file with the values the run would send now"}),
        (("--save",), {"help": "when this proposal already wrote the item: write its approved payload to this file"}))
    add("step", cmd_step, md, prop, item, at, ref, (("--step",), {"required": True}))
    add("executed", cmd_executed, md, prop, item, at, ref,
        (("--result",), {"required": True, "choices": ("ok", "failed")}))
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        out = a.fn(a)
    except Refused as r:
        print(json.dumps(r.out, ensure_ascii=False))
        return 1
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "reason": "error", "detail": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
