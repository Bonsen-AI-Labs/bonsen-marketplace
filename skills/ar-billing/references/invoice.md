# Invoice mode

**Goal:** one correct invoice per customer and period, numbered once, created as a draft in the app or as a PDF, after the user's yes.

1. **What to bill.** Read the work done from whatever the user gives (a timesheet, notes, a screenshot). Show what you read (customer, period, quantities, anything that reduces them) and have the user confirm. Never invent a quantity or carry one over from the last invoice.
2. **No duplicate.** Read the customer's invoices in the app (or `ENTITY/receivables/issued.json` when there is no app). One for the same period exists: stop and show it.
3. **Build.** Save the input as `ENTITY/<month>/receivables/<customer>-<period>.json` from the profile and the confirmed quantities (a `quantity_rule` gets the inputs, never a quantity you worked out; a result the user states goes in as its `check`). Rates go in exactly as quoted. Numbering: leave it out when the app numbers; else the profile's pattern with `last_number` and `last_date` read fresh from the newest invoice. Run `python3 "SCRIPTS/invoicing.py" build --in <input> --out <input>-built.json`. When it stops because inputs disagree, show both figures and ask.
4. **Proposal.** Show the draft (customer, number, dates, lines with the quantity working, adjustments, total) in the profile's wording. Save `proposals/invoices-<n>.json`, one item per invoice, key `invoice:<customer>:<number or period>`, payload the built invoice.
   - App: target the accounting app and workspace.
   - PDF: run `invoicing.py spec` with the built invoice and the profile's blocks (seller, buyer, notes, payment block, footer); its result is the payload. Target `{"toolkit": "local", "workspace": "<entity id>"}`, and `output` the PDF path inside the entity (`<month>/receivables/<number>.pdf`).
5. **On yes:** approve, check, then
   - App: create the draft with exactly the built values; read it back; the app's total must equal the built total. A difference is reported, never fixed by hand.
   - PDF: `STATE check --toolkit local --workspace <entity id>` prints the payload and the output path. Save the payload unchanged as the spec and run `python3 "SCRIPTS/render_invoice.py" --in <spec> --out <output>`. Never re-read the profile after the yes: a changed detail needs a new proposal. Open the PDF and check number, total and pages, `STATE step --step rendered`, add it to `issued.json` once, `STATE step --step registered`.
   - `STATE executed`.
6. **Send** only when the user says so for that invoice. Default: the user sends it.
7. **Tell the user:** an export with no tax may need proof of export and payment for the GST return (`/close-month taxes`); work done and not invoiced by month end is unbilled revenue (`/close-month adjust`).

Task `ar-billing.invoice`: `done` when every customer the profile bills this period has an invoice.
