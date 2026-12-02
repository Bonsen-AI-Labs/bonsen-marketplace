# bonsen-marketplace
Bonsen invoice extraction for Claude, ChatGPT and Devin.

## What's here

`bonsen-finance` uses `/setup` to connect the required services and verify access to your SharePoint invoice folder, one checklist item at a time.

Run `/run-invoice-extraction` to extract a month's vendor invoices from SharePoint. Once you've reviewed them, use `/push-to-zoho` to send approved bills to Zoho Books (India GST). The plugin asks for your confirmation before sending. [Open Bonsen invoice review](https://platform.bonsen.ai/invoice).

Extraction requires an invite-only Bonsen account plus the Zoho Books and Microsoft 365 connectors. Ask your company's Bonsen admin for an invite. [Sign in to Bonsen](https://platform.bonsen.ai).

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

After installing, run `/setup` and sign in to the `invoice` connector with your Bonsen account.

## How long files are kept

Bonsen keeps each invoice's PDF for 7 days after extraction, so you can review it. Bonsen does not upload PDFs to Zoho Books: each pushed bill gets a comment naming the source file, and your SharePoint folder stays the home of the original. After 7 days an invoice can still be pushed, but its page images are gone from the review page.

## Your data and model training

Invoices pass through your AI tool's chat. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan. Check the matching setting in ChatGPT or Devin.

## For contributors

Edit `plugins/<name>/plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).
