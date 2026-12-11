# Convert mode

Convert a bank statement export into the CSV an accounting app imports. The script converts. You fetch the file, run the script and report. `SCRIPTS` is the absolute path of this skill's `scripts/` directory.

## Rules

- **Never convert by hand.** Don't read the statement, retype a row, or fix an amount yourself. If the script can't convert a file, say why and stop. A model copying bank numbers is exactly the mistake this skill exists to prevent.
- **Don't open the statement or the CSV** to check them. The script's checks are the check. Show rows only when the user asks to see them.
- **Never pass `--skip-checks` on your own.** Only when the user says to write the file anyway, after seeing the mismatches.
- Nothing is written to an accounting app, or anywhere else, without the user's yes in this conversation.

## What it supports

Run `python3 "SCRIPTS/convert_statement.py" --help` for the current list.

| Bank (`--bank`) | File |
| --- | --- |
| `hdfc-xls` | HDFC Bank (India) account statement, downloaded from NetBanking as XLS |

| Format (`--to`) | Columns | For |
| --- | --- | --- |
| `zoho-books` (default) | Date, Withdrawals, Deposits, Payee, Description, Reference Number | Zoho Books bank statement import |
| `generic` | Date, Description, Reference, Payee, Withdrawal, Deposit, Balance | Any app that lets you map columns on import |

The bank is detected from the file. For a bank or file type not in the table (including PDF statements and credit card statements), say it isn't supported yet and ask for a supported export. Never fall back to reading the file with the model. Adding a bank means adding a reader to the script with tests (see the script's header).

Ask which accounting app the user imports into when you don't know. Use `zoho-books` for Zoho Books, `generic` for anything else.

## Steps

1. **Get the statement into a working folder:** the one the user names, else `bank-statements/` in the current folder.
   - A path the user gives: copy it there.
   - In email or cloud storage: download it with the connector tools you have (in this plugin, follow the `composio` skill). Save the file; don't read its contents into the conversation.
   - Several months or accounts: fetch them all, then convert them in one run.

2. **Check Python.** Run `python3 --version` (3.9 or later). Banks whose files are XLS need `xlrd`: run `python3 -c "import xlrd"` and, if it fails, `python3 -m pip install xlrd==2.0.1`. If pip refuses (an "externally managed" Python), create a virtual environment with `python3 -m venv .venv`, install there, and use `.venv/bin/python` in place of `python3` below. No Python at all: tell the user this skill needs Python 3 and stop.

3. **Convert.**

   ```
   python3 "SCRIPTS/convert_statement.py" bank-statements/<file> [more files] --to <format>
   ```

   Each file is written next to itself as `<name>-<format>.csv`. For each file, the script prints the bank, the last four digits of the account, the statement period, the transaction counts and how many lines have no payee. It then prints either `checks: all passed` or one `MISMATCH` line per failed check. It exits 1 when any check fails and writes nothing for that file.

4. **When a check fails,** show the user the `MISMATCH` lines as printed. The usual causes:
   - The download doesn't cover the whole period (a partial range or a filtered export). Ask for the full statement again.
   - The file was edited after download. Ask for the original.
   - The bank changed its layout. Say so and stop.

   Rerun with `--details` only if the user wants the dates and amounts behind each mismatch. Use `--skip-checks` only on the user's explicit word.

5. **Report** in a few lines per file: the bank, the account ending, the period, the transactions (withdrawals and deposits), whether the checks passed, the lines without a payee, and the CSV's path. Lines without a payee are normal (bank charges, interest, cheques). The payee is only filled when the narration names one, and never guessed.

6. **Next.** Tell the user how to import it:
   - **Zoho Books:** open Banking, open the bank account, choose Import Statement, pick the CSV, and map the columns (Date format `yyyy-MM-dd`).
   - **Other apps:** use the app's bank statement import and map the `generic` columns.

   Offer to upload the CSV next to the statement in their storage, and do it only on yes. To code the lines to GL accounts, the CSV is the bank file `/bank-and-recon code` takes.

7. **Status** (only when the run is for an entity and a month). Set the close status as the skill's "Every run" says: task `bank-and-recon.convert.<account id>` (the skill's "Account ids"; the statement's bank and account ending find it, and the user says which when more than one account fits), `done` when the checks passed and the user says the file is imported, or when the account has a live bank feed and no file is needed, `in_progress` with what is missing otherwise.
