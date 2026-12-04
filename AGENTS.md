# Bonsen AI plugins

The `bonsen-finance` plugin prepares invoices for connected Bonsen review and Zoho Books or for browser-local review.

- Start with the `setup` skill and establish the mode before connector calls. Connected setup checks one item at a time and uses an invite-only Bonsen account.
- Local extraction hands off a v2 bundle and keeps the Bonsen invoice and Zoho Books connectors out of the flow. Format and validate against the generated contract in the invoice SOP skill.
- Never write to Zoho Books without the user's yes in this conversation.

## Working in this repo

- Skills live once, in `plugins/<name>/skills/<skill>/SKILL.md`. Subagents in `plugins/<name>/agents/` are for Claude only.
- `plugins/<name>/plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate every other manifest and the build stamp in `invoice-sop/SKILL.md`, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `plugins/<name>/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
- Regenerate the pinned local JSON schema, validator and results CLI with `node scripts/build-local-contract.mjs <platform-checkout>` before rebuilding manifests when the platform contract changes. Run the validator tests described in the README.
