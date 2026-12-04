---
name: setup
description: Ask how the person handles invoices (sources, outputs, team workflow), save a workflow profile, and set up local review or a connected Bonsen workspace. Use for /setup and the first run when no profile exists.
---

Skill names are written here without a prefix. Some hosts prefix them with the plugin name (for example `bonsen-finance:setup`), and plain requests such as "set up Bonsen Finance" work in every host.

Set up the Bonsen Finance plugin by asking how this person works. Assume nothing: no storage service, mailbox or accounting system is a default. Follow [the workflow profile instructions](../invoice-sop/references/profile.md) for what is saved and where. Accept `/setup connected`, `/setup connected-v2` and `/setup local` as explicit mode choices. Use the first run's questions too, when no profile exists yet.

If a saved profile exists, show its short summary and ask only what the person wants to change. `/setup` changes it.

## Workflow questions

Ask these one at a time, using a question tool when the host has one. Offer the listed choices and accept "Other".

1. **Where do invoices come from?** Uploaded or attached PDFs, Google Drive, Gmail, Outlook, SharePoint or OneDrive, Notion, Dropbox, Box, or Other. They may pick several. For a source that is not an upload, ask for the folder, label, search or page to read.
2. **Where should results go?** CSV or Excel download, Zoho Books, Xero or QuickBooks bills and vendors files, or Other. These are files the person imports; nothing is pushed to an accounting system.
3. **How do you work?** Ask who reviews and approves, how often they run it (ad hoc, daily, weekly, every two weeks, monthly) and how invoices are organised (by month folder, by vendor, one flat folder, by email label or search).

Then summarise the answers in two or three lines, ask for a yes, write the profile with the person's chosen storage, validate it with `workflow-profile.mjs` and say where it is saved.

## Reading from the source

Read each source with the AI host's own connector (for example the Google Drive, Gmail, Outlook, Notion, Dropbox or Box connector in the host's connector or app list). Check that the host has one and can open the chosen location. If it has no connector for that source, say how to add one from the host's connector or app settings, or offer to upload the PDFs instead. Never route files through Bonsen for this. Verify that the host can read the chosen originals, including exact filenames and byte counts.

## Choose the workflow

Local review is the default path and needs no account: the person supplies or connects the PDFs, the host reads them, and they open a JSON bundle in their browser. Nothing goes to Bonsen. Do not connect Bonsen, ask for company settings, offer a schedule or start extraction. Once the source is ready, point to `/run-invoice-extraction local <YYYY-MM>` and [the local review page](https://platform.bonsen.ai/invoice/try).

Connected Bonsen mode supports SharePoint only today. Offer it only to someone with an invite-only Bonsen account. When they pick it, say plainly that it reads from SharePoint or OneDrive only, and that if their invoices live elsewhere local review is the way. Set `mode` in the profile only after they choose. Then use the checklist in the connected section below.

## Conversation style

- At the beginning, show the short checklist, then start the first incomplete item in the same reply. Keep its progress in this conversation: pending, current, complete, blocked, or skipped (optional items only). Mark an item complete only after its check or save succeeds; a user saying "done" triggers verification. Do not show a status table or pass/fail grid.
- Each prompt has a short step label, one sentence explaining what the item is and why it is needed, and **one question or action**. Usually two or three short sentences are enough. Do not bundle questions, including in a question tool. Wait for the user's answer or action result before continuing.
- Use a question tool when available, with concise choices for the current question only; otherwise ask directly in chat. Put clickable links in the chat even when using a question tool.
- Make every URL the user needs to visit a descriptive Markdown hyperlink, with the main action on its own line in bold: **[Connect <service>](<URL returned by the tool>)**. Use the actual URL returned by a tool, already supplied by the user, or documented below. Never show a bare URL, a URL in a code block, or an invented settings link. If the host has no known settings URL, give its short menu path instead.
- Check existing settings quietly and skip completed work. Show progress with only the item just completed and the next item, e.g. "✓ <service> connected. Next: the following item." Do not repeat the full checklist unless the user asks for progress. Keep tool names, raw responses and diagnostic detail out of normal prompts.
- If a check fails, explain only that issue and give one next action. Recheck after the user acts. Do not continue to unrelated checks or collect a list of failures. If an admin is needed, say who must act and pause there; resume at the blocked step when resolved.
- Keep confirmed choices during this conversation. When resuming, recheck the blocked item and any dependent state that may have changed; do not restart the questionnaire.

## Connected Bonsen workspace (SharePoint only)

Use this section only after the person chose connected mode, which supports SharePoint only. Complete one item before asking about the next. For `connected-v2`, apply [the schema check](../invoice-sop/references/connected-v2.md) after the Bonsen account check, skip the legacy GSTIN step, and if `tax_profile` is unset optionally offer to set the organisation's two-letter country code and typed tax ID. An owner or admin saves the confirmed values with `set_settings` using `tax_profile: {country, tax_id}`; the tax ID object has `kind` and `value`; send `null` for an unknown ID. Never clear or overwrite an existing profile without confirmation. Use `connected-v2` in the finish instructions and any new schedule when this is the chosen workflow.

### Opening checklist

> We'll work through this checklist, one item at a time:
>
> - [ ] Bonsen account
> - [ ] Microsoft 365 connection
> - [ ] Invoice storage connection
> - [ ] Company GSTIN
> - [ ] Invoice folder and layout
> - [ ] Folder access and invoice check
>
> I'll check what's already connected and guide you through anything missing.

Follow this with the first needed action, or keep checking quietly if no user input is needed yet. Ask only about the current checklist item. Offer scheduling as an optional follow-on checklist after the required setup works; track its frequency and notification separately, and mark it skipped if declined or unavailable.

## Invoice extraction

During invoice extraction setup, never write to SharePoint or any accounting system. Do not start extraction. Saving Bonsen settings, connecting storage and confirming the company-wide folder are part of setup.

The `invoice` connector comes with this plugin and uses an invite-only Bonsen account. It may appear under another name (such as "Invoice extraction"); identify it by its tools (`get_settings`, `start_run`, `check_setup`). Microsoft 365 comes from the AI tool's connector list.

Run these steps in order. Resolve each failed check before moving to the next step. Use the relevant recovery below when needed.

### 1. Bonsen account

Call `invoice` `get_settings`. Keep its settings for the following steps.

If the connector is missing or needs sign-in, explain: "Bonsen connects this chat to your company's invoice workflow." Give the host's connector action or settings path, then wait and retry `get_settings`. For a Bonsen sign-in page, use **[Sign in to Bonsen](https://platform.bonsen.ai)**. If sign-in is refused because there is no account, explain that accounts are invite only and ask the user to get an invite from their company's Bonsen admin. Do not ask for passwords or tokens.

### 2. Microsoft 365

Call `get_me`. If unavailable, explain: "Microsoft 365 lets this chat find and read your SharePoint invoice folder." Ask the user to connect **Microsoft 365** from the host's connector list and sign in with an account that can open the invoice folder. Wait and retry.

Then proceed to invoice storage. For hosts without a known settings URL, use the menu path (usually under Settings, then Connectors or Apps). Do not send the user to several connector settings at once.

### 3. Invoice storage

`get_settings` returns `storage` (`connected`, `provider`, `account`, `available_providers`). This is Bonsen's access to the folder, separate from the chat's Microsoft 365 connector.

- If `storage.connected` is true, briefly say which `storage.account` is connected and keep it. Reconnect only if the user requests another account or a tool reports that the connection has lapsed.
- If disconnected and `available_providers` is empty, explain that Bonsen has not enabled storage connections on this server. Ask the user to contact Bonsen and pause.
- Otherwise call `connect_storage` with `provider` `microsoft`. Explain: "This lets Bonsen read invoices from SharePoint using your Microsoft account." Put the returned URL on its own line as **[Connect invoice storage](<returned URL>)**. Give only the immediate sign-in instruction from its `steps`, the `expires_in_minutes` expiry, and ask the user to reply "done" when the page says Microsoft 365 is connected. They must use an account that can open the invoice folder; mention signing in to Bonsen first only if the returned steps require it or the user encounters it.
- After "done", call `get_settings` again. Continue only when `storage.connected` is true; confirm the account in one line. If the link expired, generate a new one for this same step.
- Only a Bonsen organisation owner or admin can connect storage. If the tool denies permission, ask the user to have an owner or admin run `/setup` and pause.

### 4. Company details

Check each setting separately; only an owner or admin can save these.

1. If `our_gstin` is empty, ask: "Your company's GSTIN identifies it for GST checks on invoices. What is its 15-character GSTIN?" Call `set_settings` with `our_gstin`. If refused, explain the returned validation issue briefly and ask for the corrected GSTIN. If already set, do not ask again.

If a required setting needs an admin, explain and pause.

### 5. Invoice folder

1. If `sharepoint_folder` is configured, show `sharepoint_folder_name` as a clickable link to the folder when an HTTPS link is available. Ask: "This is where Bonsen looks for invoices. Keep this folder for everyone at your company?" Offer **Keep** or **Change**. Do not render an internal `file:///` URI as a browser link.
   - **Keep:** if `sharepoint_folder_layout` is set, proceed to verification. Otherwise learn its layout below.
   - **Change**, or no folder configured: ask for the SharePoint folder link: "Bonsen needs the folder containing your invoices. Open it in SharePoint, choose Share → Copy link, and paste the link here." Do not also ask about its layout yet.
2. **Learn the layout.** For a new link, resolve its `file:///` URI with `sharepoint_folder_search`. Use Microsoft 365 `read_resource` to list the folder and enough sub-folders to see how one month's invoices are identified. Layouts may use months, years or financial years, vendors, or one flat folder. If the folder cannot be resolved, or names do not identify months, ask one focused question about how to find a month's invoices. Record the answer as the layout.
3. **Confirm, then save.** Describe the layout in one or two short sentences with a real example from the listing, e.g. "Year folders, then month folders such as ‘Nov 2026’. Invoices sit inside vendor folders." Show the folder as a clickable link when available. Ask: "Use this folder and layout for invoice extraction for everyone at your company?" Only on yes, call `set_sharepoint_folder` with the link (or URI) and layout. If declined, ask what to change before saving.
4. **Verify in sequence.** Resolve any failure before the next check:
   - Call `invoice` `check_setup` to prove Bonsen can read the folder through its connected storage account.
   - List `sharepoint_folder` with Microsoft 365 `read_resource` to prove the user's chat can read it.
   - Following the layout as `invoice-sop` step 3 does, find the most recent month with files and count its PDFs. Start no run. If none are found, use the recovery below; do not claim a successful invoice check.

### Finish and optional schedule

When the required checks pass, reply briefly: "Invoice extraction is ready. Found N PDFs for <month>. Next: `/run-invoice-extraction connected <YYYY-MM>`." Add **[Open invoice review](https://platform.bonsen.ai/invoice)** on its own line. Do not repeat completed checks in a table. If the folder is confirmed empty, say "The folder is connected. Upload invoices before running extraction" instead of claiming invoices were found.

Only after all required checks pass and a month with PDFs is found, offer scheduling one question at a time; let the user decline:

1. "Run extraction automatically so invoices are ready to review?" Offer **Weekly**, **Every 2 weeks**, **Monthly**, or **No**.
2. If scheduling: "How should I tell you when it's done?" Offer only what the host supports: a push notification, an email to yourself (Gmail or Outlook connector), or none.

Use the host's own scheduler (for example a scheduled task or cron job). The task runs `/run-invoice-extraction connected` or `/run-invoice-extraction connected-v2` for the chosen workflow and current month; already-extracted files are skipped. It sends only the chosen notification: "N invoices ready to review", with [Open invoice review](https://platform.bonsen.ai/invoice) as a hyperlink wherever the notification format supports it. It never changes anything outside Bonsen. If no scheduler is available, say so briefly and finish without asking scheduling questions. Confirm a created schedule and notification in one line; do not claim it is scheduled without a successful scheduler result.

## Recovery for the current step

Apply only the relevant recovery, keeping the same short, single-action format. These are instructions for the assistant, not a list to show the user.

- **Connector missing or sign-in required:** use the corresponding connection step above. The `invoice` connector uses Bonsen; Microsoft 365 is added from the host's connector list.
- **"Not enabled" (403), or signed in but nothing allowed:** ask the company's Bonsen admin to contact Bonsen to enable invoice extraction or correct the organisation settings.
- **Account suspended/deleted or not an active member:** ask the user to sign in again and select their company's organisation. If it persists, ask them to contact their Bonsen admin.
- **"Pick an organisation when you sign in":** ask the user to reconnect the `invoice` connector and select their company's organisation.
- **Monthly quota exhausted:** ask the Bonsen admin to contact Bonsen to raise the documents-per-month quota.
- **"Missing or invalid settings":** name only the settings that need fixing. Guide an owner or admin through the relevant company detail one at a time using `set_settings`, or link to **[Open invoice settings](https://platform.bonsen.ai/services/invoice)**.
- **Folder cannot be read by Bonsen:** first ask the user to open the folder link and confirm it opens a folder, not a file or search page. If the tool reports disconnected or expired storage, return to the storage step; fallback: **[Open invoice settings](https://platform.bonsen.ai/services/invoice)**, then **Connect Microsoft 365**. If storage is connected but access is denied, ask for access from the folder owner or reconnect with an account that has access, one action at a time. If an admin must help, give the clickable folder link and relevant error to pass on.
- **Link points to a file:** ask for the containing folder's link.
- **User cannot list the folder but Bonsen can:** ask the folder owner to share it with the user's Microsoft account.
- **No month with PDFs:** briefly describe what was found and ask where one month's invoices are. Correct the layout and confirm before saving again. A confirmed empty folder is allowed; explain that invoices must be uploaded before a run, without repeatedly asking for files.
