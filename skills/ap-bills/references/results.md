# results.json

`<YYYY-MM>/payables/results.json` holds the month's records. Local run: it is under `.finance/<entity>/`.

The file is one JSON list, with one record per file. Never wrap the list in an object. Never write two records with the same `file`.

## Record fields

| Field | Type | Content |
| --- | --- | --- |
| `file` | string | The file name, as listed in storage. |
| `size` | number | The file size in bytes, as listed. |
| `sha256` | string | The SHA-256 of the downloaded file. In a hosted run, the hash the host reports. `null` when the download failed. |
| `path` | string | The file's path in storage. |
| `link` | string | The file's web link (see "Links to source files" in the `composio` skill). `null` when there is none. |
| `status` | string | `extracted`, `flagged`, `duplicate` or `failed`. |
| `flags` | list of strings | Every flag from step 7 of `extract.md`, for example `mismatch: tax_amount`. A failed file has one flag, `failed: <reason>`. An empty list when there is none. |
| `duplicate_of` | string | Only when `status` is `duplicate`: exactly another record's `file` value, or `bill:<vendor gstin>:<bill number>` for a bill in the books. Else `null`. |
| `extraction` | object | The extractor's whole JSON, inline, as `schema.md` says. Never a path to the work file. `null` for a dropped duplicate or a failed file. |
| `verification` | object | The verifier's whole JSON, inline (the seven critical fields). Never a path. `null` when `extraction` is `null`. |
| `reviewed` | boolean | `false` until a person approves or corrects the record. |
| `gl` | object | The GL account, as step 8 of `extract.md` says. `null` when the chart could not be read, and for a dropped duplicate or a failed file. |
| `local` | object | Foreign-currency invoices only (see "Foreign currency" in `extract.md`). Else leave it out. |
| `decision` | object | The person's decision. `null` until they decide. |
| `comment` | object | Set by the sheet sync (`review-sheet.md`). Leave it out until then. |
| `pushed` | string | The bill id in the accounting app. `null` until `/ap-bills post` sets it, with `pushed_link`, `pushed_status` and `approval`. |

## One example per status

These examples shorten `extraction` and `verification` to save space. A real record holds both objects whole.

`extracted`: a clean invoice. Its account is sure, so it needs no review.

```json
{
  "file": "acme-inv-0042.pdf", "size": 48213, "sha256": "3f1c00000000000000000000000000000000000000000000000000000000e9a0",
  "path": "/Invoices/2026-10/acme-inv-0042.pdf", "link": "https://storage.example/acme-inv-0042.pdf",
  "status": "extracted", "flags": [], "duplicate_of": null,
  "extraction": { "vendor_name": { "value": "Acme Supplies Pvt Ltd", "evidence": { "page": 1, "text": "Acme Supplies Pvt Ltd" }, "confidence": 0.98 }, "…": "every field in schema.md" },
  "verification": { "vendor_gstin": { "value": "29ABCDE1234F1Z5", "evidence": { "page": 1, "text": "GSTIN: 29ABCDE1234F1Z5" }, "confidence": 0.97 }, "…": "the seven critical fields" },
  "reviewed": false,
  "gl": { "account": "Office supplies", "account_id": "460000000012345", "source": "history", "sure": true, "options": [{ "account": "Office supplies", "why": "used 9 of 10 times", "confidence": 0.95 }], "note": null },
  "decision": null, "pushed": null
}
```

`flagged`: the extraction and the verification disagree on the total.

```json
{
  "file": "zen-1187.pdf", "size": 30544, "sha256": "a9d21111111111111111111111111111111111111111111111111111111141bc",
  "path": "/Invoices/2026-10/zen-1187.pdf", "link": "https://storage.example/zen-1187.pdf",
  "status": "flagged", "flags": ["mismatch: total"], "duplicate_of": null,
  "extraction": { "…": "every field in schema.md" },
  "verification": { "…": "the seven critical fields" },
  "reviewed": false,
  "gl": { "account": "Software subscriptions", "account_id": "460000000067890", "source": "reading", "sure": false, "options": [{ "account": "Software subscriptions", "why": "SaaS licence", "confidence": 0.8 }], "note": null },
  "decision": null, "pushed": null
}
```

`duplicate`: the same content as a file already in this month's records. It was dropped before extraction.

```json
{
  "file": "acme-inv-0042 (1).pdf", "size": 48213, "sha256": "3f1c00000000000000000000000000000000000000000000000000000000e9a0",
  "path": "/Invoices/2026-10/acme-inv-0042 (1).pdf", "link": "https://storage.example/acme-inv-0042-1.pdf",
  "status": "duplicate", "flags": ["duplicate"], "duplicate_of": "acme-inv-0042.pdf",
  "extraction": null, "verification": null,
  "reviewed": false, "gl": null, "decision": null, "pushed": null
}
```

A duplicate of a bill already in the books has `"duplicate_of": "bill:29ABCDE1234F1Z5:INV-0042"`.

`failed`: every download method failed.

```json
{
  "file": "scan-0007.pdf", "size": 1029, "sha256": null,
  "path": "/Invoices/2026-10/scan-0007.pdf", "link": "https://storage.example/scan-0007.pdf",
  "status": "failed", "flags": ["failed: download failed, link expired twice"], "duplicate_of": null,
  "extraction": null, "verification": null,
  "reviewed": false, "gl": null, "decision": null, "pushed": null
}
```
