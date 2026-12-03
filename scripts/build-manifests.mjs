#!/usr/bin/env node
// Writes every generated file from plugins/*/plugin.src.json.
//   node scripts/build-manifests.mjs          write the files
//   node scripts/build-manifests.mjs --check  exit 1 if any file is missing or stale
//
// Every per-platform format choice lives in this file. When a platform changes its
// manifest format, change the matching function below and nothing else.
//
// Build stamp: for the plugin's `build.skill`, this script writes plugin_version and sop_hash
// into the GENERATED block of skills/<skill>/SKILL.md. The skill reads its meta from there.
// sop_hash is sha256 over, in order: skills/<skill>/SKILL.md with the GENERATED block emptied
// (markers kept), then skills/<skill>/references/*.md sorted, agents/*.md sorted, then extraInputs sorted. Each file
// is fed as "<path relative to the plugin root>\n<content>\n". Any edit to the SOP, its
// references or a subagent changes the hash, and the backend stores it with every extraction.

import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

const MARKETPLACE = {
  name: "bonsen",
  displayName: "Bonsen AI",
  description: "Bonsen AI plugins for Claude, ChatGPT and Devin: connected and browser-local invoice workflows.",
  owner: { name: "Bonsen AI Labs", url: "https://bonsen.ai" },
  repository: "https://github.com/Bonsen-AI-Labs/bonsen-marketplace",
};

const AGENT_PLUGINS = "https://agent-plugins.org/schemas/1.0.0";

const metadata = (src) => ({
  version: src.version,
  description: src.description,
  author: src.author,
  homepage: src.homepage,
  repository: MARKETPLACE.repository,
  license: src.license,
  keywords: src.keywords,
});

const servers = (src, shape) =>
  Object.fromEntries(Object.entries(src.mcpServers ?? {}).map(([name, s]) => [name, shape(s)]));

// Claude Code: .claude-plugin/plugin.json. skills/, agents/ and .mcp.json load from their default locations.
const claudePlugin = (src) => ({ name: src.name, displayName: src.displayName, ...metadata(src) });

const claudeMcp = (src) => ({ mcpServers: servers(src, (s) => ({ type: "http", url: s.url })) });

// Agent Plugins 1.0.0 root plugin.json, read by OpenAI (Codex, ChatGPT). skills/ and mcp.json are discovered.
const agentPlugin = (src) => ({
  $schema: `${AGENT_PLUGINS}/plugin.schema.json`,
  name: src.name,
  ...metadata(src),
  extensions: {
    "com.openai": {
      ...(src.onboardingSkill && { onboardingSkill: `./skills/${src.onboardingSkill}/SKILL.md` }),
      interface: { displayName: src.displayName, category: src.category },
    },
  },
});

const agentMcp = (src) => ({
  $schema: `${AGENT_PLUGINS}/mcp.schema.json`,
  mcpServers: servers(src, (s) => ({ type: "streamable-http", url: s.url })),
});

// Devin: .devin-plugin/plugin.json wins over the other manifests. An inline mcpServers map suppresses
// Devin's root .mcp.json convention, so Devin never has to read Claude's "type": "http".
const devinPlugin = (src) => ({
  name: src.name,
  ...metadata(src),
  author: { name: src.author.name },
  mcpServers: servers(src, (s) => ({ type: "streamable-http", url: s.url })),
});

export const STAMP = /(<!-- BEGIN GENERATED[^\n]*-->\n)[\s\S]*?(<!-- END GENERATED -->)/;

const markdownIn = (pluginDir, rel) =>
  existsSync(join(pluginDir, rel)) ? readdirSync(join(pluginDir, rel)).filter((f) => f.endsWith(".md")).sort().map((f) => `${rel}/${f}`) : [];

function stampSkill(pluginDir, { skill, extraInputs = [] }, version) {
  const skillRel = `skills/${skill}/SKILL.md`;
  const text = readFileSync(join(pluginDir, skillRel), "utf8");
  if (!STAMP.test(text)) throw new Error(`${skillRel}: missing the <!-- BEGIN GENERATED ... --> / <!-- END GENERATED --> markers`);
  const hash = createHash("sha256");
  hash.update(`${skillRel}\n${text.replace(STAMP, "$1$2")}\n`);
  const inputs = [
    ...markdownIn(pluginDir, `skills/${skill}/references`),
    ...markdownIn(pluginDir, "agents"),
    ...[...extraInputs].sort(),
  ];
  for (const rel of inputs) {
    hash.update(`${rel}\n${readFileSync(join(pluginDir, rel), "utf8")}\n`);
  }
  const line = `**Build.** plugin_version \`${version}\`, sop_hash \`${hash.digest("hex")}\`.\n`;
  return text.replace(STAMP, `$1${line}$2`);
}

function pluginOutputs(dir, src) {
  const out = {
    [`${dir}/.claude-plugin/plugin.json`]: claudePlugin(src),
    [`${dir}/.mcp.json`]: claudeMcp(src),
    [`${dir}/plugin.json`]: agentPlugin(src),
    [`${dir}/mcp.json`]: agentMcp(src),
    [`${dir}/.devin-plugin/plugin.json`]: devinPlugin(src),
  };
  return out;
}

function marketplaceOutputs(plugins) {
  return {
    ".claude-plugin/marketplace.json": {
      name: MARKETPLACE.name,
      description: MARKETPLACE.description,
      owner: MARKETPLACE.owner,
      plugins: plugins.map(({ dir, src }) => ({ name: src.name, source: `./${dir}`, description: src.description })),
    },
    ".agents/plugins/marketplace.json": {
      name: MARKETPLACE.name,
      interface: { displayName: MARKETPLACE.displayName },
      plugins: plugins.map(({ dir, src }) => ({
        name: src.name,
        source: { source: "local", path: `./${dir}` },
        policy: { installation: "AVAILABLE", authentication: src.marketplaceAuthentication ?? "ON_INSTALL" },
        category: src.category,
      })),
    },
    ".devin-plugin/plugin.json": {
      name: MARKETPLACE.name,
      description: `Meta-plugin: installing it installs every plugin in ${MARKETPLACE.repository}.`,
      author: { name: MARKETPLACE.owner.name },
      repository: MARKETPLACE.repository,
      license: "MIT",
      requiredPlugins: plugins.map(({ dir }) => ({ source: "git-subdir", url: `${MARKETPLACE.repository}.git`, path: dir })),
    },
  };
}

export function readPlugins() {
  return readdirSync(join(ROOT, "plugins"), { withFileTypes: true })
    .filter((e) => e.isDirectory() && existsSync(join(ROOT, "plugins", e.name, "plugin.src.json")))
    .map((e) => e.name)
    .sort()
    .map((name) => {
      const dir = `plugins/${name}`;
      return { dir, src: JSON.parse(readFileSync(join(ROOT, dir, "plugin.src.json"), "utf8")) };
    });
}

export function buildOutputs() {
  const plugins = readPlugins();
  const files = Object.assign({}, ...plugins.map(({ dir, src }) => pluginOutputs(dir, src)), marketplaceOutputs(plugins));
  const out = Object.fromEntries(Object.entries(files).map(([path, json]) => [path, JSON.stringify(json, null, 2) + "\n"]));
  for (const { dir, src } of plugins) {
    if (src.build) out[`${dir}/skills/${src.build.skill}/SKILL.md`] = stampSkill(join(ROOT, dir), src.build, src.version);
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const check = process.argv.includes("--check");
  const stale = [];
  for (const [rel, text] of Object.entries(buildOutputs())) {
    const abs = join(ROOT, rel);
    const current = existsSync(abs) ? readFileSync(abs, "utf8") : null;
    if (current === text) continue;
    if (check) stale.push(rel);
    else {
      mkdirSync(dirname(abs), { recursive: true });
      writeFileSync(abs, text);
      console.log(`wrote ${rel}`);
    }
  }
  if (check && stale.length) {
    console.error(`Stale generated files. Run node scripts/build-manifests.mjs and commit:\n${stale.map((f) => `  - ${f}`).join("\n")}`);
    process.exit(1);
  }
  console.log(check ? "Generated files are up to date." : "Done.");
}
