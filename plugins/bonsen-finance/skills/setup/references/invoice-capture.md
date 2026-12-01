# Invoice capture setup

Use the setup skill's conversation style: one opening checklist, one question or action at a time, short context and bold clickable action links. Capture collects original invoices into cloud storage; extraction reads those stored files later. Do not require Zoho Books, GSTIN, SharePoint or the invoice backend for capture alone. Do not write capture settings or invoices into Bonsen's database.

Opening checklist:

- [ ] Company names
- [ ] Invoice sources and scope
- [ ] Source connections and file access
- [ ] Cloud destination and folder structure
- [ ] Destination read and write access
- [ ] Capture rules and first search period
- [ ] Schedule
- [ ] Completion notification

Keep individual companies, sources, access checks and scheduling choices as separate prompts within those items. Read the [capture plan contract](../../run-invoice-capture/references/capture-plan.md) before saving the plan or creating a scheduled task.

## 1. Companies

Ask: "Which company or companies should I collect invoices for? This helps filter messages and avoid unrelated invoices." Then ask about aliases or billing email addresses only where needed to distinguish the companies. Offer names already known from this conversation for confirmation. Do not infer a company from a sender alone or require tax identifiers for capture. Keep a separate destination mapping for each company.

## 2. Sources

Ask: "Where do your invoices arrive? Choose the services you use, such as email, Drive, Slack or Notion." Allow multiple services and other providers. Do not require a fixed stack.

For each service selected, ask one scope question: which account and inbox/folder, Drive folder, Slack channels, or Notion pages/databases should be searched? Split account and location into separate prompts when either is unknown. Ask about useful sender filters only if needed; restrict searches to the agreed scope. Do not silently search every mailbox, channel or workspace. A linked file needs access to the actual file provider as well as the message/page.

## 3. Source access

Discover the host's available connectors and tools for the chosen services. Connect only what is needed, one service at a time; use a real connection URL when supplied, otherwise the host's known settings path. Never invent connector tools or promise that a read-only search connector can download files.

For each source, verify account identity where supported, list/search within its chosen scope, and retrieve one representative invoice attachment or file as original bytes. A search result or snippet alone does not prove file access. Do not copy invoices yet. Do not mark the source verified if a permission error or unsupported attachment download remains. If the source is empty, distinguish successful listing from untested file retrieval and ask for an accessible sample before enabling automatic transfers from that source. Offer to leave an unavailable source out; record that choice rather than silently omitting it.

## 4. Destination and structure

Ask: "Where should collected invoices be stored? Choose a cloud folder your team uses." Accept one destination or company-specific roots. If extraction's folder is already known, suggest reusing it and its saved layout; do not change extraction settings. If not known, ask for an existing invoice folder link rather than requiring the invoice backend just to discover one.

If the root already contains a capture plan, read it and reuse its plan ID, source IDs, history and existing task; ask only about missing or changed choices. Do not replace a different plan or reset search boundaries.

List the chosen root and enough sub-folders to understand its actual structure. Suggest that structure with a real example and ask whether to use it. If it is empty or has no clear structure, suggest `Company / YYYY-MM / Vendor` (omit Company for a single-company root). Confirm the invoice-date rule, financial-year start where applicable, and company-to-root mapping one question at a time. Missing or ambiguous company, date or destination goes to suspense, rather than guessing the current month. Use existing folder names and conventions; do not reorganise old files.

## 5. Destination access

The destination connector must support reading files and capture history, creating the agreed sub-folders, and uploading original invoice bytes. It must also support writing the capture plan and run records. Read-only access is insufficient. Check each company root. Verify using the same account that scheduled runs will use.

Explain that setup will create a small capture configuration folder, then confirm the proposed destination and layout before writes. Create `.bonsen-capture` under the confirmed root (or another agreed name if the provider forbids it), upload a uniquely named harmless text probe, read it back and compare its contents. Delete only that probe if deletion is supported; otherwise retain it in the configuration folder and exclude it from capture. Also verify folder creation needed by the layout. A permissions listing alone is not proof of working uploads. Do not delete or modify existing invoices.

If needed tools are missing, explain the missing capability and ask to connect a provider with file uploads, or use another destination. Pause the affected item; never claim capture is ready on read-only connectors.

## 6. Capture plan

Confirm these choices one at a time, reusing known answers:

- The initial search period. Suggest the last 7 days; allow a historical start date. Later runs search from the last successfully searched boundary with an overlap, so delayed messages and retries can be checked safely.
- Automatic copies of clearly identified invoices for the selected companies, within the agreed sources and destinations. Keep originals intact. Uncertain documents, company matches, destinations or duplicate conflicts remain in suspense until the user decides. Do not mark source messages read, move them, or post replies.
- The existing [Bonsen dashboard](https://platform.bonsen.ai) is a navigation link. This workflow does not create dashboard review records; suspense decisions happen by replying in chat. Do not describe capture as extraction or suggest the extraction review page for these files.

Show a concise plan summary (companies, scoped sources, destination/layout and period) and ask: "Use these rules to copy matching invoices and keep uncertain files for your review?" On yes, write and read back `plan.json` under the configuration folder, following the contract. Store no secrets. Save configuration even if the user chooses manual runs only. Setup does not start an initial capture unless requested.

## 7. Schedule

Ask: "How often should I gather invoices? Weekly is a good starting point." Offer **Weekly (recommended)**, **Daily**, **Choose another frequency**, or **Manual only**. For a chosen frequency, ask the day/time and timezone separately when not already known. Support the user's chosen cadence only when the host scheduler can represent it accurately.

Discover scheduler support and whether scheduled tasks can use the selected connectors, download/upload files, read the cloud plan/history and produce a persistent result the user can reply to. Interactive access alone does not prove scheduled access. Do not create a recurring reminder and call it automated capture. If unavailable or unverified, explain that limitation, retain the manual plan and provide `/run-invoice-capture`; label scheduling as unavailable or unverified, not complete. If an existing task must be stopped, follow the manual-only transition below even when scheduler access is unavailable; do not assume saving a preference cancelled it. The user may decline automatic runs.

## 8. Notification and activation

For manual-only capture, stop existing automation before confirming the change:

1. Save `schedule.status` as `manual` and read the plan back. Preserve the existing task ID and history. This blocks queued runs through the execution guard; changing this value alone does not cancel the scheduler task.
2. If a task ID exists, use the host scheduler to disable or delete that task, then read its state to verify it is disabled or absent. Cancel queued/running executions where supported; an in-progress run must recheck the plan before its next upload. Never delete unrelated tasks. A task already verified disabled or absent needs no repeated cancellation.
3. If saving/read-back or scheduler cancellation/verification fails, still attempt the other stop action and report exactly what remains active or unverified, with the task link/ID and the next action. Retain the task ID and error for retry. Do not mark scheduling skipped or report manual-only success until both the saved manual state and the stopped task are verified. If an upload was already in flight, reconcile its result and report it; do not promise that cancelling can undo a completed transfer.
4. With no existing task, a saved and verified manual plan is enough. After successful stopping, mark scheduling skipped and finish with the manual command and plan link; results will appear in chat.

Otherwise continue below.

Ask: "How should I notify you when capture finishes?" Offer only supported channels: the host's task notification or an email to the user's verified address. Include **No notification** if they decline. Do not send to anyone else. Ensure there is a persistent task result/chat link for suspense replies; if a scheduler cannot support interactive follow-up, offer manual capture instead. An email notification should link back to that result, rather than promising that email replies can be processed.

Before activation, show the exact cadence/timezone, notification choice and destination in a short summary; ask to create the task. Use the scheduler's actual API and include a self-contained instruction: run `/run-invoice-capture` explicitly in scheduled mode with the invoking task ID, verified plan URI, destination connector/account and history root; read the plan and previous run records first; preserve suspense and rejected decisions; copy only confident matches; never write to the database, extract or push to Zoho; report success, suspense and failures and send the chosen notification. Before creating or updating the task, save and verify `schedule.status` as `pending`. After creation/update succeeds, put its actual returned task ID in the saved task instructions (or verify the host supplies it at execution); do not leave a placeholder. Save its returned task ID, chosen details and `schedule.status` as `active`, read the plan back, and verify the saved task. Scheduled runs must remain blocked until that activation succeeds. If task creation succeeds but saving its ID fails, report the existing task ID and repair that record before retrying creation. Reuse/update a known task instead of creating duplicates.

Finish with one line stating **scheduled**, **manual only**, or **blocked**, and the next action. Show **[Open invoice folder](<verified destination URL>)** and **[Open Bonsen dashboard](https://platform.bonsen.ai)** as separate highlighted links. Do not claim a live run has succeeded during setup.
