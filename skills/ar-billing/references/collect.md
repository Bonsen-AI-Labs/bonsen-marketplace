# Collect mode

Show what customers owe by age, and draft reminders. Nothing is written to the accounting app.

1. **Open invoices.** Read every unpaid invoice from the accounting app (and `ENTITY/receivables/issued.json` for a seller with no app): id, customer, number, date, due date, currency, balance.
2. **Reminder stages** come from `ENTITY/profile/ar-billing.json` → `reminder_stages` (name and days overdue from which it applies). None saved: use none, and offer to save stages after showing the aging. The last stage sent for each invoice is in `ENTITY/receivables/reminders.json`: pass it as `last_reminder_stage`.
3. **Run** `python3 "SCRIPTS/invoicing.py" aging --in <input> --out ENTITY/<YYYY-MM>/receivables/aging.json`.
4. **Show**, in the format `review.format` says: one row per invoice (customer, number linked, due date, days overdue, bucket, balance, reminder stage), then the totals by customer and by currency from the result. Amounts in different currencies are never added together.
5. **Reminders.** For each invoice in `reminders`, draft an email with the wording `ar-billing.md` has for that stage, else a short neutral one: invoice number, date, amount, due date, days overdue, and how to pay. Copy every figure from the result. Use the customer's billing address from the app. Show the drafts and send only on the user's yes, through the email app in the settings. Then save the stage sent in `reminders.json`.
6. **A customer the user says not to chase** (a dispute, an agreed delay): offer to save the rule with its end date in `ar-billing.md`, and leave that customer out until then.
7. **Status.** Task `ar-billing.collect`, `done` when the aging was shown and every reminder due was sent or declined.
