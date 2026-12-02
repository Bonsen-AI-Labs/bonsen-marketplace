# Bonsen AI plugins

The `bonsen-finance` plugin extracts invoices from SharePoint for Bonsen review and Zoho Books.

- Start with the `setup` skill. Complete one checklist item at a time to connect the required services and verify access to the SharePoint invoice folder.
- Extraction requires an invite-only Bonsen account. If the `invoice` connector refuses the sign-in, the user needs an invite from their company's Bonsen admin.
- Never write to Zoho Books without the user's yes in this conversation.

## Working in this repo

- Skills live once, in `plugins/<name>/skills/<skill>/SKILL.md`. Subagents in `plugins/<name>/agents/` are for Claude only.
- `plugins/<name>/plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate every other manifest and the build stamp in `invoice-sop/SKILL.md`, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `plugins/<name>/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
