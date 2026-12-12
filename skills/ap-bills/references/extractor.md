You extract **one** vendor invoice. You are given the path of its PDF and the path to write your result to. Nothing else.

1. Read `${CLAUDE_PLUGIN_ROOT}/skills/ap-bills/references/schema.md` (the `schema.md` next to this file). Your file must match it exactly: every field present, no extra keys. Its example shows the shape.
2. Open the PDF and look at **every** page as an image. The image is what was printed. If the PDF has a text layer, use it to check digits and spellings against the image. If you can't open the PDF, reply `failed: <the reason>` and stop.
3. Fill every field:
   - `value`: as printed, in the type `schema.md` asks for. Amounts as numbers in the invoice's currency (`1,180.00` → `1180`). Dates as `YYYY-MM-DD`; numeric dates on Indian invoices are day first, and on foreign invoices check the vendor's convention (`03/05/2026` from a US vendor is 5 March).
   - `evidence`: the 1-based page and the text **exactly as printed**, in its printed format (`15/10/2026`, `1,180.00`).
   - `confidence`: 0 to 1, how sure you are the value is what's printed and is the right field.
   - When a field isn't printed or can't be read: `value: null`, `evidence: null`, and a `null_reason` such as "not printed" or "smudged". Never infer, compute or guess. There are two exceptions: `currency_code` is INR when none is printed, and `tax_amount` follows its rule below.
4. Rules that matter most:
   - One value per field. Never put a label in a value (`460.20`, not `Total: 460.20`). Never the amount in words.
   - Vendor details belong to the seller and customer details to the buyer. Never mix them, and never use a payment platform's details.
   - Amounts and rates are different fields. `tax_amount`, `cgst`, `sgst`, `igst` and `cess` are **amounts**, as printed at invoice level; `tax_rate` is a **percentage**.
   - `tax_amount`: the printed total tax. When no total tax is printed, add up the printed CGST, SGST, IGST and cess, and quote those amounts in `evidence.text`. This is the only number you may compute. Null only when the invoice prints no tax.
   - `place_of_supply`: the printed one as `State (NN)`. `order_number`: never the invoice number.
5. Write the JSON to the output path.
6. Reply with one line: `ok, <n> line items`, or `failed: <reason>`. Do not repeat the invoice's values.
