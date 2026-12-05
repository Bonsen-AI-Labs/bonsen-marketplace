#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";
import { makePdfs } from "./make-synthetic-pdfs.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const bundleCli = join(root, "skills/invoice-sop/scripts/local-bundle.mjs");
const profileCli = join(root, "skills/invoice-sop/scripts/workflow-profile.mjs");
const plugin = "bonsen-finance";

export function countAccuracy(labels, summary, fields, counts) {
  function record(name, correct) {
    const count = counts.get(name) ?? { correct: 0, total: 0 };
    count.total += 1;
    count.correct += Number(correct);
    counts.set(name, count);
  }

  for (const [index, result] of summary.results.entries()) {
    if (result.status === "scored" && !result.pdfProblem) {
      for (const cell of result.cells) record(cell.field, ["tp", "tn"].includes(cell.outcome));
    } else {
      const { expected } = labels[index];
      for (const field of fields) {
        if (Object.hasOwn(expected, field.key)) record(field.name, false);
      }
      if (Array.isArray(expected.tax_lines)) {
        for (let i = 0; i < Math.max(1, expected.tax_lines.length); i++) record("tax component", false);
      }
    }
  }
}

function run(command, args, options = {}) {
  const result = spawnSync(command, args, { encoding: "utf8", maxBuffer: 32 * 1024 * 1024, timeout: 60_000, ...options });
  if (result.error) throw result.error;
  return result;
}

function checked(result) {
  if (result.status !== 0) throw new Error((result.stderr || result.stdout || `Process exited ${result.status}`).trim());
  return result.stdout;
}

const number = (value, min, max, name, integer = false) => {
  const n = Number(value);
  if (!value.trim() || !Number.isFinite(n) || n < min || n > max || (integer && !Number.isInteger(n))) {
    throw new Error(`Invalid --${name}: ${value}`);
  }
  return n;
};

async function main() {
  const string = (value) => ({ type: "string", default: value });
  const options = {
    scorer: string(join(root, "evals/invoice-acceptance/score.mjs")),
    labels: string(join(root, "scripts/ci/fixtures/synthetic-labels.jsonl")),
    pdfs: { type: "string" },
    out: { type: "string" },
    "bundle-out": { type: "string" },
    model: string("claude-sonnet-5-5"),
    "max-budget-usd": string("3"),
    "max-turns": string("60"),
    threshold: string("0.90"),
    "field-threshold": string("0.80"),
    repeat: string("1"),
    "host-auth": { type: "boolean" },
    "dry-run": { type: "boolean" },
  };
  const { values } = parseArgs({ options });
  const threshold = number(values.threshold, 0, 1, "threshold");
  const fieldThreshold = number(values["field-threshold"], 0, 1, "field-threshold");
  const repeat = number(values.repeat, 1, 5, "repeat", true);
  const turns = number(values["max-turns"], 1, 200, "max-turns", true);
  const budget = number(values["max-budget-usd"], 0.01, 30, "max-budget-usd");
  const hostAuth = values["host-auth"];
  const dryRun = values["dry-run"];
  const bundleOut = values["bundle-out"];
  const bundleOnly = bundleOut !== undefined;
  if (bundleOnly && (!bundleOut || !values.pdfs || repeat !== 1 || hostAuth)) {
    throw new Error("--bundle-out requires an output file, --pdfs, a single run and isolated authentication");
  }
  const provided = values.pdfs
    ? readdirSync(resolve(values.pdfs), { withFileTypes: true }).filter((entry) => /\.pdf$/i.test(entry.name))
    : [];
  const scorer = bundleOnly ? null : await import(pathToFileURL(resolve(values.scorer)));
  const labels = scorer?.loadLabels(resolve(values.labels)) ?? [];
  const files = bundleOnly ? provided.map(({ name }) => name) : labels.map(({ file }) => file);
  const months = new Set(labels.map(({ expected }) => expected.bill_date?.slice(0, 7)));
  const [labelMonth] = months;
  const month = bundleOnly
    ? new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit" }).format(new Date())
    : labelMonth;
  if (!bundleOnly) {
    if (!labels.length || labels.length > 50 || months.size !== 1 || !/^\d{4}-(0[1-9]|1[0-2])$/.test(month) ||
        new Set(files).size !== files.length ||
        labels.some(({ synthetic, file, expect_unreadable }) =>
          synthetic !== true || expect_unreadable || !/^[\w.-]+\.pdf$/i.test(file) || basename(file) !== file)) {
      throw new Error("Use 1–50 readable synthetic invoices with unique PDF basenames and ISO dates in one month");
    }
    for (const { file, expected } of labels) {
      if (!scorer.FIELDS.some((field) => Object.hasOwn(expected, field.key))) {
        throw new Error(`Missing expected fields for ${file}`);
      }
    }
  }
  if (values.pdfs && (!provided.length || provided.length > 50 || provided.length !== files.length ||
      provided.some((entry) => !entry.isFile() || !files.includes(entry.name)))) {
    throw new Error("Provide 1–50 regular PDFs, one per label when scoring");
  }
  if (!dryRun && !hostAuth && !process.env.ANTHROPIC_API_KEY && !process.env.CLAUDE_CODE_OAUTH_TOKEN) {
    throw new Error("Set ANTHROPIC_API_KEY (or CLAUDE_CODE_OAUTH_TOKEN), or use --host-auth for a signed-in local session");
  }

  const work = mkdtempSync(join(tmpdir(), "bonsen-e2e-"));
  try {
    const project = join(work, "project");
    const pdfs = join(project, "pdfs");
    const out = bundleOnly ? join(work, "evidence")
      : values.out ? resolve(values.out) : mkdtempSync(join(tmpdir(), "bonsen-e2e-results-"));
    mkdirSync(out, { recursive: true });
    console.log(`Evidence directory: ${out}`);
    mkdirSync(join(project, ".bonsen"), { recursive: true });
    if (values.pdfs) {
      mkdirSync(pdfs);
      for (const file of files) copyFileSync(resolve(values.pdfs, file), join(pdfs, file));
    } else {
      makePdfs(labels, pdfs);
    }

    const metadata = JSON.parse(checked(run(process.execPath, [bundleCli, "pdf-metadata", ...files.map((file) => join(pdfs, file))])));
    const originals = new Map(metadata.map((file) => [file.name, file]));
    const env = { ...process.env, DISABLE_AUTOUPDATER: "1" };
    if (!hostAuth || dryRun) env.CLAUDE_CONFIG_DIR = join(work, "claude-config");
    const claude = (args, options = {}) => run("claude", args, { cwd: project, env, ...options });
    let pluginArgs = ["--plugin-dir", root, "--setting-sources", ""];
    let pluginPath = root;
    if (!hostAuth || dryRun) {
      checked(claude(["plugin", "marketplace", "add", root, "--scope", "user"]));
      checked(claude(["plugin", "install", `${plugin}@bonsen`, "--scope", "user"]));
      const installed = JSON.parse(checked(claude(["plugin", "list", "--json"])));
      const candidate = installed.find(({ id, enabled }) => id === `${plugin}@bonsen` && enabled);
      if (!candidate) throw new Error("Candidate plugin missing or disabled after isolated install");
      console.log(`Installed ${candidate.id} ${candidate.version} in a fresh Claude config`);
      pluginArgs = ["--setting-sources", "user"];
      pluginPath = candidate.readFromFolder ?? candidate.installPath;
    }
    if (dryRun) {
      console.log(`Dry run staged ${files.length} PDFs for ${month}, verified original metadata and installed the candidate. No model calls.`);
      return 0;
    }

    let cost = 0;
    function invoke(stage, skill, instruction, maxTurns, maxBudget) {
      const started = Date.now();
      const readTools = "Read,Glob,Grep,Skill,Agent";
      const editRule = stage === "setup" ? "Edit(/.bonsen/finance-profile.json)" : "Edit(/bundle.json)";
      const prompt = `/${plugin}:${skill}\n\n${instruction}`;
      const session = claude([
        "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", values.model,
        "--max-turns", String(maxTurns), "--max-budget-usd", String(maxBudget),
        "--permission-mode", "dontAsk", "--tools", `${readTools},Write,Edit`,
        "--allowedTools", `${readTools},${editRule}`,
        "--settings", JSON.stringify({ permissions: {
          blockReadsOutsideWorkingDirectories: true, blockWritesOutsideWorkingDirectories: true,
        } }),
        "--add-dir", join(pluginPath, "skills"), join(pluginPath, "agents"),
        "--strict-mcp-config", "--no-session-persistence", ...pluginArgs,
      ], { timeout: 12 * 60_000 });
      if (!session.stdout.trim()) throw new Error(`${stage}: Claude returned no events (exit ${session.status})`);
      const events = session.stdout.trim().split("\n").filter(Boolean).map((line) => JSON.parse(line));
      const init = events.find(({ type, subtype }) => type === "system" && subtype === "init");
      const result = events.findLast(({ type }) => type === "result");
      const evidence = {
        cli: init?.claude_code_version,
        model: init?.model,
        candidateLoaded: init?.plugins?.some(({ name }) => name === plugin),
        skillAvailable: init?.slash_commands?.includes(`${plugin}:${skill}`),
        mcpServers: init?.mcp_servers?.map(({ name }) => name),
        elapsedSeconds: (Date.now() - started) / 1000,
        turns: result?.num_turns,
        costUsd: result?.total_cost_usd,
        error: result?.is_error,
        reason: result?.api_error ?? result?.subtype,
      };
      writeFileSync(join(out, `${stage}.json`), JSON.stringify(evidence, null, 2) + "\n");
      console.log(`${stage}: ${JSON.stringify(evidence)}`);
      cost += result?.total_cost_usd ?? 0;
      if (!evidence.candidateLoaded || !evidence.skillAvailable || evidence.mcpServers?.length !== 0) {
        throw new Error(`${stage}: expected candidate skill and no MCP servers`);
      }
      if (session.status !== 0 || !result || result.is_error) {
        throw new Error(`${stage}: ${result?.api_error ?? result?.subtype ?? `Claude exited ${session.status}`}`);
      }
    }

    const profilePath = join(project, ".bonsen/finance-profile.json");
    invoke("setup", "setup", `Local mode. I am answering and confirming the local setup questions now, including permission to save.
The source is uploaded PDFs, supplied on disk in ${pdfs}. Check their filenames with Glob. The output is a CSV or Excel download.
CI Reviewer reviews and CI Approver approves. We run ad hoc, in one flat folder.
Use the working folder ${project} and save the confirmed profile to .bonsen/finance-profile.json.
This is unattended and I have already said yes. Apply the setup skill with these answers. Use local files only and stop after saving.
The runner validates the saved profile with Node outside this session.`, 15, Math.min(budget, 0.50));
    checked(run(process.execPath, [profileCli, "validate", profilePath]));
    const profile = JSON.parse(readFileSync(profilePath));
    if (profile.mode !== "local" || profile.sources.length !== 1 || profile.sources[0].kind !== "upload" ||
        profile.outputs.length !== 1 || profile.outputs[0].kind !== "csv_excel" ||
        profile.workflow.frequency !== "ad_hoc" || profile.workflow.organisation !== "flat") {
      throw new Error("Setup saved a profile that differs from the confirmed choices");
    }

    copyFileSync(profilePath, join(out, "profile.json"));

    const counts = new Map();
    let incomplete = false;
    for (let i = 1; i <= repeat; i++) {
      const bundlePath = join(project, "bundle.json");
      rmSync(bundlePath, { force: true });
      invoke(`extraction-${i}`, "run-invoice-extraction", `Use local mode for ${month}, using the saved profile and the PDFs in ${pdfs}.
The runner measured the originals with the plugin's pdf-metadata command: ${JSON.stringify(metadata)}.
Use the plugin's local invoice SOP. Read all pages of each original PDF with Read. Give the verifier the original in a separate context.
Save the plain v2 JSON review bundle to ${bundlePath}. The runner validates it outside this session. Stop after writing the file.`, turns, budget);
      if (!bundleOnly) copyFileSync(bundlePath, join(out, `bundle-${i}.json`));
      checked(run(process.execPath, [bundleCli, "validate", bundlePath]));
      const bundle = JSON.parse(readFileSync(bundlePath));
      if (bundle.month !== month) throw new Error("Bundle month differs from the requested month");
      for (const { file } of bundle.invoices) {
        const original = originals.get(file.name);
        if (original && (file.size !== original.size || file.sha256 !== original.sha256)) {
          throw new Error(`Bundle fingerprint differs from the original PDF: ${file.name}`);
        }
      }
      const bundled = new Set(bundle.invoices.map(({ file }) => file.name));
      if (bundleOnly) {
        if (bundle.invoices.length !== files.length || bundled.size !== files.length ||
            files.some((name) => !bundled.has(name))) {
          throw new Error("Bundle must contain each input PDF exactly once");
        }
        copyFileSync(bundlePath, resolve(bundleOut));
        return 0;
      }
      const summary = scorer.score(labels, bundle, { pdfs });
      writeFileSync(join(out, `report-${i}.md`), scorer.markdown(summary, { synthetic: true }));
      incomplete ||= bundle.invoices.length !== files.length || bundled.size !== files.length || summary.unlabelled.length > 0;
      countAccuracy(labels, summary, scorer.FIELDS, counts);
    }
    const fields = [...counts];
    const totals = fields.reduce((total, [, row]) => ({ correct: total.correct + row.correct, total: total.total + row.total }), { correct: 0, total: 0 });
    const accuracy = totals.correct / totals.total;
    const failing = fields.filter(([, row]) => row.correct / row.total < fieldThreshold).map(([name]) => name);
    const pass = !incomplete && accuracy >= threshold && failing.length === 0;
    const percent = (value) => `${(value * 100).toFixed(1)}%`;
    const summary = [
      "| Field | Correct | Accuracy |", "| --- | ---: | ---: |",
      ...fields.map(([name, row]) => `| ${name} | ${row.correct}/${row.total} | ${percent(row.correct / row.total)} |`),
      "", `**${pass ? "PASS" : "FAIL"}**. ${percent(accuracy)} overall across ${repeat} run(s). Gates ${percent(threshold)} overall and ${percent(fieldThreshold)} per field.`,
      ...(failing.length ? [`Below field threshold: ${failing.join(", ")}.`] : []),
      ...(incomplete ? ["At least one bundle had missing, unknown or duplicate PDF names."] : []),
      `Claude-reported cost including setup: US$${cost.toFixed(3)}.`, "",
    ].join("\n");
    writeFileSync(join(out, "summary.md"), summary);
    console.log(summary);
    return pass ? 0 : 1;
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main().then((code) => { process.exitCode = code; }).catch((error) => {
    console.error(`Plugin CI: ${error.message}`);
    process.exitCode = 2;
  });
}
