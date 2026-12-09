# Invoice mode

Build one invoice, or one per customer, from the work done. `STATE` is `python3 "SCRIPTS/finance_state.py"`. Proposals and approvals are in `setup`'s `references/state.md`.

## What the profile holds

`ENTITY/profile/ar-billing.json`, per customer: the customer's id or name in the accounting app, currency, `terms_days`, the lines to bill (description wording, rate, tax percent, and how the quantity is found: given each time, or a `quantity_rule`), recurring `adjustments` and when each applies, and `numbering` when the seller numbers invoices itself. Also `output`: `app` (the invoice is made in the accounting app) or `pdf` (the seller has no app: a PDF is made), and for `pdf` the seller block, notes, and the payment block exactly as the seller prints them on its invoices. That payment block is the one place a seller's own receiving account may be saved. `ar-billing.md` holds the rules in words: what counts as billable, what to check, who gets the invoice.

## Steps

1. **What to bill.** The user gives the work done in any form: a timesheet, a notes page, a screenshot, a message. Read the quantities and the period from it. Show what you read (customer, period, each quantity, anything that reduces it) and have the user confirm. Never invent a quantity, and never carry one over from the last invoice.
2. **Duplicate guard.** Read the customer's invoices from the accounting app (or `ENTITY/receivables/issued.json` for `pdf`). An invoice for the same customer and period exists: stop and show it.
3. **Build the input** as `ENTITY/<YYYY-MM>/receivables/<customer>-<period>.json`, as the top of `SCRIPTS/invoicing.py` describes: `date`, `terms_days`, `currency`, `lines`, `adjustments` (each with `apply` true or false, by the profile's rule for when it applies), `numbering`. When the profile has a `quantity_rule`, pass the confirmed inputs to it and never work out the quantity yourself. When the user also states the result they expect, pass it as the rule's `check`.
4. **Numbering.** The app numbers invoices: leave `numbering` out. The seller numbers them: take the pattern from the profile, and `last_number` and `last_date` from the newest invoice in the app or in `issued.json`. Read it fresh every time.
5. **Run** `python3 "SCRIPTS/invoicing.py" build --in <input> --out <input, ending -built.json>`. When it stops because the inputs disagree, show both figures and ask which is right. Never pick one.
6. **Show the draft:** customer, number, date, due date, each line (description, quantity with its working, rate, amount, tax), adjustments, total. Use the profile's wording for descriptions and notes; fill only the period and the facts of this invoice.
7. **Proposal.** Save `ENTITY/<YYYY-MM>/proposals/invoices-<n>.json`, one item per invoice, `key` `invoice:<customer>:<number, else period>`, `payload` the built invoice. Ask: "Create this invoice as a draft in <the app>?" (or "Make the PDF?").
8. **On yes:** `STATE approve`, `STATE check`, then:
   - `app`: create the invoice as a draft with exactly the built values (operation: draft invoice). Read it back: the app's total must equal the built total. A difference is reported, never adjusted by hand.
   - `pdf`: write the spec from the built invoice and the profile's blocks, then `python3 "SCRIPTS/render_invoice.py" --in <spec> --out <file>.pdf`. Open the PDF and check the number, the total and the page count. Add the invoice to `ENTITY/receivables/issued.json` (number, date, customer, period, total, file).
   - `STATE executed`.
9. **Send** only when the user says so for this invoice: by the app's send action, or as an email draft with the PDF through the email app in the settings. Default: the user sends it.
10. **Sales tax notes.** A sale to a customer abroad with no tax charged can need proof of the export and of the payment received: list such invoices for `/tax-compliance gst-returns`. Work done in the month and not invoiced by month end: tell the user it belongs in `/close-month adjust` as unbilled revenue.
11. **Status.** Task `ar-billing.invoice`: `done` when every customer the profile bills in this period has an invoice, `in_progress` with who is left, `pending_approval` while a draft waits.
