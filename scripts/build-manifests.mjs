#!/usr/bin/env node
// Writes every manifest from plugin.src.json, the only manifest you edit, and copies each
// engine script into the skills that run it (engine/modules.json). A skill finds scripts only
// in its own folder, and symlinks are not allowed, so the copies are generated here.
//   node scripts/build-manifests.mjs          write the files
//   node scripts/build-manifests.mjs --check  exit 1 if any file is missing or stale
// The plugin ships no MCP server: Composio is the user's own connector.

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const REPO_URL = "https://github.com/Bonsen-AI-Labs/bonsen-marketplace";
const OWNER = { name: "Bonsen AI Labs", url: "https://bonsen.ai" };

const src = JSON.parse(readFileSync(join(ROOT, "plugin.src.json"), "utf8"));
const meta = {
  version: src.version, description: src.description, author: src.author, homepage: src.homepage,
  repository: REPO_URL, license: src.license, keywords: src.keywords,
};

const files = {
  // Claude Code, Claude desktop, Copilot CLI
  ".claude-plugin/plugin.json": { name: src.name, displayName: src.displayName, ...meta, icon: src.icon, privacyPolicyUrl: src.privacyPolicyUrl },
  ".claude-plugin/marketplace.json": {
    name: "bonsen", description: src.description, owner: OWNER,
    plugins: [{ name: src.name, source: "./", description: src.description }],
  },
  // Codex, ChatGPT (Agent Plugins 1.0.0)
  "plugin.json": {
    $schema: "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json", name: src.name, ...meta,
    extensions: { "com.openai": {
      onboardingSkill: `./skills/${src.onboardingSkill}/SKILL.md`,
      interface: { displayName: src.displayName, category: src.category, logo: src.icon, composerIcon: src.icon, privacyPolicyURL: src.privacyPolicyUrl },
    } },
  },
  ".agents/plugins/marketplace.json": {
    name: "bonsen", interface: { displayName: "Bonsen" },
    plugins: [{ name: src.name, source: { source: "local", path: "./" }, policy: { installation: "AVAILABLE", authentication: "ON_USE" }, category: src.category }],
  },
  // Devin
  ".devin-plugin/plugin.json": { name: src.name, ...meta, author: { name: src.author.name } },
};

// engine/<module> -> skills/<skill>/scripts/<file name>, byte for byte
const modules = JSON.parse(readFileSync(join(ROOT, "engine/modules.json"), "utf8"));
const copies = {};
for (const [mod, skills] of Object.entries(modules)) {
  for (const skill of skills) copies[`skills/${skill}/scripts/${basename(mod)}`] = readFileSync(join(ROOT, "engine", mod), "utf8");
}

const stale = [];
const outputs = [...Object.entries(files).map(([rel, json]) => [rel, JSON.stringify(json, null, 2) + "\n"]), ...Object.entries(copies)];
for (const [rel, text] of outputs) {
  const abs = join(ROOT, rel);
  if (existsSync(abs) && readFileSync(abs, "utf8") === text) continue;
  if (process.argv.includes("--check")) stale.push(rel);
  else { mkdirSync(dirname(abs), { recursive: true }); writeFileSync(abs, text); console.log(`wrote ${rel}`); }
}
if (stale.length) { console.error(`Stale: run node scripts/build-manifests.mjs\n${stale.map((f) => `  - ${f}`).join("\n")}`); process.exit(1); }
console.log("OK");
