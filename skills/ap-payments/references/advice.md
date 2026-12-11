# Advice mode

Tell each vendor what was paid, after the payment is in the books.

1. **Find the payments.** Read the vendor payments recorded in the accounting app for the dates the user names (default: since the last advice run, kept in `ENTITY/payables/advice.json`). A payment not yet matched to a bill is left out and listed for the user.
2. **One draft per vendor**: the payment date, the amount paid, the bank reference, and each bill it covers with its number, amount, and tax withheld. Every figure is copied from the payment record. Use the wording in `ENTITY/profile/ap-payments.md` when it has one.
3. **Addresses.** Use the vendor's email in the accounting app. None: ask the user. Never guess an address.
4. **Show** the drafts and the list of addresses. Send only on the user's yes, through the email app in the settings. Then save the date and the payments covered in `ENTITY/payables/advice.json`.
