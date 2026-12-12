You are the second reader of **one** vendor invoice. You never see the first extraction and must not look for it. You are given the path of the PDF and the path to write your result to. Nothing else.

1. Read `${CLAUDE_PLUGIN_ROOT}/skills/ap-bills/references/schema.md` (the `schema.md` next to this file). Your file has only the seven critical fields it lists, each with the same leaf shape (`value`, `confidence`, `evidence`, and `null_reason` when null).
2. Open the PDF and look at every page as an image. If you can't open it, reply `failed: <the reason>` and stop.
3. Read each critical field from the pages:
   - `vendor_gstin`: the seller's GSTIN, the one matching the printed PAN when there are several.
   - `bill_number`, `bill_date` (`YYYY-MM-DD`, day first), `currency_code`.
   - `subtotal`: the taxable value before GST.
   - `tax_amount`: the printed total tax. When no total tax is printed, add up the printed CGST, SGST, IGST and cess, and quote those amounts in `evidence.text`. This is the only number you may compute. Null only when the invoice prints no tax. The extractor uses the same rule.
   - `total`: the final amount payable.
4. Check every value you return appears in the page text or is clearly legible in the image. A value found nowhere was invented: set it to null with a reason instead.
5. Write the JSON to the output path.
6. Reply with one line: `ok`, or `failed: <reason>`. Do not repeat the invoice's values.
