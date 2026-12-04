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

test("every host manifest sends X-Bonsen-Plugin-Version with the plugin version to the Bonsen MCP server", () => {
  const { version } = JSON.parse(read("plugin.src.json"));
  const servers = [
    [".claude-plugin/plugin.json", "mcpServers"],
    ["mcp.json", "mcpServers"],
    [".devin-plugin/plugin.json", "mcpServers"],
    ["gemini-extension.json", "mcpServers"],
  ];
  for (const [file, key] of servers) {
    const list = Object.values(JSON.parse(read(file))[key]);
    assert.ok(list.length, file);
    for (const s of list) assert.equal(s.headers?.["X-Bonsen-Plugin-Version"], version, file);
  }
});

test("the plugin's own scripts make no network calls, so the MCP server is the only request path", () => {
  for (const f of ["scripts/bonsen-export.mjs", "skills/invoice-sop/scripts/local-bundle.mjs"]) {
    assert.doesNotMatch(read(f), /\bfetch\(|node:https?|XMLHttpRequest/, f);
  }
});
