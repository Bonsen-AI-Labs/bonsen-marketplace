import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { norm, equal, score, run, accuracy, automated, loadLabels, FIELDS, OUTCOMES } from "./score.mjs";

const FIX = new URL("./fixtures/synthetic/", import.meta.url).pathname;
const r = (value, confidence = 1) => ({ value, confidence, evidence: null });
const line = (kind, rate, amount) => ({ kind, rate, amount, label: null, evidence: null });
const ext = (o = {}) => ({ vendor_name: r("Acme"), bill_number: r("A1"), bill_date: r("2026-11-03"), vendor_tax_id: r({ kind: "other", value: "T1" }), currency_code: r("INR"), subtotal: r(100), tax_total: r(18), tax_rate: r(18), total: r(118), tax_lines: [line("igst", 18, 18)], ...o });
const ver = (o = {}) => ({ vendor_tax_id: r({ kind: "other", value: "T1" }), bill_number: r("A1"), bill_date: r("2026-11-03"), currency_code: r("INR"), subtotal: r(100), tax_total: r(18), total: r(118), ...o });
const exp = (o = {}) => ({ vendor_name: "Acme", bill_number: "A1", bill_date: "2026-11-03", vendor_tax_id: "T1", currency_code: "INR", subtotal: 100, tax_total: 18, tax_rate: 18, total: 118, tax_lines: [{ kind: "igst", rate: 18, amount: 18 }], ...o });
// score one invoice and return its cells by field
const one = (e, x, v, opts) => {
  const s = score([{ file: "a.pdf", expected: e }], { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: x, verification: v }] }, opts);
  return Object.fromEntries(s.results[0].cells.map((c) => [c.field, c]));
};

test("matching: supplier ignores case, legal suffix, punctuation; invoice number keeps leading zeros; a typo is wrong", () => {
  assert.equal(norm.text("Acme & Sons Pvt. Ltd."), norm.text("ACME AND SONS PRIVATE LIMITED"));
  assert.notEqual(norm.text("Acme Sons"), norm.text("Acme Son"));
  assert.equal(norm.id("inv-001"), norm.id("INV 001"));
  assert.notEqual(norm.id("INV-001"), norm.id("INV-0001"));
});

test("amounts compare in minor units: half a cent rounds away, one cent is an error however floats fall; label strings with commas parse", () => {
  assert.ok(equal("amount", 100.004, 100));
  assert.ok(!equal("amount", 100.01, 100));
  assert.ok(!equal("amount", 1180.01, 1180)); // float subtraction gives 0.00999..., which a < 0.01 test would accept
  assert.ok(!equal("amount", 100.006, 100));
  assert.equal(norm.amount("1,234.50"), 1234.5);
  assert.equal(norm.amount("abc"), undefined);
});

test("dates: ISO, datetime and '3 Nov 2026' agree; ambiguous numeric and impossible dates are refused; no day tolerance", () => {
  assert.equal(norm.date("2026-11-03T00:00:00Z"), "2026-11-03");
  assert.equal(norm.date("3 Nov 2026"), "2026-11-03");
  assert.equal(norm.date("03/11/2026"), undefined);
  assert.equal(norm.date("2026-02-30"), undefined);
  assert.equal(one(exp(), ext({ bill_date: r("2026-11-04") }), null).date.outcome, "flagged");
});

test("outcomes: tp, tn, fn, fp for every critical field present", () => {
  const c = one(exp({ vendor_tax_id: null, tax_lines: [] }), ext({ vendor_tax_id: r(null), bill_number: r(null), vendor_name: r("Other"), tax_lines: [] }), ver());
  assert.equal(c["tax ID"].outcome, "tn");
  assert.equal(c["invoice number"].outcome, "fn");
  assert.equal(c.supplier.outcome, "fp");
  assert.equal(c.total.outcome, "tp");
  assert.equal(c["tax component"].outcome, "tn");
  assert.equal(Object.keys(c).length, FIELDS.length + 1);
});

test("an unlabelled key is not counted; an unusable label throws", () => {
  assert.equal(one({ total: 118 }, ext(), null).supplier, undefined);
  assert.throws(() => one({ bill_date: "03/11/2026" }, ext(), null), /not a usable date/);
});

test("flagging: only verifier absence or disagreement, or low confidence when asked, catches a wrong value", () => {
  const wrong = ext({ total: r(99) });
  assert.equal(one(exp(), wrong, null).total.outcome, "flagged");
  assert.equal(one(exp(), wrong, ver({ total: r(100) })).total.outcome, "flagged");
  assert.equal(one(exp(), wrong, ver({ total: r(99) })).total.outcome, "fp"); // verifier repeats it
  assert.equal(one(exp(), ext({ vendor_name: r("B") }), ver()).supplier.outcome, "fp"); // never verified
  const low = ext({ vendor_name: r("B", 0.5) });
  assert.equal(one(exp(), low, ver()).supplier.outcome, "fp"); // confidence is ignored by default
  assert.equal(one(exp(), low, ver(), { minConfidence: 0.9 }).supplier.outcome, "flagged");
});

test("tax ID is read from the typed object, ignoring spaces and dashes", () => {
  const e = ext({ vendor_tax_id: r({ kind: "in_gstin", value: "27 AAAA-0000A1Z5" }) });
  assert.equal(one(exp({ vendor_tax_id: "27AAAA0000A1Z5" }), e, null)["tax ID"].outcome, "tp");
});

test("tax components: order-free; wrong rate is fp; missing is fn; extra is fp; never flagged", () => {
  const e2 = exp({ tax_lines: [{ kind: "cgst", rate: 9, amount: 9 }, { kind: "sgst", rate: 9, amount: 9 }] });
  const cells = (lines, label = e2) => score([{ file: "a.pdf", expected: label }], { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: ext({ tax_lines: lines }), verification: ver() }] }).results[0].cells.filter((c) => c.field === "tax component").map((c) => c.outcome).sort();
  assert.deepEqual(cells([line("sgst", 9, 9), line("cgst", 9, 9)]), ["tp", "tp"]);
  assert.deepEqual(cells([line("sgst", 9, 9), line("cgst", 6, 9)]), ["fp", "tp"]);
  assert.deepEqual(cells([line("sgst", 9, 9)]), ["fn", "tp"]);
  assert.deepEqual(cells([line("sgst", 9, 9), line("cgst", 9, 9), line("cess", 1, 1)]), ["fp", "tp", "tp"]);
});

test("classification: right value under the wrong kind is reported; identical CGST/SGST values can swap", () => {
  const cls = (lines, tax_lines) => score([{ file: "a.pdf", expected: exp({ tax_lines }) }], { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: ext({ tax_lines: lines }), verification: null }] }).classification;
  assert.deepEqual(cls([line("cgst", 18, 18)], [{ kind: "igst", rate: 18, amount: 18 }]).wrong.map((w) => w.got), ["cgst"]);
  assert.equal(cls([line("sgst", 9, 9), line("cgst", 9, 9)], [{ kind: "cgst", rate: 9, amount: 9 }, { kind: "sgst", rate: 9, amount: 9 }]).wrong.length, 0);
});

test("accuracy and automated follow Luca: flagged counts as correct only for accuracy", () => {
  const c = { tp: 6, fp: 1, fn: 1, tn: 1, flagged: 1 };
  assert.equal(accuracy(c), 0.8);
  assert.equal(automated(c), 0.7);
  assert.equal(accuracy({ tp: 0, fp: 0, fn: 0, tn: 0, flagged: 0 }), null); // no denominator is n/a, never 100%
  assert.equal(automated({ tp: 0, fp: 0, fn: 0, tn: 0, flagged: 0 }), null);
});

test("failed and unreadable: not in bundle, no extraction, missing PDF are listed with the fallback result", () => {
  const s = score([{ file: "a.pdf", expected: {}, manual_fallback: "worked" }, { file: "b.pdf", expected: {} }], { invoices: [{ id: "b", file: { name: "b.pdf" }, extraction: null, verification: null }] });
  assert.deepEqual(s.failed.map((x) => [x.file, x.status, x.fallback]), [["a.pdf", "NOT IN BUNDLE", "worked"], ["b.pdf", "FAILED", "not tested"]]);
});

test("synthetic fixture: exact findings, labelled synthetic, 4 wrong values nothing catches", () => {
  const { summary, markdown } = run({ bundle: FIX + "bundle.json", labels: FIX + "labels.jsonl" });
  const got = summary.all.filter((c) => c.outcome !== "tp" && c.outcome !== "tn").map((c) => `${c.file}|${c.field}|${c.outcome}`).sort();
  assert.deepEqual(got, [
    "syn-002.pdf|supplier|fp", "syn-002.pdf|tax component|fp", "syn-002.pdf|total|flagged",
    "syn-003.pdf|invoice number|fp", "syn-005.pdf|date|flagged", "syn-005.pdf|tax ID|fn",
    "syn-007.pdf|tax component|fn", "syn-007.pdf|tax component|fp",
  ]);
  assert.equal(summary.unflagged, 4);
  assert.deepEqual(summary.unlabelled, ["syn-006.pdf"]);
  assert.match(markdown, /SYNTHETIC SAMPLE/);
  assert.deepEqual(loadLabels(FIX + "labels.jsonl").every((l) => l.synthetic), true);
});

test("CLI: writes markdown, xlsx and json; --strict and --fail-under exit 1; bad input exits 2", () => {
  const d = mkdtempSync(join(tmpdir(), "acc-"));
  const base = ["score.mjs", "--bundle", FIX + "bundle.json", "--labels", FIX + "labels.jsonl"];
  const cwd = new URL(".", import.meta.url).pathname;
  execFileSync("node", [...base, "--out", d + "/r.md", "--xlsx", d + "/r.xlsx", "--json", d + "/r.json"], { cwd });
  assert.match(readFileSync(d + "/r.md", "utf8"), /Accuracy per field/);
  assert.equal(readFileSync(d + "/r.xlsx").subarray(0, 2).toString(), "PK");
  const j = JSON.parse(readFileSync(d + "/r.json", "utf8"));
  assert.equal(j.unflagged, 4);
  assert.deepEqual(OUTCOMES.map((o) => typeof j.total[o]), OUTCOMES.map(() => "number"));
  const code = (extra) => spawnSync("node", [...base, ...extra], { cwd }).status;
  assert.equal(code([]), 0);
  assert.equal(code(["--strict"]), 1);
  assert.equal(code(["--fail-under", "99"]), 1);
  assert.equal(code(["--fail-under", "50"]), 0);
  writeFileSync(d + "/bad.jsonl", "{nope\n");
  assert.equal(spawnSync("node", ["score.mjs", "--bundle", FIX + "bundle.json", "--labels", d + "/bad.jsonl"], { cwd }).status, 2);
});

test("vacuous runs fail instead of passing: no labels, no bundle invoices, nothing matched by file name", () => {
  const good = { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: ext(), verification: null }] };
  assert.throws(() => run({ bundle: good, labels: [] }), /No labels/);
  assert.throws(() => run({ bundle: { invoices: [] }, labels: [{ file: "a.pdf", expected: exp() }] }), /Not an invoice bundle/);
  assert.throws(() => run({ bundle: good, labels: [{ file: "other.pdf", expected: exp() }] }), /Nothing was scored: 1 labels, 1 bundle invoices, 0 matched/);
  assert.throws(() => run({ bundle: good, labels: [{ file: "a.pdf", expected: {} }] }), /Nothing was scored/); // matched, but no labelled field
});

test("CLI: empty sample and all-missing bundle exit 2; --require-all exits 1 when any label is unscored", () => {
  const d = mkdtempSync(join(tmpdir(), "acc-"));
  const cwd = new URL(".", import.meta.url).pathname;
  const code = (args) => spawnSync("node", ["score.mjs", ...args], { cwd }).status;
  writeFileSync(d + "/empty.jsonl", "");
  writeFileSync(d + "/none.json", JSON.stringify({ invoices: [] }));
  assert.equal(code(["--bundle", FIX + "bundle.json", "--labels", d + "/empty.jsonl"]), 2);
  assert.equal(code(["--bundle", d + "/none.json", "--labels", FIX + "labels.jsonl"]), 2);
  assert.equal(code(["--bundle", FIX + "bundle.json", "--labels", FIX + "labels.jsonl", "--out", d + "/r.md"]), 0);
  assert.equal(code(["--bundle", FIX + "bundle.json", "--labels", FIX + "labels.jsonl", "--out", d + "/r.md", "--require-all"]), 1); // syn-004 is not in the bundle
});

test("a corrupt bundle error names no content", () => {
  const d = mkdtempSync(join(tmpdir(), "acc-"));
  writeFileSync(d + "/b.json", "ACME SECRET Ltd invoice 4711 total 1180");
  assert.throws(() => run({ bundle: d + "/b.json", labels: [{ file: "a.pdf", expected: exp() }] }), (e) => e.message === "bundle is not valid JSON");
  const out = spawnSync("node", ["score.mjs", "--bundle", d + "/b.json", "--labels", FIX + "labels.jsonl"], { cwd: new URL(".", import.meta.url).pathname });
  assert.doesNotMatch(out.stderr.toString() + out.stdout.toString(), /ACME|SECRET|4711/);
});

test("a correct tax line with no printed rate is TP; a wrong or missing rate is not", () => {
  const res = (lines, label) => score([{ file: "a.pdf", expected: exp({ tax_lines: label }) }], { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: ext({ tax_lines: lines }), verification: null }] }).results[0];
  const outcomes = (r) => r.cells.filter((c) => c.field === "tax component").map((c) => c.outcome);
  const unrated = [{ kind: "vat", rate: null, amount: 90 }];
  assert.deepEqual(outcomes(res([line("vat", null, 90)], unrated)), ["tp"]);
  assert.deepEqual(outcomes(res([line("vat", 20, 90)], unrated)), ["fp"]);
  assert.deepEqual(outcomes(res([line("vat", null, 90)], [{ kind: "vat", rate: 20, amount: 90 }])), ["fp"]);
  assert.equal(res([line("vat", null, 90)], unrated).classification.every((c) => c.ok), true);
});

test("an empty-string extraction is a missing value (FN or TN), never flagged as correct", () => {
  assert.equal(one(exp(), ext({ bill_number: r("") }), null)["invoice number"].outcome, "fn");
  assert.equal(one(exp({ bill_number: null }), ext({ bill_number: r("  ") }), null)["invoice number"].outcome, "tn");
  assert.equal(one(exp({ bill_number: "" }), ext({ bill_number: r(null) }), null)["invoice number"].outcome, "tn");
});

test("classification judges the kind when the amount differs only below a minor unit", () => {
  const s = score([{ file: "a.pdf", expected: exp({ tax_lines: [{ kind: "igst", rate: 18, amount: 180 }] }) }], { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: ext({ tax_lines: [line("cgst", 18, 180.001)] }), verification: null }] });
  assert.deepEqual(s.classification.wrong.map((w) => w.got), ["cgst"]);
});
