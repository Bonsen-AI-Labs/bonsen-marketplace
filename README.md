# bonsen-marketplace
Bonsen invoice extraction for Claude, ChatGPT and Devin.

## What's here

`bonsen-finance` uses `/setup` to get you started, one checklist item at a time, with or without a Bonsen account.

Run `/run-invoice-extraction` to extract a month's vendor invoices. It works two ways:

- **Without an account:** Claude reads invoices from your files or your own Microsoft 365 or Google Drive connector, and you review them in your browser at [platform.bonsen.ai/invoice/local](https://platform.bonsen.ai/invoice/local). Nothing is stored by Bonsen. Up to 50 invoices per run.
- **With a Bonsen account** (invite only; ask your company's Bonsen admin): Bonsen reads your SharePoint folder, your team reviews at [platform.bonsen.ai/invoice](https://platform.bonsen.ai/invoice), and `/push-to-zoho` sends approved bills to Zoho Books after asking.

Either way, `/export-invoices` or the review page's **Export** menu gives import files for Zoho Books, Xero or QuickBooks, or a CSV or Excel file. Tax and registration ids from any country work (GSTIN, VAT, ABN, EIN…).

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

After installing, run `/setup`. It asks whether you have a Bonsen account and sets up either way.

## How long files are kept

Without an account, nothing reaches Bonsen: the review page keeps your invoices in your browser for 7 days, or until you clear them. With an account, Bonsen keeps each invoice's PDF for 7 days after extraction, so you can review it. Bonsen does not upload PDFs to Zoho Books: each pushed bill gets a comment naming the source file, and your SharePoint folder stays the home of the original. After 7 days an invoice can still be pushed, but its page images are gone from the review page.

## Your data and model training

Invoices pass through your AI tool's chat. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan. Check the matching setting in ChatGPT or Devin.

## For contributors

Edit `plugins/<name>/plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).
