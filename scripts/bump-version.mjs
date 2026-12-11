#!/usr/bin/env node
// Bumps the patch version in plugin.src.json (and regenerates the manifests) when plugin files
// changed since <base> but the version did not. Used by CI on pull requests.
//   node scripts/bump-version.mjs origin/main
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const base = process.argv[2];
if (!base) { console.error("usage: bump-version.mjs <base-ref>"); process.exit(1); }
const git = (...a) => execFileSync("git", a, { encoding: "utf8" });
const changed = git("diff", "--name-only", `${base}...HEAD`, "--", "skills", "agents", "assets", "workflows.json", "schemas/workflows.schema.json").trim();
const src = JSON.parse(readFileSync("plugin.src.json", "utf8"));
const before = JSON.parse(git("show", `${base}:plugin.src.json`)).version;
if (!changed || before !== src.version) { console.log("no bump needed"); process.exit(0); }
const [a, b, c] = before.split(".").map(Number);
const next = `${a}.${b}.${c + 1}`;
// edit the text, not the parsed JSON, so the file keeps its formatting
writeFileSync("plugin.src.json", readFileSync("plugin.src.json", "utf8").replace(/("version":\s*")[^"]+/, `$1${next}`));
execFileSync("node", ["scripts/build-manifests.mjs"], { stdio: "inherit" });
console.log(`bumped ${before} -> ${next}`);
