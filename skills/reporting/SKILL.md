---
name: reporting
description: Management reports and planning from the books. Profit and loss, balance sheet, cash flow and ratios for a period; what changed against last month or the budget, with the cause of each change; budget, profit and loss forecast, 13-week cash forecast and runway; and the monthly management pack. Use when the user asks for a P&L, balance sheet, cash flow, financial statements, flux or variance analysis, a budget, a forecast, cash runway, or a monthly report.
---

Follow the `ground-rules` skill first. Then run the mode the request names, reading only its file. `REFS` is this skill's `references/` folder and `SCRIPTS` its `scripts/` folder.

| Mode | The user asks for | Read |
| --- | --- | --- |
| `statements` | profit and loss, balance sheet, cash flow, ratios | `REFS/statements.md` |
| `flux` | what changed against last month or the budget, and why | `REFS/statements.md`, "Flux" |
| `budget`, `forecast`, `cash` | a budget, a forecast of the months ahead, or cash for 13 weeks and the runway | `REFS/plan.md` |
| `pack` | the monthly management report | `REFS/plan.md`, "Pack" |

Company rules are in `ENTITY/profile/reporting.md` and `reporting.json` (thresholds, account types and groups, forecast rules, minimum cash, who gets the pack). Results go in `ENTITY/<month>/reports/`.

**Limits.**
- `SCRIPTS/reporting.py` works out every total, change, percent, ratio and forecast (its header has the input shapes). Every figure in a report is copied from a script result; a sentence may say what a figure means, never carry one the script did not give.
- A change is explained from the transactions behind it. When they do not show the cause, ask the user and say it is their explanation. Never guess a cause.
- Reports are read one call at a time, and balances are copied with a script, never retyped.
- Nothing is written to the accounting app. Pay per employee never appears in a report.

At the end of a mode, record its status with the task `reporting.<mode>`.
