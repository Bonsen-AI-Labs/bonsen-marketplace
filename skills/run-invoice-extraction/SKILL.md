---
name: run-invoice-extraction
description: Extract a month's vendor invoices in a connected Bonsen workspace or create a browser-local review bundle. Accepts connected, connected-v2 or local, and YYYY-MM.
---

Find the saved workflow profile first and show its short summary; if there is none and someone can answer, run the `setup` questions. Follow the `invoice-sop` skill, starting with its mode choice. Use the requested month, or the current month in IST when omitted. Use `connected` for the existing India GST workflow, `connected-v2` for structured connected review and file exports, or `local` for browser-local review. For example, `/run-invoice-extraction connected-v2 2026-11`. Connected extraction skips files already extracted by Bonsen.

With no mode given, follow the mode choice: ask, local first, when someone can answer. An unattended run such as a schedule needs no profile and uses `connected` when `get_settings` succeeds, and never stops on a question. Connected Bonsen mode supports SharePoint only today.

Skill names are written here without a prefix. Some hosts prefix them with the plugin name (for example `bonsen-finance:setup`), and plain requests such as "set up Bonsen Finance" work in every host.
