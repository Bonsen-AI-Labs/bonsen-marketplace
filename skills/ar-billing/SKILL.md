---
name: ar-billing
description: Sales invoices and collections. Builds customer invoices from the work done and the company's own rates and rules with a script, numbers them, creates them in the accounting app or as a PDF, tracks what customers owe by age, drafts payment reminders, and matches money received to invoices. Use when the user asks to create, raise or draft a sales or customer invoice, bill a client, see who owes money, chase or remind customers, or match a customer receipt.
---

One workflow, three modes. Pick the mode from what the user asked, read its file, and follow it. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `invoice` | create or draft an invoice, or bill a customer | `REFS/invoice.md` |
| `collect` | see what customers owe, or send reminders | `REFS/collect.md` |
| `receipts` | match money received to invoices | `REFS/receipts.md` |

## Every run

1. Follow the `composio` skill for every app call, and its `references/accounting.md` for the accounting app.
2. **Entity.** `ENTITY` is the folder of the company that sells, `.finance/<entity>/`. Find it as `setup`'s `references/state.md` says. Each seller is its own entity: work billed from two sellers is two runs, one per entity, each with its own rules.
3. **Company rules.** Read `ENTITY/profile/ar-billing.md` and `ar-billing.json`: customers, rates, how quantities are worked out, numbering, wording, where an invoice is made. They do not exist and the user asks for an invoice: ask how they bill, and offer to save the answers as `setup`'s `references/profile.md` says. A company rule never overrides a "Never" rule, the user's yes before a write, or a check a script makes.
4. **No arithmetic by the model.** `SCRIPTS/invoicing.py` works out quantities, amounts, tax, totals, numbers, ages and matches. Never work out or change a figure yourself.
5. **Status.** `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`.
6. **Writes** go through a saved proposal the user approved. An invoice is never sent to a customer without the user's yes for that invoice.
