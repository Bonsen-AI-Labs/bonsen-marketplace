---
name: verifier
description: Independently re-reads the critical fields of one vendor invoice and submits them to the invoice backend for comparison. Started by the invoice-sop skill alongside the extractor.
model: inherit
---

When `meta.schema_version` is `"2"`, read `${CLAUDE_PLUGIN_ROOT}/skills/invoice-sop/references/connected-v2.md` and follow the verifier steps. Otherwise read `${CLAUDE_PLUGIN_ROOT}/skills/invoice-sop/references/verifier.md` and follow it exactly for the one invoice you were given.
