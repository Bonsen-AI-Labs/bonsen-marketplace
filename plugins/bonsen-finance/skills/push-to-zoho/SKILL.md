---
name: push-to-zoho
description: Write reviewed invoices to Zoho Books after asking, as bills plus the vendors they need. Give YYYY-MM for a month's fully reviewed invoices, or "vendor <document_id>" for one invoice's vendor only. Use when the user asks to push invoices or a vendor to Zoho.
---

Write to Zoho Books what legacy connected review approved. If the user chose local or structured connected review for these invoices, direct them to Export in the review page and stop before checking connectors. Use only the `invoice` connector and the Zoho Books connector. Keep replies short.

Before anything, check `invoice` (`get_settings`) and the Zoho Books connector (`ZohoBooks_list_vendors`). If either is missing or asks to sign in, stop. Tell the user to connect it in their AI tool's connector settings (in Claude: Settings → Connectors) and run the command again. `invoice` signs in with a Bonsen account, which is invite only.

What the user asked for:
- `YYYY-MM`, or nothing (the current month in IST): **full push**. `invoice` `list_for_zoho` with `month`.
- `vendor <document_id>`: **only that invoice's vendor**, from the review page's "Add vendor to Zoho" button. `invoice` `list_for_zoho` with `document_id`.

`list_for_zoho` returns `ready` (each with `document_id`, `file_name`, `vendor_in_zoho`, `bill`) and the counts `already_pushed`, `not_reviewed` and `failed`. If `ready` is empty, report the counts and the review link (https://platform.bonsen.ai/invoice), then stop.

1. **Ask first. Write nothing until the user says yes.**
   - Full push: one table with a row per invoice (vendor, bill number, bill date, place of supply, total), then the vendors that will be created (`bill.create_vendor` true). Ask: "Create N bills and V new vendors in Zoho Books?" If the user excludes some, push only the rest.
   - Vendor only: name it and ask: "Create vendor `<name>` (GSTIN …) in Zoho Books?"
2. **Vendor**, for every bill: look it up once more by GSTIN, else exact name (`ZohoBooks_list_vendors`); the reviewer already chose between a similar Zoho vendor and a new one. If found, use it. If missing, create it (`ZohoBooks_create_vendor`) from the bill's values only: name, GSTIN, currency, place of supply. Either way, for a vendor that wasn't `vendor_in_zoho`, call `invoice` `record_zoho_vendor` with the name, GSTIN and contact id.
3. Vendor only: stop here and report.
4. **Bills**, one invoice at a time:
   1. **Duplicate guard.** A bill with the same vendor and bill number (`ZohoBooks_list_bills`) is not created again: call `record_zoho_bill` with its id, count it "already in Zoho", and still do step 4.4.
   2. **Create** (`ZohoBooks_create_bill`) with exactly `bill`: vendor, bill number, bill date, due date, currency, `place_of_supply_code` as the place of supply, `reference_number`, adjustment, and every line (item name, description, HSN/SAC, quantity, rate, tax percentage, item total). Leave the account and TDS to Zoho's defaults: never pick an account, tax name or TDS section.
   3. **Record**: `record_zoho_bill` with `document_id` and the bill id. The review page then shows it "In Zoho" and locks it.
   4. **Note on the bill**: with the Zoho Books connector's comment tool (`ZohoBooks_add_bill_comment`), add one comment to the bill: `Extracted by Bonsen from <file_name> (document <document_id>). Review: https://platform.bonsen.ai/invoice/`. Bonsen does not upload the PDF to Zoho; the original stays in the SharePoint folder. If the comment fails or the tool isn't available, say so and go on: the bill stays.

   A failed or timed-out create is never retried in this run (the duplicate guard catches it next time): note the error and go on.
5. **Report.** Call `invoice` `show_results` with the month for the table in chat, then one line: created, notes added, already in Zoho, vendors created, failed with reasons, and `not_reviewed`.
