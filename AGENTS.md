# Bonsen AI plugins

The Bonsen Finance plugin (`bonsen-finance`) runs finance workflows as plain skills and subagents. It has no backend, no login and no UI. Composio is the one required connector.

- Start with the `setup` skill. It checks Composio, asks which storage and accounting apps the user uses (no provider is a default), connects them through it, and saves `.finance/<entity>/settings.json`. Each company or client is one entity with its own folder.
- Every read or write in the user's apps goes through Composio (see the `ground-rules` skill). Never use a direct connector for the same app, even if one is installed, unless the user says so in the conversation. The one exception is SharePoint file downloads, which may fall back to the Microsoft 365 connector when it is already enabled (see the `ground-rules` skill).
- Never write to an accounting app, or anywhere else, without the user's yes in this conversation. A write to the accounting app is a saved proposal first, then an approval in the log, then the write (`skills/ground-rules/references/work-folder.md`). A run with nobody present only proposes. How an agent host collects approvals is the host's business, not this plugin's.
- Users see "Bonsen Finance plugin", never "marketplace". Keep the repo name and the required manifest file names.

## Working in this repo

- Skills live once, in `skills/<skill>/SKILL.md`, as plain Markdown with nothing host-specific. Rules every skill shares live once, in `ground-rules`.
- Write for current models: say the goal, the limits and the reasons, not every step. Keep what only we know (app facts, company-rule mechanics, hard judgment calls); cut what a capable model already does. A rule a script checks is not explained again in a skill: the skill says to run the script. App facts go in `skills/ground-rules/references/app-<app>.md`, country tax rules in `country-<code>.md`.
- Size limits, checked by `scripts/validate.mjs`: a `SKILL.md` at most 900 words, a reference file at most 1,000 words. No "hosted run" branches in skills: one text serves every run. `agents/` holds optional Claude subagents.
- One skill per workflow, not per step. A workflow's steps are modes: one file each in `references/`, chosen by a short table in `SKILL.md`, so the model reads only the mode it runs. Add a mode before you add a skill.
- Skills never name the publisher, a person, a company or its data. Keep them general for any country, accounting app and model provider. A company's own rules, rates and methods live in its profile in the user's work folder (`skills/ground-rules/references/work-folder.md`), never in this repo.
- A model never does arithmetic on money, and never retypes or sums figures. Every calculation and every parse is a script in `engine/`: JSON or files in, JSON or files out, with no knowledge of the host, the apps or the model. Python 3 standard library plus pinned packages only, with tests on made-up data in `tests/` (`python3 -m unittest discover -s tests`). Never commit a real statement, invoice or client file.
- A skill finds scripts only in its own `scripts/` folder. List each engine script and the skills that run it in `engine/modules.json`; the build copies it there. Never edit a file in `skills/<skill>/scripts/` by hand.
- The shapes of the work folder's files are JSON Schemas in `schemas/`. Change the schema, the script and the tests together.
- `plugin.src.json` is the only manifest you edit. Run `node scripts/build-manifests.mjs` to regenerate the rest and the script copies, then `node scripts/validate.mjs`.
- Bump the version in `plugin.src.json` whenever anything under `skills/`, `agents/` or `assets/` changes. CI fails otherwise.
- No symlinks. GitHub-based installers don't reliably follow them.
- Don't add an MCP server to the plugin. Composio is the user's own connector.
- Extraction and verification run on small models, whatever the provider. Use the provider's smallest tier first (for example Haiku in Claude, Luna in OpenAI, Flash-Lite in Gemini). Use one tier up (Sonnet, Terra, Flash) only for a retry. Never use the provider's largest model (Opus, Sol, Pro). The rule must work on any provider and any plan: name tiers, not version numbers. Write the rule in skills in this general form, with provider names only as examples.
- Claude reads the model from the agent frontmatter: keep `model: haiku` in `agents/extractor.md` and `agents/verifier.md`, never `opus` or `inherit`. Other hosts pick the model from the skill text.
