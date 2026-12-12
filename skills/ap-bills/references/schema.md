# Invoice fields

Every field is a leaf: `{ "value": ..., "evidence": { "page": 1, "text": "as printed" } | null, "confidence": 0 to 1, "null_reason": "only when value is null" }`. Every field is present, and there are no extra keys.

| Field | Type | Notes |
| --- | --- | --- |
| `vendor_name` | string | The seller. |
| `vendor_gstin` | string | 15 upper-case characters. With several, the one whose characters 3–12 equal the printed PAN. |
| `vendor_pan` | string | 10 characters, as printed. |
| `bill_number` | string | The invoice number, never the order number. |
| `bill_date` | `YYYY-MM-DD` | Day first on Indian invoices; check the vendor's convention on foreign ones. |
| `due_date` | `YYYY-MM-DD` | |
| `currency_code` | string | INR when none is printed. |
| `subtotal` | number | Taxable value before tax. |
| `tax_amount` | number | The printed total tax. When no total tax is printed, the sum of the printed CGST, SGST, IGST and cess, with those amounts quoted in `evidence.text`. Null only when the invoice prints no tax. The extractor and the verifier use this same rule. |
| `cgst`, `sgst`, `igst`, `cess` | number | Invoice-level tax amounts, as printed. |
| `tax_rate` | number | Percent, the combined rate for the whole invoice (CGST 9 + SGST 9 → 18), only when one rate is printed. |
| `total` | number | The final amount payable. |
| `place_of_supply` | string | `State (NN)` with its 2-digit GST code, e.g. `Karnataka (29)`. |
| `order_number` | string | The PO or order number. |
| `adjustment` | number | Rounding or adjustment line, as printed. |
| `line_items` | array | One row per billed line in printed order: `item_name`, `description`, `hsn_sac`, `quantity`, `rate`, `tax_rate` (the line's combined percent), `amount` (the line's taxable amount). Each is a leaf. |

The verifier's file has only these seven fields: `vendor_gstin`, `bill_number`, `bill_date`, `currency_code`, `subtotal`, `tax_amount`, `total`.

## Example

An extractor's whole file for an invoice with CGST and SGST but no printed total tax. It has every field in the table and no other key.

```json
{
  "vendor_name": { "value": "Acme Supplies Pvt Ltd", "evidence": { "page": 1, "text": "Acme Supplies Pvt Ltd" }, "confidence": 0.98 },
  "vendor_gstin": { "value": "29ABCDE1234F1Z5", "evidence": { "page": 1, "text": "GSTIN: 29ABCDE1234F1Z5" }, "confidence": 0.97 },
  "vendor_pan": { "value": "ABCDE1234F", "evidence": { "page": 1, "text": "PAN: ABCDE1234F" }, "confidence": 0.95 },
  "bill_number": { "value": "INV-0042", "evidence": { "page": 1, "text": "Invoice No. INV-0042" }, "confidence": 0.99 },
  "bill_date": { "value": "2026-10-15", "evidence": { "page": 1, "text": "15/10/2026" }, "confidence": 0.96 },
  "due_date": { "value": null, "evidence": null, "confidence": 0.9, "null_reason": "not printed" },
  "currency_code": { "value": "INR", "evidence": { "page": 1, "text": "₹" }, "confidence": 0.95 },
  "subtotal": { "value": 1000, "evidence": { "page": 1, "text": "1,000.00" }, "confidence": 0.97 },
  "tax_amount": { "value": 180, "evidence": { "page": 1, "text": "CGST 90.00 + SGST 90.00" }, "confidence": 0.95 },
  "cgst": { "value": 90, "evidence": { "page": 1, "text": "CGST @9% 90.00" }, "confidence": 0.96 },
  "sgst": { "value": 90, "evidence": { "page": 1, "text": "SGST @9% 90.00" }, "confidence": 0.96 },
  "igst": { "value": null, "evidence": null, "confidence": 0.9, "null_reason": "not printed" },
  "cess": { "value": null, "evidence": null, "confidence": 0.9, "null_reason": "not printed" },
  "tax_rate": { "value": 18, "evidence": { "page": 1, "text": "CGST @9% SGST @9%" }, "confidence": 0.9 },
  "total": { "value": 1180, "evidence": { "page": 1, "text": "Total 1,180.00" }, "confidence": 0.98 },
  "place_of_supply": { "value": "Karnataka (29)", "evidence": { "page": 1, "text": "Place of Supply: Karnataka (29)" }, "confidence": 0.94 },
  "order_number": { "value": "PO-7781", "evidence": { "page": 1, "text": "PO No. PO-7781" }, "confidence": 0.93 },
  "adjustment": { "value": null, "evidence": null, "confidence": 0.9, "null_reason": "not printed" },
  "line_items": { "value": [
    { "item_name": { "value": "A4 paper", "evidence": { "page": 1, "text": "A4 paper" }, "confidence": 0.95 },
      "description": { "value": "500 sheets, 75 gsm", "evidence": { "page": 1, "text": "500 sheets, 75 gsm" }, "confidence": 0.92 },
      "hsn_sac": { "value": "4802", "evidence": { "page": 1, "text": "4802" }, "confidence": 0.95 },
      "quantity": { "value": 4, "evidence": { "page": 1, "text": "4" }, "confidence": 0.97 },
      "rate": { "value": 250, "evidence": { "page": 1, "text": "250.00" }, "confidence": 0.96 },
      "tax_rate": { "value": 18, "evidence": { "page": 1, "text": "18%" }, "confidence": 0.93 },
      "amount": { "value": 1000, "evidence": { "page": 1, "text": "1,000.00" }, "confidence": 0.97 } }
  ], "evidence": { "page": 1, "text": "A4 paper 4 x 250.00 = 1,000.00" }, "confidence": 0.95 }
}
```

The verifier's file holds only the seven critical fields, in this same leaf shape.
