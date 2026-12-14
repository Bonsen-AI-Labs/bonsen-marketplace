# Lessons: not making the same mistake twice

A lesson is a short rule a run writes for itself after it got something wrong, so the next run doesn't. It is the plugin's memory of its own errors. It works with or without a records store.

**Only when the user turned it on.** Everything below applies only when `settings.lessons.record` is `true`. When it is missing or false, skip this whole file: read no lessons, ask nothing, record nothing. Setup asks the question once; a run never does, and a scheduled run or a hosted run never reads or records lessons. Also skip it when the run has no entity or no settings file (for example `bank-and-recon convert` on a loose statement).

`RECORDS` is `python3 "SCRIPTS/records.py"`, where `SCRIPTS` is the `scripts/` directory of the skill you are running. Exit code 1 means a check refused: say the `reason` and stop.

**Read them first.** At the start of every run, before the mode's steps: Notion: `RECORDS lessons --rows rows.json --entity <id> --task <skill>.<mode> --limit 10` (`rows.json` as `records.md` makes it); local: the lines for this skill in `ENTITY/profile/lessons.md`, if the file exists; document: its Lessons section. Before the step a lesson names, check its `rule`. A lesson never overrides a "Never" rule, the user's yes before a write, or a script's check.

**Record one** when any of these happened in this run:
- The user corrected something you did or said.
- A script refused or flagged a value because of an input you prepared or passed wrongly.
- You had to redo a step because you misread a file, skipped a step, used the wrong account, folder or month, or guessed something you should have asked.
- You caught your own error before finishing.

Not a lesson: a change of the user's preference (that is a company rule, `profile.md`); an outage or a permission problem; a value the user simply hadn't provided yet.

**How.** Say the lesson in one line first: what went wrong, why, what to do next time. No names, amounts or invoice numbers: write it so it holds for any company. Then:
- Notion: `RECORDS lesson --rows rows.json --entity <id> --task <skill>.<mode> --mistake "..." --cause "..." --rule "..."` and save the row as `records.md` says. A mistake already on file comes back as a new row with a higher `occurrences`, and `repeat: true`: tell the user the same mistake happened again.
- Local: `RECORDS lesson --file ENTITY/profile/lessons.md --entity <id> --task <skill>.<mode> --mistake "..." --cause "..." --rule "..."`. The script adds the line, or raises the count of the line for the same mistake. This file is a plain list, not the append-only log.
- Document: `RECORDS lesson --file <a scratch copy of the Lessons text> ...`, then replace the document's Lessons section with the file's text.

A repeat is found only when the mistake is worded the same way: when a lesson you read describes it, use that lesson's `mistake` text word for word.

A lesson the user says no longer applies is retired: Notion `RECORDS lesson --rows rows.json --entity <id> --retire <lesson id>` and save the row; local or document, delete its line, with their yes.

At the end of a run that recorded lessons, say how many in one line, and which ones repeated.
