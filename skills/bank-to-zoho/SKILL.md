---
name: bank-to-zoho
description: Convert an HDFC Bank account statement (the .xls from NetBanking) into the bank statement CSV that Zoho Books imports. A Python script does the conversion and reconciles every row against the bank's own balances, so no model reads or retypes the numbers. Use when the user asks to convert, map or import a bank statement for Zoho Books, or runs /bank-to-zoho.
---

The script converts. You fetch the file, run the script and report. Follow the `composio` skill for every app call. `SCRIPTS` is the absolute path of this skill's `scripts/` directory.

## Rules

- **Never convert by hand.** Don't read the statement, retype a row, or fix an amount yourself. If the script can't convert a file, say why and stop. A model copying bank numbers is exactly the mistake this skill exists to prevent.
- **Don't open the statement or the CSV** to check them. The script's checks are the check. Show rows only when the user asks to see them.
- **Never pass `--skip-checks` on your own.** Only when the user says to write the file anyway, after seeing the mismatches.
- Nothing is written to Zoho Books or to any app without the user's yes in this conversation.

## Supported statements

HDFC Bank account statements downloaded from NetBanking as **XLS** (the sheet with Date, Narration, Chq./Ref.No., Value Dt, Withdrawal Amt., Deposit Amt., Closing Balance and a statement summary at the end).

Anything else is not supported yet: other banks, HDFC credit card statements, and the password-protected PDF statements HDFC emails out. Say so and ask for the account statement downloaded from HDFC NetBanking in XLS format, for the full period. Never fall back to reading a PDF.

## Steps

1. **Get the statement into `.bonsen/bank/`** in the working folder.
   - A path the user gives: copy it there.
   - In their storage (SharePoint, OneDrive, Google Drive): download it with the storage download steps in the `composio` skill.
   - In email: search the mailbox through Composio for the message with the statement attached, then download the attachment.
   - Several months or accounts: fetch them all, then run the script once over all the files.

2. **Check Python.** Run `python3 -c "import xlrd"`. If it fails, run `python3 -m pip install xlrd==2.0.1`. If pip refuses (an "externally managed" Python), create `.bonsen/.venv` with `python3 -m venv .bonsen/.venv`, install there, and use `.bonsen/.venv/bin/python` in place of `python3` below. No Python at all: tell the user this skill needs Python 3 and stop.

3. **Convert.** Run:

   ```
   python3 "SCRIPTS/hdfc_to_zoho.py" .bonsen/bank/<statement>.xls
   ```

   Pass every statement in one run. Each one is written next to itself as `<name>-zoho.csv`. The script prints, per file, the account's last four digits, the statement period, the transaction counts, how many lines have no payee, and either `checks: all passed` or one `MISMATCH` line per failed check. It exits 1 when any check fails and writes nothing for that file.

4. **When a check fails,** show the user the `MISMATCH` lines as printed. The usual causes:
   - The download doesn't cover the whole period (a partial range or a filtered export). Ask for the full statement again.
   - The file was edited after download. Ask for the original.
   - A layout the script doesn't know yet. Say so and stop.

   Rerun with `--details` only if the user wants the dates and amounts behind each mismatch. Use `--skip-checks` only on the user's explicit word.

5. **Report** in a few lines per file: account ending, period, transactions (withdrawals, deposits), checks passed, lines without a payee, and a link to the CSV. Lines without a payee are normal (bank charges, interest, cheques): the payee is only filled when the narration names one, and never guessed.

6. **Next.** Tell the user how to import it: in Zoho Books, open Banking, open the bank account, choose Import Statement, pick the CSV, and map the columns (Date in `yyyy-MM-dd`, Withdrawals, Deposits, Payee, Description, Reference Number). Offer to upload the CSV next to the statement in their storage, and do it only on yes. For coding the lines to GL accounts, the CSV is the bank file `/gl-coding` takes.
