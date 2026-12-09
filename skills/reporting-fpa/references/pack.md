# Pack mode

The monthly management report: one document a founder or a board reads in five minutes. It is built only from results the other modes saved. A part whose result is missing is listed as "not done", with the mode that makes it.

1. **Read** from `ENTITY/<month>/`: `reports/statements.json`, `reports/flux.json` and `flux-notes.json`, `reports/cash13.json`, `reports/forecast.json`, `receivables/aging.json`, `payables/payment-plan.json`, `close.json`, and the dates due from `/close-month calendar`.
2. **Write the document** in the host's document tool, in this order:
   - **Headline:** revenue, profit, cash, each with its change. Three lines.
   - **Profit and loss:** the period beside the prior period and the budget, year to date beside the budget.
   - **What changed and why:** the flagged accounts with their explanations, as written in flux mode.
   - **Cash:** the balance, the 13-week view, the lowest week, the runway when the company burns cash.
   - **Customers and vendors:** what is owed to the company by age with the largest overdue names; what the company owes with what is overdue.
   - **Compliance:** what was filed and paid in the month, what is overdue, what is due next.
   - **Close:** tasks done of the total, what is open, whether the month is locked.
   - **Decisions needed:** each open question a mode left for the user.
3. **Every figure is copied** from a result file. Check the headline figures against the files once more before showing. A sentence that gives a cause is one saved in flux mode, with "management's explanation" when the user gave it.
4. **Show** the document. Send it only on the user's yes, to the addresses in `summary.to`, through the email app in the settings. Pay per employee is never in the pack.
