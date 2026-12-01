# Capture plan and history

Capture uses files in the confirmed cloud destination, not Bonsen database settings. Use the provider's real file APIs; these names are a storage contract, not new tool names. Keep original invoice files outside the metadata folder. Never store passwords, tokens or original message bodies in the plan/history.

## Configuration

Save `.bonsen-capture/plan.json` (or the confirmed alternative) with:

- `schema_version`: 1; a stable `plan_id`; `timezone`.
- `companies`: stable IDs, confirmed names/aliases and billing addresses where provided.
- `sources`: stable IDs, provider, connector/account identity, explicit scope IDs/links and filters, enabled status and observed listing/download capabilities.
- `destinations`: company-to-root IDs/links, connector/account identity, confirmed folder layout, invoice-date and financial-year rules, metadata folder ID and observed read/upload/folder-creation capabilities.
- `search`: initial start boundary, overlap duration (default 48 hours), agreed invoice formats/filters if restricted. Source filtering should use arrival/modified time, not invoice date; folder placement uses invoice date.
- `review`: suspense decisions in chat, dashboard URL `https://platform.bonsen.ai` and persistent run-result location when available.
- `schedule`: `status` (manual/pending/active/unavailable), chosen cadence/timezone, `task_id` once created, notification channel and verified self-recipient if email. Preserve the task ID and cancellation error while stopping an existing task; record the verified disabled/absent task state once confirmed.

A scheduled instruction must identify scheduled mode, the invoking task ID, the plan URI and the connector/account needed to read it. Scheduled runs require a freshly read active status and matching task ID at entry and before each upload. A manual preference blocks scheduled transfers but is not evidence the scheduler task has stopped; setup must verify cancellation separately. Explicit manual runs and user suspense decisions do not require an active schedule. Do not rely on the setup chat, local disk, an unsaved memory or the scheduler inferring configuration. If several roots are used, designate one confirmed root for plan/history and include every destination in the plan. Do not alter extraction settings when capture shares its folder.

## Durable run records

Use a uniquely named run record under `runs/` in the metadata folder. Read prior records before searching or transferring. Each record contains a stable run ID, start/end time, per-source search boundaries and pagination completeness, partial failures, the persistent task-result link if provided, and item records. Keep item IDs stable across runs using source provider/account, message/page/file ID, attachment ID and source version. Store only the metadata needed for routing, deduplication and review.

An item record includes source IDs/link, original name, company evidence and proposed company, invoice date/vendor where visible, proposed destination, size and a content checksum when actual bytes can be hashed, status, reason, destination ID/link after transfer, and any user decision with its time. Statuses are `pending-transfer`, `transferred`, `duplicate`, `suspense`, `rejected` or `failed`. Preserve unresolved suspense and rejected items across runs. A changed source version is a new candidate; an unchanged rejected item must not be copied automatically later.

Before uploading, persist `pending-transfer` with the intended destination path. After upload, verify destination bytes/checksum where supported (otherwise read back and compare original bytes), then persist `transferred` with the destination ID. If interrupted between upload and history save, reconcile the intended destination before retrying. Do not count unverified uploads as success. If history cannot be saved, stop further transfers and report the uncertainty; do not silently lose decisions or advance source boundaries.

Use stable destination names incorporating an item identifier to avoid same-name overwrites; follow confirmed folder organisation and retain the original name in history. Reuse destination checksums and prior history for cross-source duplicate detection. Matching names or equal sizes alone do not establish a duplicate. If byte comparison is unavailable and a likely duplicate cannot be resolved, use suspense. Never overwrite an existing different file.

Persist a per-source successful search boundary only after all pages and candidates for that window are recorded, including failed and suspense items. Failed items remain retryable independently of the boundary. A failed/incomplete source keeps its previous boundary; report the run as partial. On the next run include the overlap and unresolved failures, even if the scheduler was offline for several intervals. Never advance a failed source just because other sources succeeded.

Do not assume a cloud connector offers atomic locks or appends. Configure one active task per plan. If a run is already active, do not start a second transfer pass; report/retry later. Use conditional writes or a lease only when the provider actually supports them. If the host cannot prevent overlapping runs or history cannot be safely reconciled, require serial/manual execution rather than promising exactly-once transfers.

## Review decisions

Suspense holds metadata and source links, not an uploaded copy of the uncertain invoice in the target invoice folders. Use the persistent run output as the review list. Keep source references retrievable; if a source file expires or becomes inaccessible, report it and ask for renewed access rather than inventing a copy.

Record `transfer` or `do not transfer` against stable item IDs. A refusal becomes `rejected`, leaving the source unchanged. An approval supplies any missing company/date/destination before transfer, then uses the same pending-transfer/upload/verify/history sequence. If a failed approved transfer is retried, preserve its approval only for the same source version and confirmed destination. Do not interpret silence, a scheduler retry or ambiguous item numbering as approval. Reload history before applying a reply to avoid overwriting a later decision.
