#!/usr/bin/env node
// Checks skills, agents and manifests. Node stdlib only.
//   node scripts/validate.mjs                shape, frontmatter and path checks
//   node scripts/validate.mjs --base <ref>   also fail when plugin files changed since <ref> but the version did not

import { execFileSync } from "node:child_process";
import { existsSync, lstatSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const errors = [];
const fail = (m) => errors.push(m);
const read = (rel) => readFileSync(join(ROOT, rel), "utf8");

const src = JSON.parse(read("plugin.src.json"));
if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(src.name ?? "")) fail("plugin.src.json: name must be kebab-case");
if (!/^\d+\.\d+\.\d+$/.test(src.version ?? "")) fail("plugin.src.json: version must be semver");
if (src.mcpServers) fail("plugin.src.json: no mcpServers. Composio is the user's connector, not shipped here");

function frontmatter(rel) {
  const m = read(rel).match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n/);
  if (!m) return fail(`${rel}: missing frontmatter`);
  const f = {};
  for (const line of m[1].split(/\r?\n/)) {
    const i = line.indexOf(":");
    if (i > 0 && !/^\s/.test(line)) f[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return f;
}

const skills = readdirSync(join(ROOT, "skills"), { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name);
for (const name of skills) {
  const rel = `skills/${name}/SKILL.md`;
  if (!existsSync(join(ROOT, rel))) { fail(`${rel}: missing`); continue; }
  const f = frontmatter(rel);
  if (!f) continue;
  if (f.name !== name) fail(`${rel}: name "${f.name}" must match its folder`);
  if (!f.description || f.description.length > 1024) fail(`${rel}: description missing or over 1024 characters`);
  if (/: /.test(f.description ?? "") && !/^["']/.test(f.description)) fail(`${rel}: description has an unquoted ": "`);
}
if (!skills.includes(src.onboardingSkill)) fail(`onboardingSkill "${src.onboardingSkill}" is not a skill`);
if (!skills.includes("ground-rules")) fail("skills/ground-rules is required: every other skill depends on it");

for (const file of existsSync(join(ROOT, "agents")) ? readdirSync(join(ROOT, "agents")) : []) {
  const f = frontmatter(`agents/${file}`);
  if (f && (!f.name || !f.description)) fail(`agents/${file}: needs name and description`);
}

// Everything that touches an app goes through Composio: no direct connector tool names.
const DIRECT = /\b(ZohoBooks_\w+|mcp__\w*(zoho|microsoft|sharepoint)\w*)/i;
for (const rel of [...skills.map((s) => `skills/${s}/SKILL.md`), ...skills.flatMap((s) => walk(`skills/${s}/references`))]) {
  if (existsSync(join(ROOT, rel)) && DIRECT.test(read(rel))) fail(`${rel}: names a direct connector tool. Use Composio`);
}
function walk(dir) {
  return existsSync(join(ROOT, dir)) ? readdirSync(join(ROOT, dir)).map((f) => `${dir}/${f}`) : [];
}

// Skills stay short: say the goal and the limits, not every step (AGENTS.md). One text serves every run.
const words = (rel) => read(rel).split(/\s+/).filter(Boolean).length;
for (const s of skills) {
  const main = `skills/${s}/SKILL.md`;
  if (existsSync(join(ROOT, main)) && words(main) > 900) fail(`${main}: ${words(main)} words, over 900. Cut it`);
  for (const rel of walk(`skills/${s}/references`).filter((f) => f.endsWith(".md"))) {
    if (words(rel) > 1000) fail(`${rel}: ${words(rel)} words, over 1000. Cut it or split the mode`);
  }
  for (const rel of [main, ...walk(`skills/${s}/references`)]) {
    if (existsSync(join(ROOT, rel)) && /\bhosted run\b/i.test(read(rel))) fail(`${rel}: no "hosted run" branch. One text serves every run`);
  }
}

// Skill scripts are generated copies of engine modules: none is written by hand in a skill.
const modules = JSON.parse(read("engine/modules.json"));
const expected = new Set(Object.entries(modules).flatMap(([mod, list]) => list.map((s) => `skills/${s}/scripts/${mod.split("/").pop()}`)));
for (const [mod, list] of Object.entries(modules)) {
  if (!existsSync(join(ROOT, "engine", mod))) fail(`engine/modules.json: engine/${mod} does not exist`);
  for (const s of list) if (!skills.includes(s)) fail(`engine/modules.json: "${s}" is not a skill`);
}
for (const rel of skills.flatMap((s) => walk(`skills/${s}/scripts`))) {
  if (!expected.has(rel)) fail(`${rel}: not listed in engine/modules.json. Put the script in engine/ and list it there`);
}

// Every schema parses and names its draft.
for (const rel of walk("schemas")) {
  try { if (!JSON.parse(read(rel)).$schema) fail(`${rel}: missing $schema`); } catch { fail(`${rel}: not valid JSON`); }
}

function noSymlinks(dir) {
  for (const e of readdirSync(dir)) {
    if (e === ".git" || e === "node_modules") continue;
    const abs = join(dir, e), st = lstatSync(abs);
    if (st.isSymbolicLink()) fail(`${relative(ROOT, abs)}: symlinks are not allowed`);
    else if (st.isDirectory()) noSymlinks(abs);
  }
}
noSymlinks(ROOT);

const i = process.argv.indexOf("--base");
if (i !== -1) {
  const base = process.argv[i + 1];
  const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" });
  const changed = git("diff", "--name-only", `${base}...HEAD`, "--", "skills", "agents", "assets", "plugin.src.json").trim();
  if (changed) {
    const before = JSON.parse(git("show", `${base}:plugin.src.json`)).version;
    if (before === src.version) fail(`files changed since ${base} but plugin.src.json version is still ${src.version}. Bump it.`);
  }
}

if (errors.length) { console.error(`Validation failed:\n${errors.map((e) => `  - ${e}`).join("\n")}`); process.exit(1); }
console.log(`Validation passed: ${skills.length} skills.`);
