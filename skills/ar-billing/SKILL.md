---
name: ar-billing
description: Sales invoices and money received. Builds customer invoices from the work done and the company's own rates with a script, numbers them, creates them in the accounting app or as a PDF, shows what customers owe by age with reminder drafts, and matches money received to invoices, including foreign-currency receipts through a payment platform with its fee. Use when the user asks to create, raise or draft a sales or customer invoice, bill a client, see who owes money, chase customers, or match or book a customer receipt.
---

Follow the `ground-rules` skill first. Then run the mode the request names, reading only its file. `REFS` is this skill's `references/` folder and `SCRIPTS` its `scripts/` folder. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `invoice` | create or draft an invoice, or bill a customer | `REFS/invoice.md` |
| `collect` | see what customers owe, or send reminders | `REFS/collect.md` |
| `receipts` | match or book money received from customers | `REFS/receipts.md` |

`ENTITY` is the company that sells. Two sellers are two entities, each with its own rules. Company rules are in `ENTITY/profile/ar-billing.md` (words) and `ar-billing.json` (customers, rates, quantity rules, numbering, wording, reminder stages, receipt options). No profile and the user asks for an invoice: ask how they bill, and offer to save it.

`SCRIPTS/invoicing.py` works out every quantity, amount, tax, total, number, age, rate and match; its header has the input shapes. Never work out or change a figure yourself. Nothing reaches a customer (an invoice, a reminder) without the user's yes for that message.

At the end of a mode, record its status with the task `ar-billing.<mode>`.
