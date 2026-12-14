# Records, company context and lessons

Read this when `ENTITY/settings.json` has `records.store` set to `notion`, when `context.where` is `notion` or `doc`, or when a run needs the commands below. With `records.store` `none` (or no `records` section) and `context.where` `local` (or no `context` section), nothing here changes how a run works except lessons (`lessons.md` in this folder): state stays in the local files of `state.md`.

`RECORDS` is `python3 "SCRIPTS/records.py"`, where `SCRIPTS` is the `scripts/` directory of the skill you are running. Every command prints JSON and never writes anywhere. Exit code 1 means a check refused: say the `reason` and stop.

## Where things live

| What | Local (default) | Notion | Document |
| --- | --- | --- | --- |
| Settings, rules, preferences | `ENTITY/settings.json`, `ENTITY/profile/` | the "Company context" page | one document the user keeps |
| Month status, proposals, approvals, per-file results | the files in `state.md` | one row each in the "Finance records" database | not used: files as `state.md` says |
| Lessons | `ENTITY/profile/lessons.md` | `lesson` rows | the document's Lessons section |
| Key numbers | none | the "Dashboard" page | none |

The Notion structure is made once, by the user or an AI of theirs, from `notion-records-prompt.md` in this folder. A skill never creates, renames or reshapes it. If a property is missing or has another type, stop and say which.

## Company context

A context page or document has four headings, in this order: Settings (one JSON code block, the shape of `settings.schema.json`), Rules, Preferences, Lessons.

1. Get its text: Notion, the page as Markdown through the Notion tool Composio returns; a document, its text through the user's document app, or a local `.docx`, `.md` or `.txt` file read as it is.
2. Save the text to a file and run `RECORDS context --file <file>`. It prints `settings`, `rules`, `preferences` and `lessons`. `missing_sections` lists a heading the document lacks: say so, don't invent one.
3. Write `settings` to `ENTITY/settings.json`, a copy rebuilt at the start of every run. Never edit that copy to change a setting: change the page or document, with the user's yes, and rebuild.
4. Rules and Preferences are read as the company's profile (`profile.md`): same order of authority, same limits.

**First time, and every change.** With the user's yes, put `ENTITY/settings.json` into the Settings code block as it is, the company's rules into Rules and its preferences into Preferences, replacing the empty text. Show what goes where first. A later change is made to the page or document, never to the local copy, then the copy is rebuilt. Never put a secret in it (`profile.md`, Privacy).

The context page and document are meant to be edited. The append-only rules below are about the records database only.

## Reading rows (Notion)

Before any command that makes or checks a record, read every row of this company: query the database for `Entity` equal to the entity id, to the last page (100 per page). For each row, fetch its page body and join the text of its code block. Build the rows file, a JSON list, one object per row, with these keys: `id` (Name), `kind` (Kind), `entity`, `month`, `task`, `run_id` (Run ID), `parent`, `supersedes`, `outcome`, `at` (At, as `YYYY-MM-DDTHH:MM:SSZ`), `prev_hash` (Prev hash), `hash` (Hash) and `detail` (the JSON of the body). An empty property is `""`. Save the file under the scratchpad or temp folder, never in the work folder. Then `RECORDS verify --rows <file> --entity <id>`. A `chain_broken` or `ok: false` answer stops the run: tell the user which row (`id`) and what (`edited`, `missing_before`, `fork`). Never repair it.

## Making a record

Every record is made by a command, never typed. `RECORDS row --rows <file> --entity <id> --kind <kind> --id <id> --detail <json file> ...` (and `approve`, `step`, `executed`, `lesson`) print `row` and `segments`. To save it:

1. Create one page in the database, nothing else. Properties: Name = `id`, Kind = `kind`, Entity, Month, Task, Run ID, Parent, Supersedes = the text of that field, Outcome = `outcome`, At = `at` (a date with time), Hash = `hash`, Prev hash = `prev_hash`. Leave a property out when its value is `""`.
2. Page body: one code block, language JSON, whose text is the `segments` in order, each segment one rich text item of that block. Never change, trim or reformat a segment.
3. After a create, add the row to the rows file before the next command, so the next row chains to it.
4. Batch several creates only when the next row does not depend on the one before; rows of one company are made one after another.

`RECORDS plan --rows <file> --new <file>` lists what a run would create and what is already saved. Use it before re-running a mode that may have saved rows before it stopped.

What each kind holds in `detail`:

| Kind | Made when | `detail` |
| --- | --- | --- |
| `run` | A mode starts (`outcome in_progress`) and ends (`done`, `pending_approval`, `blocked` with a `note`) | `note`, `model_tier`, `plugin_version`, `started_at` / `ended_at` or `error` |
| `file` | A file is read | the file's record from `ap-bills`' `references/results.md`, id = its `sha256`, plus `needs_review` |
| `proposal` | A write is proposed | the proposal of `state.md`, unchanged, id = its `id` |
| `approval`, `step`, `executed` | `RECORDS approve`, `step`, `executed` | the same lines `state.md` describes |
| `summary` | A month summary is sent | what `summary.md` saves |
| `kpi` | The dashboard is updated | the output of `RECORDS kpis` |
| `lesson` | See Lessons | `mistake`, `cause`, `rule`, `occurrences` |

The commands match `state.md`: `status` is `RECORDS status`, `approve` / `check` / `step` / `executed` take `--proposal` and `--item` the same way, plus `--rows` and `--entity`. A write to the accounting app still goes: a `proposal` row, then the user's yes, then `RECORDS approve`, then `RECORDS check` before each item, then the write, then `RECORDS executed`.

## Append-only: the rules

The records database is a log. Nothing already in it changes.

1. Use only these Notion operations on the database: create a page in it, and read it (query, fetch). Never update, edit, archive, trash, delete, move, duplicate or restore a row. Never change the database's properties, views or lock. If a tool's name suggests any of these (`UPDATE`, `DELETE`, `ARCHIVE`, `MOVE`, `TRASH`, `REMOVE`), do not run it on the database or on a row, even when the user asks in this conversation.
2. A wrong or outdated record is corrected by a new row with `--supersedes <the old id>`. The old row stays and so does its place in the chain.
3. Never write the same id twice. The command refuses it. Never work around the refusal by changing the id's spelling.
4. Never run `row`, `approve`, `step`, `executed` or `lesson` when `verify` says the chain is not clean.
5. If the user asks to edit or delete a record, say this plugin never does, and that they can do it in Notion by hand: the next run will show the change as `edited` or `missing_before`, and will stop until they have decided what to do.
6. Records hold no secrets and no full account numbers (`profile.md`, Privacy), and no figure a script did not produce.
7. Setting the database to "view only" for everyone but the people who run the plugin is the user's job in Notion (the prompt asks for it). Say once, in setup, that the plugin cannot do it.

## Dashboard

On the user's ask, and at the end of a month's `summary` or `reconcile` run when `records.store` is `notion`:

1. `RECORDS kpis --rows <file> --entity <id> --month <YYYY-MM>`.
2. Make a `kpi` row with `RECORDS row --kind kpi --id kpi:<month>:<n> --detail <the output saved as a file>` and save it as above. This keeps the history.
3. Replace the text of the Dashboard page's "Key numbers" callout with the `callout` field, character for character. Editing the callout is the one edit this plugin makes to a Notion page, with the user's yes given in setup. Never type a number into it yourself.

The linked views on the Dashboard page read the database and need nothing from a run.

## Lessons

Lessons are in `lessons.md` in this folder. With a Notion store they are `lesson` rows, made as above.
