#!/usr/bin/env node
// Acceptance scorer for invoice extraction. Node stdlib only.
//   node score.mjs --labels <dir> --bundle <bundle.json> [--pdfs <dir>] [--out report.md] [--strict]
// Compares a bonsen.invoice.bundle/v2 (what the extraction flow produced) with hand-written labels.
// It reports mismatches. It is NOT an accuracy score and gates nothing unless --strict.

import { existsSync, readFileSync, readdirSync, writeFileSync, openSync, readSync, closeSync } from "node:fs";
import { join, basename } from "node:path";
import { fileURLToPath } from "node:url";

export const AMOUNT_TOL = 0.005; // half a minor unit; rates use the same tolerance
const LEGAL = /\b(pvt|private|ltd|limited|llp|llc|inc|incorporated|corp|corporation|co|gmbh|pty|plc)\b/g;
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const alnum = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");

// Each normaliser returns a canonical string/number, or undefined when the value is unusable.
export const norm = {
  text: (s) => alnum(String(s).toLowerCase().replace(/&/g, " and ").replace(LEGAL, " ")),
  id: (s) => alnum(s), // invoice number: case and separators ignored, leading zeros kept
  taxId: (s) => alnum(s),
  amount: (n) => (typeof n === "number" && Number.isFinite(n) ? n : undefined),
  // ISO date or ISO datetime, or "3 Nov 2026". Numeric d/m/y is ambiguous, so it is refused.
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

export const equal = (kind, a, b, tol = AMOUNT_TOL) =>
  a !== undefined && b !== undefined && (kind === "amount" ? Math.abs(a - b) <= tol + 1e-9 : a === b);

const val = (r) => (r && r.value !== undefined ? r.value : null);
// critical field -> { how to read bundle extraction, label key, verifier key or null }
export const FIELDS = [
  { name: "supplier", kind: "text", label: "supplier", ext: (e) => val(e.vendor_name), ver: null },
  { name: "invoice number", kind: "id", label: "invoice_number", ext: (e) => val(e.bill_number), ver: "bill_number" },
  { name: "date", kind: "date", label: "date", ext: (e) => val(e.bill_date), ver: "bill_date" },
  { name: "tax ID", kind: "taxId", label: "tax_id", ext: (e) => val(e.vendor_tax_id)?.value ?? null, ver: "vendor_tax_id" },
  { name: "subtotal", kind: "amount", label: "subtotal", ext: (e) => val(e.subtotal), ver: "subtotal" },
  { name: "tax value", kind: "amount", label: "tax_total", ext: (e) => val(e.tax_total), ver: "tax_total" },
  { name: "tax %", kind: "amount", label: "tax_rate", ext: (e) => val(e.tax_rate), ver: null },
  { name: "total", kind: "amount", label: "total", ext: (e) => val(e.total), ver: "total" },
];

const clean = (kind, v) => (v === null || v === undefined ? null : norm[kind](v));

// Compare one field. Returns null when it matches (or is not labelled), else a mismatch row.
export function compareField(f, label, extraction, verification, tol = AMOUNT_TOL) {
  if (label[f.label] === undefined) return null; // not labelled: skipped, not counted
  const exp = clean(f.kind, label[f.label]);
  if (exp === undefined) return { field: f.name, expected: label[f.label], got: "-", issue: "BAD LABEL", flagged: true };
  const raw = f.ext(extraction);
  const got = clean(f.kind, raw);
  const row = { field: f.name, expected: label[f.label], got: raw ?? "(null)" };
  if (got === undefined) return { ...row, issue: "WRONG", flagged: false, note: "unparseable value" };
  if (exp === null && got === null) return null;
  if (got === null) return { ...row, issue: "MISSING", flagged: true, note: "empty required field shows as pending in review" };
  if (exp !== null && equal(f.kind, got, exp, tol)) return null;
  return { ...row, issue: exp === null ? "EXTRA" : "WRONG", ...flag(f, got, verification, tol) };
}

// A wrong value is "flagged" only if something other than the reviewer's own eyes can catch it:
// the independent reading is absent or disagrees. Fields the verifier does not read can never be flagged.
function flag(f, got, verification, tol) {
  if (!f.ver) return { flagged: false, note: "field is not read by the verifier" };
  if (!verification) return { flagged: true, note: "no independent reading" };
  const vraw = f.ver === "vendor_tax_id" ? val(verification[f.ver])?.value : val(verification[f.ver]);
  const v = clean(f.kind, vraw);
  if (v === null || v === undefined || !equal(f.kind, got, v, tol)) return { flagged: true, note: "verifier disagrees" };
  return { flagged: false, note: "verifier agrees with the wrong value" };
}

// Tax components: every labelled component needs one extracted component of the same kind with
// the same rate and amount, and nothing extra may be extracted.
export function compareTaxLines(label, extraction, tol = AMOUNT_TOL) {
  if (label.tax_components === undefined) return [];
  const lines = [...(extraction.tax_lines ?? [])];
  const rows = [];
  const show = (c) => `${c.kind} ${c.rate ?? "?"}% = ${c.amount ?? "?"}`;
  const bad = (exp, got, issue) => rows.push({ field: "tax component", expected: exp, got, issue, flagged: false, note: "tax components are not read by the verifier" });
  for (const c of label.tax_components) {
    const i = lines.findIndex((l) => l.kind === c.kind && equal("amount", l.amount ?? undefined, c.amount, tol) && equal("amount", l.rate ?? undefined, c.rate, tol));
    if (i >= 0) { lines.splice(i, 1); continue; }
    const j = lines.findIndex((l) => l.kind === c.kind);
    if (j < 0) bad(show(c), "(none)", "MISSING");
    else { bad(show(c), show(lines[j]), "WRONG"); lines.splice(j, 1); }
  }
  for (const l of lines) bad("(none)", show(l), "EXTRA");
  return rows;
}

export function loadLabels(dir) {
  return readdirSync(dir).filter((f) => f.endsWith(".json")).sort().map((f) => {
    const l = JSON.parse(readFileSync(join(dir, f), "utf8"));
    if (!l.file) throw new Error(`${f}: label needs "file" (the PDF name)`);
    return l;
  });
}

const isPdf = (path) => {
  if (!existsSync(path)) return false;
  const fd = openSync(path, "r"); const b = Buffer.alloc(5);
  readSync(fd, b, 0, 5, 0); closeSync(fd);
  return b.toString("ascii") === "%PDF-";
};

// One result per label, plus bundle invoices that have no label.
export function score(labels, bundle, { pdfs, tol = AMOUNT_TOL } = {}) {
  const byFile = new Map(bundle.invoices.map((i) => [i.file.name, i]));
  const results = labels.map((label) => {
    const inv = byFile.get(label.file);
    byFile.delete(label.file);
    const r = { file: label.file, rows: [], status: "scored", fallback: label.manual_fallback ?? "not tested", expectUnreadable: !!label.expect_unreadable };
    if (pdfs && !isPdf(join(pdfs, label.file))) r.pdfProblem = "PDF missing or not a PDF in --pdfs";
    if (!inv) return { ...r, status: "NOT IN BUNDLE" };
    if (!inv.extraction) return { ...r, status: "FAILED", error: "no extraction in bundle" };
    r.verified = !!inv.verification;
    for (const f of FIELDS) { const m = compareField(f, label, inv.extraction, inv.verification, tol); if (m) r.rows.push(m); }
    r.rows.push(...compareTaxLines(label, inv.extraction, tol));
    return r;
  });
  const unlabelled = [...byFile.keys()];
  return { results, unlabelled };
}

const cell = (s) => String(s ?? "").replace(/\|/g, "\\|").replace(/\n/g, " ");
export function report({ results, unlabelled }, { synthetic = false } = {}) {
  const out = [];
  out.push("# Invoice extraction acceptance sample", "");
  out.push(synthetic ? "> **SYNTHETIC SAMPLE. Not real invoices. Proves the harness, says nothing about extraction quality.**" : "> Bounded acceptance sample. Not a general accuracy percentage.", "");
  const mism = results.flatMap((r) => r.rows.map((x) => ({ file: r.file, ...x })));
  const unflagged = mism.filter((m) => !m.flagged && m.issue !== "BAD LABEL");
  const failed = results.filter((r) => r.status !== "scored" || r.pdfProblem);
  out.push(`Invoices labelled: ${results.length}. With a mismatch: ${new Set(mism.map((m) => m.file)).size}. Failed or unreadable: ${failed.length}. Mismatches nothing but the reviewer would catch: ${unflagged.length}.`, "");
  out.push("## Critical-field mismatches", "");
  if (mism.length) {
    out.push("| Invoice | Field | Expected | Extracted | Issue | Flagged by the flow? | Note |", "|---|---|---|---|---|---|---|");
    for (const m of mism) out.push(`| ${cell(m.file)} | ${m.field} | ${cell(m.expected)} | ${cell(m.got)} | ${m.issue} | ${m.flagged ? "yes" : "**NO**"} | ${cell(m.note)} |`);
  } else out.push("None.");
  out.push("", "## Failed or unreadable invoices and manual fallback", "");
  if (failed.length) {
    out.push("| Invoice | Result | Manual fallback |", "|---|---|---|");
    for (const r of failed) out.push(`| ${cell(r.file)} | ${cell([r.status !== "scored" ? r.status : "", r.error, r.pdfProblem].filter(Boolean).join(": "))} | ${r.fallback} |`);
  } else out.push("None.");
  const unverified = results.filter((r) => r.status === "scored" && !r.verified).map((r) => r.file);
  out.push("", "## Other", "");
  out.push(`- Bundle invoices with no label (ignored): ${unlabelled.length ? unlabelled.join(", ") : "none"}`);
  out.push(`- Invoices with no independent reading (every value needs manual verification): ${unverified.length ? unverified.join(", ") : "none"}`);
  out.push("- \"Flagged\" means the independent reading is absent or disagrees, or the value is empty. Every local-mode bundle still exports as \"Needs review\" until a person approves it in the browser, so a **NO** row is a wrong value only the approving person can stop.");
  return { markdown: out.join("\n") + "\n", unflagged: unflagged.length };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const a = process.argv.slice(2);
  const opt = (k) => (a.includes(k) ? a[a.indexOf(k) + 1] : undefined);
  if (!opt("--labels") || !opt("--bundle")) {
    console.error("Usage: node score.mjs --labels <dir> --bundle <bundle.json> [--pdfs <dir>] [--out report.md] [--strict] [--synthetic]");
    process.exit(2);
  }
  const labels = loadLabels(opt("--labels"));
  const bundle = JSON.parse(readFileSync(opt("--bundle"), "utf8"));
  if (!Array.isArray(bundle.invoices)) { console.error("Not an invoice bundle."); process.exit(2); }
  const { markdown, unflagged } = report(score(labels, bundle, { pdfs: opt("--pdfs") }), { synthetic: labels.every((l) => l.synthetic) || a.includes("--synthetic") });
  if (opt("--out")) writeFileSync(opt("--out"), markdown); else process.stdout.write(markdown);
  if (a.includes("--strict") && unflagged) process.exit(1);
}
