# Work folder

```
.finance/<entity>/            one per company or client; id is lower case, words joined by "-"
  settings.json               apps, folders, company details (setup writes it)
  profile/<skill>.md|.json    the company's own rules (words) and numbers (for scripts)
  review.json  gather.json    links to the review workbooks, by financial year
  <YYYY-MM>/
    close.json                status of each task in the month
    proposals/<id>.json       what a skill wants to write, saved before asking
    approvals.jsonl           one line per approval and per write step, never edited
    payables/  bank/          working files of each workflow
```

The folder holds settings, working papers, status and approvals. It is never a second ledger. `STATE` is `python3 "SCRIPTS/finance_state.py"`, where `SCRIPTS` is the `scripts/` folder of the skill you run. It prints JSON. Never edit `close.json` or `approvals.jsonl` by hand.

## Entity

`STATE entity --root .finance [--id <entity>]`. `entity` set: use its `path`. Several and none named: ask which. None: the user runs `/setup`. An unattended run passes the id it was given and stops on `unknown_entity`.

## Month status

At the end of each mode: `STATE status --month-dir ENTITY/<YYYY-MM> --task <skill>.<mode> --status <not_started|in_progress|pending_approval|blocked|done> --note "<one line>"`. `blocked` needs a note. With no `--task` it only reads, and `unfinished` lists writes that stopped part way.

## Proposals

1. **Propose.** Save `ENTITY/<YYYY-MM>/proposals/<id>.json`:

   ```json
   { "id": "bills-1", "kind": "bills", "skill": "ap-bills", "month": "2026-11",
     "target": { "toolkit": "<accounting app>", "workspace": "<id>" },
     "items": [ { "key": "bill:<vendor tax id>:<bill number>", "action": "create_bill", "summary": "<vendor, number, total>",
                  "evidence": "<past entry or document>", "payload": { } } ] }
   ```

   `key` names the one thing the item creates. `payload` holds every value to send. A saved proposal never changes: a change is a new proposal.
2. **Approve**, on a person's yes only: `STATE approve --month-dir ENTITY/<YYYY-MM> --proposal <id> --approver "<name>" --via chat|sheet [--item "<key>"]...` (one `--item` per approved key when the yes covers only some).
3. **Write.** Before each item: `STATE check --month-dir … --proposal <id> --item "<key>" --toolkit <app> --workspace <id> [--payload <file with the values as they are now>]`. Send only the `payload` it prints, to the `target` it prints. For a write in several calls, log each: `STATE step … --step started` before the first call, then `--step <name> --ref <app id>` as the app answers. End with `STATE executed … --result ok|failed --ref <app id>`.

`check` refuses with a reason: `not_approved`, `changed_after_approval`, `payload_changed` or `target_changed` (save a new proposal and ask again), `already_executed` (skip), `unfinished_write` (an earlier proposal stopped this item: finish it under that proposal first). When it prints `progress`, an earlier run stopped part way at that step and id: look in the app before you create anything, so the item is never written twice.

## Company rules

- A rule or method in words goes in `profile/<skill>.md`, one per line, with the date and who said it.
- A number a calculation uses (rate, limit, rounding) goes in `profile/<skill>.json`, which the scripts read. A method no script can follow yet is written with `Not automated: calculate by hand`, and the skill says so instead of calculating.
- Save only the id or name of records the app already holds. Never save secrets or full account numbers.
- To save: show the line and its file, save on yes, and replace the older line it changes. A document of rules the user already has is sorted line by line into these kinds and shown as one table before saving.
