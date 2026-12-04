# Invoice extraction acceptance sample

A small repeatable check of the extraction flow on a bounded set of invoices. It lists critical-field mismatches, failed or unreadable invoices and whether the manual fallback worked. **It is not an accuracy percentage and gates nothing.** The result goes to the go/no-go call as a table.

Extraction is done by the AI host following the plugin skill (`/run-invoice-extraction local`), not by code in this repo. So the harness does not call a model. It scores the review bundle the flow produces. Node 22, no dependencies.

## Run it

1. Put 10-20 **authorised** invoice PDFs in a folder outside the repo, for example `~/invoice-sample/pdfs`. Never commit PDFs or labels made from real invoices. `.gitignore` here blocks `real/` and `*.pdf`; keep the sample under `evals/invoice-acceptance/real/` or elsewhere.
2. Hand-label each one, one JSON file per invoice in `~/invoice-sample/labels/` (format below). Label from the printed PDF, not from the extraction.
3. Run the candidate flow on the folder in the AI host: `/run-invoice-extraction local`. Ask for the `bonsen-review-<month>.json` bundle and save it, for example as `~/invoice-sample/bundle.json`. Validate it with the plugin's `scripts/local-bundle.mjs validate` where the candidate has it.
4. Score it:

```sh
node evals/invoice-acceptance/score.mjs \
  --labels ~/invoice-sample/labels --bundle ~/invoice-sample/bundle.json \
  --pdfs ~/invoice-sample/pdfs --out ~/invoice-sample/report.md
```

`--strict` exits 1 when any wrong value is not flagged. `--pdfs` also reports a missing or non-PDF file. Attach `report.md` to the story.

5. For each invoice listed under failed or unreadable, try the manual fallback in the browser review page (platform.bonsen.ai/invoice/try, attach the PDF, type the values), then set `"manual_fallback": "worked"` or `"failed"` in its label and rerun. Until then it shows "not tested".

Try it now on the synthetic sample: `node evals/invoice-acceptance/score.mjs --labels evals/invoice-acceptance/fixtures/synthetic/labels --bundle evals/invoice-acceptance/fixtures/synthetic/bundle.json`. Tests: `node --test evals/invoice-acceptance/score.test.mjs`.

## Label format

```json
{
  "file": "supplier-2026-11-03.pdf",
  "supplier": "Name as printed",
  "invoice_number": "INV-001",
  "date": "2026-11-03",
  "tax_id": "27AAAAA0000A1Z5",
  "subtotal": 1000,
  "tax_total": 180,
  "tax_rate": 18,
  "tax_components": [{ "kind": "cgst", "rate": 9, "amount": 90 }, { "kind": "sgst", "rate": 9, "amount": 90 }],
  "total": 1180,
  "expect_unreadable": false,
  "manual_fallback": null
}
```

- `null` means the invoice does not print it, and the flow must also return null. A key left out is not checked.
- `kind` is the bundle schema's tax kind (`cgst`, `sgst`, `igst`, `vat`, `gst`, `withholding`, ...).
- `date` as `YYYY-MM-DD` or `3 Nov 2026`. Numeric `03/11/2026` is refused as ambiguous.

## Matching rules

| Field | Rule |
|---|---|
| supplier | case, punctuation, `&`/`and` and legal suffixes (Pvt, Ltd, LLP, Inc...) ignored. A typo is a mismatch |
| invoice number, tax ID | case, spaces and separators ignored. Leading zeros are kept |
| date | exact day. No day tolerance |
| amounts and rates | within 0.005 |
| tax components | matched by kind with rate and amount. Order is free. Missing, wrong and extra components are each reported |

## Flagged or not

A wrong value is **flagged** only when something besides the person reviewing it can catch it: the independent reading is absent or disagrees, or the value is empty. The verifier reads only tax ID, invoice number, date, subtotal, tax value and total. **Supplier, tax % and tax components are never cross-checked**, and a wrong value the verifier repeats is not flagged either. Those rows show **NO** in the report. In local mode every bundle exports as "Needs review" until a person approves it in the browser, so a NO row is a wrong value only the approver can stop. The review page itself is in bonsen-platform and is not exercised here.
