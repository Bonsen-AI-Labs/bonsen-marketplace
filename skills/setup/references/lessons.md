# Lessons: not making the same mistake twice

A lesson is a short rule a run writes for itself after it got something wrong, so the next run doesn't. It is the plugin's memory of its own errors. Every company has them, with or without a records store.

`RECORDS` is `python3 "SCRIPTS/records.py"`, where `SCRIPTS` is the `scripts/` directory of the skill you are running. Exit code 1 means a check refused: say the `reason` and stop.

**Read them first.** At the start of every run, before the mode's steps: Notion: `RECORDS lessons --rows <file> --entity <id> --task <skill>.<mode> --limit 10`; local: read `ENTITY/profile/lessons.md` lines for this skill; document: the Lessons section. Before the step a lesson names, check its `rule`. A lesson never overrides a "Never" rule, the user's yes before a write, or a script's check.

**Record one** when any of these happened in this run:
- The user corrected something you did or said.
- A script refused or flagged a value because of an input you prepared or passed wrongly.
- You had to redo a step because you misread a file, skipped a step, used the wrong account, folder or month, or guessed something you should have asked.
- You caught your own error before finishing.

Not a lesson: a change of the user's preference (that is a company rule, `profile.md`); an outage or a permission problem; a value the user simply hadn't provided yet.

**How.** Say the lesson in one line first: what went wrong, why, what to do next time. No names, amounts or invoice numbers: write it so it holds for any company. Then, once `lessons.record` is true in settings (the user's standing yes, asked in setup; if it is missing, ask once and save the answer):
- Notion: `RECORDS lesson --rows <file> --entity <id> --task <skill>.<mode> --mistake "..." --cause "..." --rule "..."` and save the row. A mistake already on file comes back as a new row with a higher `occurrences`, and `repeat: true`: tell the user the same mistake happened again.
- Local or document: append the `line` it prints to `ENTITY/profile/lessons.md`, or to the document's Lessons section. If a line for the same mistake is already there, raise its `xN` by one and tell the user it repeated, instead of adding a second line. This file is a plain list, not the append-only log, so editing a line is allowed.

A lesson the user says no longer applies is retired with a new row that supersedes it: `RECORDS row --kind lesson --supersedes <id> --detail` with the old detail plus `"retired": true`.

At the end of a run that recorded lessons, say how many in one line, and which ones repeated.
