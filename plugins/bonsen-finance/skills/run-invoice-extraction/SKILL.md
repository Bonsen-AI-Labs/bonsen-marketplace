---
name: run-invoice-extraction
description: Extract a month's vendor invoices in a connected Bonsen workspace or create a browser-local review bundle. Accepts connected or local, and YYYY-MM.
---

Follow the `invoice-sop` skill, starting with its mode choice. Use the requested month, or the current month in IST when omitted. Examples are `/run-invoice-extraction connected 2026-11` and `/run-invoice-extraction local 2026-11`. Connected extraction skips files already extracted by Bonsen.
