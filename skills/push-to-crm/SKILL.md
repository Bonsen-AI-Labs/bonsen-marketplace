---
name: push-to-crm
description: Write reviewed invoices to the user's CRM or accounting app through Composio after asking, as bills plus the vendors they need. Works with whatever accounting software was chosen in setup. Give YYYY-MM for a month's reviewed invoices. Use when the user asks to push invoices or vendors to their books.
---

Follow the `composio` skill for every app call. Write to the accounting app only what the user reviewed and says yes to. Keep replies short.

Month: the `YYYY-MM` the user gave, else the current month in IST. Read `.bonsen/settings.json` (for `accounting.toolkit` and `accounting.workspace`) and `.bonsen/invoices/<month>/results.json`. If either is missing, tell the user to run `/setup` or `/run-invoice-extraction` and stop.

First, if `review.format` in the settings is not `inline`, sync the people's decisions from the month's tab of the review sheet (see `invoice-sop`'s `references/review-sheet.md`). Rows they approved in the sheet, and the confident ones below, are what this skill pushes.

Pushable: confident, or `reviewed: true`. **Confident** is `status` `extracted`, no `flags`, `gl.sure` true and no `decision` yet: it needs no review, so it is pushed on the user's one yes below without waiting for them to approve it. Anything else (flagged, unsure account) is pushed only after the user approves or corrects it (decision approved or corrected). In both cases never excluded or held, `status` not `duplicate` or `failed`, and `pushed` null (records from older runs call this field `zoho`: treat it the same). Count the rest (`needs review`, meaning waiting for the user's yes, `already pushed`, `failed`). If nothing is pushable, report the counts and stop.

1. **Ask first. Write nothing until the user says yes.** Show the table only when the format is `inline`; otherwise give the workbook link instead, since the approved rows are in it. Then the summary below as short bullets, never a paragraph. Leave out a bullet that would be empty. So the bullets are real, first do the read-only parts: look up the vendors (step 2, without creating any) and check for existing bills (step 3.1, without recording any).
   - Split the list in two: **confident** (pushed on this yes) and **needs your yes** (with their reasons; pushed only after the user says so, for example "approve all", "approve the rest" or by row). Ask one question for the confident ones. When some need review, end with: "N more need your review. Approve them in the sheet or tell me which, and say go, and I'll push those too." When they do, push those the same way, with no second question about the same rows.
   - Table: a row per invoice (file linked to its source, vendor, bill number, bill date, place of supply, total).
   - Summary, in this order:
     - **Bills to create:** N, total amount.
     - **Created as:** drafts. Each bill is created, then marked void, then marked draft, so nothing is posted to the books and you open and approve each one in the app.
     - **Coded to:** each GL account with its invoice count. **No account chosen:** how many, which use the app's default.
     - **New vendors:** V, then one sub-bullet each (name, GSTIN). Vendors that already exist are not listed.
     - **Already in the app:** bills that exist, one sub-bullet each (vendor, bill number). They are not created again.
     - **Left out:** needs review, excluded, held, failed, one count each.
     - **Attached:** each bill gets its invoice PDF as an attachment.
     - **Not done:** TDS stays at the app's default.
   - Then one question: "Create N bills and V new vendors in <the app>?" If the user excludes some, push only the rest.
2. **Vendors.** Read the app's vendors (suppliers, or contacts of type vendor). For each invoice find the vendor by tax ID (GSTIN), else exact name. Found: use it. Missing: create it from the invoice's values only (name, GSTIN, currency, place of supply), with the vendor-create tool `COMPOSIO_SEARCH_TOOLS` finds.
3. **Bills**, one invoice at a time:
   1. **Duplicate guard.** If the app already has a bill with that vendor and bill number in any status (draft and void included), don't create it: set `pushed` in the record to its id and count it "already in the app".
   2. **Create** the bill with the app's create-bill tool, using exactly the invoice's values: vendor, bill number, bill date, due date, currency, GSTIN, place of supply, reference number, adjustment, and every line (item name, description, HSN/SAC, quantity, rate, item total). Where the app has GST tax rates, use the one whose percentage matches the line's `tax_rate`; if none matches, leave it blank and say so. Set every line's account to the invoice's `gl.account_id` when it has one; with none, leave the account to the app's default. Leave TDS to the app's defaults: never pick a tax name or TDS section. Put these two lines in the bill's notes: `Processed using AI (Bonsen Finance plugin). Review the values against the original.` and `Source: <file name>, in <storage folder>.` The first line is always there. If the app's bill has no notes field, add the same lines as a comment on the bill with the app's comment tool; if it has neither, say so in the report. The PDF is attached in step 4.
   3. **Make it a draft.** Every bill must end as a draft, never as an open bill. If the create tool has a draft or status option, use it. Otherwise use this workaround, found to work in Zoho Books: with the app's tools (search `COMPOSIO_SEARCH_TOOLS`), mark the new bill void, then mark it draft. Then read the bill back: its status must be `draft`. Never void or change a bill you didn't just create in this run. If the app can't do this, create nothing and tell the user, rather than posting open bills. If the bill ends up void or open instead of draft, don't retry: record it, and report it as failed with its bill number, link and status so the user can fix it in the app.
   4. **Attach the invoice file.** Once the bill is confirmed as a draft, attach the original PDF to it, so the bill can be checked against its source. The file is `.bonsen/invoices/<month>/files/<file name>`; if it is missing, download it again with the ladder in the `composio` skill ("Downloading files from storage"). Use the app's attach-file-to-bill tool, which `COMPOSIO_SEARCH_TOOLS` finds (search "attach a file to a bill in <the app>"; read its schema first, as it may take a local file, a base64 body or a temporary link). Then read the bill's attachments back and check the file is listed with a matching name. Save `attached: true` in the record, or `attached: failed: <reason>`. If the app has no way to attach a file to a bill, say so once and attach nothing. An attach failure never undoes the bill and is never retried in this run; list it in the report so the user can attach it by hand. Only attach to a bill this run created.
   5. **Record.** Save the bill id in the record's `pushed` its link in `pushed_link` and its status in `pushed_status`. The link is, in this order: `accounting.bill_url` with `{bill_id}` and `{workspace_id}` filled in; else the web address the create response returns, if it has one; else one from a get-link tool that `COMPOSIO_SEARCH_TOOLS` finds; else none: show the bill number as plain text and say once that the user can paste any bill's web address to get links, which you then save as `accounting.bill_url`. Never ask this before the bills are made, and never guess a pattern.

   A failed or timed-out create is never retried in this run (the duplicate guard catches it next time): note the error and go on.
5. **Result.** With a review sheet, write each row's outcome into its `Result` column (the bill number linked to `pushed_link`, `Already in the app`, or the failure reason) and skip the table. Only for `inline`, show the user's decisions again, a row per invoice in the month: file (linked), vendor, bill number, GL account, decision (approved, corrected, excluded, held, or not reviewed), what changed, and the result in the app (created as a draft with its bill number, already there, failed with the reason, or not pushed). Make the bill number a link to `pushed_link` when there is one.
6. **Report.** As bullets, not a paragraph:
   - **Created as drafts:** each bill as `[bill number](pushed_link)`. Say they still need approving in the app.
   - **Attached:** count of bills with their PDF; any that failed, each with its reason.
   - **Vendors created:** count, then names.
   - **Already there:** count.
   - **Failed:** each with its reason.
   - **Waiting for your yes:** count, and say how to approve them.
   - **Next:** "For the bank and card lines, use `/gl-coding`."
