---
name: export-invoices
description: Export invoice results as CSV or Excel, or open the accounting import preview for reviewed bills. Accepts a target and a month (YYYY-MM) or a local review bundle.
---

Targets: `csv`, `xlsx`, `zoho`, `xero`, `quickbooks`. Zoho Books, Xero and QuickBooks are supported only through exported files (bills and vendors) that the user imports. Nothing is pushed to them. This skill produces those files for the user to inspect and import.

1. **Select the source.** A supplied local review bundle establishes local mode. Otherwise follow [the mode choice](../invoice-sop/references/mode.md) before calling connectors. A month alone does not establish a mode.
2. **Local results.** For CSV or Excel, follow [the results workflow](../invoice-sop/references/results.md), including the browser fallback. Results generated from a bundle precede any browser edits. Open the saved review and use its Export menu to include edits.
3. **Local accounting.** Open [local review](https://platform.bonsen.ai/invoice/try) for approved bills and the Xero or QuickBooks import preview. The user supplies the provider template or settings and confirms the account and required tax mappings. The Zoho Books India file is available for eligible v1 bills in a connected workspace as a download.
4. **Connected results or accounting.** Ask for the month if missing. Once connected access is established, give the [authenticated review link](https://platform.bonsen.ai/invoice/?month=<YYYY-MM>&export=<target>) with the chosen month and target. The Export dialog uses the current saved values. It lists which bills qualify for each accounting format and requires the user's download action.

Historical `bonsen.bills/v1` archives can produce CSV and Excel results through the installed results CLI. For provider import, use the original review bundle or source workspace so the reviewer can confirm the current account, tax mappings and source values. Use the provider's import preview to check the file before saving bills.
