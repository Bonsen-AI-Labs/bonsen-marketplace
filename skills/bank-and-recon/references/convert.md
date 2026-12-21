# Convert mode

Turn a bank statement export into the CSV an accounting app imports. The script converts and checks every row against the bank's own balances; you fetch the file, run it and report. Never read, retype or fix a statement row yourself: if the script cannot convert a file, say why and stop.

Run `python3 "SCRIPTS/convert_statement.py" --help` for the supported banks and formats. Today: `hdfc-xls` (HDFC Bank NetBanking XLS, needs `xlrd==2.0.1`), to `zoho-books` or `generic` (any app that maps columns). A bank or file type not listed (PDF, card statements) is not supported yet: ask for a supported export.

1. Put the statement in `bank-statements/` (or the folder the user names), downloading it through Composio when it is in mail or storage. Several months or accounts convert in one run.
2. `python3 "SCRIPTS/convert_statement.py" bank-statements/<file>... --to <format>`. Each file is written beside itself as `<name>-<format>.csv`. Python 3.9+; if pip refuses to install `xlrd`, use a virtual environment.
3. `checks: all passed`, or one `MISMATCH` line per failed check and no file. Show the mismatches. Usual causes: the export does not cover the whole period, the file was edited, or the bank changed its layout. `--details` shows the amounts; `--skip-checks` only on the user's word.
4. Report per file: bank, account ending, period, withdrawals and deposits, checks, lines without a payee (normal for charges and interest), and the CSV path. Then how to import it (Zoho Books: Banking, the account, Import Statement, date format `yyyy-MM-dd`), or `/bank-and-recon code` to code the lines.
