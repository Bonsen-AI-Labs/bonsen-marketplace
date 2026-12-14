# Notion records prompt

Give the user the prompt below to paste into Notion AI, or into any AI that can create Notion pages and databases. Never create this structure yourself: ask for the links when it is done. The user sets the parent page by opening it first, or by pasting its link where the prompt says `<PAGE LINK>`.

````text
On the page <PAGE LINK>, create exactly the structure below. Do not add, rename or drop anything. Reply with the link to each item when done.

1. A database named "Finance records", full-page, placed on that page. Properties, with exact names and types:
   - Name: title. Holds the record id.
   - Kind: select. Options: run, file, proposal, approval, step, executed, summary, kpi, lesson.
   - Entity: text.
   - Month: text, format YYYY-MM.
   - Task: text, like ap-bills.extract.
   - Run ID: text.
   - Parent: text. The id of the record this one belongs to.
   - Supersedes: text. The id of the record this one corrects.
   - Outcome: select. Options: not_started, in_progress, pending_approval, blocked, done.
   - At: date, with time.
   - Hash: text.
   - Prev hash: text.
   Add these views: "All", a table sorted by At, newest first; "Lessons", a table filtered to Kind is lesson; "Open work", a board grouped by Outcome, filtered to Kind is run. Leave the page body of each row empty: the plugin writes a JSON code block there.

2. A page named "Company context" on that page, with three sections in this order and nothing else: a heading "Settings" followed by one empty code block (language JSON); a heading "Rules" followed by an empty paragraph; a heading "Preferences" followed by an empty paragraph.

3. A page named "Dashboard" on that page, with: a heading "Key numbers" followed by an empty callout; a linked view of "Finance records" filtered to Kind is kpi, as a table sorted by At, newest first; a linked view filtered to Outcome is blocked or pending_approval, as a table; a linked view filtered to Kind is lesson, as a table.

4. Permissions. Only the people I name can edit the database and the "Company context" page. Everyone else with access gets view only. Turn on "lock database" on the database and lock the "Company context" page, so nobody can change their structure by accident.
````

## Why these names

The plugin reads and writes these exact names. A different name or type makes the first write fail, and the skill stops and reports which property is wrong. It never renames or adds a property.

## After the user replies

Ask for the links to the database, the context page and the dashboard. Save their ids in `settings.records` (`database_id`, `context_page_id`, `dashboard_page_id`), then read the database once to check every property is there with the right type.
