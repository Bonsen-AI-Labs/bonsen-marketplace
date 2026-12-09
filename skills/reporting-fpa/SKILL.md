---
name: reporting-fpa
description: Management reports and planning from the books. Profit and loss, balance sheet, cash flow and ratios for a period. Flux analysis of changes against last month and the budget, with the drivers and an explanation for each. Budget, profit and loss forecast, 13-week cash forecast, and the monthly management pack. Use when the user asks for a P&L, balance sheet, cash flow, financial statements, flux or variance analysis, a budget, a forecast, cash runway, or a monthly report.
---

One workflow, six modes. Pick the mode from what the user asked, read its file, and follow it. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks for | Read |
| --- | --- | --- |
| `statements` | profit and loss, balance sheet, cash flow, ratios | `REFS/statements.md` |
| `flux` | what changed against last month or the budget, and why | `REFS/flux.md` |
| `budget` | a budget to make or change | `REFS/plan.md`, "Budget" |
| `forecast` | profit and loss for the months ahead | `REFS/plan.md`, "Forecast" |
| `cash` | cash for the next 13 weeks, or the runway | `REFS/plan.md`, "Cash" |
| `pack` | the monthly management report | `REFS/pack.md` |

## Every run

1. Follow the `composio` skill for every app call, and its `references/accounting.md` for the accounting app. Reports are read one call at a time.
2. **Entity.** `ENTITY` is the folder of the company this run is for, `.finance/<entity>/`. Find it as `setup`'s `references/state.md` says. No entity yet: tell the user to run `/setup` and stop.
3. **Company rules.** Read `ENTITY/profile/reporting-fpa.md` and `reporting-fpa.json` when they exist: thresholds, how accounts are grouped, forecast rules, who gets the pack.
4. **No arithmetic by the model.** `SCRIPTS/reporting.py` works out every total, change, percent, ratio and forecast. In a report, every figure is copied from a script result. A sentence may say what a figure means; it never carries a figure the script did not give.
5. **Facts, then causes.** A change is explained from the transactions behind it. When the data does not show the cause, ask the user and say it is their explanation. Never guess a cause.
6. **Nothing is written to the accounting app** by this skill.
7. **Status.** `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`.
