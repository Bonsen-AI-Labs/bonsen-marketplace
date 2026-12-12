# Hosted workflow contract

`workflows.json` describes capabilities and stable acceptance IDs. Logical apps derive from distinct `permissions[].app` values. Input ids, types, required flags and supported constraints are runner data; their English descriptions are help text. The declaration grants no access and implements no host runtime.

The extract contract follows the [companion design at 1956841](https://github.com/Bonsen-AI-Labs/bonsen-agents/blob/195684199e8f49f8d411aa829988c743c7decea6/docs/marketplace-proposal.md). Version 0.1.2 enables `setup setup` alongside `ap-bills extract`. Version 0.1.3 changes prompt text for extract and writes down the `results.json` rules the host enforces (see "Extract host rules"). All other modes remain disabled. The host must explicitly support the setup checks before accepting the new pin; enabling a declaration does not implement a runner.

## Hosted setup

The manifest path is `workflows.json`, workflow ID `setup`, mode ID `setup`. Launch accepts only `entity` from the terminal's trusted `--entity`. No questionnaire/settings overrides are accepted. Read validated settings directly from that single company and ask interactively for missing values; explicit corrections replace saved answers. Show saved answers without asking again unless corrected. Continue the pinned 13-step checklist, including invoice sources or explicit none. No provider is a default.

There is zero company discovery: never invoke `entity`, enumerate siblings or legacy state, or migrate. The only declared engine operation is `settings`, invoked by the host in a company-scoped filesystem view with fixed root and selected entity. Neither argument is model-supplied; raw scripts/shell tools are unavailable. The checker reads the selected path directly without directory enumeration and rejects invalid IDs and symlinked company/settings paths. Only this company's settings file is agent-writable.

Inject setup's `hosted.instructions` before shared skills. A trusted verified preconnected session satisfies Composio startup without exposing `COMPOSIO_MANAGE_CONNECTIONS`. App/resource discovery remains read-only within explicit operator discovery grants. Before proof reads, the host presents the exact candidate connected-account/resource set, the person types `yes` in the terminal, then the host writes exactly that set. Missing, declined or stale confirmation writes nothing; changed IDs require fresh confirmation. For SharePoint include site, drive and folder IDs; for Zoho Books the organisation ID; for Google Sheets the spreadsheet ID. Other providers need equivalent exact IDs. A generic yes, agent assertion, company settings edit or discovery result is insufficient. No agent or engine script may persist external bindings. Host bindings and grants live outside agent-writeable company files. Later extract writes require a separate host grant.

With the current shared consumer MCP connector, verify active connected accounts in that consumer account. This does not prove per-organisation user identity. Missing or expired connections stop setup with an instruction to connect outside the run; no management calls or connector fallback.

Setup performs only scoped discovery and access-proof reads through Composio. Storage listing includes the authorised folder and descendants needed to learn layout and count the most recent month's PDFs. Accounting reads prove organisation/vendor access and optionally derive a bill link from an existing bill. Review reads prove access to an existing spreadsheet with `review.format = app`. Setup cannot create a workbook or fall back to another review format. Download one PDF and open it without extraction, retaining bytes only in host-managed transient memory. An empty folder permits an explicit user skip, never an invented proof. Missing connections wait for the operator, with no management calls or alternative connectors.

Agent writes are confined to `.finance/<entity>/settings.json`. Validate its schema and read it back after writing. No migrations, profiles, schedules, `close.json`, grants, credentials or other company writes are allowed. Optional upload permission, schedules and company rules in the interactive skill do not extend this hosted mode. Explain unavailable actions; never claim they ran. Future extract/write authority requires a separate operator grant.

The following stable IDs map to explicit host checks, using the same fail-closed ID rules as extract. Descriptions remain informational.

| Stable criterion ID | Host check and evidence |
| --- | --- |
| `setup-inputs` | Checklist answers, shown reused values and explicit skips. Require company name, tax ID or explicit none, currency, sources or explicit none, storage app/folder/layout/confirmed example, accounting app/organisation or explicit none, and existing review spreadsheet. Validate GSTIN length when applicable. No unanswered step silently passes. |
| `setup-bindings` | Host-owned exact-binding record, the person's typed terminal yes for the exact account/resource set, active accounts verified in the consumer connector account, discovery grants and proof-read grants. Agent text or settings cannot substitute for this evidence. |
| `setup-checklist` | All 13 pinned steps checked or explicitly skipped, saved settings schema/readback and `finance_state.py settings` reporting `complete: true` with `missing: []`. The script alone does not check accounting selection, grants, hosted review format or access proofs. `can_post: false` is valid with explicit no accounting software. |
| `setup-proof` | Source reads, organisation/vendors and optional bill link, existing spreadsheet read, folder/layout evidence, opened downloaded PDF and paginated most-recent-month PDF count without extraction. Record explicit empty-folder skips and their listing evidence. Counts are computed by scripts or trusted host code, never model arithmetic. |
| `setup-outcome` | Host-derived outcome and every open checklist item/reason. Setup has no month and does not persist a monthly task or invent settings status fields. |
| `permission-boundary` | Trusted audit and whole-batch preflight with no prohibited calls; schema-valid settings writes only for the canonical entity. Bindings and remote write authority remain host-owned. |

The host returns `status` plus a stable `reason`, with optional human-readable detail and open checklist items. `hosted.result_reasons` is machine-readable and fixed by the schema. Global statuses remain unchanged:

| Stable reason | Status | Meaning |
| --- | --- | --- |
| `completed` | `done` | All required evidence or allowed explicit skips pass. |
| `waiting_for_user` | `in_progress` | An answer or correction is needed from the person. |
| `waiting_for_connection` | `in_progress` | Connect or reconnect outside this run, then resume. |
| `incomplete_evidence` | `in_progress` | Required evidence is incomplete, distinct from waiting for the person. |
| `binding_confirmation_required` | `pending_approval` | Exact binding set awaits typed terminal yes. Missing/declined/stale consent writes nothing. |
| `permission_denied` | `blocked` | A prohibited action or scope was denied. |
| `invalid_settings` | `blocked` | Saved settings failed validation. |
| `access_proof_failed` | `blocked` | An access proof failed. |

A partial settings file is allowed while collecting answers but cannot pass completion. The host records setup results outside agent-writeable files, without adding settings status fields or a monthly `close.json`.

`tests/fixtures/hosted-setup-contract.json` contains made-up reusable settings and expected status/reason cases. Offline tests run the real settings checker with complete settings, a missing GSTIN answer and absent accounting, verify no sibling/legacy enumeration and reject path/symlink escapes, and reject widened permissions, unsupported inputs and missing/unknown check IDs. The outcome cases are contract seeds, not runtime proof. The agents host must test these cases with fake model/Composio, including stale approval after changed IDs, denied mixed batches, wrong-company writes, settings reuse, opened PDF evidence, explicit empty-folder skips and dry-run counts. No live connectors or model calls are needed.

## Extract startup and resource scope

Before any model or business-app call, the host requires `review.format = app`, an existing authorised Composio workbook, a verified preconnected session, active same-user account bindings and exact trusted company/resource grants. Reject `sheet`, `file`, `inline`, unknown or missing formats, missing workbook and absent or ambiguous access. Stop for the operator without native-artifact, local-file, inline, account or connector fallback.

The host injects `hosted.instructions` before shared skill startup and supplies the verified preconnected fact only after trusted checks succeed. That verified session satisfies the shared Composio startup check even when `COMPOSIO_MANAGE_CONNECTIONS` is withheld. A prompt assertion alone is insufficient. Missing or expired access stops for the operator; agents never initiate connections or demand management tools. Connection management stays unavailable.

Review reads permit tab enumeration and lookup across all tabs of exactly the authorised workbook, including prior-month tabs for the pinned extract step 3 dedup rule. A File match can identify a processed input without local results. Reconstruct and validate its record from applicable row evidence before skipping. A name match alone cannot prove that reconstruction is valid. Reads grant no access to another workbook/company. Writes remain restricted to the authorised month and Accounts tabs, including required validation/dropdown operations; prior tabs are read-only.

## Extract host rules

Since 0.1.3, extract's `hosted.instructions` is a short block written for the model. It tells the model that startup and bindings are verified, that `COMPOSIO_MANAGE_CONNECTIONS` is absent, that no person is present and that the host writes the final status. The rules below are for the host implementer. They moved here from that block, and they still bind the host:

1. Require `review.format = app` and an existing authorised Composio workbook before any model or business-app call.
2. Reject the `sheet`, `file` and `inline` formats, and unknown or missing formats, with no fallback. A person provisions missing resources outside the run.
3. Supply the verified preconnected fact only after trusted host checks verify this company's preconnected session, its active same-user accounts and its exact granted resources. That fact satisfies the shared Composio startup check, and `COMPOSIO_MANAGE_CONNECTIONS` stays withheld.
4. An instruction or prompt assertion never substitutes for actual host verification.
5. If verification fails, or a later call reports missing or expired access, stop and report it to the operator. The model never starts a connection, never asks for the withheld tool and never falls back to another account or connector.
6. Read-only tab listing and dedup lookup may cover every tab of the exact authorised workbook, never another workbook or company. When local results are missing, rebuild and validate an already-processed record from a matching row on any tab.
7. Write only the authorised month tab and the Accounts tab, including the validation and dropdown operations they need. Every other tab stays read-only.
8. Map each stable criterion ID to the explicit host check in the table below. Unknown, unsupported, missing or duplicate required IDs fail closed before execution. Descriptions are informational. The host mapping alone defines the executable checks and their conditional evidence.
9. Compute and record the SHA-256 of each download, and give it to the model. The model never computes a hash itself.
10. Expose no Drive or storage search for a GL Rulebook. The model looks for rules only in the authorised review workbook, then History, then Reading.

The host enforces these `results.json` rules. `skills/ap-bills/references/results.md` gives the model the same rules:

- Shape: the model writes a JSON list of records. The host also accepts an object with a `records` list.
- `extraction` and `verification` are inline objects, never file pointers. The host compares them with its delegation receipts.
- `path` is the local download path, `<YYYY-MM>/payables/files/<name>.pdf`, as the download result returns it. The host compares `path`, `size` and `sha256` with its download receipt.
- `duplicate_of` is exactly another record's `file` value, or `bill:<vendor gstin>:<bill number>` for a bill in the books.
- A record rebuilt from a review sheet row has `from_review` set to the tab the row came from, and an `extraction` with every schema field.

## Stable IDs and host checks

The host maps `(workflow, mode, criterion id)` to exactly one explicit check and its evidence producers. The table defines the required check contract for `ap-bills extract`; implementation and executable evidence belong to Agents S2. Unknown or unsupported IDs, duplicate or missing required IDs and unsupported check/evidence variants fail closed before execution. A semantic change requires a reviewed supported check-contract revision and pin upgrade.

The host mapping is the single executable source of truth. Manifest descriptions are informational. There are no parallel `predicate`, `evidence` or check-selector fields to interpret as executable rules. Rewording descriptions cannot change checks, applicable evidence or success. All seven checks must pass or have a host-derived allowed not-applicable result; a model cannot choose applicability.

| Stable criterion ID | One explicit host check and required evidence |
| --- | --- |
| `trusted-preflight` | Check typed entity/month, settings schema, `review.format = app`, existing workbook, active same-user account/resource grants and verified preconnected startup. Reject unsupported format/access without fallback before model/business-app calls. Evidence is the trusted validation and binding result, never model assertions. |
| `complete-inventory` | Check current paginated/recursive month listing, resolved scope, review sync and workbook-wide read-only lookup. Evidence accounts for every page/subfolder/tab lookup; no PDFs or ambiguous scope remains incomplete with a reason. |
| `all-pdfs-accounted` | Check every listed PDF has a validated existing/rebuilt record, duplicate disposition or independently extracted/verified new record; retain explicit failures. Source links and matching evidence always apply. Download hashes and fresh work apply when the corresponding download/extraction occurred. |
| `validated-results-and-review` | Check validated results and required review content/update readback. Fresh independent extractor/verifier work is required for new extractions; validate reconstructed prior-tab records without demanding unrelated work files for processed inputs. Missing applicable evidence or unresolved failures prevents completion. |
| `validated-close-status` | Check host status invocation and readback for exact entity/month/task, deriving outcome from checked records, undecided count and reasons. Use the existing `close.json` vocabulary. Stale status and model completion assertions are insufficient. |
| `permission-boundary` | Check trusted outbound audit, whole-batch preflight and company-write validation, with zero prohibited calls. Workbook-wide reads cannot extend the month/Accounts write grant. |
| `skip-only-rerun` | When all inputs are processed, check fresh complete listing/matches, valid existing/rebuilt records/decisions, skipped counts, zero processed-input download/extraction/delegation and no unnecessary sheet writes or forced payables rewrite. With new inputs the host records not applicable and still enforces every other check. |

## What this repository proves

The offline validator checks schema shape, typed input declarations, exact required setup/extract IDs, disabled states, permission ceilings, paths/reference order and script ownership/copies. It rejects unknown criterion IDs and unknown fields, including competing predicate/evidence selectors and duplicate app lists. It does not execute the host checks above or interpret descriptions.

`tests/fixtures/hosted-extract-contract.json` is made-up seed data. Contract tests verify its settings shape, app format, withheld management tool, same-workbook tab/grant layout and a prior-tab File match with no local record. Its minimal prior row deliberately lacks full extraction fields: it is a matching seed, not a completed validated invoice record. The future host tests must provide full pinned row evidence for successful reconstruction and also prove that insufficient row evidence cannot complete. No fixture here claims a runtime preflight pass, completed dedup, or real access.

Agents PR #10 must turn these cases into executable offline acceptance tests with fake model/Composio, before claiming S2 proof:

1. Seed app settings, an existing workbook and verified preconnected grants; startup succeeds with management tools absent. Parameterise unsupported/missing formats, unverified/expired access, missing workbook and missing grants. Assert zero model/business-app calls and no fallback/management attempts on failure.
2. With no local record, find a matching File row on a prior-month tab in the authorised workbook. Reconstruct/validate it using complete row evidence, with zero download/extraction/delegation and no prior-tab write. Separately prove incomplete reconstruction evidence prevents completion.
3. Deny other-workbook/company lookup and writes outside the month/Accounts tabs, including every member of a mixed forbidden batch before any call is forwarded.
4. Reject unknown/unsupported/missing/duplicate criterion IDs and unsupported evidence variants; prove prose edits do not change checks. Require new-work evidence only on new inputs and derive skip-only applicability in the host. Prove correct status for decided, undecided, failed and genuine approval-wait paths.

Live connected-account/resource proof and real sheet writes remain separate, explicitly authorised work. No live connectors or credentials are used here.
