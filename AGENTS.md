# Bonsen AI plugins

The Bonsen Finance plugin (`bonsen-finance`) runs finance workflows as plain skills and subagents. It has no backend, no login and no UI. Composio is the one required connector.

- Start with the `setup` skill. It checks Composio, asks which storage and accounting apps the user uses (no provider is a default), connects them through it, and saves `.finance/settings.json`.
- Every read or write in the user's apps goes through Composio (see the `composio` skill). Never use a direct connector for the same app, even if one is installed, unless the user says so in the conversation. The one exception is SharePoint file downloads, which may fall back to the Microsoft 365 connector when it is already enabled (see the `composio` skill).
- Never write to an accounting app, or anywhere else, without the user's yes in this conversation.
- Users see "Bonsen Finance plugin", never "marketplace". Keep the repo name and the required manifest file names.

## Working in this repo

- Skills live once, in `skills/<skill>/SKILL.md`, as plain Markdown with nothing host-specific. `agents/` holds optional Claude subagents.
- Skills never name the publisher, a person, a company or its data. Keep them general for any country, accounting app and model provider.
- A skill may ship a script in `skills/<skill>/scripts/` when the work must be exact, like converting bank statements. Python 3 standard library plus pinned packages only, with tests on made-up data in `tests/` (`python3 -m unittest discover -s tests`). Never commit a real statement, invoice or client file.
- `plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate the rest, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `skills/`, `agents/` or `assets/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
- Don't add an MCP server to the plugin. Composio is the user's own connector.
- Extraction and verification run on small models, whatever the provider. Use the provider's smallest tier first (for example Haiku in Claude, Luna in OpenAI, Flash-Lite in Gemini). Use one tier up (Sonnet, Terra, Flash) only for a retry. Never use the provider's largest model (Opus, Sol, Pro). The rule must work on any provider and any plan: name tiers, not version numbers. Write the rule in skills in this general form, with provider names only as examples.
- Claude reads the model from the agent frontmatter: keep `model: haiku` in `agents/extractor.md` and `agents/verifier.md`, never `opus` or `inherit`. Other hosts pick the model from the skill text.
