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

Run `STATE entity --root .finance` (add `--id <entity>` when the user named one).

- `entity` is set: `ENTITY` is its `path`.
- `legacy: true`: the folder has the older layout (settings and months directly in `.finance/`). Run `STATE migrate --root .finance --dry-run`, tell the user in one line what moves, then run it without `--dry-run`. It only moves files inside `.finance/` and never overwrites one.
- `entities` lists several and none was named: ask the user which company or client this run is for.
- None: the user runs `/setup`.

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

   Each item's `key` names the one thing it creates, so the same thing is never written twice. A saved proposal is never changed: a change is a new proposal.
2. **Approve.** Show the proposal and ask. Only on the user's yes in this conversation: `STATE approve --month-dir ENTITY/<YYYY-MM> --proposal <id> --approver "<name>" --via chat [--items <key,key>]`. The log keeps the time, the approver and a hash of the proposal.
3. **Write.** Before each item: `STATE check --month-dir ENTITY/<YYYY-MM> --proposal <id> --item <key>`. Write only on `"ok": true`. After: `STATE executed --month-dir ENTITY/<YYYY-MM> --proposal <id> --item <key> --result ok --ref <the app's id>` (or `--result failed`).

`check` refuses an item that was not approved, a proposal changed after approval, and an item already written. A run with nobody present (a schedule) stops after step 1 and sets the task to `pending_approval`.
