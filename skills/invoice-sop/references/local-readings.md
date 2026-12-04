# Read a PDF with the structured invoice schema

Use [the v2 schema](local-bundle.schema.json) for exact fields and allowed values. The schema's extraction and verification definitions are separate. Read all pages of the same original. Use the document's printed text as evidence and check it visually when that view is available.

## Extractor

Read the full invoice. Fill every required field. A reading carries the value, confidence from 0 to 1, and evidence with a 1-based page number and exact printed text. An unreadable or unprinted value is null with a `null_reason`. Do not guess its currency, country, place of supply or tax details. A clearly printed country or currency can be normalised to its ISO code. For ambiguous numeric dates, leave the value null unless context resolves it. Dates in the output use `YYYY-MM-DD`. Amounts and rates are numbers, with rates expressed in percent.

An indirect-tax registration is a tax ID, such as GSTIN, VAT or ABN. A business or income-tax registration, such as PAN, company number or EIN, is a registration ID. Each is an object containing the specific `kind` and the printed `value`. Keep supplier and buyer entries separate. Leave an uncertain classification null and explain why.

Record each printed tax component with its kind, rate, amount and evidence. Preserve the printed label when it clarifies the tax. `tax_total` is the printed transaction tax excluding withholding. Record withholding separately. Capture printed line items in their original order, including their own tax components when present. An empty line or tax-components array means no rows were read for it.

## Independent verifier

Read the original pages independently. You receive the PDF and these verification instructions. Do not read any extraction result, prior draft or combined bundle. Return only the v2 verification fields, with evidence for each populated value.

Check the seller's tax ID, bill number, bill date, currency, subtotal, transaction-tax total and total payable. If transaction-tax total is not printed and every transaction-tax component is legible, sum those components and quote the components as evidence. Leave other unprinted or unreadable values null with a reason. Keep withholding separate. The review compares these independent readings when they are both available.
