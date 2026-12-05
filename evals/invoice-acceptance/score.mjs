#!/usr/bin/env node
// Acceptance scorer for invoice extraction: a Node port of the Luca evals (accuracy, classification,
// markdown and excel reports) that scores a bonsen.invoice.bundle/v2 instead of a pipeline run.
//   node score.mjs --bundle <bundle.json> --labels <labels.jsonl> [--out report.md] [--xlsx report.xlsx]
//                  [--json report.json] [--summary-json counts.json] [--pdfs <dir>] [--min-confidence 0.9] [--strict] [--require-all] [--fail-under <pct>]
// Stdlib only. Prints the markdown report unless --out is given. Importable: run({ bundle, labels, ... }).

import { closeSync, existsSync, openSync, readFileSync, readSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { xlsx } from "./xlsx.mjs";

export const OUTCOMES = ["tp", "fp", "fn", "tn", "flagged"];
// Amounts and rates compare in minor units (x100, rounded), so 1180.01 vs 1180 is a one-cent error however floats fall.
const minor = (x) => Math.round(x * 100);
const LEGAL = /\b(pvt|private|ltd|limited|llp|llc|inc|incorporated|corp|corporation|co|gmbh|pty|plc)\b/g;
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const alnum = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");

// Normalisers return a canonical value, or undefined when the value is unusable.
export const norm = {
  text: (s) => alnum(String(s).toLowerCase().replace(/&/g, " and ").replace(LEGAL, " ")),
  id: (s) => alnum(s), // case and separators ignored, leading zeros kept
  code: (s) => alnum(s),
  amount(n) {
    const x = typeof n === "string" && n.trim() !== "" ? Number(n.replace(/,/g, "")) : n;
    return typeof x === "number" && Number.isFinite(x) ? x : undefined;
  },
  // ISO date or datetime, or "3 Nov 2026". Numeric d/m/y is ambiguous, so it is refused.
  date(s) {
    s = String(s).trim();
    let m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$/.exec(s);
    if (!m) {
      const t = /^(\d{1,2})[ -]([A-Za-z]{3})[a-z]*[ -,]*(\d{4})$/.exec(s);
      const mi = t && MONTHS.indexOf(t[2].toLowerCase());
      if (!t || mi < 0) return undefined;
      m = [0, t[3], String(mi + 1).padStart(2, "0"), t[1].padStart(2, "0")];
    }
    const [, y, mo, d] = m;
    const dt = new Date(Date.UTC(+y, +mo - 1, +d));
    return dt.getUTCMonth() === +mo - 1 && dt.getUTCDate() === +d ? `${y}-${mo}-${d}` : undefined;
  },
};

export const equal = (kind, a, b) =>
  a !== undefined && b !== undefined && (kind === "amount" ? minor(a) === minor(b) : a === b);
// Tax line numbers: an absent rate or amount on both sides is a match (an unrated tax line is legitimate).
const same = (a, b) => (a == null && b == null) || (a != null && b != null && equal("amount", a, b));

const read = (r) => (r && r.value !== undefined ? r.value : null);
const conf = (r) => (r && typeof r.confidence === "number" ? r.confidence : null);
// Critical field: label key (also the bundle extraction key), kind, and the verifier's key if it reads it.
export const FIELDS = [
  { name: "supplier", key: "vendor_name", kind: "text", ver: null },
  { name: "invoice number", key: "bill_number", kind: "id", ver: "bill_number" },
  { name: "date", key: "bill_date", kind: "date", ver: "bill_date" },
  { name: "tax ID", key: "vendor_tax_id", kind: "code", ver: "vendor_tax_id", obj: true },
  { name: "currency", key: "currency_code", kind: "code", ver: "currency_code" },
  { name: "subtotal", key: "subtotal", kind: "amount", ver: "subtotal" },
  { name: "tax value", key: "tax_total", kind: "amount", ver: "tax_total" },
  { name: "tax %", key: "tax_rate", kind: "amount", ver: null },
  { name: "total", key: "total", kind: "amount", ver: "total" },
];
export const FIELD_NAMES = [...FIELDS.map((f) => f.name), "tax component"];

const clean = (kind, v) => (v === null || v === undefined || (typeof v === "string" && v.trim() === "") ? null : norm[kind](v)); // blank counts as nothing
const pick = (f, reading) => (f.obj ? read(reading)?.value ?? null : read(reading));

// Luca's outcome(): null answer is tn/fn; a wrong answer is fp unless something catches it (flagged).
// Here "something" = the independent reading is absent or disagrees, or confidence < minConfidence.
function fieldCell(f, label, extraction, verification, { minConfidence = 0 } = {}) {
  if (label[f.key] === undefined) return null; // not labelled: not counted
  const expRaw = label[f.key], exp = clean(f.kind, expRaw);
  const cell = (outcome, got, note = "", caughtBy = "") => ({ field: f.name, expected: expRaw ?? "(none)", got: got ?? "(none)", outcome, note, caughtBy });
  if (exp === undefined) throw new Error(`the "${f.name}" label is not a usable ${f.kind}`); // never echo the label: it may be real data
  const reading = extraction[f.key], raw = pick(f, reading), got = clean(f.kind, raw);
  if (got === undefined) return cell("fp", raw, "unparseable value");
  if (got === null) return cell(exp === null ? "tn" : "fn", raw, exp === null ? "" : "nothing extracted");
  if (exp !== null && equal(f.kind, got, exp)) return cell("tp", raw);
  // Wrong value asserted. Is anything besides the approver able to catch it?
  const c = conf(reading);
  if (minConfidence && c !== null && c < minConfidence) return cell("flagged", raw, `confidence ${c} below ${minConfidence}`, "low confidence");
  if (!f.ver) return cell("fp", raw, "the verifier does not read this field");
  if (!verification) return cell("flagged", raw, "no independent reading", "no independent reading");
  const v = clean(f.kind, pick({ obj: f.obj }, verification[f.ver]));
  if (v === null || v === undefined || !equal(f.kind, got, v)) return cell("flagged", raw, "verifier disagrees", "verifier");
  return cell("fp", raw, "verifier repeats the wrong value");
}

const show = (c) => `${c.kind} ${c.rate ?? "?"}% = ${c.amount ?? "?"}`;
// Tax components: each labelled one needs an extracted line of the same kind, rate and amount.
// Missing = fn, wrong or extra = fp. Never flagged: the verifier does not read components.
function taxCells(label, extraction) {
  if (!Array.isArray(label.tax_lines)) return [];
  const lines = [...(extraction.tax_lines ?? [])];
  const cell = (outcome, expected, got, note = "") => ({ field: "tax component", expected, got, outcome, note, caughtBy: "" });
  const cells = [];
  for (const c of label.tax_lines) {
    const i = lines.findIndex((l) => l.kind === c.kind && same(l.amount, c.amount) && same(l.rate, c.rate));
    if (i >= 0) { lines.splice(i, 1); cells.push(cell("tp", show(c), show(c))); continue; }
    const j = lines.findIndex((l) => l.kind === c.kind);
    if (j < 0) cells.push(cell("fn", show(c), "(none)", "component not extracted"));
    else { cells.push(cell("fp", show(c), show(lines[j]), "wrong rate or amount")); lines.splice(j, 1); }
  }
  for (const l of lines) cells.push(cell("fp", "(none)", show(l), "extra component"));
  if (!label.tax_lines.length && !cells.length) cells.push(cell("tn", "(none)", "(none)"));
  return cells;
}

// Luca's classification eval: is each value filed under the right kind? A component with the same
// amount and rate as another (CGST = SGST) can't be told apart by value, so either kind counts.
// Also checks the tax ID kind when the label carries `vendor_tax_id_kind`.
function classification(label, extraction) {
  const items = [];
  const want = Array.isArray(label.tax_lines) ? label.tax_lines : [];
  for (const c of want) {
    const l = (extraction.tax_lines ?? []).find((x) => same(x.amount, c.amount) && same(x.rate, c.rate));
    if (!l) continue; // value not read: already an accuracy miss, not a classification one
    const ok = l.kind === c.kind || want.some((o) => o.kind === l.kind && same(o.amount, c.amount) && same(o.rate, c.rate));
    items.push({ item: show(c), expected: c.kind, got: l.kind, ok });
  }
  if (label.vendor_tax_id_kind) {
    const got = read(extraction.vendor_tax_id)?.kind;
    if (got) items.push({ item: "tax ID", expected: label.vendor_tax_id_kind, got, ok: got === label.vendor_tax_id_kind });
  }
  return items;
}

export function loadLabels(path) {
  return readFileSync(path, "utf8").split("\n").map((l, i) => [l.trim(), i + 1]).filter(([l]) => l).map(([l, n]) => {
    let rec;
    try { rec = JSON.parse(l); } catch { throw new Error(`${path}:${n}: not valid JSON`); }
    if (!rec.file || typeof rec.expected !== "object" || !rec.expected) throw new Error(`${path}:${n}: needs "file" and "expected"`);
    return rec;
  });
}

const isPdf = (p) => {
  if (!existsSync(p)) return false;
  const fd = openSync(p, "r"); const b = Buffer.alloc(5);
  readSync(fd, b, 0, 5, 0); closeSync(fd);
  return b.toString("ascii") === "%PDF-";
};

// One result per label, plus bundle invoices that have no label.
export function score(labels, bundle, { pdfs, ...opts } = {}) {
  const byFile = new Map(bundle.invoices.map((i) => [i.file.name, i]));
  const results = labels.map((label, n) => {
    const inv = byFile.get(label.file);
    byFile.delete(label.file);
    const r = { id: label.id ?? label.file, file: label.file, cells: [], classification: [], status: "scored", fallback: label.manual_fallback ?? "not tested", expectUnreadable: !!label.expect_unreadable };
    if (pdfs && !isPdf(join(pdfs, label.file))) r.pdfProblem = "PDF missing or not a PDF in --pdfs";
    if (!inv) return { ...r, status: "NOT IN BUNDLE" };
    if (!inv.extraction) return { ...r, status: "FAILED", error: "no extraction in bundle" };
    r.verified = !!inv.verification;
    try {
      for (const f of FIELDS) { const c = fieldCell(f, label.expected, inv.extraction, inv.verification, opts); if (c) r.cells.push(c); }
    } catch (e) { throw new Error(`label ${n + 1}: ${e.message}`); } // by position, not by file name
    r.cells.push(...taxCells(label.expected, inv.extraction));
    r.classification = classification(label.expected, inv.extraction);
    return r;
  });
  return summarise(results, [...byFile.keys()]);
}

const rate = (n, d) => (d ? n / d : null); // no denominator is "n/a", never 100%
const counts = (cells) => Object.fromEntries(OUTCOMES.map((o) => [o, cells.filter((c) => c.outcome === o).length]));
export const accuracy = (c) => rate(c.tp + c.tn + c.flagged, OUTCOMES.reduce((s, o) => s + c[o], 0)); // flagged count as correct: a human reviews them
export const automated = (c) => rate(c.tp + c.tn, OUTCOMES.reduce((s, o) => s + c[o], 0)); // answered right with no human review

function summarise(results, unlabelled) {
  const scored = results.filter((r) => r.status === "scored");
  const all = scored.flatMap((r) => r.cells.map((c) => ({ ...c, id: r.id, file: r.file })));
  const perField = FIELD_NAMES.map((name) => ({ name, counts: counts(all.filter((c) => c.field === name)) })).filter((x) => OUTCOMES.some((o) => x.counts[o]));
  const total = counts(all);
  const cls = scored.flatMap((r) => r.classification);
  return {
    results, unlabelled, all, perField, total,
    accuracy: accuracy(total), automated: automated(total),
    classification: { correct: cls.filter((c) => c.ok).length, total: cls.length, wrong: cls.filter((c) => !c.ok) },
    // a wrong value nothing but the approver would stop: the number that must be zero before approving anything
    unflagged: total.fp,
    failed: results.filter((r) => r.status !== "scored" || r.pdfProblem),
  };
}

const esc = (s) => String(s ?? "").replace(/\|/g, "\\|").replace(/\n/g, " ");
const pct = (x) => (x === null ? "n/a" : `${(x * 100).toFixed(1)}%`);

export function tables(s) {
  const mismatches = s.all.filter((c) => c.outcome !== "tp" && c.outcome !== "tn");
  return {
    perField: [["Field", ...OUTCOMES.map((o) => o.toUpperCase()), "Accuracy %", "Automated %"], ...s.perField.map(({ name, counts: c }) => [name, ...OUTCOMES.map((o) => c[o]), pct(accuracy(c)), pct(automated(c))]), ["All fields", ...OUTCOMES.map((o) => s.total[o]), pct(s.accuracy), pct(s.automated)]],
    mismatches: [["Invoice", "Field", "Expected", "Extracted", "Outcome", "Flagged by", "Note"], ...mismatches.map((c) => [c.file, c.field, String(c.expected), String(c.got), c.outcome.toUpperCase(), c.caughtBy || (c.outcome === "fn" ? "n/a, empty" : "NOBODY"), c.note])],
    failed: [["Invoice", "Result", "Manual fallback"], ...s.failed.map((r) => [r.file, [r.status !== "scored" ? r.status : "", r.error, r.pdfProblem].filter(Boolean).join(": "), r.fallback])],
    classification: [["Invoice", "Item", "Expected kind", "Extracted kind"], ...s.results.flatMap((r) => r.classification.filter((c) => !c.ok).map((c) => [r.file, c.item, c.expected, c.got]))],
  };
}

const md = (rows) => rows.length < 2 ? "None." : [rows[0], rows[0].map(() => "---"), ...rows.slice(1)].map((r) => `| ${r.map(esc).join(" | ")} |`).join("\n");

export function markdown(s, { synthetic = false } = {}) {
  const t = tables(s), withReading = s.results.filter((r) => r.status === "scored" && !r.verified).map((r) => r.file);
  return [
    "# Invoice extraction acceptance sample", "",
    synthetic ? "> **SYNTHETIC SAMPLE. Not real invoices. Proves the harness, says nothing about extraction quality.**" : "> Bounded acceptance sample. Counts over these invoices only, not a general accuracy figure.", "",
    `Invoices labelled: ${s.results.length}. Failed or unreadable: ${s.failed.length}. **Wrong values nothing but the approver would catch (FP): ${s.unflagged}.**`, "",
    "## Accuracy per field", "", md(t.perField), "",
    "TP right. TN nothing printed, nothing extracted. FN printed but nothing extracted. FP a wrong value that nothing flags. FLAGGED a wrong value the independent reading disagrees with, or that has no independent reading. Accuracy % = (TP + TN + FLAGGED) / total. Automated % = (TP + TN) / total.", "",
    "## Mismatches", "", md(t.mismatches), "",
    `## Classification`, "", `Tax component and tax ID kinds: ${s.classification.correct}/${s.classification.total} = ${pct(rate(s.classification.correct, s.classification.total))}`, "", s.classification.wrong.length ? md(t.classification) : "", "",
    "## Failed or unreadable invoices and manual fallback", "", md(t.failed), "",
    "## Other", "",
    `- Bundle invoices with no label (ignored): ${s.unlabelled.length ? s.unlabelled.join(", ") : "none"}`,
    `- Invoices with no independent reading: ${withReading.length ? withReading.join(", ") : "none"}`,
    "- The verifier reads only tax ID, invoice number, date, subtotal, tax value, total and currency. Supplier, tax % and tax components are never cross-checked, so a wrong value there is always FP. Every local-mode bundle exports as \"Needs review\" until a person approves it in the browser.", "",
  ].join("\n");
}

export function workbook(s) {
  const t = tables(s);
  return xlsx([["Accuracy per field", t.perField], ["Mismatches", t.mismatches], ["Failed and fallback", t.failed], ["Classification", t.classification]]);
}

// Counts only: no file names, no values. Safe for a public job summary.
export function aggregate(s) {
  return {
    invoices: s.results.length,
    scored: s.results.filter((r) => r.status === "scored").length,
    failed_or_unreadable: s.failed.length,
    manual_fallback: Object.fromEntries(["worked", "failed", "not tested"].map((k) => [k, s.failed.filter((r) => r.fallback === k).length])),
    unlabelled_in_bundle: s.unlabelled.length,
    total: s.total, accuracy: s.accuracy, automated: s.automated, unflagged_fp: s.unflagged,
    per_field: Object.fromEntries(s.perField.map((f) => [f.name, { ...f.counts, accuracy: accuracy(f.counts), automated: automated(f.counts) }])),
    classification: { correct: s.classification.correct, total: s.classification.total },
  };
}

export function run({ bundle, labels, pdfs, minConfidence }) {
  let b = bundle;
  if (typeof bundle === "string") {
    try { b = JSON.parse(readFileSync(bundle, "utf8")); } catch { throw new Error("bundle is not valid JSON"); } // never echo content
  }
  if (!b || !Array.isArray(b.invoices) || !b.invoices.length) throw new Error("Not an invoice bundle (no invoices).");
  const l = typeof labels === "string" ? loadLabels(labels) : labels;
  if (!l.length) throw new Error("No labels.");
  const summary = score(l, b, { pdfs, minConfidence });
  // A run that scored nothing must not look like a pass.
  if (!summary.results.some((r) => r.status === "scored") || !summary.all.length) {
    throw new Error(`Nothing was scored: ${l.length} labels, ${b.invoices.length} bundle invoices, ${summary.results.filter((r) => r.status === "scored").length} matched by file name.`);
  }
  return { summary, markdown: markdown(summary, { synthetic: l.length > 0 && l.every((x) => x.synthetic) }) };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const a = process.argv.slice(2);
  const opt = (k) => (a.includes(k) ? a[a.indexOf(k) + 1] : undefined);
  if (!opt("--labels") || !opt("--bundle")) {
    console.error("Usage: node score.mjs --bundle <bundle.json> --labels <labels.jsonl> [--out report.md] [--xlsx report.xlsx] [--json report.json] [--summary-json counts.json] [--pdfs <dir>] [--min-confidence 0.9] [--strict] [--require-all] [--fail-under <pct>]");
    process.exit(2);
  }
  try {
    const { summary, markdown: text } = run({ bundle: opt("--bundle"), labels: opt("--labels"), pdfs: opt("--pdfs"), minConfidence: opt("--min-confidence") ? Number(opt("--min-confidence")) : 0 });
    if (opt("--out")) writeFileSync(opt("--out"), text); else process.stdout.write(text);
    if (opt("--xlsx")) writeFileSync(opt("--xlsx"), workbook(summary));
    if (opt("--json")) writeFileSync(opt("--json"), JSON.stringify({ total: summary.total, accuracy: summary.accuracy, automated: summary.automated, unflagged: summary.unflagged, perField: summary.perField, classification: summary.classification, failed: summary.failed.map((r) => ({ file: r.file, status: r.status, fallback: r.fallback })), mismatches: tables(summary).mismatches.slice(1) }, null, 2) + "\n");
    if (opt("--summary-json")) writeFileSync(opt("--summary-json"), JSON.stringify(aggregate(summary), null, 2) + "\n");
    // Gates are opt-in. The real-invoice acceptance sample passes neither; a CI runner on synthetic PDFs may.
    if (a.includes("--strict") && summary.unflagged) process.exit(1);
    if (a.includes("--require-all") && summary.failed.length) process.exit(1); // any label unscored, unreadable or with a bad PDF
    if (opt("--fail-under") && (summary.accuracy === null || summary.accuracy * 100 < Number(opt("--fail-under")))) process.exit(1);
  } catch (e) {
    console.error(e.message);
    process.exit(2);
  }
}
