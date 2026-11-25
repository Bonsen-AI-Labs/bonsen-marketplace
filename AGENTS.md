# Bonsen AI plugins

These plugins run Bonsen's finance workflows through the user's Bonsen account. Today that is `bonsen-finance`: vendor invoices from SharePoint, reviewed at platform.bonsen.ai/invoice, pushed to Zoho Books.

- Start with the `setup` skill. It checks the connectors and the SharePoint folder.
- A Bonsen account is required and is invite only. If the `invoice` connector refuses the sign-in, the user needs an invite from their company's Bonsen admin.
- Never write to Zoho Books without the user's yes in this conversation.

## Working in this repo

- Skills live once, in `plugins/<name>/skills/<skill>/SKILL.md`. Subagents in `plugins/<name>/agents/` are for Claude only.
- `plugins/<name>/plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate every other manifest and the build stamp in `invoice-sop/SKILL.md`, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `plugins/<name>/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
