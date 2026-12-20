# Code mode

Claude prepares. The accountant approves. Nothing goes into the books without a person.

Sheets use the review format from the settings (`review.format`; order in `ap-bills`' `references/review-sheet.md`, "Formats"): the host's native spreadsheet artifact first, else a sheet app such as Google Sheets through Composio, else an `.xlsx`. The layout and formulas are in `REFS/rulebook-sheet.md` . Read it before Step 3.

The `ap-bills` skill reuses the Rules tab to code vendor invoices during extraction, so rules saved here apply to invoices too.

## The one rule that matters most

**A bank line that pays a bill is matched, not coded.** The bill already booked the expense. Coding the payment again counts the expense twice. Check for bills first, then code what is left.

## Clients and saved Sheets

Client details and Sheets live under fixed titles, so they can be found by searching.

- **One client is one entity.** Each client has its own entity folder (`ENTITY`, see `setup`'s `references/state.md`), so its files never mix with another client's.
- **Client Register:** one Sheet titled exactly `GL Coding – Client Register`. One row per client. Columns: A Client | B Software (Zoho Books, QuickBooks, Xero, or other) | C Not-sure account | D Review limit | E Accounts Payable name | F TDS (yes/no) | G Bank date order (DD/MM or MM/DD) | H Bank and card accounts | I Notes | J Latest Sheet (link).
- **Rulebook Sheets:** one per client per month, titled exactly `<Client> – GL Rulebook – YYYY-MM`. Its Rules tab is that client's rulebook.
- Find a Sheet by its title: in the host's artifact list, the sheet app's storage (for example Drive), or `ENTITY/`.

### Start of every run

1. Find the Client Register. If there isn't one, create it.
2. If the user didn't name the client, ask which one.
3. **Known client:** take the settings from its Register row and don't ask again. Ask only for this month's bank lines.
4. **New client:** gather everything in Step 1, then add a Register row.
5. Find the client's latest Rulebook Sheet. If there is one, copy its Rules, Settings and Accounts tabs into the new month's Sheet.

### "Pull up October's rulebook"

Search for `<Client> – GL Rulebook – YYYY-10` (the most recent October if no year). If more than one client matches, list them and ask. Open it and give one line from its counts: lines, matched to bills, Auto, Review, will post. If none exists, say so and list the months that do.

### End of every run

Put the new Sheet's link in the client's Latest Sheet cell and update any settings that changed. Tell the user the Sheet can be downloaded as .xlsx for the working papers.

## Step 1: Gather what you need

Ask for anything missing. Never guess a number. Use what the user attached first.

- **Chart of accounts:** read it from the client's accounting app through Composio when it is the company's own books (the app is in `ENTITY/settings.json`), else a CSV or Excel export.
- **Bank and card lines** for the month: any bank CSV the user attaches. For a bank export the convert mode (`REFS/convert.md`) supports, run it first (`--to generic`) and use its CSV.
- **The client's rules:** a rules memo in the client's words, past coded transactions (an export), or a short chat (top vendors, owners, anything unusual).
- **The client's existing bank rules** in their accounting software (or just a list). Lines those rules already handle stay there; don't redo them.
- **Open bills** up to the month end: through Composio, from the client's accounting app, bills with status open, overdue and partially paid. Bills pushed by `/ap-bills post` are included. Otherwise an Unpaid Bills or A/P Ageing export. No bills at all: say so and skip the Bills tab.
- **Three settings:** the review limit (any line above it goes to Review), the account for "not sure" lines (for example Ask My Accountant), and the exact name of their Accounts Payable account.
- **Tax withheld on payments:** ask whether they deduct tax before paying vendors (TDS in India). If yes, the payment is the bill minus the tax, so fill the TDS column on the Bills tab.

## Step 2: Write the rules

Turn what the client told you into rows on the Rules tab. Each row is one plain test: text the line contains, plus optional money in or out, amount range and weekday.

- Show each memo sentence next to the rows it became.
- "Ask us" or "check with us" becomes a **Review** rule, never Auto.
- A split (like 70% / 30%) becomes a Review rule, with the split in the Note.
- The client's own words beat patterns from past coding. Give memo rules a lower priority number.
- Use only accounts in the chart. The "Account OK?" column flags any that aren't.
- For each bank rule the client already has and trusts, add a rule row with status **In software**. Those lines are left to the software and never go in the import file. If such a rule is wrong for some lines (say it codes every Uber to travel, weekends included), write a sharper rule above it and tell the user.
- Show the rules to the user before going on.

### Learning from past coding

When the user gives past coded transactions (ideally 6–12 months), learn the rules by counting, not guessing:

1. **Hold back the newest 1–2 months** (or the months the user names) for the proof step. Don't look at them yet.
2. **Group the rest by vendor,** using the word the bank uses, like `OFFICESPACE` or `AMAZON MKTPL`.
3. **For each vendor, count where it went.**
   - One account 90% of the time or more, seen at least 3 times → **Auto** rule to that account.
   - Two or more accounts → **Review** rule to the most common one, with the split in the Note ("8 Office Supplies / 3 Computer Equipment").
   - Seen once or twice → no rule yet. Mention it.
4. **Look for a pattern behind a split** before settling for Review: an amount range, money in vs out (refunds), weekday vs weekend. If one fits every past line, use it.
5. **Memo rules win.** Where the memo and the history disagree, follow the memo and tell the user.

Do the counting with a quick script or pivot of the history file; don't eyeball it. Show a short table: vendor, times seen, accounts used, the rule you made.

## Step 2b: Prove the rules work

Before using the rules on a new month, test them on the months you held back:

1. Put those lines in the Transactions tab, with the account the accountant actually used in column M.
2. The Sheet shows **Match?** per line and the match rate: overall, and on Auto lines.
3. Tell the user the two numbers, then list every Auto line that didn't match, with the reason.
4. Suggest the smallest rule fixes. Change rules only with their OK, and re-read the score after.

Auto lines should match 95% or more. If they don't, move the rules causing the misses to Review until they do. A lower overall rate is fine: it means more Review lines, not wrong lines getting through. Clear columns M and N before coding a real month.

## Step 3: Fill the Sheet

1. **Bills tab:** one row per open bill. Fill "Shows on bank as" with the word the bank uses for that vendor (the bill says *Office Space Co*, the bank says *OFFICESPACE*). Fill "TDS deducted" only when tax is held back.
2. **Transactions tab:** paste the lines. Amounts are positive; In / Out says which way the money went.
   - **Check the dates first.** A bank date like 03/10 can be 3 October or 10 March. Find a date after the 12th of a month to tell the order, and confirm with the user if unsure.
3. The formulas do the rest:
   - **Pays a bill** (same vendor word, same amount, or the amount minus TDS) → **Match bill**, account Accounts Payable. A foreign-currency bill from `/ap-bills post` is entered at the local amount the bank paid, so it matches its bank line exactly. When the payment is recorded in the software, use the bank line's narration as the payment's description, so the bill and the debit match one to one.
   - **Same vendor, different amount** → **Review**, with both amounts in Why.
   - **A rule matches** → that rule's account, and Auto, Review or In software.
   - **Nothing matches** → the "not sure" account, Review.
4. **Check the matches with the script.** Save the month's lines, the Bills tab (with TDS), open invoices, the rules and the "Shows on bank as" words as one JSON file and run `python3 "SCRIPTS/match.py" <file>` (shape in the script's header). Its `proposals` are the bill, invoice and rule matches; `open` lines are Review with its reason. A line where the Sheet and the script disagree is Review, with both in Why.

## Step 4: Check before handing back

- Every Review line has a reason. For "No rule matched" lines, write your suggested account and why into those two cells, still marked Review.
- Look hard at Auto lines: a refund coded as an expense, a weekend charge, an amount far from normal. Move any doubtful line to Review and say why.
- Transfers, card payments, loan payments and owner draws are not income or expense.
- Refunds go back to the account of the original charge.
- Don't state GST or sales tax treatment as fact. Flag it.
- The counts at the top match what you say in your reply.

## Step 5: Tell the user

Start with one line: how many lines, how many matched to bills, Auto and Review. Then group the Review lines:

- **Needs the client:** "ask us" items, unknown payees.
- **Needs the accountant:** near-matches, splits, big items.
- **Personal:** owner spending.

Point out any line where a rule would have coded a bill payment again: that is the double count the bill check prevented. Say which patterns are simple enough to become bank rules in the software (plain text, one account, no weekday, no split by judgement) and which need Claude. Give the simple ones as rules the user can add.

## Step 6: Post the approved lines

- **Auto lines go in by default.** The accountant can change the Final account, or type HOLD to keep a line out.
- **Review lines go in only when ticked Approved.**
- **Match bill and In software lines never go in.**

Make one import file so the accountant posts everything in one go:

1. **Leave out** Match bill, In software, HOLD and unticked Review lines.
2. **Every other line becomes one journal entry,** using the Final account if filled, else Claude's account. Money out: debit the account, credit the bank or card. Money in: debit the bank or card, credit the account.
3. **A transfer between two of the client's own accounts** shows in both feeds. Post it once, from the bank side.
4. **Write a CSV** with these columns: Journal No, Journal Date, Account Name, Debits, Credits, Description. One journal number per line, two rows each. Check total debits equal total credits, and every account name is exactly as in the chart. Save it in `ENTITY/<YYYY-MM>/bank/journals.csv`.
5. **Tell the user how to post it,** by the Register's software:
   - QuickBooks: Settings → Import data → Journal Entries (turn off account numbers first if the chart uses them). Then in the bank feed (*For review*), select the matched lines and use Batch actions → Accept selected. Use **Match**, never **Add**: adding a line that already has a journal counts it twice.
   - Any other software (Zoho Books, Xero, ...): use the software's manual-journal import, and match bank lines to the journals afterwards. Check the exact menu in the client's account: it is not verified here.
6. **Say how many lines went in,** and how many were left out and why.
7. **Status.** Set the close status as the skill's "Every run" says: task `bank-and-recon.code`, `done` when the import file is made and no Review line is open, else `in_progress`.
8. **Then reconcile.** Once the month is posted, run the reconcile mode (`REFS/reconcile.md`) on each bank and card account to prove the balance.

Never post the journals yourself through Composio unless the user asks for that in this conversation. Journals carry no payee, so vendor reports (and 1099 totals in the US) won't show those payees. If that matters, categorise those vendors in the bank feed instead.

## Next month

Make a new Sheet per month, named as above, and copy last month's Rules, Settings and Accounts tabs. After each month, look at the lines where the accountant changed the account and suggest rule fixes.

## When the accountant changes things

- **Changes a rule row:** the Sheet recodes at once. Read the Sheet and explain what moved.
- **Types a different account in Final account:** that line changes. Suggest the smallest rule change for next month, and change rules only with their OK.
- **Ticks Approved on a Review line:** it goes in the next import file. Auto lines are already in unless marked HOLD.
