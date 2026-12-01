# Bonsen AI plugins

These plugins run Bonsen's finance workflows through the user's connected services. `bonsen-finance` supports invoice capture from user-selected sources into cloud folders, and invoice extraction from SharePoint for Bonsen review and Zoho Books.

- Start with the `setup` skill. Choose capture, extraction, or both, then complete one checklist item at a time. Capture needs source read/download and destination read/write access; extraction checks its connectors and SharePoint folder.
- Extraction requires an invite-only Bonsen account. Capture alone uses the selected service connectors without the invoice backend. If the `invoice` connector refuses the sign-in, the user needs an invite from their company's Bonsen admin.
- Capture stores its plan/history in the confirmed cloud destination, not the database. Uncertain files remain in suspense until the user decides in chat. Use the existing Bonsen dashboard link; no new review UI is implemented here.
- Never write to Zoho Books without the user's yes in this conversation.

## Working in this repo

- Skills live once, in `plugins/<name>/skills/<skill>/SKILL.md`. Subagents in `plugins/<name>/agents/` are for Claude only.
- `plugins/<name>/plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate every other manifest and the build stamp in `invoice-sop/SKILL.md`, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `plugins/<name>/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
