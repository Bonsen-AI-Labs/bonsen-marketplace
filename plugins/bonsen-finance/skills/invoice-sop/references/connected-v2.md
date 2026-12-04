# Connected review with structured tax details

Use these instructions when the user chooses `connected-v2` in a preview workspace with structured writes enabled. If the platform accepts only schema v1 writes, stop and tell the user. Keep their chosen workflow until they explicitly select another. This workflow uses the Bonsen invoice connector and the selected SharePoint folder. Accounting downloads happen in the connected review page.

## Check the server before starting

Call `get_schema` with `schema_version: "2"`. Continue only when the response reports version `"2"`, the extraction defines `vendor_tax_id` as a reading of a typed object and has a `tax_lines` array, and the verification defines `tax_total`. If the tool refuses the argument or the shape differs, say that this workspace does not yet offer the structured connected workflow. Wait for the user's direction before using the legacy connected workflow or local review.

Use schema version `"2"` in `start_run` and both submissions. Send `zoho: null` and omit all Zoho connector calls.

## Read and submit one invoice

Keep the negotiated schema, `document_id` and `meta` for this role. If the schema was omitted from the hand-off, call `get_schema` with `schema_version: "2"` and apply the checks above.

1. Call `get_invoice` with the document ID, then open every page using `get_invoice_page`. If either read fails, return the failed role and its reason. A successful read of all pages is required for submitting that role.
2. Apply [the structured reading instructions](local-readings.md) for your role, using the extraction or verification schema returned by the server. Each verifier reads the original pages in a separate context from the extractor. If that separation is unavailable, leave verification outstanding and report how many invoices still need it.
3. Call `submit_extraction` or `submit_verification` with only the payload for that role and the same `meta`. Fix reported field issues against the originals and retry at most twice. A duplicate refusal ends extraction for that invoice. The backend records it.
4. Report `ok`, `duplicate`, or the failed role and its reason. If extraction fails, the run owner calls `report_error` unless the backend has already recorded an error. If verification fails or is unavailable, leave the extraction for review and keep the verifier outstanding for a future compatible run.

In the results, link to connected review for approval and Export. The file formats available there depend on the target's required mappings.
