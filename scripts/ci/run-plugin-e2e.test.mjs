import test from "node:test";
import assert from "node:assert/strict";
import { countAccuracy } from "./run-plugin-e2e.mjs";
import { renderPdf } from "./make-synthetic-pdfs.mjs";

test("the automated gate counts flagged answers, extra tax and missing invoices as misses", () => {
  const label = { expected: { total: 10, tax_lines: [] } };
  const summary = { results: [
    { status: "scored", cells: [
      { field: "total", outcome: "flagged" },
      { field: "tax component", outcome: "fp" },
    ] },
    { status: "scored", cells: [
      { field: "total", outcome: "tp" },
      { field: "tax component", outcome: "tn" },
    ] },
    { status: "NOT IN BUNDLE", cells: [] },
  ] };
  const counts = new Map();
  countAccuracy([label, label, label], summary, [{ name: "total", key: "total" }], counts);
  assert.deepEqual(Object.fromEntries(counts), {
    total: { correct: 1, total: 3 },
    "tax component": { correct: 1, total: 3 },
  });
});

test("synthetic PDF carries the printed values and a valid cross-reference offset", () => {
  const pdf = renderPdf({
    vendor_name: "Synthetic (Vendor)",
    bill_number: "TEST-1",
    bill_date: "2026-11-03",
    currency_code: "INR",
    vendor_tax_id: null,
    subtotal: 10,
    tax_total: 0,
    total: 10,
  }).toString("latin1");
  assert.match(pdf, /^%PDF-/);
  assert.ok(pdf.includes(String.raw`Synthetic \(Vendor\)`));
  assert.ok(pdf.includes("Currency: INR"));
  assert.ok(pdf.includes("Total Payable: 10.00"));
  assert.equal(pdf.slice(Number(/startxref\n(\d+)/.exec(pdf)[1]), -1).slice(0, 4), "xref");
});
