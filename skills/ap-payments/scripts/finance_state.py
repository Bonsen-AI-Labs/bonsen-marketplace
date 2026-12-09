#!/usr/bin/env python3
"""State of the finance work folder: entities, month status, proposals and approvals.

Python 3.9+, standard library only. Every command prints one JSON object. The script knows
nothing about any app, host or model: it reads and writes files under the folder it is given.

    finance_state.py entity   --root .finance [--id ID]
    finance_state.py migrate  --root .finance [--id ID] [--dry-run]
    finance_state.py status   --month-dir DIR [--task T --status S [--note N]]
    finance_state.py approve  --month-dir DIR --proposal ID --approver NAME [--via chat] [--items K,K]
    finance_state.py check    --month-dir DIR --proposal ID --item KEY
    finance_state.py executed --month-dir DIR --proposal ID --item KEY --result ok|failed [--ref R]

Exit code 0 on success, 1 when a check refuses or the input is wrong.
Shapes are in schemas/ at the repository root. Tests: tests/test_finance_state.py.
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("not_started", "in_progress", "pending_approval", "blocked", "done")
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
LEGACY_TOP = ("settings.json", "profile", "gather", "gather.json", "review.json", "review")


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


def is_legacy(root):
    root = Path(root)
    return (root / "settings.json").is_file() or (root / "invoices").is_dir()


def cmd_entity(a):
    found = entities(a.root)
    out = {"entity": None, "path": None, "entities": found, "legacy": is_legacy(a.root)}
    if a.id:
        if a.id not in found:
            raise Refused("unknown_entity", entities=found)
        out["entity"] = a.id
    elif len(found) == 1 and not out["legacy"]:
        out["entity"] = found[0]
    if out["entity"]:
        out["path"] = str(Path(a.root) / out["entity"])
    return out


def legacy_moves(root, entity):
    """(source, destination) pairs that turn the older flat layout into the entity layout."""
    root = Path(root)
    dest = root / entity
    moves = [(root / n, dest / n) for n in LEGACY_TOP if (root / n).exists()]
    inv = root / "invoices"
    if inv.is_dir():
        for m in sorted(inv.iterdir()):
            if m.is_dir() and MONTH.match(m.name):
                moves.append((m, dest / m.name / "payables"))
    for folder, name in (("gl", "{stem}{suffix}"), ("recon", "recon-{stem}{suffix}")):
        d = root / folder
        if d.is_dir():
            for f in sorted(d.iterdir()):
                m = re.search(r"-(\d{4}-\d{2})(?=-|$)", f.stem)
                if f.is_file() and m and MONTH.match(m.group(1)):
                    stem = (f.stem[: m.start()] + f.stem[m.end():]).strip("-") or folder
                    moves.append((f, dest / m.group(1) / "bank" / name.format(stem=stem, suffix=f.suffix)))
    return moves


def cmd_migrate(a):
    root = Path(a.root)
    if not is_legacy(root):
        return {"migrated": False, "reason": "no_legacy_layout", "moves": []}
    entity = a.id
    settings = {}
    if (root / "settings.json").is_file():
        settings = read_json(root / "settings.json")
    name = (settings.get("company") or {}).get("name")
    entity = entity or (settings.get("entity") or {}).get("id") or slug(name)
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", entity):
        raise Refused("bad_entity_id", entity=entity)
    moves = legacy_moves(root, entity)
    clashes = [str(d) for _, d in moves if d.exists()]
    if clashes:
        raise Refused("destination_exists", paths=clashes)
    out = {"migrated": not a.dry_run, "entity": entity, "path": str(root / entity),
           "moves": [{"from": str(s), "to": str(d)} for s, d in moves]}
    if a.dry_run:
        return out
    for s, d in moves:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
    for leftover in ("invoices", "gl", "recon"):
        d = root / leftover
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
    sp = root / entity / "settings.json"
    if sp.is_file() and "entity" not in settings:
        settings["entity"] = {"id": entity, "name": name or entity}
        write_json(sp, settings)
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
        close["tasks"][a.task] = {"status": a.status, "note": a.note or "", "updated_at": now(a.at)}
        write_json(path, close)
    open_tasks = sorted(t for t, v in close["tasks"].items() if v["status"] != "done")
    return {**close, "open": open_tasks, "ready_to_close": bool(close["tasks"]) and not open_tasks}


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
    items = keys if not a.items else [k.strip() for k in a.items.split(",") if k.strip()]
    unknown = [k for k in items if k not in keys]
    if unknown:
        raise Refused("unknown_items", items=unknown)
    return append(d, {"event": "approved", "proposal": a.proposal, "hash": digest, "items": items,
                      "approver": a.approver.strip(), "via": a.via, "at": now(a.at)})


def verdict(d, pid, key):
    _, keys, digest = load_proposal(d, pid)
    if key not in keys:
        raise Refused("unknown_item", item=key)
    log = events(d)
    if any(e["event"] == "executed" and e["item"] == key and e["result"] == "ok" for e in log):
        raise Refused("already_executed", item=key)
    approvals = [e for e in log if e["event"] == "approved" and e["proposal"] == pid and key in e["items"]]
    if not approvals:
        raise Refused("not_approved", item=key)
    if approvals[-1]["hash"] != digest:
        raise Refused("changed_after_approval", item=key)
    return digest


def cmd_check(a):
    d = month_dir(a.month_dir)
    digest = verdict(d, a.proposal, a.item)
    return {"ok": True, "proposal": a.proposal, "item": a.item, "hash": digest}


def cmd_executed(a):
    d = month_dir(a.month_dir)
    digest = verdict(d, a.proposal, a.item)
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
    add("entity", cmd_entity, root, eid)
    add("migrate", cmd_migrate, root, eid, (("--dry-run",), {"action": "store_true"}))
    add("status", cmd_status, md, at, (("--task",), {}), (("--status",), {}), (("--note",), {}))
    add("approve", cmd_approve, md, prop, at, (("--approver",), {"required": True}),
        (("--via",), {"default": "chat"}), (("--items",), {}))
    add("check", cmd_check, md, prop, item)
    add("executed", cmd_executed, md, prop, item, at,
        (("--result",), {"required": True, "choices": ("ok", "failed")}), (("--ref",), {}))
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
