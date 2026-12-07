---
name: composio
description: How every Bonsen Finance skill reaches the user's apps (SharePoint or other storage, Zoho Books, Google Sheets, CRM) through Composio. Other Bonsen skills load this first. Use when a skill says to follow the composio skill, or before any read or write in the user's apps.
---

Composio is the one required connector for Bonsen Finance. All app access goes through it.

## The rule

Use Composio for every read and write in the user's apps (storage, accounting, spreadsheets, CRM). Never use a direct connector for the same app (a Zoho Books, Microsoft 365, Google Drive or QuickBooks connector), even if one is installed, unless the user says so in this conversation. Never fall back to a direct connector when Composio fails: report the failure.

## Check it first

Composio is present when its meta tools answer: `COMPOSIO_SEARCH_TOOLS`, `COMPOSIO_GET_TOOL_SCHEMAS`, `COMPOSIO_MANAGE_CONNECTIONS`, `COMPOSIO_MULTI_EXECUTE_TOOL`. If they are missing, stop and tell the user: "Connect Composio in your AI tool's connector settings (in Claude: Settings → Connectors), then run this again." Do nothing else.

## How to call an app

1. `COMPOSIO_SEARCH_TOOLS` with the task in plain words and the app name (`list files in a SharePoint folder`). Start a session on the first call and pass the returned session id on every later Composio call.
2. Read the plan and pitfalls it returns. Tools shown without a full schema need `COMPOSIO_GET_TOOL_SCHEMAS` first. Never guess a tool's arguments.
3. If the app has no active connection, call `COMPOSIO_MANAGE_CONNECTIONS` with its toolkit name, give the user the link, and wait with `COMPOSIO_WAIT_FOR_CONNECTIONS`. Never run a tool without an active connection.
4. Run tools with `COMPOSIO_MULTI_EXECUTE_TOOL`. Page through results until the last page.
5. A tool that answers `successful: false` failed, even if the HTTP status was 200. Treat "not found" as a real error, not an empty result.

Tool slugs change. The ones named in other Bonsen skills are examples of what to look for; use what the search returns.

## Never

- Never write anywhere (create, update, delete, send) unless the skill's own step says to and the user said yes.
- Never send invoice or bank data to an app other than the one the user chose for it.
