# Invoice extraction acceptance sample

A Node port of the Luca invoice evals (`Luca/apps/invoice_extraction/tests/evals`: accuracy, classification, markdown and excel reports), rewritten to score the review bundle (`bonsen.invoice.bundle/v2`) that the plugin's local flow produces. It adds a mismatch table and a manual-fallback column.

Extraction is done by the AI host following the plugin skill, not by code here, so the scorer does not call a model. It takes a bundle and labels and writes a report. A CI runner (headless `claude -p` or the Agent SDK) can produce the bundle and call it.

**Why Node:** the repo, its CI and the bundle validator and exporter are all Node. Luca's code is Python on a private framework (`core.*`, `src.*`), so it cannot run here, and Python would add a second toolchain to CI. Stdlib only, Node 22.

For the real acceptance sample the numbers are counts over a bounded sample, **not a general accuracy percentage**, and nothing gates. Write the table down for the go/no-go call.

## Run it

```sh
node evals/invoice-acceptance/score.mjs --bundle <bundle.json> --labels <labels.jsonl> \
  [--out report.md] [--xlsx report.xlsx] [--json report.json] [--pdfs <dir>] \
  [--min-confidence 0.9] [--strict] [--require-all] [--fail-under <pct>]
```

- Prints the markdown report to stdout unless `--out` is given. `--xlsx` writes four sheets (accuracy per field, mismatches, failed and fallback, classification). `--json` writes counts, per-field rows and mismatches for a program to read.
- Exit code 0 normally. `--strict` exits 1 if any FP (a wrong value nothing flags). `--require-all` exits 1 if any label was not scored (not in the bundle, no extraction, or a bad PDF). `--fail-under N` exits 1 if overall accuracy is below N percent. All three are opt-in. Bad input exits 2, as does a run that scored nothing (no labels, no bundle invoices, or no label matched a bundle invoice by file name), so an empty run can never look like a pass. Accuracy with nothing to score is `n/a`, never 100%.
- From code: `import { run } from "./score.mjs"; run({ bundle, labels })` returns `{ summary, markdown }`.
- `--pdfs` also reports a label whose PDF is missing or not a PDF. `--min-confidence` is explained under Flagged.

**Real sample:** put 10-20 authorised PDFs and the labels outside the repo (or under `real/`, which is gitignored along with `*.pdf`). Never commit real invoice data. Run `/run-invoice-extraction local`, save the `bonsen-review-<month>.json` bundle, score it, and attach the report to the story. For each invoice listed under failed or unreadable, try the manual fallback in the browser review page (platform.bonsen.ai/invoice/try), then set `manual_fallback` in its label to `"worked"` or `"failed"` and rerun. Until then it shows "not tested".

Try it on the synthetic sample: `node evals/invoice-acceptance/score.mjs --bundle evals/invoice-acceptance/fixtures/synthetic/bundle.json --labels evals/invoice-acceptance/fixtures/synthetic/labels.jsonl`. Tests: `node --test evals/invoice-acceptance/score.test.mjs`.

## Labels

One JSON object per line, one line per invoice, like Luca's `extraction_dataset.jsonl` (`id`, file, `expected`). Keys inside `expected` are the bundle's extraction keys, so scoring is a direct comparison.

```json
{"id": "inv-01", "file": "inv-01.pdf", "expected": {
  "vendor_name": "Name as printed", "bill_number": "INV-001", "bill_date": "2026-11-03",
  "vendor_tax_id": "27AAAAA0000A1Z5", "vendor_tax_id_kind": "in_gstin", "currency_code": "INR",
  "subtotal": 1000, "tax_total": 180, "tax_rate": 18, "total": 1180,
  "tax_lines": [{"kind": "cgst", "rate": 9, "amount": 90}, {"kind": "sgst", "rate": 9, "amount": 90}]},
 "manual_fallback": null}
```

- `null` means nothing is printed. Extracting nothing is then a TN, and extracting a value is an FP. A key left out is not scored. `tax_lines: []` means no tax is printed.
- Amounts may be numbers or strings (`"1,234.50"`). Dates are `YYYY-MM-DD` or `3 Nov 2026`. Numeric `03/11/2026` is refused as ambiguous.
- `tax_lines` kinds are the schema's (`cgst`, `sgst`, `igst`, `vat`, `gst`, `cess`, `withholding`...).
- Optional: `synthetic: true` (every label synthetic puts a banner on the report), `expect_unreadable`, `manual_fallback`.

## What is scored

Per critical field: supplier, invoice number, date, tax ID, currency, subtotal, tax value, tax %, total, and each tax component (kind, rate and amount).

| Outcome | Meaning (Luca's outcome rule) |
|---|---|
| TP | matches the label |
| TN | nothing printed, nothing extracted |
| FN | printed, nothing extracted (a visible gap, not an unsafe value) |
| FP | a wrong value that nothing flags |
| FLAGGED | a wrong value that is flagged (below) |

Accuracy % = (TP + TN + FLAGGED) / total, since a human reviews flagged values. Automated % = (TP + TN) / total. Totals are micro-averaged over every field, as in Luca's suite.

**Matching.** Supplier ignores case, punctuation, `&`/`and` and legal suffixes. Invoice number and tax ID ignore case and separators and keep leading zeros. Dates match to the day, with no tolerance. Amounts and rates compare in minor units (rounded to 0.01), so a one-cent difference is a mismatch. Blank values count as nothing printed. A tax line with no printed rate matches only a label with no rate. Tax components match by kind with rate and amount, in any order.

**Classification** (Luca's classification eval): each labelled tax component's value must be filed under the right kind, and the tax ID kind if `vendor_tax_id_kind` is labelled. Two components with the same rate and amount (CGST and SGST) can swap.

**Not ported:** Luca's extraction recall (looks for the value in the raw strings the vision model reported; a bundle has none), its `accuracy_without_validation` variant (the bundle has no pre-validation values) and its city-alias list (Indian addresses are not scored here).

## Flagged

A wrong value is flagged when the independent reading is absent or disagrees. The verifier reads only tax ID, invoice number, date, subtotal, tax value, total and currency. **Supplier, tax % and tax components are never cross-checked**, and a wrong value the verifier repeats is not flagged. All of those are FP, and **FP is the number that has to be zero before anyone approves an export**. In local mode every bundle exports as "Needs review" until a person approves it in the browser, so an FP is a wrong value only the approver can stop. The review page is in bonsen-platform and is not exercised here.

Luca also flags below a confidence threshold of 0.90. The plugin's exporter does not flag on confidence, so by default confidence is ignored. `--min-confidence 0.9` turns Luca's rule on, which counts low-confidence wrong values as FLAGGED. Use it only if the platform really routes them to a person.

## Real sample in CI (`.github/workflows/real-invoice-eval.yml`)

The real invoices and labels are too heavy for git, so they live in Azure Blob Storage and the workflow fetches them at run time. **This repo is public, so job logs and artifacts are public.** The design keeps invoice content out of both.

- **Triggers:** `workflow_dispatch` only (a `schedule` is there, commented out). There is no pull-request trigger, so a fork PR can never reach the credentials. `workflow.test.mjs` fails CI if one appears. It also checks that the summary step reads only the aggregate file, that actions are pinned to commit SHAs, and that the cleanup step is `always()`.
- **Environment:** the job runs only from `main` and in the GitHub Environment `eval-real-invoices`. Secrets and variables live there, not at repo level, and are passed to the steps that need them (login and download), never job-wide. Azure is logged out right after the download, and the plugin hook runs without the OIDC request variables, so it cannot reach the storage.
- **Auth:** OIDC federation (`azure/login`), so no storage key or SAS token is stored. If OIDC cannot be set up, a read-only container-scoped SAS token would be the fallback, but it is not wired in. It would need `::add-mask::` on the token.
- **Output:** the job summary shows aggregate per-field counts and accuracy only (`score.mjs --summary-json`, then `summary.mjs`). The full report (real supplier names and amounts) is written to the runner's temp dir and deleted. Keeping it as an artifact is off by default (`keep_report`). On a public repo, asking for it fails the run before anything is downloaded. On a private repo it is kept for one day.
- **Logs:** the download is silent (`-o none --no-progress`, no listing, since blob names can hold supplier names), the plugin hook's output is discarded, and `score.mjs` writes to files only. Its errors name a label by position and never echo its value. Do not turn on step debug logging for this workflow.

### What Irshad must create

1. **Storage layout** (one immutable prefix per sample version, for example `sample-2026-12-v1/`):
   - `<prefix>/labels.jsonl` (format above)
   - `<prefix>/pdfs/<file>.pdf`, with names matching `file` in the labels
2. **Entra app registration** (no secret) with a **federated credential**: issuer `https://token.actions.githubusercontent.com`, subject `repo:Bonsen-AI-Labs/bonsen-marketplace:environment:eval-real-invoices`, audience `api://AzureADTokenExchange`.
3. **Role assignment:** `Storage Blob Data Reader` for that app, scoped to the **container only** (not the account). It grants read and list and nothing else: no write, delete or SAS creation. If the account has a firewall, GitHub-hosted runners must be allowed to reach it.
4. **GitHub Environment `eval-real-invoices`** (Settings, Environments): add required reviewers, and restrict deployment branches to `main`. Then add:

| Kind | Name | Value |
|---|---|---|
| secret | `AZURE_CLIENT_ID` | the app registration's client ID |
| secret | `AZURE_TENANT_ID` | the tenant ID |
| secret | `AZURE_SUBSCRIPTION_ID` | a subscription ID the identity can sign in to |
| secret | `EVAL_STORAGE_ACCOUNT` | storage account name |
| secret | `EVAL_CONTAINER` | container name |
| secret | `ANTHROPIC_API_KEY` | Claude Code credential, passed only to the headless extraction step |
| variable | `EVAL_PREFIX` | the sample's prefix, for example `sample-2026-12-v1` |
| variable | `EVAL_LABELS_SHA256` | required: `shasum -a 256 labels.jsonl`. The run fails if the labels change. It also fails with no PDFs, or if the PDF count differs from the label count |

GitHub masks the account and container names in logs because they are secrets.

### The plugin run hook

The step "Produce the bundle (headless plugin run)" calls `scripts/ci/produce-bundle.sh <pdf-dir> <bundle-out.json>` after Azure logout. The runner uses the plugin's current month in IST for the review batch, processes the supplied PDFs in local mode and writes one validated `bonsen.invoice.bundle/v2` JSON covering every PDF. The scoring step reads the labels separately. GitHub discards the hook's output because it can contain invoice details.

With Node 22 and Claude Code installed, add `--dry-run` after the two paths to check PDF staging, fingerprinting and isolated plugin installation without model calls. A dry run leaves the output path untouched.

The workflow can only be dispatched once it is on `main` (GitHub lists dispatchable workflows from the default branch).
