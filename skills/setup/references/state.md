# Work folder

Everything this plugin keeps is in `.finance/` in the user's working folder. Each company or client is one **entity** with its own folder, so one accountant can serve many clients and their files never mix. The accounting app stays the books of record: this folder holds settings, working papers, status and approvals only, never a second ledger.

```
.finance/
  <entity>/                  one per company or client; id is lower case, words joined by "-"
    settings.json            apps, folders, company details (see the setup skill)
    profile/                 the company's own rules and methods (see profile.md)
    gather/  gather.json     invoice gathering state and the gathering workbook link
    review.json  review/     review workbook links and file copies
    <YYYY-MM>/               one per month
      close.json             status of each task in the month
      proposals/<id>.json    what a skill wants to write to an app, saved before asking
      approvals.jsonl        one line per approval and per write, never edited
      payables/              files/, work/, results.json, summary.json
      bank/                  journals.csv, recon-<account>.json
```

`STATE` below is `python3 "SCRIPTS/finance_state.py"`, where `SCRIPTS` is the `scripts/` directory of the skill you are running. Every command prints JSON. Never edit `close.json` or `approvals.jsonl` by hand: use the script.

## Find the entity

Hosted `setup.setup` never runs this discovery or the migration below. Its trusted `--entity` fixes the only accessible company, with zero sibling listing or legacy scanning. Only the host invokes `settings` in a company-scoped view; agents cannot supply root/entity arguments, invoke raw scripts or persist external bindings. Host binding persistence requires the person's typed terminal yes to the exact candidate account/resource set and writes nothing on missing, declined or stale consent. Hosted `ap-bills.extract` follows the same rule: its trusted `--entity` fixes the one company folder, it never runs this discovery or the migration, and it never runs `STATE` itself, because its host writes the month status. The remaining commands describe interactive workflows outside hosted setup and hosted extract.

Run `STATE entity --root .finance` (add `--id <entity>` when the user or the schedule named one).

- `entity` is set: `ENTITY` is its `path`.
- `legacy: true`: the folder has files of the older layout (settings and months directly in `.finance/`). Follow "Older layout" below.
- `entities` lists several and none was named: ask the user which company or client this run is for.
- None: the user runs `/setup`.

**A run with nobody present** (a schedule) always has the entity id in its saved command and passes it as `--id`, before it reads settings or calls an app. With no id, with `unknown_entity`, or with `legacy: true`, it stops, writes nothing and says why. It never picks a company.

## Older layout

1. Run `STATE migrate --root .finance --dry-run` (add `--id <entity>` when one was named). Tell the user in one line what moves.
2. `entity_required`: nothing tells which company owns the files. Ask the user and pass `--id`.
3. Journals stay in `unassigned` when their client name matches zero or several entities. Ask which company owns each file. If needed, create its entity with `/setup`, then run `STATE migrate --map <client>=<entity>` to place its journals.
4. Run it without `--dry-run`. It only moves files inside `.finance/` and never overwrites one. It saves its plan first, so if a run stops, run the same command again: it finishes under the same entity.
5. `unresolved_moves`: tell the user which paths are named and why. Nothing was lost. Run it again after they are fixed.

Saved links to local workbooks (`review.json`, `gather.json`) are changed to the new place. Web links stay as they are.

Say which entity a run is for in the first line of the report when there is more than one.

## Month status

`STATE status --month-dir ENTITY/<YYYY-MM> --task <skill>.<mode> --status <status> --note "<one line>"` records where a task stands. Status is one of `not_started`, `in_progress`, `pending_approval`, `blocked`, `done`. `blocked` always has a note that says what blocks it. `STATE status --month-dir ENTITY/<YYYY-MM>` with no task prints the month and changes nothing. Its `unfinished` lists each write that stopped part way: `proposal`, `item`, `step` and `ref` (see "A write with several steps" below).

## Stories in Notion

By default the plugin plans the month itself: each mode records its task in `close.json` (above). When `settings.json` has `stories.source: "notion"`, the month's work is defined by a Notion database of stories (`stories.database`) and the plugin neither generates nor maintains a monthly plan. A story's fields are `Story` (title), `Status`, `Goal` (what to do, for example `/ap-bills extract`), `Company`, `Period` (`YYYY-MM`), `Source file`, `Depends on`, `Checkpoint`, `Result`, `Last error` and `Reviewer`. Read and update them through Composio as the `composio` skill says.

- **Start.** A run does a story only when a person has set its `Status` to `In Progress` and its `Company` and `Period` are this run's. It never starts a story itself, never moves one to `In Progress`, and does nothing for a story that is not started or whose `Depends on` stories are not done. No such story: say so and stop.
- **As it goes.** Write what is done so far in `Checkpoint` (a short line, rewritten, not appended) at each step that finishes. A stopped item sets `Last error` with the reason and `Status` to the database's blocked option.
- **Finish.** Write the outcome in `Result` (counts and links, as the mode's report says). A write that waits for the person's yes sets `Status` to the database's waiting-for-approval option and names the `Reviewer`. A story is `Done` only when the person who owns it says so, or the mode's own "done" test is met and its `Reviewer` has no open question.
- **Status script.** The month's `close.json` is not the plan, so `STATE status` with this setting adds `"stories": "notion"` and returns `ready_to_close: null` (the answer is in Notion), also when `close.json` does not exist. A mode may still record its task with `--task`. `unfinished` writes still come from the approval log.

## Proposals and approvals

A skill never writes to the accounting app straight from the conversation. It goes in three steps:

1. **Propose.** Save what will be written as `ENTITY/<YYYY-MM>/proposals/<id>.json`:

   ```json
   { "id": "bills-1", "kind": "bills", "skill": "ap-bills", "month": "2026-11",
     "target": { "toolkit": "<accounting app>", "workspace": "<id>" },
     "items": [ { "key": "bill:<vendor tax id>:<bill number>", "action": "create_draft_bill", "summary": "<vendor, number, total>", "payload": { } } ] }
   ```

   Each item's `key` names the one thing it creates, so the same thing is never written twice. `target` names the app (`toolkit`) and, when the app has more than one, the workspace the user approves, and each `payload` holds every value that will be sent. A saved proposal is never changed: a change is a new proposal.
2. **Approve.** Show the proposal and ask. Only on the user's yes in this conversation: `STATE approve --month-dir ENTITY/<YYYY-MM> --proposal <id> --approver "<name>" --via chat`. When the yes covers only some items, add one `--item "<key>"` for each, the key whole and exactly as saved. The log keeps the time, the approver and a hash of the proposal.
3. **Write.** Before each item: `STATE check --month-dir ENTITY/<YYYY-MM> --proposal <id> --item "<key>" --toolkit <app> --workspace <id>`, with the app and workspace this run is about to write to. Write only on `"ok": true`, and send the `payload` the script prints to the `target` it prints, not values from a working file or the settings. Add `--payload <file>` with the values as they are now to find a change made after the yes. After the write: `STATE executed --month-dir ENTITY/<YYYY-MM> --proposal <id> --item "<key>" --result ok --ref <the app's id>` (or `--result failed`).

`check` refuses an item that was not approved (`not_approved`), a proposal changed after approval (`changed_after_approval`), a proposal that names no app (`target_not_pinned`), another app or workspace than the approved one, including a workspace the proposal did not name (`target_required`, `target_changed`), values that differ from the approved ones (`payload_changed`), and an item already written (`already_executed`). On `target_changed` or `payload_changed`, save a new proposal and ask again.

**A write with several steps** (create, set a status, attach a file) logs each one: `STATE step --month-dir ENTITY/<YYYY-MM> --proposal <id> --item "<key>" --step <name> [--ref <the app's id>]`. Log `started` before the first call to the app and the app's id as soon as it answers. `check` then prints `progress` (the last step and the id), so a run that stopped finishes the same record and never creates a second one. `started` with no id means the app may hold the record: look there before you create.

Only the approved proposal that started a write may finish it: its steps belong to that proposal and its hash, and `progress` shows only those. While it has no `executed` line, `check`, `step` and `executed` refuse the same item under any other proposal with `unfinished_write`, naming that `proposal`, its `step` and `ref`. Then finish it under that proposal: read its saved file, pass its `target` to `check`, and leave out `--payload`, since the record may have changed since. Ask the user before any app write it still needs, in this conversation; a run with nobody present writes nothing and reports it. If the app shows it can't be finished, record what happened with `STATE executed` under that proposal (`--result ok --ref <id>` when the record is there and correct, else `--result failed`), then go on with the new proposal.

A run with nobody present (a schedule) stops after step 1 and sets the task to `pending_approval`.

## Settings check

`STATE settings --root .finance --id <entity>` prints `missing` (the values setup still has to save), `complete` and `can_post`.
