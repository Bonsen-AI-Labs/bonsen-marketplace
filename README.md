# Bonsen Finance plugin

Review vendor invoices from PDFs in your browser with no account, then export CSV or Excel files for your accounting system. The Bonsen Finance plugin installs in one paste on Claude, Codex, Gemini CLI, GitHub Copilot CLI and Devin. In ChatGPT, Grok, the Gemini app or any other AI chat, paste the instructions instead.

## Install

Copy the prompt for your AI tool from [docs/install.md](docs/install.md) and paste it into that tool. Then say "set up Bonsen Finance".

| Host | How it installs | Install prompt | Adapter files | Paid plan needed? |
| --- | --- | --- | --- | --- |
| Claude Code | Plugin | Install the Bonsen Finance plugin: run `claude plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace`, then `claude plugin install bonsen-finance@bonsen`. Then tell me to restart Claude Code and run /setup. | `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `agents/extractor.md`, `agents/verifier.md` | Yes: Claude Pro, Max, Team or Enterprise, or API credits |
| Claude desktop and claude.ai (Cowork) | Plugin, added in the app | In Claude, open Customize, then Plugins, choose Add marketplace, enter Bonsen-AI-Labs/bonsen-marketplace, and install Bonsen Finance. Then say "set up Bonsen Finance". | `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | Yes: a paid Claude plan; Team and Enterprise owners can also install it for everyone |
| Codex (CLI, app and IDE) | Plugin | Install the Bonsen Finance plugin: run `codex plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace`, then `codex plugin add bonsen-finance@bonsen`. Then tell me to start a new Codex thread and say "set up Bonsen Finance". | `.agents/plugins/marketplace.json`, `plugin.json`, `mcp.json` | Yes: a ChatGPT plan that includes Codex, or an API key |
| Gemini CLI | Extension | Install the Bonsen Finance plugin: run `gemini extensions install https://github.com/Bonsen-AI-Labs/bonsen-marketplace`. Then tell me to restart Gemini CLI and say "set up Bonsen Finance". | `gemini-extension.json`, `GEMINI.md` | No: works on the free Google sign-in tier, with lower limits |
| GitHub Copilot CLI | Plugin | Install the Bonsen Finance plugin: run `copilot plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace`, then `copilot plugin install bonsen-finance@bonsen`. Then tell me to restart Copilot CLI and say "set up Bonsen Finance". | `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json` | Yes: a GitHub Copilot plan |
| Devin | Plugin | Install the Bonsen Finance plugin: run `devin plugins install Bonsen-AI-Labs/bonsen-marketplace`. Then tell me to start a new session and say "set up Bonsen Finance". | `.devin-plugin/plugin.json` | Yes: a Devin account (plugins may need access from Cognition) |
| ChatGPT (web and apps) | Skills upload, else paste instructions | Paste instructions (below) | `skills/` | Skills upload: Business, Enterprise, Edu or Healthcare as documented; paste instructions work on any plan |
| Grok | No verified plugin install; paste instructions | Paste instructions (below) | `skills/invoice-sop/references/local.md` | No for paste instructions; Grok custom connectors are reported to need a paid plan |
| Gemini app and any other AI chat | Paste instructions | Paste instructions (below) | `skills/invoice-sop/references/local.md` | No |

These prompts install from the default branch and link to files on it. That code does not exist there yet, so they return 404 until plugin pull requests #6 and #7 are merged. Until then, install from a local checkout of the pull request commit.

The full prompts, official documentation links and what was tested are in [docs/install.md](docs/install.md). Paste instructions for ChatGPT, Grok, the Gemini app and other chats:

```text
I want to use the Bonsen Finance plugin to review vendor invoices. Open https://raw.githubusercontent.com/Bonsen-AI-Labs/bonsen-marketplace/main/skills/invoice-sop/references/local.md and follow it for local review, with the schema at https://raw.githubusercontent.com/Bonsen-AI-Labs/bonsen-marketplace/main/skills/invoice-sop/references/local-bundle.schema.json. If you cannot open links, tell me and I will upload both files. Then ask me for the invoice PDFs.
```

## What it does

Say "set up Bonsen Finance" to start. Commands below are written without a prefix; some tools prefix plugin skills with the plugin name (Claude Code uses `/bonsen-finance:setup`, `/bonsen-finance:run-invoice-extraction` and `/bonsen-finance:export-invoices`, and has no bare `/setup`), and the plain request works everywhere. The plugin first asks how you work: where invoices come from (uploaded PDFs, Google Drive, Gmail, Outlook, SharePoint or OneDrive, Notion, Dropbox, Box or another source), where results should go (CSV or Excel, or bills and vendors files for Zoho Books, Xero or QuickBooks) and how your team reviews, how often and how invoices are organised. It saves the answers as a workflow profile and reuses it on every run without asking again. `/setup` changes it. No storage service, mailbox or accounting system is a default, and the plugin reads your invoices through your AI tool's own connectors.

- **Local review (default).** Run `/run-invoice-extraction local 2026-11`. The AI tool reads your PDFs from the sources in your profile. Open the JSON bundle or paste it into [local review](https://platform.bonsen.ai/invoice/try), then attach the same PDFs. No Bonsen account is needed and nothing is sent to Bonsen.
- **Connected review (secondary, invite-only).** With an invite-only Bonsen account use `/setup connected` and `/run-invoice-extraction connected 2026-11` for [shared review](https://platform.bonsen.ai/invoice). Connected Bonsen mode supports SharePoint only today. `connected-v2` adds international tax details and file downloads; it is a preview for workspaces where structured writes are enabled. A scheduled run with no mode uses connected when the Bonsen connection works.

Zoho Books, Xero and QuickBooks are supported only through exported CSV or Excel files (bills and vendors).

### Where the workflow profile is saved

| Host | Profile location |
| --- | --- |
| Claude Code | A file named .bonsen/finance-profile.json in the project or folder you choose (asked before the first save). |
| Claude desktop and claude.ai (Cowork) | Not stored by the host. The plugin shows you the profile JSON to keep, and you paste or attach it at the start of a new chat (or keep it in the tool's project files or custom instructions). |
| Codex (CLI, app and IDE) | A file named .bonsen/finance-profile.json in the project or folder you choose (asked before the first save). |
| Gemini CLI | A file named .bonsen/finance-profile.json in the project or folder you choose (asked before the first save). |
| GitHub Copilot CLI | A file named .bonsen/finance-profile.json in the project or folder you choose (asked before the first save). |
| Devin | A file named .bonsen/finance-profile.json in the project or folder you choose (asked before the first save). |
| ChatGPT (web and apps) | Not stored by the host. The plugin shows you the profile JSON to keep, and you paste or attach it at the start of a new chat (or keep it in the tool's project files or custom instructions). |
| Grok | Not stored by the host. The plugin shows you the profile JSON to keep, and you paste or attach it at the start of a new chat (or keep it in the tool's project files or custom instructions). |
| Gemini app and any other AI chat | Not stored by the host. The plugin shows you the profile JSON to keep, and you paste or attach it at the start of a new chat (or keep it in the tool's project files or custom instructions). |

## Export invoice results

Run `/export-invoices` with a month or a local bundle. In connected review, choose **Export** for CSV or Excel using the current saved values. In local mode, ask for a results CSV or Excel workbook with the JSON bundle. Tools with Node 22 and file access can run the packaged exporter. If the tool cannot deliver a results file, open or paste the same JSON into local review and download from **Export**. Earlier bundles from this plugin still open in the browser and the exporter.

## How long files are kept

For connected review, Bonsen keeps each invoice's PDF for seven days after extraction, so you can review it. Your own folder stays the home of the original. After seven days the page images are gone from the review page.

Local reviews, edits and attached PDFs stay in the browser. Access expires after seven days and the next visit clears expired data. Keep the original PDFs and the bundle if you need to open it again.

## Your data and model training

The AI tool processes the invoices it reads in either workflow. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan. Check the matching setting in your own tool.

## For contributors

One shared core, a thin adapter per host:

- **Core, the same for every host:** `skills/` (plain Markdown invoice skills and the generated local validator), `scripts/bonsen-export.mjs` and the review link.
- **Adapters, one per host:** the manifest files listed in the table above, all generated from `plugin.src.json` and `hosts.json`. `agents/` holds optional Claude subagents.

The plugin sends no custom headers to Bonsen, so saved sign-ins survive plugin updates. The plugin's own scripts make no network calls.

Edit `plugin.src.json` or `hosts.json`, never the generated files. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs` and `node --test scripts/*.test.mjs`. See [AGENTS.md](AGENTS.md). The GitHub repository keeps its name; the user-facing name is the Bonsen Finance plugin.

The local JSON schema, Node validator and standalone results CLI are generated from the platform checkout. Deploy the matching browser reader before releasing a plugin that writes a new bundle version. To update them, check out the intended platform revision and run `npm ci` in its `web/` directory. Run `node scripts/build-local-contract.mjs <platform-checkout>` here, rebuild the manifests and commit the generated files. With `--check`, the command verifies the packaged digests. Add the pinned platform checkout to compare the generated bytes as well.
