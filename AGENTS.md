# Bonsen AI plugins

The Bonsen Finance plugin (`bonsen-finance`) runs finance workflows as plain skills and subagents. It has no backend, no login and no UI. Composio is the one required connector.

- Start with the `setup` skill. It checks Composio, asks which storage and accounting apps the user uses (no provider is a default), connects them through it, and saves `.finance/<entity>/settings.json`. Each company or client is one entity with its own folder.
- Every read or write in the user's apps goes through Composio (see the `composio` skill). Never use a direct connector for the same app, even if one is installed, unless the user says so in the conversation. The one exception is SharePoint file downloads, which may fall back to the Microsoft 365 connector when it is already enabled (see the `composio` skill).
- Never write to an accounting app, or anywhere else, without the user's yes in this conversation. A write to the accounting app is a saved proposal first, then an approval in the log, then the write (`skills/setup/references/state.md`).
- Users see "Bonsen Finance plugin", never "marketplace". Keep the repo name and the required manifest file names.

## Working in this repo

- Skills live once, in `skills/<skill>/SKILL.md`, as plain Markdown with nothing host-specific. `agents/` holds optional Claude subagents.
- One skill per workflow, not per step. A workflow's steps are modes: one file each in `references/`, chosen by a short table in `SKILL.md`, so the model reads only the mode it runs. Add a mode before you add a skill.
- Skills never name the publisher, a person, a company or its data. Keep them general for any country, accounting app and model provider. A company's own rules, rates and methods live in its profile in the user's work folder (`skills/setup/references/profile.md`), never in this repo.
- A model never does arithmetic on money, and never retypes or sums figures. Every calculation and every parse is a script in `engine/`: JSON or files in, JSON or files out, with no knowledge of the host, the apps or the model. Python 3 standard library plus pinned packages only, with tests on made-up data in `tests/` (`python3 -m unittest discover -s tests`). Never commit a real statement, invoice or client file.
- No country's rule is written in a script or a skill. A rate, a threshold, a code or a due date is a row in a table in `engine/packs/<country>/`, with `as_of`, `sources` and a note that it must be confirmed. A company can replace any table in its profile. When a rule changes, change the table and its date, not the code.
- `close-month` is the control skill: `engine/close/close_checklist.json` lists the month's tasks, their order and what each waits for. A new mode that the month needs gets a row there, and records its status as `<skill>.<mode>`.
- This plugin never moves money, never files on a government portal and never signs. A skill that reaches such a step gives the person the figures and stops.
- A skill finds scripts only in its own `scripts/` folder. List each engine script and the skills that run it in `engine/modules.json`; the build copies it there. Never edit a file in `skills/<skill>/scripts/` by hand.
- The shapes of the work folder's files are JSON Schemas in `schemas/`. Change the schema, the script and the tests together.
- `plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate the rest and the script copies, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `skills/`, `agents/` or `assets/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
- Don't add an MCP server to the plugin. Composio is the user's own connector.
- Extraction and verification run on small models, whatever the provider. Use the provider's smallest tier first (for example Haiku in Claude, Luna in OpenAI, Flash-Lite in Gemini). Use one tier up (Sonnet, Terra, Flash) only for a retry. Never use the provider's largest model (Opus, Sol, Pro). The rule must work on any provider and any plan: name tiers, not version numbers. Write the rule in skills in this general form, with provider names only as examples.
- Claude reads the model from the agent frontmatter: keep `model: haiku` in `agents/extractor.md` and `agents/verifier.md`, never `opus` or `inherit`. Other hosts pick the model from the skill text.
