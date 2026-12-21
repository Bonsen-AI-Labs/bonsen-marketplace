# results.json

`ENTITY/<YYYY-MM>/payables/results.json` is one JSON list, one record per file, never two with the same `file`.

| Field | Content |
| --- | --- |
| `file`, `size`, `link` | As listed in storage |
| `sha256`, `path` | Of the downloaded copy in `payables/files/`; `null` when the download failed |
| `status` | `extracted`, `flagged`, `duplicate` or `failed` |
| `flags` | Every flag from extract step 4; `[]` when clean |
| `duplicate_of` | Another record's `file`, or `bill:<vendor tax id>:<bill number>` for a bill in the books |
| `extraction`, `verification` | The two readers' whole JSON, inline (`schema.md`); `null` for a duplicate or failure |
| `gl` | `{ account, account_id, source: rule | history | reading | asked, sure, options: [{ account, why, confidence }], note }` |
| `local` | Foreign currency only: `{ amount, currency, rate, bank_line, date, source: bank | person }` |
| `decision` | The person's decision from the sheet: `{ action, changes: [{ field, from, to }], at }` |
| `reviewed` | `true` once a person approved or changed it |
| `pushed`, `pushed_link`, `pushed_status`, `attached` | Set by post |

```json
{
  "file": "acme-inv-0042.pdf", "size": 48213, "sha256": "3f1c…e9a0",
  "path": "2026-10/payables/files/acme-inv-0042.pdf", "link": "https://storage.example/acme-inv-0042.pdf",
  "status": "extracted", "flags": [], "duplicate_of": null,
  "extraction": { }, "verification": { },
  "gl": { "account": "Office supplies", "account_id": "460000000012345", "source": "history", "sure": true,
          "options": [{ "account": "Office supplies", "why": "used 9 of 10 times", "confidence": 0.95 }], "note": null },
  "decision": null, "reviewed": false, "pushed": null
}
```
