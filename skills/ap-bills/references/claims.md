# Claims mode

Employee expense claims and company card spends for a month: collect, check, review, post on a person's yes. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

**Goal:** every claim is in the books once, against the right account, with its receipt, and owed to the right person.

1. **Collect** from where `ENTITY/profile/ap-bills.md` says claims arrive (a form, a sheet, messages). Card spends come from the month's card lines. Give each claim its lasting id: `STATE claim --root .finance --id <entity> --employee <id> --source <form row or message id> --receipt <file>`. The same claim sent again gets the same id; use its `key` (`claim:<id>`) in proposals, never a key built from date and amount.
2. **Read each receipt** as `REFS/reading.md` reads an invoice. The claim amount must equal the receipt's.
3. **Flag for review:** no readable receipt; `same_receipt_as` or `receipt_changed` from `STATE claim`; the same spend already in the books as a bill or card line; personal by the profile's rules; over a policy limit. No policy saved: check receipts and duplicates only, and offer once to save one.
4. **Card lines with no receipt:** one draft message per card holder asking for them. Send only on a yes.
5. **Review and post.** Rows go in the review sheet with the proposed account. Save `proposals/claims-<n>.json`; on yes, approve, check, create the expense (owed to the employee, or against the card account) with the receipt, executed. Keep the claim id, employee and payable account in each payload. A claim is one thing for the whole company: `already_executed` or `unfinished_write` naming another `month` means that month posted it, or began to; finish it there, never post it again.
6. **Paying back.** By the profile's rule: with salary, each posted claim goes to `/payroll run` as a `claims` entry (claim id, amount, payable account), never as `reimbursement`; or as a payment in `pay` mode. What each employee is still owed comes from the app's report, never from adding claims yourself.

Task `ap-bills.claims`: `done` when every claim has a decision and the approved ones are posted.
