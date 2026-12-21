# Zoho Books

Facts found in live use, through Composio. Use the tool schemas for argument names.

- **Organisation.** Every call names `organization_id` (`accounting.workspace.id`). Some endpoints need the region's absolute URL, for example `https://www.zohoapis.in/books/v3/...`, through the proxy tool.
- **Rate limit.** Parallel calls led to HTTP 429 and a one-hour block of the whole organisation. One call every 2 to 3 seconds.
- **Roles.** A connection made by a user with a Staff role cannot read journals, the chart of accounts, reports or TDS payments (403). The fix is an Admin or Accountant role in Zoho, not a new OAuth scope.
- **Bills are created open.** The API has no draft for an API-made bill, and a voided bill cannot be edited. Tell the person before the yes that bills will be open. Never void a bill to make a draft.
- **Request key.** Put `fo-<key>` in the bill's `reference_number` and search by it before any create.
- **TDS taxes** are not in the normal tax list: `GET /settings/taxes?is_tds_request=true`. Send the chosen one as the bill's `tds_tax_id`.
- **Attach a PDF to a bill.** Download the file from storage through Composio; the returned link's path, without the leading `/` and the query, is the storage key. Pass `{name, mimetype: "application/pdf", s3key}` to the attach-to-bill tool, then read the bill's documents back. Expenses made from bank lines cannot take an attachment through this route: record the receipt's link in the sheet.
- **Round-off.** A small difference between a bill and its payment goes in the bill's adjustment field (`Round off`), as an approved item, so the bill closes.
- **Bank lines.** In the bank transactions list, `debit_or_credit: credit` is money out. Categorise a line with `POST /banktransactions/uncategorized/{id}/categorize/<expenses|vendorpayments|...>`. To undo a coding, uncategorise by the statement line id (`imported_transaction_id`); this deletes the expense it made.
- **Reports.** `reports/trialbalance` needs `filter_by=TransactionDate.CustomDate` with `from_date` and `to_date`, else it ignores the dates. `chartofaccounts/transactions` takes `date_start` and `date_end`.
- **Refunds and out-of-scope lines** (a card refund) need `gst_treatment: out_of_scope`.
