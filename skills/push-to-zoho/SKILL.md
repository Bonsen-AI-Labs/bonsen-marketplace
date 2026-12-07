---
name: push-to-zoho
description: Write reviewed invoices to Zoho Books through Composio after asking, as bills plus the vendors they need. Give YYYY-MM for a month's reviewed invoices. Use when the user asks to push invoices or vendors to Zoho.
---

Follow the `composio` skill for every app call. Write to Zoho Books only what the user reviewed and says yes to. Keep replies short.

Month: the `YYYY-MM` the user gave, else the current month in IST. Read `.bonsen/settings.json` (for `accounting.organization_id`) and `.bonsen/invoices/<month>/results.json`. If either is missing, tell the user to run `/setup` or `/run-invoice-extraction` and stop.

Pushable: `reviewed: true` (decision approved or corrected, never excluded or held), `status` not `duplicate` or `failed`, and `zoho` null. Count the rest (`not reviewed`, `already pushed`, `failed`). If nothing is pushable, report the counts and stop.

1. **Ask first. Write nothing until the user says yes.** Show one table, a row per invoice (file linked to its source, vendor, bill number, bill date, place of supply, total). Then say which vendors don't exist in Zoho yet (below). Ask: "Create N bills and V new vendors in Zoho Books?" If the user excludes some, push only the rest.
2. **Vendors.** Read the Zoho vendors (contacts of type vendor). For each invoice find the vendor by GSTIN, else exact name. Found: use it. Missing: create it from the invoice's values only (name, GSTIN, currency, place of supply), with the vendor-create tool `COMPOSIO_SEARCH_TOOLS` finds.
3. **Bills**, one invoice at a time:
   1. **Duplicate guard.** If Zoho already has a bill with that vendor and bill number, don't create it: set `zoho` in the record to its id and count it "already in Zoho".
   2. **Create** the bill (`ZOHO_BOOKS_CREATE_BILL`) with exactly the invoice's values: vendor, bill number, bill date, due date, currency, GSTIN, place of supply, reference number, adjustment, and every line (item name, description, HSN/SAC, quantity, rate, item total). Use the GST tax rate whose percentage matches the line's `tax_rate`, found in Zoho's tax list; if none matches, leave it blank and say so. Leave the account and TDS to Zoho's defaults: never pick an account, tax name or TDS section. Put one line in the bill's notes: `Extracted by Bonsen from <file name>. Original stays in <storage folder>.` The PDF is not uploaded to Zoho.
   3. **Record.** Save the bill id in the record's `zoho`.

   A failed or timed-out create is never retried in this run (the duplicate guard catches it next time): note the error and go on.
4. **Decisions table.** Show the user's decisions again, a row per invoice in the month: file (linked), vendor, bill number, decision (approved, corrected, excluded, held, or not reviewed), what changed, and the Zoho result (created with its bill number, already in Zoho, failed with the reason, or not pushed). Link the Zoho bill too when Zoho gives a bill address.
5. **Report.** One line: created, already in Zoho, vendors created, failed with reasons, not reviewed. Then: "For the bank and card lines, use `/gl-coding`."
