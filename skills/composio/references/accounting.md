# Accounting app operations

Skills name an operation, never a tool. Find the tool for it with `COMPOSIO_SEARCH_TOOLS` (the operation in plain words plus the app's name) and read its schema before the first call.

| Read | Used for |
| --- | --- |
| Chart of accounts, with each account's type | journals, statements |
| Trial balance at a date | statements, flux, close |
| Transactions of one account in a date range | flux drivers, reconciliations, tax payable checks |
| Open (unpaid) bills, with vendor, dates and balance | payment list, payables aging |
| Open (unpaid) invoices, with customer, dates and balance | collections, receipts, cash forecast |
| Bills and invoices of a period, with tax lines | tax returns, input credit match |
| Bank lines not yet coded | receipts, payments |
| Vendors, customers, items, tax rates, withholding tax rates | bills, invoices |
| Journals of a period | duplicate guard |
| Lock date of the books | every write |

| Write | Rule |
| --- | --- |
| Draft bill, draft invoice | Draft first when the app has drafts |
| Tax to withhold on a bill | Pick the app's existing tax by rate and code. Never create a tax. The amount the app holds must equal the amount worked out: when only a part of the bill is taxed and the app can only apply the rate to the whole bill, leave it for the user |
| Vendor payment, customer payment | Applied to its bill or invoice, on the bank or clearing account the profile names |
| Journal | Balanced, checked by `journals.py`, with its reference |
| Attach a file | Only to a record this run created |
| Lock a period | Only in `close-month`'s `lock` mode |

## When the app has no tool for an operation

Try in this order, and say which one you used:

1. **The app's own API through Composio.** Search `COMPOSIO_SEARCH_TOOLS` for a proxy or raw-request tool for the toolkit, and call the app's documented API path with the same connected account. Read the app's API reference first: never guess a path or a field.
2. **An export.** Ask the user to export the report from the app (CSV or spreadsheet) and give the file. A script reads it; never retype it.
3. **An import file.** For journals, write the file with `journals.py csv` and tell the user where to import it. Then mark the proposal's items as written only after the user says the import is done.

If none works, say so and stop that step. Never use a direct connector for the app.

## Reading reports

- **One call at a time.** Never send report or list calls in parallel, and leave two to three seconds between them. Some apps lock the whole workspace for an hour after a burst. On a rate-limit answer, stop, tell the user, and do not retry in this run.
- **Prove the dates.** A report can ignore a date filter and still answer. Read the date range in the response itself. When the response does not show it, check one figure the user knows (a bank balance on that date).
- **Balances are debit-positive** when passed to a script, credits negative. Before using a trial balance, check its debits equal its credits. A balance the app shows only in a report (for example retained earnings) still belongs in the trial balance.
- **A permission error** (401 or 403) on reports or journals means the connected user's role in the app cannot see them. Tell the user to connect a user with an admin or accountant role. Do not retry.
- Page through every list to the last page before counting or matching.

## Writing

- Write only items of a saved proposal the user approved, one at a time, as `setup`'s `references/state.md` says. Send the `payload` that `check` prints, to the `target` it prints, and log each step of a write that has several.
- **Duplicate guard.** Before a create, search the app for the same number or reference. Found: record it as already there and write nothing.
- Read the record back after the create and check its amounts and status.
- A failed or timed-out write is never retried in the same run. Record it as failed and report it.
- Never edit or delete a posted entry. A correction is a new entry that reverses it, with its own proposal.
- Never write on or before the books' lock date. Ask the user instead.
