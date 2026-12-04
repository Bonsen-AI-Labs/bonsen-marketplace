# Bonsen AI plugins

The Bonsen Finance plugin (`bonsen-finance`) prepares invoices for connected Bonsen review or for browser-local review. Zoho Books, Xero and QuickBooks are supported only through exported CSV or Excel files.

- Start with the `setup` skill and establish the mode before connector calls. Connected setup checks one item at a time and uses an invite-only Bonsen account.
- Local extraction hands off a v2 bundle and keeps the Bonsen invoice and Zoho Books connectors out of the flow. Format and validate against the generated contract in the invoice SOP skill.
- Never connect to or write to Zoho Books, Xero or QuickBooks. There is no Zoho connector.
- Users see "Bonsen Finance plugin", never "marketplace". Keep the repo name and the required manifest file names.

## Working in this repo

- One shared core, a thin adapter per host. Skills live once, in `skills/<skill>/SKILL.md`, as plain Markdown with nothing host-specific. `agents/` holds optional Claude subagents.
- `plugin.src.json` and `hosts.json` are the only files you edit for manifests, `docs/install.md` and the install prompts. Run `node scripts/build-manifests.mjs` to regenerate every other manifest, `docs/install.md` and the build stamp in `invoice-sop/SKILL.md`, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever a file a host installs changes (skills, agents, manifests, the exporter). CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
- Regenerate the pinned local JSON schema, validator and results CLI with `node scripts/build-local-contract.mjs <platform-checkout>` before rebuilding manifests when the platform contract changes. Run `node --test scripts/*.test.mjs`.
