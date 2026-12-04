// Checks the host table, install prompts and wording rules. Run: node --test scripts/*.test.mjs
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = join(fileURLToPath(import.meta.url), "../..");
const read = (p) => readFileSync(join(root, p), "utf8");
const hosts = JSON.parse(read("hosts.json"));
const walk = (dir) => readdirSync(join(root, dir)).flatMap((n) => {
  const rel = `${dir}/${n}`;
  return statSync(join(root, rel)).isDirectory() ? walk(rel) : [rel];
});
const skillFiles = [...walk("skills"), ...walk("agents")].filter((f) => /\.md$/.test(f));
// Words a command or UI label needs; these are not prose a user reads.
const allowed = /(plugin|extensions?) marketplace (add|upgrade)|Add marketplace|marketplace\.json|bonsen-marketplace/gi;

test("every host has a prompt that names the Bonsen Finance plugin and adapter files that exist", () => {
  for (const h of hosts.hosts) {
    const prompt = h.prompt === "@paste" ? hosts.groups.paste.prompt : h.prompt;
    assert.match(prompt, /Bonsen Finance/, h.id);
    for (const f of h.adapter) assert.ok(existsSync(join(root, f)), `${h.id}: ${f} is missing`);
    for (const k of ["mechanism", "plan", "tested"]) assert.ok(h[k], `${h.id}: ${k}`);
  }
});

test("docs/install.md and the README table match hosts.json", () => {
  const out = read("docs/install.md");
  for (const h of hosts.hosts) assert.ok(out.includes(`| ${h.name} |`), `${h.id} missing from docs/install.md`);
  assert.match(read("README.md"), /docs\/install\.md/);
});

test("users never see the word marketplace outside commands and file names", () => {
  for (const f of ["README.md", "docs/install.md", "hosts.json", "plugin.src.json", "GEMINI.md", ...skillFiles]) {
    assert.doesNotMatch(read(f).replace(allowed, ""), /marketplace/i, f);
  }
});

test("no Zoho connector, Zoho push or Zoho setup remains", () => {
  const banned = /ZohoBooks_|push-to-zoho|list_for_zoho|record_zoho_bill|zoho_books_url|Zoho Books connector|Zoho Books connection/i;
  for (const f of ["README.md", "docs/install.md", "plugin.src.json", ...skillFiles]) assert.doesNotMatch(read(f), banned, f);
  assert.equal(existsSync(join(root, "skills/push-to-zoho")), false);
});

test("the shared core is host-neutral", () => {
  for (const f of walk("skills").filter((f) => /\.md$/.test(f))) {
    assert.doesNotMatch(read(f), /Claude|CLAUDE_PLUGIN_ROOT|\/plugin\b/, f);
  }
});

test("no manifest sends custom headers: Claude keys saved MCP sign-ins by type, url and headers, so a version header forces re-login on every release", () => {
  for (const file of [".claude-plugin/plugin.json", "mcp.json", ".devin-plugin/plugin.json", "gemini-extension.json"]) {
    const list = Object.values(JSON.parse(read(file)).mcpServers);
    assert.ok(list.length, file);
    for (const s of list) assert.equal(s.headers, undefined, file);
  }
});

test("local, no-account review leads the README and the mode choice; connected is secondary", () => {
  const readme = read("README.md");
  assert.doesNotMatch(readme, /Claude Code is the (only )?tested|tested installation path/i);
  const what = readme.slice(readme.indexOf("## What it does"));
  assert.ok(what.search(/\*\*Local review/) !== -1 && what.search(/\*\*Local review/) < what.search(/\*\*Connected/), "README order");
  assert.match(what, /invite-only/);
  const mode = read("skills/invoice-sop/references/mode.md");
  assert.ok(mode.indexOf("**Local review") < mode.indexOf("**Connected workspace"), "mode order");
  for (const f of ["README.md", "skills/setup/SKILL.md", "skills/invoice-sop/references/mode.md"]) {
    assert.doesNotMatch(read(f).replace(/Zoho Books, Xero (and|or) QuickBooks/g, ""), /zoho/i, f);
  }
});

test("a bare scheduled run with no mode never stops on a question: it uses connected when get_settings works", () => {
  const mode = read("skills/invoice-sop/references/mode.md");
  assert.match(mode, /No one to answer/);
  assert.match(mode, /never stops on the question/i);
  assert.match(mode, /call `invoice` `get_settings` once\. If it succeeds, continue as `connected`/);
  assert.match(mode, /Never fall back to local mode/);
  const run = read("skills/run-invoice-extraction/SKILL.md");
  assert.match(run, /no mode|mode choice/i);
});

test("install docs warn that the prompts need the plugin on the default branch", () => {
  assert.match(read("docs/install.md"), /does not exist on the default branch yet|404 until/i);
});

test("the plugin's own scripts make no network calls, so the MCP server is the only request path", () => {
  for (const f of ["scripts/bonsen-export.mjs", "skills/invoice-sop/scripts/local-bundle.mjs"]) {
    assert.doesNotMatch(read(f), /\bfetch\(|node:https?|XMLHttpRequest/, f);
  }
});

test("manifests that take an icon or privacy policy URL reference the packaged 512px PNG and https://bonsen.ai/privacy", () => {
  const png = readFileSync(join(root, "assets/icon.png"));
  assert.equal(png.readUInt32BE(16), 512);
  assert.equal(png.readUInt32BE(20), 512);
  const claude = JSON.parse(read(".claude-plugin/plugin.json"));
  assert.equal(claude.icon, "./assets/icon.png");
  assert.equal(claude.privacyPolicyUrl, "https://bonsen.ai/privacy");
  const ui = JSON.parse(read("plugin.json")).extensions["com.openai"].interface;
  assert.equal(ui.logo, "./assets/icon.png");
  assert.equal(ui.composerIcon, "./assets/icon.png");
  assert.equal(ui.privacyPolicyURL, "https://bonsen.ai/privacy");
});

const section = (text, from, to) => text.slice(text.indexOf(from), to ? text.indexOf(to) : undefined);

test("setup asks the three profile questions first, saves a profile and reuses it", () => {
  const setup = read("skills/setup/SKILL.md");
  for (const q of ["Where do invoices come from?", "Where should results go?", "How do you work?"]) assert.ok(setup.includes(q), q);
  for (const k of ["Uploaded or attached PDFs", "Google Drive", "Gmail", "Outlook", "SharePoint or OneDrive", "Notion", "Dropbox", "Box", "Other"]) assert.ok(setup.includes(k), k);
  for (const k of ["CSV or Excel download", "Zoho Books, Xero or QuickBooks"]) assert.ok(setup.includes(k), k);
  assert.match(setup, /who reviews and approves/i);
  assert.match(setup, /how often/i);
  assert.match(setup, /by month folder|by vendor/i);
  assert.match(setup, /workflow-profile\.mjs/);
  assert.match(setup, /`\/setup` changes it/);
  assert.ok(setup.indexOf("Where do invoices come from?") < setup.indexOf("## Connected Bonsen workspace"));
  const profile = read("skills/invoice-sop/references/profile.md");
  assert.match(profile, /without asking again/i);
  assert.match(profile, /short summary/i);
  for (const h of hosts.hosts) assert.ok(h.profile, `${h.id} needs a profile storage note in hosts.json`);
});

test("SharePoint, Microsoft and Zoho are never a default in setup, mode, run or local instructions", () => {
  const only = /Connected Bonsen mode supports SharePoint only[^.]*\./g;
  const checks = [
    ["setup", section(read("skills/setup/SKILL.md"), "", "## Connected Bonsen workspace")],
    ["mode", read("skills/invoice-sop/references/mode.md")],
    ["run", read("skills/run-invoice-extraction/SKILL.md")],
    ["local", read("skills/invoice-sop/references/local.md")],
    ["profile", read("skills/invoice-sop/references/profile.md")],
    ["sop", section(read("skills/invoice-sop/SKILL.md"), "", "## Before step 1")],
  ];
  for (const [name, text] of checks) {
    const stripped = text.replace(only, "").replace(/SharePoint or OneDrive|sharepoint_onedrive|zoho_books|Zoho Books, Xero (or|and) QuickBooks|Zoho Books, Xero or QuickBooks/g, "");
    assert.doesNotMatch(stripped, /microsoft|sharepoint|zoho/i, `${name} names a default service`);
  }
  assert.match(read("skills/setup/SKILL.md"), /Connected Bonsen mode supports SharePoint only/);
  assert.match(read("skills/invoice-sop/references/mode.md"), /Connected Bonsen mode supports SharePoint only/);
});

test("local mode reads through the host's own connectors and sends nothing to Bonsen", () => {
  const local = read("skills/invoice-sop/references/local.md");
  assert.match(local, /host's own connector/i);
  assert.match(local, /how to add|add (one|a connector)/i);
  assert.match(local, /upload/i);
  assert.match(local, /nothing (is sent|goes) to Bonsen/i);
});

test("the unattended get_settings fallback survives and a missing profile never blocks it", () => {
  const mode = read("skills/invoice-sop/references/mode.md");
  assert.match(mode, /call `invoice` `get_settings` once/);
  assert.match(mode, /no profile/i);
});

test("every host adapter tells the agent to use the workflow profile", () => {
  assert.match(read("GEMINI.md"), /workflow profile/i);
  assert.match(read("docs/install.md"), /workflow profile/i);
  assert.match(read("README.md"), /workflow profile/i);
});

test("install prompts and docs use the name users actually type for the setup skill", () => {
  const bare = /(^|[\s`(])\/(setup|run-invoice-extraction|export-invoices)\b/;
  for (const h of hosts.hosts) {
    const prompt = h.prompt === "@paste" ? hosts.groups.paste.prompt : h.prompt;
    assert.doesNotMatch(prompt, bare, `${h.id}: a bare slash command may not exist in this host`);
    assert.match(prompt, /set up Bonsen Finance|Bonsen Finance plugin/, h.id);
    assert.ok(h.start, `${h.id} needs a start note in hosts.json`);
    assert.doesNotMatch(h.start, bare, `${h.id} start`);
  }
  const claude = hosts.hosts.find((h) => h.id === "claude-code");
  assert.match(claude.prompt, /set up Bonsen Finance/);
  assert.match(claude.start, /\/bonsen-finance:setup/);
  assert.match(hosts.hosts.find((h) => h.id === "codex").start, /\$/);
  assert.match(hosts.hosts.find((h) => h.id === "gemini-cli").start, /\/skills list/);
  const docs = read("docs/install.md");
  assert.match(docs, /\/bonsen-finance:setup/);
  assert.match(docs, /set up Bonsen Finance/);
  assert.match(read("README.md"), /prefix/i);
  for (const f of ["skills/setup/SKILL.md", "skills/run-invoice-extraction/SKILL.md"]) assert.match(read(f), /bonsen-finance:setup|prefix/i, f);
});
