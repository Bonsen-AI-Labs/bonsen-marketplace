# Work folder

Everything this plugin keeps is in `.finance/` in the user's working folder. Each company or client is one **entity** with its own folder, so one accountant can serve many clients and their files never mix. The accounting app stays the books of record: this folder holds settings, working papers, status and approvals only, never a second ledger.

```
.finance/
  <entity>/                  one per company or client; id is lower case, words joined by "-"
    settings.json            apps, folders, company details, registrations (see the setup skill)
    profile/                 the company's own rules and methods (see profile.md)
    gather/  gather.json     invoice gathering state and the gathering workbook link
    review.json  review/     review workbook links and file copies
    payroll/                 history.json: one entry per month paid
    receivables/             issued.json, reminders.json
    payables/                advice.json
    budget/                  <year>.json
    compliance/              done.json: filings and payments the user confirmed
    <YYYY-MM>/               one per month
      close.json             status of each task in the month
      proposals/<id>.json    what a skill wants to write to an app, saved before asking
      approvals.jsonl        one line per approval and per write, never edited
      payables/              files/, work/, results.json, summary.json, tds.json, payment-plan.json
      receivables/           invoices built, aging.json, receipts.json
      payroll/               input.json, result.json, payout.csv
      bank/                  journals.csv, recon-<account>.json
      tax/                   tax withheld, credit match, return figures, income tax estimate
      close/                 schedules.json and the adjusting journals
      reports/               statements.json, flux.json, forecast.json, cash13.json
```

`STATE` below is `python3 "SCRIPTS/finance_state.py"`, where `SCRIPTS` is the `scripts/` directory of the skill you are running. Every command prints JSON. Never edit `close.json` or `approvals.jsonl` by hand: use the script.

## Find the entity

Run `STATE entity --root .finance` (add `--id <entity>` when the user or the schedule named one).

- `entity` is set: `ENTITY` is its `path`.
- `legacy: true`: the folder has files of the older layout (settings and months directly in `.finance/`). Follow "Older layout" below.
- `entities` lists several and none was named: ask the user which company or client this run is for.
- None: the user runs `/setup`.

**A run with nobody present** (a schedule) always has the entity id in its saved command and passes it as `--id`, before it reads settings or calls an app. With no id, with `unknown_entity`, or with `legacy: true`, it stops, writes nothing and says why. It never picks a company.

## Older layout

1. Run `STATE migrate --root .finance --dry-run` (add `--id <entity>` when one was named). Tell the user in one line what moves.
2. `entity_required`: nothing tells which company owns the files. Ask the user and pass `--id`.
3. `unassigned` lists journal files of a client that has no folder yet. They stay where they are. Ask the user which company or client each belongs to. The client needs its own entity (`/setup`); then run `STATE migrate` again with `--map <client>=<entity>` when the names differ.
4. Run it without `--dry-run`. It only moves files inside `.finance/` and never overwrites one. It saves its plan first, so if a run stops, run the same command again: it finishes under the same entity.
5. `unresolved_moves`: tell the user which paths are named and why. Nothing was lost. Run it again after they are fixed.

Saved links to local workbooks (`review.json`, `gather.json`) are changed to the new place. Web links stay as they are.

Say which entity a run is for in the first line of the report when there is more than one.

## Month status

`STATE status --month-dir ENTITY/<YYYY-MM> --task <skill>.<mode> --status <status> --note "<one line>"` records where a task stands. Status is one of `not_started`, `in_progress`, `pending_approval`, `blocked`, `done`. `blocked` always has a note that says what blocks it. `STATE status --month-dir ENTITY/<YYYY-MM>` with no task prints the month.

## Proposals and approvals

A skill never writes to the accounting app straight from the conversation. It goes in three steps:

1. **Propose.** Save what will be written as `ENTITY/<YYYY-MM>/proposals/<id>.json`:

   ```json
   { "id": "bills-1", "kind": "bills", "skill": "ap-bills", "month": "2026-11",
     "target": { "toolkit": "<accounting app>", "workspace": "<id>" },
     "items": [ { "key": "bill:<vendor tax id>:<bill number>", "action": "create_draft_bill", "summary": "<vendor, number, total>", "payload": { } } ] }
   ```

   Each item's `key` names the one thing it creates, so the same thing is never written twice. `target` names the app and workspace the user approves, and each `payload` holds every value that will be sent. A saved proposal is never changed: a change is a new proposal.
2. **Approve.** Show the proposal and ask. Only on the user's yes in this conversation: `STATE approve --month-dir ENTITY/<YYYY-MM> --proposal <id> --approver "<name>" --via chat`. When the yes covers only some items, add one `--item "<key>"` for each, the key whole and exactly as saved. The log keeps the time, the approver and a hash of the proposal.
3. **Write.** Before each item: `STATE check --month-dir ENTITY/<YYYY-MM> --proposal <id> --item "<key>" --toolkit <app> --workspace <id>`, with the app and workspace this run is about to write to. Write only on `"ok": true`, and send the `payload` the script prints to the `target` it prints, not values from a working file or the settings. Add `--payload <file>` with the values as they are now to find a change made after the yes. After the write: `STATE executed --month-dir ENTITY/<YYYY-MM> --proposal <id> --item "<key>" --result ok --ref <the app's id>` (or `--result failed`).

`check` refuses an item that was not approved (`not_approved`), a proposal changed after approval (`changed_after_approval`), another app or workspace than the approved one (`target_required`, `target_changed`), values that differ from the approved ones (`payload_changed`), and an item already written (`already_executed`). On `target_changed` or `payload_changed`, save a new proposal and ask again.

**A write with several steps** (create, set a status, attach a file) logs each one: `STATE step --month-dir ENTITY/<YYYY-MM> --proposal <id> --item "<key>" --step <name> [--ref <the app's id>]`. Log `started` before the first call to the app and the app's id as soon as it answers. `check` then prints `progress` (the last step and the id), so a run that stopped finishes the same record and never creates a second one. `started` with no id means the app may hold the record: look there before you create.

A run with nobody present (a schedule) stops after step 1 and sets the task to `pending_approval`.

## Settings check

`STATE settings --root .finance --id <entity>` prints `missing` (the values setup still has to save), `complete` and `can_post`.
