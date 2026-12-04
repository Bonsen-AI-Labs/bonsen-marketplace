import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const packaged = new URL("../plugins/bonsen-finance/skills/invoice-sop/scripts/", import.meta.url);
const fixture = new URL("./fixtures/local-review.bundle.json", import.meta.url);

function install(t) {
  const folder = mkdtempSync(join(tmpdir(), "bonsen-results-"));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  cpSync(packaged, join(folder, "scripts"), { recursive: true });
  const run = (...args) => spawnSync(
    process.execPath, [join(folder, "scripts/local-results.generated.mjs"), ...args],
    { cwd: folder, encoding: "utf8" },
  );
  return { folder, run };
}

test("the installed exporter creates safe CSV and a native Excel workbook without npm dependencies", (t) => {
  const { folder, run } = install(t);
  const bundle = JSON.parse(readFileSync(fixture, "utf8"));
  const extraction = bundle.invoices[0].extraction;
  extraction.vendor_name.value = "=1+1";
  extraction.vendor_registration_id = {
    ...extraction.vendor_name,
    value: { kind: "other", value: "000007" },
  };
  const input = join(folder, "review bundle.json");
  const csv = join(folder, "invoice results.csv");
  const xlsx = join(folder, "invoice results.xlsx");
  writeFileSync(input, JSON.stringify(bundle));

  const csvResult = run("csv", input, csv);
  assert.equal(csvResult.status, 0, csvResult.stderr);
  const csvData = readFileSync(csv, "utf8");
  assert.ok(csvData.startsWith("\uFEFFDocument ID"));
  assert.match(csvData, /Needs review,Disagrees,Text: =1\+1,51824753556,au_abn,000007,other/);

  const legacy = join(folder, "older review.json");
  const legacyCsv = join(folder, "older results.csv");
  writeFileSync(legacy, JSON.stringify({ ...bundle, format: "bonsen.invoice.bundle/v1" }));
  const legacyResult = run("csv", legacy, legacyCsv);
  assert.equal(legacyResult.status, 0, legacyResult.stderr);
  assert.equal(readFileSync(legacyCsv, "utf8"), csvData);

  const xlsxResult = run("xlsx", input, xlsx);
  assert.equal(xlsxResult.status, 0, xlsxResult.stderr);
  const xml = (name) => execFileSync("unzip", ["-p", xlsx, name], { encoding: "utf8" });
  assert.match(xml("xl/workbook.xml"), /name="Invoices".*name="Line items".*name="Tax lines"/s);
  const strings = xml("xl/sharedStrings.xml");
  assert.match(strings, />=1\+1</);
  assert.match(strings, />000007</);
  const worksheets = xml("xl/worksheets/sheet*.xml");
  assert.doesNotMatch(worksheets, /<f(?:>|\s)/);
  assert.match(worksheets, /<v>110<\/v>/);
});

test("invalid and incompatible bundles produce no output, and retries cannot overwrite results", (t) => {
  const { folder, run } = install(t);
  const input = join(folder, "candidate.json");
  const output = join(folder, "results.csv");
  writeFileSync(input, "{");
  const malformed = run("csv", input, output);
  assert.equal(malformed.status, 1);
  assert.match(malformed.stderr, /valid JSON/);
  assert.equal(existsSync(output), false);

  const bundle = JSON.parse(readFileSync(fixture, "utf8"));
  bundle.format = "bonsen.invoice.bundle/v1";
  bundle.context = { country: "AU" };
  writeFileSync(input, JSON.stringify(bundle));
  assert.equal(run("csv", input, output).status, 1);
  assert.equal(existsSync(output), false);

  delete bundle.context;
  writeFileSync(input, JSON.stringify(bundle));
  writeFileSync(output, "existing file");
  assert.equal(run("csv", input, output).status, 1);
  assert.equal(readFileSync(output, "utf8"), "existing file");
});

test("the Finance 2.1 command handles released bundles and historical reviewed files safely", (t) => {
  const { folder } = install(t);
  const plugin = join(folder, "plugin");
  cpSync(new URL("../plugins/bonsen-finance/", import.meta.url), plugin, { recursive: true });
  const run = (...args) => spawnSync(process.execPath, [join(plugin, "scripts/bonsen-export.mjs"), ...args], {
    cwd: folder, encoding: "utf8",
  });
  const released = join(folder, "marketplace-2.1-local.bundle.json");
  cpSync(new URL("./fixtures/marketplace-2.1-local.bundle.json", import.meta.url), released);
  const valid = run("validate", released);
  assert.equal(valid.status, 0, valid.stderr);
  assert.match(valid.stdout, /2 invoices/);
  const exportResult = run("--to", "csv", "--all", released);
  assert.equal(exportResult.status, 0, exportResult.stderr);
  const csv = readFileSync(join(folder, "bills-2026-10.csv"), "utf8");
  assert.match(csv, /51824753556,au_abn/);
  assert.match(csv, /blank\.pdf,2026-10,Failed/);
  const accounting = run("--to", "xero", released);
  assert.equal(accounting.status, 1);
  assert.match(accounting.stderr, /confirm the provider mappings/);
  assert.equal(existsSync(join(folder, "xero-bills-2026-10.csv")), false);

  const historical = join(folder, "reviewed.json");
  writeFileSync(historical, JSON.stringify({
    format: "bonsen.bills/v1", month: "2026-09", country: "AU", bills: [{
      document_id: "history", file_name: "old.pdf", review_status: "reviewed",
      vendor: { name: "=1+1", tax_id: "000007", tax_id_type: "other", registration_id: null,
        registration_id_type: null, country: "AU", in_accounting: null },
      bill_number: "009", bill_date: "2026-09-09", due_date: null, currency_code: "AUD",
      place_of_supply: null, place_of_supply_code: null, reference_number: null, tax_type: "gst",
      subtotal: 100, tax_total: 10, adjustment: null, total: 110,
      lines: [{ description: "Services", item_code: "010", quantity: 1, rate: 100, amount: 100, tax_rate: 10 }],
    }],
  }));
  const historicalResult = run("--to", "csv", historical);
  assert.equal(historicalResult.status, 0, historicalResult.stderr);
  assert.match(readFileSync(join(folder, "bills-2026-09.csv"), "utf8"), /Approved,Unavailable,Text: =1\+1,000007,other/);
});
