# bonsen-marketplace
Bonsen AI plugins for Claude, ChatGPT and Devin: invoice capture and invoice extraction.

## What's here

`bonsen-finance` has two workflows. Run `/setup` to choose either or both, then complete its checklist one item at a time.

- **Invoice capture** (`/run-invoice-capture`): gathers original invoices from your chosen email inboxes, drive folders, Slack channels, Notion pages or other connected sources into cloud folders. Setup confirms company names, source scope, existing folder structure, source file access and destination uploads. It suggests weekly collection, with your choice of cadence and notification. Uncertain files stay in a durable suspense list until you reply in chat to transfer or reject them. Originals remain at their sources.
- **Invoice extraction** (`/run-invoice-extraction`, then `/push-to-zoho`): reads a month's vendor invoices from SharePoint for review at [Bonsen invoice review](https://platform.bonsen.ai/invoice), then pushes approved bills to Zoho Books (India GST), only after your confirmation.

Capture uses the connectors you choose; they must support downloading original files and uploading to the destination. A read-only search connector is not enough. The capture plan and run history live in a `.bonsen-capture` folder under the agreed cloud destination, outside the invoice folders. Scheduling requires a host scheduler with connector access and a persistent task result for chat replies; otherwise capture remains manual. Setup checks and reports those limitations before enabling automation. Capture does not write into the Bonsen database or create dashboard review records. [Open the existing Bonsen dashboard](https://platform.bonsen.ai); suspense decisions happen in the capture result's chat.

Extraction requires an invite-only Bonsen account plus the Zoho Books and Microsoft 365 connectors. Ask your company's Bonsen admin for an invite, then [sign in to Bonsen](https://platform.bonsen.ai). Capture alone does not need the invoice backend or Zoho Books.

## Install

**Claude** (Claude Code, claude.ai and the desktop app):

```
/plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace
/plugin install bonsen-finance@bonsen
```

**Codex and ChatGPT:**

```
codex plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace
```

Then install `bonsen-finance` from the plugin directory in Codex or the ChatGPT desktop app. In ChatGPT, skills are only available in eligible workspaces.

**Devin:** an org admin adds this repository in Customize → Plugins → Add plugin → From repository. Installing the repository installs every plugin in it. From the Devin CLI:

```
devin plugins install Bonsen-AI-Labs/bonsen-marketplace#plugins/bonsen-finance
```

After installing, run `/setup` and choose your workflow. For extraction, sign in to the `invoice` connector with your Bonsen account. Capture connects only the selected sources and destination.

## How long files are kept

Capture keeps original copies in your chosen cloud storage under your provider's retention rules; its plan and history remain there for subsequent runs and suspense decisions.

Bonsen keeps each invoice's PDF for 7 days after extraction, so you can review it. Bonsen does not upload PDFs to Zoho Books: each pushed bill gets a comment naming the source file, and your SharePoint folder stays the home of the original. After 7 days an invoice can still be pushed, but its page images are gone from the review page.

## Your data and model training

Invoices pass through your AI tool's chat. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan. Check the matching setting in ChatGPT or Devin.

## For contributors

Edit `plugins/<name>/plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).
