# Local mode: no Bonsen account

Use this when the user chose to continue without a Bonsen account. Nothing is sent to Bonsen: you read the invoices, write a review file, and the user reviews it in their own browser at [platform.bonsen.ai/invoice/local](https://platform.bonsen.ai/invoice/local). `REFS` is this directory. `EXPORT` is `node ${CLAUDE_PLUGIN_ROOT}/scripts/bonsen-export.mjs` when you can run commands; without a shell, skip every `EXPORT` step and tell the user to load the file on the review page, which checks it too.

`WORK` is a new folder for this run: `bonsen-<YYYY-MM>/` in the current directory when you can write files, else keep the JSON in this conversation.

## Limits

One review file holds at most **50 invoices** and **100 MB of PDFs**. Count before you read anything. Over the limit, tell the user: "That's N invoices. The local review page takes 50 at a time: I can split them into batches, or your company can use Bonsen with its SharePoint connection for larger runs ([bonsen.ai](https://bonsen.ai))." Split only if they say so.

## Steps

1. **Company.** Ask once, if this conversation doesn't already say: the company's country (two-letter code, e.g. `IN`, `GB`) and its tax id (GSTIN, VAT number, ABN…) with its type from the list in `REFS/extractor.md`. Both are optional; without them the buyer check is skipped.
2. **Files.** Find the month's invoices where the user keeps them: files attached to this conversation, a local folder they name, or their own Microsoft 365 or Google Drive connector. Keep each file's name and size in bytes. PDFs and images only. Ask if it is unclear which files are this month's. Stop if there are none.
3. **Accounting data (optional).** If the user has an accounting connector (Zoho Books, Xero, QuickBooks) and agrees, read its vendors (name, tax id) and the last 12 months of bills (vendor name, tax id, bill number) and tax rates, read-only. Otherwise use `null` for each. It lets the review page match vendors and catch duplicates.
4. **Schema.** Read `REFS/schema_v2.json`. Its `extraction` and `verification` are the JSON Schemas every payload must match. `meta` is `plugin_version` and `sop_hash` from the SOP's **Build** line, `model_id` (your exact model id) and `extracted_at` (now, ISO 8601). Subagents get `meta` with `schema_version` from the file added.
5. **Extract and verify each invoice.** Give each file an id `local-1`, `local-2`… in file order. Exactly as in connected mode, each invoice gets an extractor and an independent verifier: `REFS/extractor.md` and `REFS/verifier.md`, following their **Local mode** lines. The extractor writes `WORK/extract/<id>.json`, the verifier `WORK/verify/<id>.json`; the verifier never opens the extraction.
   - **If you can start subagents**, run `batch_size` 5 invoices at a time, an `extractor` and a `verifier` for each, telling each it is in local mode, its file path, its id, its output path and `meta`.
   - **If you can't**, do one invoice at a time: the extractor's steps, then the verifier's steps from a fresh look at the pages. Never copy a value from the extraction into the verification.
   A file you cannot read gets `error: "<reason>"` and no payloads. One failure never stops the run.
6. **Bundle.** Write `WORK/bonsen-review-<YYYY-MM>.json`:

   ```json
   {
     "format": "bonsen.invoice.bundle/v1",
     "schema_version": "2",
     "month": "YYYY-MM",
     "context": { "country": "IN", "our_tax_id": "…", "our_tax_id_type": "in_gstin",
                  "vendors": null, "bills": null, "tax_rates": null },
     "meta": { "plugin_version": "…", "sop_hash": "…", "model_id": "…", "extracted_at": "<ISO time>" },
     "invoices": [
       { "id": "local-1", "file": { "name": "acme-1123.pdf", "size": 48211 }, "page_count": 2,
         "extraction": { }, "verification": { }, "error": null }
     ]
   }
   ```

   `vendors` is `[{name, tax_id}]`, `bills` is `[{vendor_name, vendor_tax_id, bill_number}]`, `tax_rates` a list of percentages; each `null` when not read. Unknown company fields are `null`. `extraction` and `verification` are the payloads from step 5, `null` when missing.
7. **Check.** Run `EXPORT validate WORK/bonsen-review-<YYYY-MM>.json`. Fix exactly the issues it lists (a payload that doesn't match the schema means re-reading that field, never guessing), at most twice.
8. **Hand over.** Tell the user, in three short lines: the file's path (or attach it when you can't write files), then **[Open the review page](https://platform.bonsen.ai/invoice/local)** on its own line, then "Drop the file and the invoice PDFs on the page. Everything stays in your browser." Then one line of counts: invoices, unreadable files by name, and whether accounting data was used.
9. **Offer a quick export.** Ask: "Want the results as Excel or CSV now?" On yes, run `EXPORT --to xlsx --all --out WORK WORK/bonsen-review-<YYYY-MM>.json` (or `--to csv`) and give the file. These include every invoice with its review status; files for Zoho Books, Xero or QuickBooks come from the review page's Export menu once invoices are reviewed, or from `/export-invoices`.

## Never

- Never send invoice contents to Bonsen or anywhere but this conversation and the user's own files.
- Never write to an accounting system here.
- Never guess a printed value. Unprinted is `null` with a `null_reason`.
