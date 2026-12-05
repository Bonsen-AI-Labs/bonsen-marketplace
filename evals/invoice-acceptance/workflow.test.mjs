import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { score, run, aggregate } from "./score.mjs";
import { summaryMarkdown } from "./summary.mjs";

const FIX = new URL("./fixtures/synthetic/", import.meta.url).pathname;
const YML = readFileSync(new URL("../../.github/workflows/real-invoice-eval.yml", import.meta.url), "utf8");
const live = YML.split("\n").filter((l) => !l.trim().startsWith("#")).join("\n"); // YAML minus comment lines
const step = (name) => live.split(/\n      - /).find((s) => s.includes(`name: ${name}`)) ?? assert.fail(`no step "${name}"`);

test("workflow: no pull_request trigger of any kind, even in a comment", () => {
  assert.doesNotMatch(YML, /pull_request/);
  const on = /^on:\n((?:[ ]+.*\n|\n)+?)(?=\S)/m.exec(live + "\n")[1];
  const triggers = [...on.matchAll(/^ {2}(\w+):/gm)].map((m) => m[1]);
  assert.deepEqual(triggers.filter((t) => !["workflow_dispatch", "schedule"].includes(t)), []);
  assert.ok(triggers.includes("workflow_dispatch"));
});

test("workflow: runs only in the protected environment, with read-only repo permission and OIDC", () => {
  assert.match(live, /environment: eval-real-invoices/);
  assert.match(live, /^permissions:\n  contents: read$/m);
  assert.doesNotMatch(live, /contents: write|pull-requests|packages: write/);
  assert.match(live, /id-token: write/);
});

test("workflow: every action is pinned to a commit SHA", () => {
  const uses = [...live.matchAll(/uses: (\S+)/g)].map((m) => m[1]);
  assert.ok(uses.length >= 4);
  for (const u of uses) assert.match(u, /@[0-9a-f]{40}$/, u);
});

test("workflow: the job summary step reads only the aggregate json", () => {
  const s = step("Job summary (aggregate counts only)");
  assert.match(s, /summary\.mjs "\$WORK\/aggregate\.json" >> "\$GITHUB_STEP_SUMMARY"/);
  assert.doesNotMatch(s, /report|labels|bundle|SAMPLE|pdfs/);
  // and no step anywhere writes real files to the log or the summary other than that one
  assert.equal([...live.matchAll(/GITHUB_STEP_SUMMARY/g)].length, 1);
  assert.doesNotMatch(live, /\b(cat|head|tail|less|jq|xxd|strings)\b[^\n]*(labels|bundle|report|SAMPLE|WORK|pdfs)/);
  assert.doesNotMatch(live, /set -x|xtrace|ACTIONS_STEP_DEBUG|ACTIONS_RUNNER_DEBUG/);
});

test("workflow: score writes to files only; the sample is downloaded silently; cleanup always runs", () => {
  const sc = step("Score");
  assert.match(sc, /--out "\$WORK\/report\.md"/);
  assert.match(sc, /--summary-json "\$WORK\/aggregate\.json"/);
  assert.doesNotMatch(sc, /--json|--xlsx/);
  const dl = step("Download the pinned sample");
  assert.match(dl, /--no-progress/);
  assert.match(dl, /-o none/);
  assert.doesNotMatch(dl, /blob list|\bls\b|\bfind\b[^|]*-print|\bcat\b/);
  assert.match(live, /name: Delete the downloaded invoices\n\s+if: always\(\)\n\s+run: \|\n\s+rm -rf "\$WORK"/);
});

test("workflow: the full report artifact is off by default, private-repo only, retained one day", () => {
  assert.match(YML, /keep_report:[\s\S]*?default: false/);
  const a = step("Keep the full report (private repo only, 1 day)");
  assert.match(a, /if: \$\{\{ inputs\.keep_report && github\.event\.repository\.private \}\}/);
  assert.match(a, /retention-days: 1/);
  assert.match(a, /path: .*report\.md/);
  assert.equal([...live.matchAll(/upload-artifact/g)].length, 1);
});

test("workflow: the plugin hook receives the PDF directory and output path and hides its output", () => {
  const h = step("Produce the bundle (headless plugin run)");
  assert.match(h, /HOOK=scripts\/ci\/produce-bundle\.sh/);
  assert.match(h, /"\$HOOK" "\$SAMPLE\/pdfs" "\$WORK\/bundle\.json"/);
  assert.match(h, />\/dev\/null 2>&1/);
});

test("aggregate counts contain no file names, ids, suppliers or amounts from the labels or bundle", () => {
  const { summary } = run({ bundle: FIX + "bundle.json", labels: FIX + "labels.jsonl" });
  const text = JSON.stringify(aggregate(summary));
  assert.doesNotMatch(text, /syn-0|Synthetic|SYN-|SYNTH|1180|\.pdf/);
  const md = summaryMarkdown(JSON.parse(text));
  assert.doesNotMatch(md, /syn-0|Synthetic|SYN-|SYNTH|\.pdf/);
  assert.match(md, /aggregate counts only/);
  // numbers only, apart from field names
  const nums = JSON.stringify(aggregate(summary), (k, v) => (typeof v === "string" ? assert.fail(`string value ${k}`) : v));
  assert.ok(nums);
});

test("an unusable label raises an error that does not echo the label value", () => {
  const bundle = { invoices: [{ id: "a", file: { name: "secret-supplier.pdf" }, extraction: { bill_date: { value: "2026-01-01" } }, verification: null }] };
  try {
    score([{ file: "secret-supplier.pdf", expected: { bill_date: "03/11/2026" } }], bundle);
    assert.fail("should throw");
  } catch (e) {
    assert.doesNotMatch(e.message, /03\/11\/2026|secret-supplier/);
    assert.match(e.message, /label 1/);
  }
});

test("workflow: the labels hash is required, an empty or mismatched PDF set fails, and Azure is gone before the plugin hook", () => {
  const dl = step("Download the pinned sample");
  assert.match(dl, /for v in PREFIX LABELS_SHA256 ACCOUNT CONTAINER/);
  assert.doesNotMatch(dl, /if \[ -n "\$LABELS_SHA256" \]/);
  assert.match(dl, /\[ "\$PDFS" -gt 0 \] && \[ "\$PDFS" -eq "\$LABELS" \]/);
  assert.match(dl, />\/dev\/null 2>&1 \\\n\s+\|\| \{ echo "::error::download failed/);
  assert.ok(dl.indexOf("az logout") > dl.indexOf("download-batch"));
  assert.match(dl, /rm -rf "\$HOME\/\.azure"/);
  assert.ok(live.indexOf("Download the pinned sample") < live.indexOf("Produce the bundle"));
  assert.match(step("Produce the bundle (headless plugin run)"), /env -u ACTIONS_ID_TOKEN_REQUEST_URL -u ACTIONS_ID_TOKEN_REQUEST_TOKEN "\$HOOK"/);
});

test("workflow: secrets are passed per step, never job-wide, and the job runs only from main", () => {
  const job = live.slice(live.indexOf("jobs:"), live.indexOf("    steps:"));
  assert.doesNotMatch(job, /secrets\./);
  assert.doesNotMatch(job, /\n    env:/);
  assert.match(live, /if: github\.ref == 'refs\/heads\/main'/);
  const holders = live.split(/\n      - /).filter((s) => /secrets\./.test(s)).map((s) => /name: (.*)/.exec(s)[1]);
  assert.deepEqual(holders, [
    "Azure login (OIDC, read-only identity)",
    "Download the pinned sample",
    "Produce the bundle (headless plugin run)",
  ]);
});

test("workflow: scoring requires every label scored; keep_report is refused loudly on a public repo before any download", () => {
  assert.match(step("Score"), /--require-all/);
  const refuse = step("Refuse keep_report on a public repo");
  assert.match(refuse, /if: \$\{\{ inputs\.keep_report && !github\.event\.repository\.private \}\}/);
  assert.match(refuse, /exit 1/);
  assert.ok(live.indexOf("Refuse keep_report") < live.indexOf("Azure login"));
});
