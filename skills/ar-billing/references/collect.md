# Collect mode

**Goal:** what each customer owes, by age, and a reminder draft for each invoice that needs one. Nothing is written to the app.

1. Read every unpaid invoice from the app (or `ENTITY/receivables/issued.json`). Pass reminder stages from the profile and the last stage sent per invoice from `ENTITY/receivables/reminders.json`.
2. Run `python3 "SCRIPTS/invoicing.py" aging --in <input> --out ENTITY/<month>/receivables/aging.json`.
3. Show one row per invoice (customer, number linked, due date, days overdue, bucket, balance, stage), then totals by customer and currency from the result. Never add amounts across currencies.
4. For each invoice in `reminders`, draft an email in the profile's wording for its stage, else short and neutral, with every figure copied from the result. Send only on a yes, through the email app in the settings, then save the stage sent.
5. A customer the user says not to chase: offer to save the rule with its end date.

Task `ar-billing.collect`: `done` when the aging was shown and each reminder due was sent or declined.
