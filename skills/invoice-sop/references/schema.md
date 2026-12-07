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
| `tax_amount` | number | One total-tax figure, only when it is printed. |
| `cgst`, `sgst`, `igst`, `cess` | number | Invoice-level tax amounts, as printed. |
| `tax_rate` | number | Percent, the combined rate for the whole invoice (CGST 9 + SGST 9 → 18), only when one rate is printed. |
| `total` | number | The final amount payable. |
| `place_of_supply` | string | `State (NN)` with its 2-digit GST code, e.g. `Karnataka (29)`. |
| `order_number` | string | The PO or order number. |
| `adjustment` | number | Rounding or adjustment line, as printed. |
| `line_items` | array | One row per billed line in printed order: `item_name`, `description`, `hsn_sac`, `quantity`, `rate`, `tax_rate` (the line's combined percent), `amount` (the line's taxable amount). Each is a leaf. |

The verifier's file has only these seven fields: `vendor_gstin`, `bill_number`, `bill_date`, `currency_code`, `subtotal`, `tax_amount`, `total`.
