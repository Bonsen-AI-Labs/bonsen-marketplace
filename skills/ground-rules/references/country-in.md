# India

Read when `company.country` is `IN`. Public tax law only; a company's own rates and certificates are in its profile.

## GST on a vendor bill

- A GSTIN is 15 characters; its first two digits are the state. A GSTIN that starts with `99`, or none, is a supplier abroad: no GST on the bill, reverse charge only when the invoice says so.
- Same state as the company's: CGST + SGST (half the rate each). Other state: IGST. The source of supply is the invoice's own GSTIN state, since one supplier can bill from many states.
- Run `bill.py gst` with the printed subtotal, tax and total. It returns the tax kind, the rate (0, 5, 12, 18, 28 or 40), an untaxed `remainder` (post it as its own 0% line) and the round-off `adjustment` (the app works tax to the paisa). Exit 1 means several rates: map each line by its own rate and use the printed round-off.
- Run `bill.py check` with the lines, the GSTIN, the place of supply and the printed tax kind. `unclear` mode or a wrong tax kind stops the bill for review.
- Pick the app's tax id that matches exactly one tax: the CGST+SGST group or the IGST tax of that rate. None or several: review. Send the id, never the name. Keep each line's HSN or SAC code.
- Input tax credit: a blocked credit (for example food and catering) is posted as ineligible, as the company's rules say.

## TDS

- TDS is deducted when the vendor's saved kind of payment (contract, professional, rent, commission and so on) is in the country table `in_tds.json`, which holds the codes, rates, thresholds and its `as_of` date for the Income-tax Act in force. `tds.py` works out the amount, including year and single-bill thresholds. A lower-deduction certificate sets its own rate and limit, saved with the vendor. Never pick a kind without a rule or the user's answer.
- The app holds the bill net of TDS. Give `bill.py check` the `tds_rate`; it then expects the total minus TDS.

## Personal or company

Invoices billed to a person (a personal PAN, a personal mailbox, ride and phone bills not naming the company or sent to a company address) and zero-value invoices are personal unless the company's rules say otherwise.
