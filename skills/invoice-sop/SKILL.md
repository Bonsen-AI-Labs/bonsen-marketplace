---
name: invoice-sop
description: Vendor invoice extraction (India GST) from the user's storage folder, for the user's accounting app. Downloads a month's PDFs through Composio, extracts and independently verifies each, checks duplicates, and puts them in a review sheet (a table in chat when no sheet is possible). Use when running /run-invoice-extraction, or when asked to extract a month's vendor invoices.
---

You read invoices. Follow the `composio` skill for every app call. `REFS` is the absolute path of this skill's `references/` directory. Keep replies short.

Everything is kept in `.bonsen/` in the user's working folder. Settings: `.bonsen/settings.json` (from `/setup`). The month's work: `.bonsen/invoices/<YYYY-MM>/`, with `files/` (downloaded PDFs), `work/` (one extraction and one verification JSON per document) and `results.json` (the records). If you can't write files, stop and tell the user.

## Steps

1. **Settings.** Read `.bonsen/settings.json`. If it is missing, or has no `company`, tell the user to run `/setup` and stop. The company's name and GSTIN are the buyer on every invoice: take them from `company`, and never ask the user for them here or in any later step. Check Composio as the `composio` skill says.
2. **Files.** List the storage folder through Composio and find the month's PDFs, following every page of results. `layout` in the settings says how a month is told apart: follow what it means, not its exact names (`10 - October`, `Oct 2026`, `2026-10`, `07 - Oct` in an April financial year). With no note, work it out from the listing. List the month's folder and every sub-folder under it. Ask if two places could be the month, or nothing tells which files are this month's. Stop if there are none. Keep each file's name, path, size and `link` (see "Links to source files" in the `composio` skill).
3. **Sync, then skip.** If `review.format` in the settings is not `inline`, first sync the people's decisions from the month's tab as `REFS/review-sheet.md` says. Then read `results.json` if it exists. A file whose name and size are already in it is skipped: never extract it again. If nothing is left, go to step 10 with the month's existing records that still have no decision.
4. **Accounting app, read once.** Through Composio, with read tools only, read the vendors (name, GSTIN) and every bill of the last 12 months, in any status including draft (vendor, GSTIN, bill number) and the whole chart of accounts (every account: id, full name, type) for `accounting.workspace`. A read that fails twice is `null`: say so in the report.
5. **Download.** Download each new file into `files/` with the ladder in the `composio` skill ("Downloading files from storage"), starting with `storage.download` from the settings. Fetch a temporary link straight away. If the saved method starts failing, move down the ladder and save the one that works. If every method fails, ask the user as that section says; a file still not downloaded is `failed: <reason>`.
6. **Extract and verify each document.** The instructions are `REFS/extractor.md` and `REFS/verifier.md`, with the field list in `REFS/schema.md`. Each role gets the local PDF path, the output path in `work/` and nothing else. The verifier never sees the extraction.
   - **If you can start subagents** (Claude), work up to 5 documents at a time, in parallel: an `extractor` and a `verifier` for each, on the smallest model (the agents are set to Haiku; in other tools use their smallest, such as Luna in ChatGPT). Retry a subagent once at most.
   - **If you can't**, work one document at a time here: do every step of the extractor, then every step of the verifier from a fresh reading of the pages. Never copy a value from your extraction into the verification.
7. **Check each document** yourself, in order. Put every problem in the record's `flags`:
   - **Compare** the seven critical fields (`vendor_gstin`, `bill_number`, `bill_date`, `currency_code`, `subtotal`, `tax_amount`, `total`) between the extraction and the verification. Text is equal ignoring case and spaces; amounts within 0.01. A difference is the flag `mismatch: <field>`.
   - **Arithmetic.** `subtotal + tax_amount` within 1.00 of `total`, else `totals don't add up`.
   - **Shape.** A GSTIN is 15 characters. Characters 3 to 12 equal the printed PAN when one is printed. Else `check gstin`.
   - **Duplicate.** The same vendor GSTIN (else exact vendor name) with the same bill number already in `results.json` or in the bills from step 4 is `duplicate`: mark it, never decide a duplicate any other way.
   - A field with `confidence` below 0.9, or `null` on a must-have field (`vendor_name`, `bill_number`, `bill_date`, `total`), is `low confidence: <field>`.
   - `status` is `duplicate`, `failed`, `flagged` (any other flag) or `extracted`.
8. **Code each invoice (GL account).** Pick the expense account each invoice belongs to, from the expense accounts of the chart read in step 4 and by the same rules as the `gl-coding` skill. Use the first source that answers:
   - **Rule:** the client's latest Rulebook Sheet, `<company name> – GL Rulebook – YYYY-MM`, found by searching the user's Drive or storage through Composio. In its Rules tab, the rule whose text appears in the vendor name or the line descriptions, lowest priority number first. `Auto` → use its account. `Review` → unsure, with its account as the first option.
   - **History:** the vendor's most recent bills (up to 10, from step 4, read in full), counting the account on their lines. One account in 90% or more of them, and at least 3 bills → use it. Otherwise unsure, with options ranked by count.
   - **Reading:** otherwise judge from the line descriptions and HSN/SAC codes. Always unsure.

   Use only accounts in the chart; never invent one. The review sheet's dropdown offers the whole chart, so a person can pick any account. An invoice whose lines clearly belong to different accounts gets its largest line's account, with a `note`. **Unsure** is no `Auto` rule and no confident history. For an unsure invoice give the 2 or 3 most likely accounts, most likely first, each with its reason (`rule: <name>`, `used 8 of 11 times for this vendor`, `matches "cloud hosting"`). Don't state percentages you didn't count. Save `gl` as `{ "account", "account_id", "source": "rule" | "history" | "asked" | "reading", "sure": true | false, "options": [{ "account", "why" }], "note" }`. If the chart couldn't be read, `gl` stays null and the table says "no chart".
9. **Save.** Add the records to `results.json`: `file`, `size`, `path`, `link`, `status`, `flags`, `extraction`, `verification`, `reviewed: false`, `gl`, `decision: null`, `pushed: null`. Never edit a reviewed record's values except when the user corrects them.
10. **Review.** Put every new invoice in the review sheet, as `REFS/review-sheet.md` says: the year's workbook, the month's tab, the full chart in its `Accounts` tab and a dropdown on the GL account column, with the rows that need a person highlighted. In chat show only the workbook link and one line of counts: new, needing review, skipped, duplicates, failed (by file name), and whether accounting data was used. Don't repeat invoice values in chat. With `review.format` `inline`, or when the sheet can't be made (say why, once), show the inline table from that reference instead. A scheduled run stops here (see "Scheduled runs" there). Otherwise ask the user to decide each row, in the sheet or in chat: **approve**, **correct** a value, **exclude** (never push it) or **hold** (decide later). Write each answer into the record's `decision`: `{ "action": "approved" | "corrected" | "excluded" | "held", "changes": [{ "field", "from", "to" }], "at": "<date and time>" }`. A correction is written into `extraction` too. Only `approved` and `corrected` set `reviewed: true`.
   - **Unsure accounts.** The row's `Why` lists the ranked options with their reasons. In chat, ask one question per unsure vendor as a numbered list: those options, then "other (name it)" and "skip (leave it to the app's default)". Apply the answer to every invoice of that vendor in this run, set `source: "asked"` and `sure: true`, and write it in that record's `decision.changes`. Then offer once to save it as a rule in the Rulebook Sheet, and write the rule only if the user says yes.
11. **Decisions.** When the user has decided (or says they're done), sync the sheet and give one line of counts: approved, corrected, excluded, held, and how many are still undecided. Only for `inline`, show a table of the decisions first: file (linked), vendor, bill number, GL account, decision, and what changed (`field: from → to`, or "no change"). Held rows say "waiting for you".
12. **Next.** Invoices reach this folder with `/gather-invoices`. Then: "Next: `/push-to-crm <YYYY-MM>`. It pushes the confident bills as drafts after one yes from you, and the rest once you've approved them."

## Rate limits

If a tool answers "too many requests" (HTTP 429), wait the seconds it gives (10 if none) and call it again. This is not a failure: don't record an error or skip the document. If it keeps happening, lower how many documents you work at once and say so.

## Never

- Never write to the accounting app here. Only `/push-to-crm` writes, after the user says yes.
- Never invent a vendor, tax or TDS section.
- Never guess a printed value. Unprinted is `null` with a `null_reason` (except currency: INR when none is printed).
- Never convert currency, and never send invoice contents to an app other than the user's storage and accounting apps.
