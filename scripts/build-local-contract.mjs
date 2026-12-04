import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const plugin = new URL("../plugins/bonsen-finance/skills/invoice-sop/", import.meta.url);
const schemaPath = "references/local-bundle.schema.json";
const validatorPath = "scripts/local-validator.generated.mjs";
const licencePath = "scripts/local-validator.LICENSE.txt";
const resultsPath = "scripts/local-results.generated.mjs";
const resultsLicencePath = "scripts/local-results.LICENSE.txt";
const manifestPath = "references/local-contract.json";
const artifacts = [schemaPath, validatorPath, licencePath, resultsPath, resultsLicencePath];
const sha256 = (contents) => createHash("sha256").update(contents).digest("hex");
const file = (path) => new URL(path, plugin);

function verify() {
  const manifest = JSON.parse(readFileSync(file(manifestPath), "utf8"));
  if (!/^[0-9a-f]{40}$/.test(manifest.platform_revision)) throw new Error("Missing pinned platform revision.");
  for (const path of artifacts) {
    if (sha256(readFileSync(file(path))) !== manifest.sha256?.[path]) {
      throw new Error(`Stale local bundle artifact: ${path}`);
    }
  }
  return manifest;
}

async function generate(platform, revision) {
  const web = join(platform, "web");
  const require = createRequire(join(web, "package.json"));
  const esbuild = require("esbuild");
  const lock = JSON.parse(readFileSync(join(web, "package-lock.json"), "utf8"));
  const packages = ["zod", "write-excel-file", "fflate"];
  const dependencies = packages.map((name) => {
    const packagePath = `node_modules/${name}`;
    const root = join(web, packagePath);
    const { version } = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
    if (lock.packages[packagePath]?.version !== version) {
      throw new Error(`Run npm ci in the platform web workspace to install the locked ${name} version.`);
    }
    return { name, version, licence: readFileSync(join(root, "LICENSE"), "utf8") };
  });
  if (lock.packages["node_modules/esbuild"]?.version !== esbuild.version) {
    throw new Error("Run npm ci in the platform web workspace to install the locked esbuild version.");
  }
  const schema = execFileSync(process.execPath, ["--experimental-strip-types", "--input-type=module", "-e", `
    import { z } from "zod";
    import { reviewBundle } from "./shared/src/invoice/local-bundle.ts";
    process.stdout.write(JSON.stringify(z.toJSONSchema(reviewBundle, { reused: "ref" }), null, 2) + "\\n");
  `], { cwd: web });
  const bundle = async (contents, licence, allowedPackages) => {
    const result = await esbuild.build({
      absWorkingDir: web,
      stdin: { contents, resolveDir: web },
      bundle: true,
      write: false,
      minify: true,
      format: "esm",
      platform: "node",
      target: "node22",
      metafile: true,
      legalComments: "none",
      banner: { js: `// Generated from bonsen-platform ${revision}. Bundled licences in ${licence}.` },
    });
    const installed = Object.keys(result.metafile.inputs)
      .map((source) => /^node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(source)?.[1])
      .filter(Boolean);
    for (const name of new Set(installed)) {
      if (!allowedPackages.includes(name)) throw new Error(`Missing bundled licence for ${name}.`);
    }
    return result.outputFiles[0].contents;
  };
  const validator = await bundle(
    'export { LOCAL_LIMITS, parseReviewBundle } from "./shared/src/invoice/local-bundle.ts"; export { isLegacyBills, legacyBills } from "./shared/src/invoice/export/legacy-bills.ts";',
    "local-validator.LICENSE.txt",
    ["zod"],
  );
  const results = await bundle(
    'import "./shared/src/invoice/export/cli.ts";',
    "local-results.LICENSE.txt",
    packages,
  );
  return {
    [schemaPath]: schema,
    [validatorPath]: validator,
    [licencePath]: dependencies[0].licence,
    [resultsPath]: results,
    [resultsLicencePath]: dependencies.map(({ name, version, licence }) =>
      `${name} ${version}\n\n${licence.replace(/\r\n/g, "\n").trimEnd()}\n`).join("\n"),
  };
}

async function main(args) {
  const check = args[0] === "--check";
  const checkout = check ? args[1] : args[0];
  if (args.length > (check ? 2 : 1) || (!check && !checkout)) {
    throw new Error("Usage: node scripts/build-local-contract.mjs [--check] [platform-checkout]");
  }
  const existing = check ? verify() : null;
  if (!checkout) {
    console.log(`Local contract digests match the artifacts pinned to ${existing.platform_revision}.`);
    return;
  }
  const platform = resolve(checkout);
  const revision = execFileSync("git", ["-C", platform, "rev-parse", "HEAD"], { encoding: "utf8" }).trim();
  const changes = execFileSync("git", ["-C", platform, "status", "--porcelain", "--untracked-files=all", "--",
    "web/shared/src/invoice", "web/package-lock.json", "web/shared/package.json"], { encoding: "utf8" });
  if (changes) throw new Error("Use a clean platform invoice source and dependency lockfile to pin the local contract.");
  if (existing && revision !== existing.platform_revision) {
    throw new Error(`Use the pinned platform revision ${existing.platform_revision}.`);
  }
  const generated = await generate(platform, revision);
  const digests = Object.fromEntries(artifacts.map((path) => [path, sha256(generated[path])]));
  if (existing) {
    for (const path of artifacts) {
      if (digests[path] !== existing.sha256[path]) throw new Error(`Generated bytes differ for ${path}.`);
    }
  } else {
    for (const path of artifacts) writeFileSync(file(path), generated[path]);
    writeFileSync(file(manifestPath), JSON.stringify({ platform_revision: revision, sha256: digests }, null, 2) + "\n");
  }
  console.log(`Local contract verified against bonsen-platform ${revision}.`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  try {
    await main(process.argv.slice(2));
  } catch (failure) {
    console.error(failure.message);
    process.exitCode = 1;
  }
}
