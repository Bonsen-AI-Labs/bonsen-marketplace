#!/usr/bin/env node
// Prints a markdown job summary from the aggregate counts file written by `score.mjs --summary-json`.
// Reads that one file and nothing else, so it cannot leak invoice content: node summary.mjs <counts.json>
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const pct = (x) => (x === null || x === undefined ? "n/a" : `${(x * 100).toFixed(1)}%`);

export function summaryMarkdown(a) {
  const O = ["tp", "fp", "fn", "tn", "flagged"];
  const rows = [...Object.entries(a.per_field), ["All fields", { ...a.total, accuracy: a.accuracy, automated: a.automated }]];
  return [
    "## Real-invoice acceptance sample (aggregate counts only)", "",
    "Bounded sample. Counts, not a general accuracy figure. No supplier names, amounts or file names are shown here.", "",
    `Invoices: ${a.invoices}. Scored: ${a.scored}. Failed or unreadable: ${a.failed_or_unreadable} (manual fallback worked ${a.manual_fallback.worked}, failed ${a.manual_fallback.failed}, not tested ${a.manual_fallback["not tested"]}). **Wrong values nothing flags (FP): ${a.unflagged_fp}.**`, "",
    `| Field | ${O.map((o) => o.toUpperCase()).join(" | ")} | Accuracy % | Automated % |`, `|${"---|".repeat(O.length + 3)}`,
    ...rows.map(([n, c]) => `| ${n} | ${O.map((o) => c[o]).join(" | ")} | ${pct(c.accuracy)} | ${pct(c.automated)} |`), "",
    `Classification: ${a.classification.correct}/${a.classification.total}.`, "",
  ].join("\n");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv.length !== 3) { console.error("Usage: node summary.mjs <counts.json>"); process.exit(2); }
  process.stdout.write(summaryMarkdown(JSON.parse(readFileSync(process.argv[2], "utf8"))));
}
