#!/usr/bin/env node
// Checks every manifest, skill and subagent in this repo. Node stdlib only.
//   node scripts/validate.mjs                  shape, frontmatter and path checks
//   node scripts/validate.mjs --base <ref>     also fail when a plugin changed since <ref>
//                                              but its plugin.src.json version did not

import { execFileSync } from "node:child_process";
import { existsSync, lstatSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { STAMP, readPlugin } from "./build-manifests.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const errors = [];
const fail = (msg) => errors.push(msg);

const KEBAB = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const SEMVER = /^\d+\.\d+\.\d+([-+].*)?$/;
const AGENT_PLUGINS_NAME = /^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$/;
const AGENT_PLUGINS = "https://agent-plugins.org/schemas/1.0.0";

const isObject = (v) => typeof v === "object" && v !== null && !Array.isArray(v);

function readJson(rel) {
  const abs = join(ROOT, rel);
  if (!existsSync(abs)) return fail(`${rel}: missing`);
  try {
    const json = JSON.parse(readFileSync(abs, "utf8"));
    if (!isObject(json)) return fail(`${rel}: must be a JSON object`);
    return json;
  } catch (e) {
    return fail(`${rel}: invalid JSON (${e.message})`);
  }
}

function requireKeys(rel, obj, keys) {
  for (const k of keys) if (obj[k] === undefined) fail(`${rel}: missing "${k}"`);
}

function onlyKeys(rel, obj, allowed) {
  for (const k of Object.keys(obj)) if (!allowed.includes(k)) fail(`${rel}: unexpected key "${k}"`);
}

function noSymlinks(dir) {
  for (const entry of readdirSync(dir)) {
    if (entry === ".git" || entry === "node_modules") continue;
    const abs = join(dir, entry);
    const st = lstatSync(abs);
    if (st.isSymbolicLink()) fail(`${relative(ROOT, abs)}: symlinks are not allowed`);
    else if (st.isDirectory()) noSymlinks(abs);
  }
}

// Every "./..." string in a manifest must exist, relative to `base`.
function pathsExist(rel, value, base) {
  if (typeof value === "string" && value.startsWith("./")) {
    if (value.includes("..")) fail(`${rel}: path "${value}" must not contain ".."`);
    else if (!existsSync(join(ROOT, base, value))) fail(`${rel}: path "${value}" does not exist`);
  } else if (Array.isArray(value)) value.forEach((v) => pathsExist(rel, v, base));
  else if (isObject(value)) Object.values(value).forEach((v) => pathsExist(rel, v, base));
}

function frontmatter(rel) {
  const text = readFileSync(join(ROOT, rel), "utf8");
  const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n/);
  if (!m) return fail(`${rel}: missing YAML frontmatter`);
  const fields = {};
  for (const line of m[1].split(/\r?\n/)) {
    const idx = line.indexOf(":");
    if (idx <= 0 || /^\s/.test(line)) continue;
    const value = line.slice(idx + 1).trim();
    const quoted = /^(["']).*\1$/.test(value);
    if (!quoted && value.includes(": ")) fail(`${rel}: frontmatter "${line.slice(0, idx)}" has an unquoted ": ", which is invalid YAML`);
    fields[line.slice(0, idx).trim()] = value;
  }
  return fields;
}

function checkSkills(dir) {
  const skillsDir = join(ROOT, dir, "skills");
  if (!existsSync(skillsDir)) return fail(`${dir}: no skills/ directory`);
  for (const name of readdirSync(skillsDir)) {
    if (!statSync(join(skillsDir, name)).isDirectory()) continue;
    const rel = `${dir}/skills/${name}/SKILL.md`;
    if (!existsSync(join(ROOT, rel))) {
      fail(`${rel}: missing`);
      continue;
    }
    const fm = frontmatter(rel);
    if (!fm) continue;
    if (!fm.name) fail(`${rel}: frontmatter missing "name"`);
    else if (fm.name !== name) fail(`${rel}: frontmatter name "${fm.name}" must match its folder "${name}"`);
    if (!fm.description) fail(`${rel}: frontmatter missing "description"`);
    else if (fm.description.length > 1024) fail(`${rel}: description is over 1024 characters`);
  }
}

function checkAgents(dir) {
  const agentsDir = join(ROOT, dir, "agents");
  if (!existsSync(agentsDir)) return;
  for (const file of readdirSync(agentsDir).filter((f) => f.endsWith(".md"))) {
    const rel = `${dir}/agents/${file}`;
    const fm = frontmatter(rel);
    if (!fm) continue;
    if (!fm.name) fail(`${rel}: frontmatter missing "name"`);
    if (!fm.description) fail(`${rel}: frontmatter missing "description"`);
  }
}

function checkPlugin({ dir, src }) {
  const label = `${dir}/plugin.src.json`;
  requireKeys(label, src, ["name", "version", "description", "author"]);
  if (!KEBAB.test(src.name ?? "")) fail(`${label}: name must be kebab-case`);
  if (!SEMVER.test(src.version ?? "")) fail(`${label}: version "${src.version}" is not semver`);
  if (!src.author?.name) fail(`${label}: author.name is required`);
  for (const [name, s] of Object.entries(src.mcpServers ?? {})) {
    if (!/^https:\/\//.test(s.url ?? "")) fail(`${label}: mcpServers.${name}.url must be an https URL`);
  }

  const claude = readJson(`${dir}/.claude-plugin/plugin.json`);
  const agent = readJson(`${dir}/plugin.json`);
  const devin = readJson(`${dir}/.devin-plugin/plugin.json`);
  const agentMcp = readJson(`${dir}/mcp.json`);

  for (const [rel, m] of [
    [".claude-plugin/plugin.json", claude],
    ["plugin.json", agent],
    [".devin-plugin/plugin.json", devin],
  ]) {
    if (!m) continue;
    if (m.name !== src.name) fail(`${dir}/${rel}: name "${m.name}" differs from plugin.src.json`);
    if (m.version !== src.version) fail(`${dir}/${rel}: version "${m.version}" differs from plugin.src.json`);
    pathsExist(`${dir}/${rel}`, m, dir);
  }

  if (agent) {
    const rel = `${dir}/plugin.json`;
    requireKeys(rel, agent, ["$schema", "name"]);
    if (agent.$schema !== `${AGENT_PLUGINS}/plugin.schema.json`) fail(`${rel}: wrong $schema`);
    onlyKeys(rel, agent, ["$schema", "name", "version", "description", "author", "homepage", "repository", "license", "keywords", "extensions"]);
    if (!AGENT_PLUGINS_NAME.test(agent.name ?? "") || agent.name.length > 64) fail(`${rel}: name breaks the Agent Plugins pattern`);
    if (agent.author) onlyKeys(`${rel} author`, agent.author, ["name", "email", "url"]);
    for (const [ns, v] of Object.entries(agent.extensions ?? {})) if (!isObject(v)) fail(`${rel}: extensions.${ns} must be an object`);
  }

  if (agentMcp) {
    const rel = `${dir}/mcp.json`;
    requireKeys(rel, agentMcp, ["$schema", "mcpServers"]);
    onlyKeys(rel, agentMcp, ["$schema", "mcpServers"]);
    if (agentMcp.$schema !== `${AGENT_PLUGINS}/mcp.schema.json`) fail(`${rel}: wrong $schema`);
    for (const [name, s] of Object.entries(agentMcp.mcpServers ?? {})) {
      if (s.type !== "streamable-http" && s.type !== "sse") fail(`${rel}: ${name}.type must be "streamable-http" or "sse"`);
      requireKeys(`${rel} ${name}`, s, ["url"]);
      onlyKeys(`${rel} ${name}`, s, ["type", "url", "headers"]);
    }
  }

  if (claude) {
    const rel = `${dir}/.claude-plugin/plugin.json`;
    for (const [name, m] of Object.entries(claude.mcpServers ?? {})) {
      if (m.type !== "http") fail(`${rel}: ${name}.type must be "http" for Claude`);
      if (!m.url) fail(`${rel}: ${name}.url is required`);
    }
  }

  const gemini = readJson(`${dir}/gemini-extension.json`);
  if (gemini) {
    if (gemini.name !== src.name || gemini.version !== src.version) fail(`${dir}/gemini-extension.json: name or version differs from plugin.src.json`);
    if (gemini.contextFileName && !existsSync(join(ROOT, dir, gemini.contextFileName))) fail(`${dir}/gemini-extension.json: ${gemini.contextFileName} is missing`);
  }

  if (devin && devin.mcpServers !== undefined && !isObject(devin.mcpServers)) fail(`${dir}/.devin-plugin/plugin.json: mcpServers must be an object`);

  if (src.build) {
    const rel = `${dir}/skills/${src.build.skill}/SKILL.md`;
    const block = existsSync(join(ROOT, rel)) && readFileSync(join(ROOT, rel), "utf8").match(STAMP)?.[0];
    const stamp = block?.match(/plugin_version `([^`]+)`, sop_hash `([0-9a-f]{64})`/);
    if (!block) fail(`${rel}: missing the GENERATED build block`);
    else if (!stamp) fail(`${rel}: GENERATED block has no plugin_version and sha256 sop_hash. Run node scripts/build-manifests.mjs`);
    else if (stamp[1] !== src.version) fail(`${rel}: stamped plugin_version ${stamp[1]} differs from plugin.src.json`);
  }

  checkSkills(dir);
  checkAgents(dir);
}

function checkMarketplaces([{ src }]) {
  const claudeRel = ".claude-plugin/marketplace.json";
  const claude = readJson(claudeRel);
  if (claude) {
    requireKeys(claudeRel, claude, ["name", "owner", "plugins"]);
    if (!claude.owner?.name) fail(`${claudeRel}: owner.name is required`);
    for (const p of claude.plugins ?? []) {
      requireKeys(`${claudeRel} ${p.name}`, p, ["name", "source"]);
      if (p.name !== src.name) fail(`${claudeRel}: unknown plugin "${p.name}"`);
      if (typeof p.source !== "string" || !existsSync(join(ROOT, p.source, ".claude-plugin/plugin.json")))
        fail(`${claudeRel}: ${p.name} source "${p.source}" has no .claude-plugin/plugin.json`);
    }
  }

  const openaiRel = ".agents/plugins/marketplace.json";
  const openai = readJson(openaiRel);
  if (openai) {
    requireKeys(openaiRel, openai, ["name", "plugins"]);
    for (const p of openai.plugins ?? []) {
      const label = `${openaiRel} ${p.name}`;
      requireKeys(label, p, ["name", "source", "policy", "category"]);
      if (p.name !== src.name) fail(`${openaiRel}: unknown plugin "${p.name}"`);
      if (!p.policy?.installation || !["ON_INSTALL", "ON_USE"].includes(p.policy?.authentication)) {
        fail(`${label}: policy.installation and a recognised policy.authentication are required`);
      }
      const path = p.source?.path;
      if (p.source?.source !== "local" || !path?.startsWith("./") || !existsSync(join(ROOT, path, "plugin.json")))
        fail(`${label}: source must be a local "./" path to a folder with plugin.json`);
    }
  }

  if (!existsSync(join(ROOT, "AGENTS.md"))) fail("AGENTS.md: missing");
}

function git(...args) {
  return execFileSync("git", args, { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
}

// Everything a host installs. Docs, tests and build scripts are not part of the plugin.
// "plugins" is where the plugin lived before it moved to the repo root.
const PLUGIN_PATHS = ["plugins", "skills", "agents", ".claude-plugin", ".agents", ".devin-plugin", "plugin.json", "mcp.json", "gemini-extension.json", "GEMINI.md", "plugin.src.json", "scripts/bonsen-export.mjs"];

function checkVersionBumps([{ src }], base) {
  const changed = git("diff", "--name-only", `${base}...HEAD`, "--", ...PLUGIN_PATHS).trim();
  if (!changed) return;
  let before;
  for (const path of ["plugin.src.json", "plugins/bonsen-finance/plugin.src.json"]) {
    try {
      before = JSON.parse(git("show", `${base}:${path}`)).version;
      break;
    } catch {}
  }
  if (!before) return; // the plugin is new on this branch
  if (before === src.version) fail(`plugin files changed since ${base} but plugin.src.json version is still ${src.version}. Bump it.`);
}

const plugins = [{ dir: ".", src: readPlugin() }];
noSymlinks(ROOT);
plugins.forEach(checkPlugin);
checkMarketplaces(plugins);
const baseIdx = process.argv.indexOf("--base");
if (baseIdx !== -1) checkVersionBumps(plugins, process.argv[baseIdx + 1]);

if (errors.length) {
  console.error(`Validation failed with ${errors.length} error(s):`);
  for (const e of errors) console.error(`  - ${e}`);
  process.exit(1);
}
console.log("Validation passed.");
