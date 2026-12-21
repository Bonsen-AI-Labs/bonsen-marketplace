#!/usr/bin/env python3
"""Move the older flat `.finance/` layout into one folder per entity. Run once, by setup.

Python 3.9+, standard library only. Prints one JSON object. Needs finance_state.py beside it.

    migrate_layout.py scan    --root .finance
    migrate_layout.py migrate --root .finance [--id ID] [--map CLIENT=ENTITY]... [--dry-run]

scan says whether anything old is left (`legacy`) and which journal files wait for a --map (`unassigned`).
migrate saves a plan first, so a stopped run finishes on the next call, and never overwrites a different file.
Exit code 0, or 1 when it refuses. Tests: tests/test_migrate_layout.py.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from finance_state import ENTITY_ID, MONTH, Refused, entities, now, read_json, slug, write_json  # noqa: E402

LEGACY_TOP = ("profile", "gather", "gather.json", "review.json", "review")
INDEXES = ("review.json", "gather.json")  # files that keep links to workbooks
PLAN = "migration.json"  # the move plan, kept in the root while a migration is not finished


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



def cmd_scan(a):
    legacy, unassigned = legacy_state(a.root)
    return {"legacy": legacy, "unassigned": unassigned}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--root", default=".finance")
    s.set_defaults(fn=cmd_scan)
    m = sub.add_parser("migrate")
    m.add_argument("--root", default=".finance")
    m.add_argument("--id", default=None)
    m.add_argument("--dry-run", action="store_true")
    m.add_argument("--map", action="append", metavar="CLIENT=ENTITY", help="owner of a legacy journal file; repeat")
    m.set_defaults(fn=cmd_migrate)
    a = p.parse_args(argv)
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
