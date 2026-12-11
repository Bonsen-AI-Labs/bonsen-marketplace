# Hosted extract contract

`workflows.json` describes capabilities and stable acceptance IDs. Logical apps derive from distinct `permissions[].app` values. Input ids, types, required flags and supported constraints are runner data; their English descriptions are help text. The declaration grants no access and implements no host runtime.

This contract follows the [companion design at 1956841](https://github.com/Bonsen-AI-Labs/bonsen-agents/blob/195684199e8f49f8d411aa829988c743c7decea6/docs/marketplace-proposal.md). Only `ap-bills extract` is enabled in S2 metadata. The host must enforce its own extraction-only ceiling.

## Startup and resource scope

Before any model or business-app call, the host requires `review.format = app`, an existing authorised Composio workbook, a verified preconnected session, active same-user account bindings and exact trusted company/resource grants. Reject `sheet`, `file`, `inline`, unknown or missing formats, missing workbook and absent or ambiguous access. Stop for the operator without native-artifact, local-file, inline, account or connector fallback.

The host injects `hosted.instructions` before shared skill startup and supplies the verified preconnected fact only after trusted checks succeed. That verified session satisfies the shared Composio startup check even when `COMPOSIO_MANAGE_CONNECTIONS` is withheld. A prompt assertion alone is insufficient. Missing or expired access stops for the operator; agents never initiate connections or demand management tools. Connection management stays unavailable.

Review reads permit tab enumeration and lookup across all tabs of exactly the authorised workbook, including prior-month tabs for the pinned extract step 3 dedup rule. A File match can identify a processed input without local results. Reconstruct and validate its record from applicable row evidence before skipping. A name match alone cannot prove that reconstruction is valid. Reads grant no access to another workbook/company. Writes remain restricted to the authorised month and Accounts tabs, including required validation/dropdown operations; prior tabs are read-only.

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

The offline validator checks schema shape, typed input declarations, exact required extract IDs, disabled states, permission ceilings, paths/reference order and script ownership/copies. It rejects unknown criterion IDs and unknown fields, including competing predicate/evidence selectors and duplicate app lists. It does not execute the host checks above or interpret descriptions.

`tests/fixtures/hosted-extract-contract.json` is made-up seed data. Contract tests verify its settings shape, app format, withheld management tool, same-workbook tab/grant layout and a prior-tab File match with no local record. Its minimal prior row deliberately lacks full extraction fields: it is a matching seed, not a completed validated invoice record. The future host tests must provide full pinned row evidence for successful reconstruction and also prove that insufficient row evidence cannot complete. No fixture here claims a runtime preflight pass, completed dedup, or real access.

Agents PR #10 must turn these cases into executable offline acceptance tests with fake model/Composio, before claiming S2 proof:

1. Seed app settings, an existing workbook and verified preconnected grants; startup succeeds with management tools absent. Parameterise unsupported/missing formats, unverified/expired access, missing workbook and missing grants. Assert zero model/business-app calls and no fallback/management attempts on failure.
2. With no local record, find a matching File row on a prior-month tab in the authorised workbook. Reconstruct/validate it using complete row evidence, with zero download/extraction/delegation and no prior-tab write. Separately prove incomplete reconstruction evidence prevents completion.
3. Deny other-workbook/company lookup and writes outside the month/Accounts tabs, including every member of a mixed forbidden batch before any call is forwarded.
4. Reject unknown/unsupported/missing/duplicate criterion IDs and unsupported evidence variants; prove prose edits do not change checks. Require new-work evidence only on new inputs and derive skip-only applicability in the host. Prove correct status for decided, undecided, failed and genuine approval-wait paths.

Live connected-account/resource proof and real sheet writes remain separate, explicitly authorised work. No live connectors or credentials are used here.
