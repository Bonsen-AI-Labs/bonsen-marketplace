# Bonsen AI plugins

The `bonsen-finance` plugin extracts vendor invoices for review. With a Bonsen account they come from SharePoint, are reviewed at platform.bonsen.ai/invoice and can be pushed to Zoho Books. Without one they come from the user's own files, are reviewed in the browser at platform.bonsen.ai/invoice/local, and nothing is stored by Bonsen. Either way they export as Zoho Books, Xero, QuickBooks, CSV or Excel files.

- Start with the `setup` skill. It asks whether the user has a Bonsen account, then completes one checklist item at a time.
- A Bonsen account is optional and invite only. If the `invoice` connector refuses the sign-in, offer local mode, or an invite from their company's Bonsen admin.
- Never write to Zoho Books without the user's yes in this conversation.

## Working in this repo

- Skills live once, in `plugins/<name>/skills/<skill>/SKILL.md`. Subagents in `plugins/<name>/agents/` are for Claude only.
- `plugins/<name>/plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate every other manifest and the build stamp in `invoice-sop/SKILL.md`, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `plugins/<name>/` changes. CI fails otherwise.
- `plugins/bonsen-finance/scripts/bonsen-export.mjs` and `skills/invoice-sop/references/schema_v2.json` are copied from bonsen-platform: there, `npm run build:export -w @bonsen/shared` writes `web/shared/dist/bonsen-export.mjs`, and the schema is `tests/cases/schema_v2.json`. Never edit the copies.
- No symlinks. GitHub-based installers don't reliably follow them.
