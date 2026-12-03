---
name: export-invoices
description: Export extracted invoices as import files for Zoho Books, Xero or QuickBooks, or as CSV or Excel. Takes a target and a month (YYYY-MM) or a review file. Use when the user asks to export, download or send invoices to an accounting system as a file.
---

Make an export file from extracted invoices. Nothing is written to an accounting system: the user imports the file themselves. Keep replies short.

Targets: `zoho`, `xero`, `quickbooks`, `csv`, `xlsx`. `EXPORT` is `node ${CLAUDE_PLUGIN_ROOT}/scripts/bonsen-export.mjs`.

1. **Which invoices.**
   - A review file (`bonsen-review-<month>.json`, or the reviewed bills file the review page's Export menu saves): use it.
   - A month, with the `invoice` connector answering `get_settings`: the invoices are in Bonsen. Give **[Export from the review page](https://platform.bonsen.ai/invoice/?month=<YYYY-MM>&export=<target>)** on its own line and stop: the page builds the file from the reviewed values.
   - Neither: ask for the review file, or suggest `/run-invoice-extraction` first.
2. **Tax codes (Xero and QuickBooks).** Their tax codes are your company's own. Ask once: "Do you want to give tax codes for your rates (e.g. VAT 20% → `20.0% S`), or leave them for the import to ask?" If given, write them to `tax-codes.json` as `{"vat:20": "20.0% S"}` (`<tax_type>:<rate>`).
3. **Make the file.** Run `EXPORT --to <target> [--tax-codes tax-codes.json] --out <folder> <file>`. Add `--all` for `csv` or `xlsx` when the user wants unreviewed invoices too (they get a review status column). Accounting imports only take reviewed invoices.
4. **Report.** The file paths, the warnings the script printed (such as lines with no tax code), and one line on how to import: Zoho Books → Purchases → Bills → Import; Xero → Bills to pay → Import; QuickBooks → Settings → Import data → Bills. Without a shell, tell the user to open the review file at [platform.bonsen.ai/invoice/local](https://platform.bonsen.ai/invoice/local) and use **Export**.

Never pick an account or invent a tax code.
