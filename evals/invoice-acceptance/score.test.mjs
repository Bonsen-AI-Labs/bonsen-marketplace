import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { norm, equal, compareField, compareTaxLines, loadLabels, score, report, FIELDS } from "./score.mjs";

const F = (name) => FIELDS.find((f) => f.name === name);
const r = (value) => ({ value, confidence: 1, evidence: null });

test("text: case, legal suffix, punctuation and ampersand are ignored; a typo is not", () => {
  assert.equal(norm.text("Acme & Sons Pvt. Ltd."), norm.text("ACME AND SONS PRIVATE LIMITED"));
  assert.notEqual(norm.text("Acme Sons"), norm.text("Acme Son"));
});

test("invoice number: separators and case ignored, leading zeros are not", () => {
  assert.equal(norm.id("inv-001"), norm.id("INV 001"));
  assert.notEqual(norm.id("INV-001"), norm.id("INV-0001"));
});

test("amounts: half a minor unit tolerated, a cent is not", () => {
  assert.ok(equal("amount", 100.004, 100));
  assert.ok(!equal("amount", 100.01, 100));
  assert.ok(equal("amount", 100.01, 100, 0.01));
  assert.equal(norm.amount("100"), undefined); // a string is not a number
});

test("dates: ISO, ISO datetime and '3 Nov 2026' agree; ambiguous or impossible dates are refused; no day tolerance", () => {
  assert.equal(norm.date("2026-11-03T00:00:00Z"), "2026-11-03");
  assert.equal(norm.date("3 Nov 2026"), "2026-11-03");
  assert.equal(norm.date("03/11/2026"), undefined);
  assert.equal(norm.date("2026-02-30"), undefined);
  assert.notEqual(norm.date("2026-11-04"), norm.date("2026-11-03"));
});

test("missing fields: null extraction is MISSING and flagged; null label with a value is EXTRA; both null is fine; unlabelled is skipped", () => {
  const e = { bill_number: r(null) };
  assert.equal(compareField(F("invoice number"), { invoice_number: "A1" }, e, null).issue, "MISSING");
  assert.equal(compareField(F("invoice number"), { invoice_number: "A1" }, e, null).flagged, true);
  assert.equal(compareField(F("invoice number"), { invoice_number: null }, { bill_number: r("A1") }, null).issue, "EXTRA");
  assert.equal(compareField(F("invoice number"), { invoice_number: null }, e, null), null);
  assert.equal(compareField(F("invoice number"), {}, e, null), null);
});

test("flagging: wrong value is flagged only when the verifier is absent or disagrees", () => {
  const e = { total: r(99) };
  const row = (v) => compareField(F("total"), { total: 100 }, e, v);
  assert.equal(row(null).flagged, true);
  assert.equal(row({ total: r(100) }).flagged, true);
  assert.equal(row({ total: r(null) }).flagged, true);
  assert.equal(row({ total: r(99) }).flagged, false); // verifier repeats the wrong value
  // supplier and tax % are never read by the verifier
  assert.equal(compareField(F("supplier"), { supplier: "A" }, { vendor_name: r("B") }, {}).flagged, false);
  assert.equal(compareField(F("tax %"), { tax_rate: 18 }, { tax_rate: r(12) }, {}).flagged, false);
});

test("tax ID is read from the typed object", () => {
  const e = { vendor_tax_id: r({ kind: "in_gstin", value: "27 AAAA-0000A1Z5" }) };
  assert.equal(compareField(F("tax ID"), { tax_id: "27AAAA0000A1Z5" }, e, null), null);
});

test("tax components: order-free match; wrong rate, missing and extra components are reported", () => {
  const line = (kind, rate, amount) => ({ kind, rate, amount });
  const label = { tax_components: [line("cgst", 9, 90), line("sgst", 9, 90)] };
  assert.deepEqual(compareTaxLines(label, { tax_lines: [line("sgst", 9, 90), line("cgst", 9, 90)] }), []);
  assert.equal(compareTaxLines(label, { tax_lines: [line("sgst", 9, 90), line("cgst", 6, 90)] })[0].issue, "WRONG");
  assert.equal(compareTaxLines(label, { tax_lines: [line("sgst", 9, 90)] })[0].issue, "MISSING");
  assert.equal(compareTaxLines(label, { tax_lines: [line("sgst", 9, 90), line("cgst", 9, 90), line("cess", 1, 1)] })[0].issue, "EXTRA");
  assert.deepEqual(compareTaxLines({}, { tax_lines: [line("igst", 18, 5)] }), []); // not labelled
});

test("synthetic fixture: exact expected findings", () => {
  const dir = new URL("./fixtures/synthetic/", import.meta.url);
  const labels = loadLabels(new URL("labels", dir).pathname);
  const bundle = JSON.parse(readFileSync(new URL("bundle.json", dir), "utf8"));
  const s = score(labels, bundle);
  const got = s.results.flatMap((x) => x.rows.map((m) => `${x.file}|${m.field}|${m.issue}|${m.flagged}`)).sort();
  assert.deepEqual(got, [
    "syn-002.pdf|supplier|WRONG|false",
    "syn-002.pdf|tax component|WRONG|false",
    "syn-002.pdf|total|WRONG|true",
    "syn-003.pdf|invoice number|WRONG|false",
    "syn-005.pdf|date|WRONG|true",
    "syn-005.pdf|tax ID|MISSING|true",
  ]);
  assert.equal(s.results.find((x) => x.file === "syn-004.pdf").status, "NOT IN BUNDLE");
  assert.deepEqual(s.unlabelled, ["syn-006.pdf"]);
  const out = report(s, { synthetic: true });
  assert.equal(out.unflagged, 3);
  assert.match(out.markdown, /SYNTHETIC SAMPLE/);
});

test("a bundle invoice with no extraction is FAILED, not silently scored", () => {
  const s = score([{ file: "a.pdf", total: 1 }], { invoices: [{ id: "a", file: { name: "a.pdf" }, extraction: null, verification: null }] });
  assert.equal(s.results[0].status, "FAILED");
});
