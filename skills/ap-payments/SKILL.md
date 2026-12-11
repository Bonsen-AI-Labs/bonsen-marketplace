---
name: ap-payments
description: Vendor payments. Builds the list of vendor bills to pay, ranked by due date and by the legal payment limit for small suppliers, less tax to withhold, within the cash available, with a payout file for the bank. Sends remittance advice after payment. Use when the user asks which vendors or bills to pay, for a payment list or payment run, a payables aging, or to send remittance advice.
---

One workflow, two modes. Pick the mode from what the user asked, read its file, and follow it. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `plan` | list what to pay, plan a payment run, or see what is owed to vendors | `REFS/plan.md` |
| `advice` | tell vendors what was paid | `REFS/advice.md` |

Recording a payment in the books is not a mode here: a payment is matched to its bill when the bank line is coded, in `/bank-and-recon code`.

## Every run

1. Follow the `composio` skill for every app call, and its `references/accounting.md` for the accounting app.
2. **Entity.** `ENTITY` is the folder of the company this run is for, `.finance/<entity>/`. Find it as `setup`'s `references/state.md` says. No entity yet: tell the user to run `/setup` and stop.
3. **Company rules.** Read `ENTITY/profile/ap-payments.md` and `ap-payments.json` when they exist: payment days, which vendors are small suppliers, holds, the cash to keep, who approves above what amount. A company rule never overrides a "Never" rule or a check a script makes.
4. **No arithmetic by the model.** `SCRIPTS/payment_list.py` ranks and totals. Never add, net or rank amounts yourself.
5. **This plugin never moves money.** It gives a list and a payout file. A person pays from the bank.
6. **Status.** `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task ap-payments.plan --status <status> --note "<one line>"`.
