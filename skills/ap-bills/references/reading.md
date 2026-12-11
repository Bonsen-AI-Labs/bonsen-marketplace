# Reading a candidate

Read the file itself (its pages as text, or as images when it is scanned). Never read the filename or the message text instead of the document. A short reading, not a full extraction: `/ap-bills extract` does that later.

Write `work/<id>.json`:

```json
{
  "is_invoice": true,
  "kind": "tax invoice | invoice | bill | credit note | receipt | statement | purchase order | other",
  "billed_to_company": true,
  "vendor_name": null, "vendor_gstin": null,
  "invoice_number": null, "invoice_date": null,
  "total": null, "currency_code": null,
  "confidence": { "vendor_name": 0, "invoice_number": 0, "invoice_date": 0, "total": 0, "billed_to": 0 },
  "notes": ""
}
```

- `is_invoice` is true only for a document a vendor issued asking this company for payment (tax invoice, invoice, bill). Credit notes, receipts for something already paid, statements, quotes, purchase orders and the company's own sales invoices are `false`, with their `kind`.
- `billed_to_company` is true when the bill-to or ship-to GSTIN equals `company.gstin`, or, with no GSTIN printed or none saved for the company (`company.gstin` is empty), when the printed name is clearly the company's. The company's own name as the vendor is a sales invoice: false.
- `invoice_date` is `YYYY-MM-DD` as printed. A date that could be day-first or month-first (`03/04/2026`) is read day-first (India) and its `invoice_date` confidence is at most 0.6 unless the document has a written month.
- Amounts are plain numbers. `currency_code` is INR when none is printed.
- `confidence` is 0 to 1 for what you read, honestly. A field not printed is `null` with confidence 0 and a line in `notes`. Never fill a field from the sender, the message subject or memory.
- Several invoices in one file: record one reading per invoice and put the page range in `notes`.
