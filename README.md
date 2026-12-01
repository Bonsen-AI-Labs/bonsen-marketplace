# bonsen-marketplace
Bonsen AI plugins for Claude, ChatGPT and Devin: finance workflows like invoice extraction, run through your Bonsen account.

## What's here

`bonsen-finance` reads a month's vendor invoices from your SharePoint folder, sends them to review at [platform.bonsen.ai/invoice](https://platform.bonsen.ai/invoice), and pushes the approved ones to Zoho Books (India GST). Its skills are `/setup`, `/run-invoice-extraction` and `/push-to-zoho`.

You need a Bonsen account. Accounts are invite only. Ask your company's Bonsen admin for an invite, then sign in at [platform.bonsen.ai](https://platform.bonsen.ai). You also need the Zoho Books and Microsoft 365 connectors in your AI tool.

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

After installing, run `/setup`. When the `invoice` connector asks you to sign in, use your Bonsen account.

## How long files are kept

Bonsen keeps each invoice's PDF for 7 days after extraction, so you can review it. Bonsen does not upload PDFs to Zoho Books: each pushed bill gets a comment naming the source file, and your SharePoint folder stays the home of the original. After 7 days an invoice can still be pushed, but its page images are gone from the review page.

## Your data and model training

Invoices pass through your AI tool's chat. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan. Check the matching setting in ChatGPT or Devin.

## For contributors

Edit `plugins/<name>/plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).
