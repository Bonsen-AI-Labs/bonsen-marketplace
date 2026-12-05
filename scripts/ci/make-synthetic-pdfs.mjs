import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const money = (n) => Number(n).toFixed(2);
const esc = (s) => s.replace(/[\\()]/g, "\\$&");

export function invoiceLines(l) {
  const [y, m, d] = l.bill_date.split("-");
  const taxLabel = ["cgst", "sgst", "igst"].includes(l.tax_lines?.[0]?.kind) ? "GSTIN" : "VAT No";
  const lines = [
    [18, l.vendor_name],
    ...(l.vendor_tax_id ? [[11, `${taxLabel}: ${l.vendor_tax_id}`]] : []),
    [11, ""],
    [16, "TAX INVOICE"],
    [11, `Invoice No: ${l.bill_number}`],
    [11, `Invoice Date: ${+d} ${MONTHS[+m - 1]} ${y}`],
    [11, ""],
    [11, "Bill To: Example Buyer Co (synthetic test data)"],
    [11, ""],
    [11, `Professional services, ${MONTHS[+m - 1]} ${y}      ${money(l.subtotal)}`],
    [11, ""],
    [11, `Currency: ${l.currency_code}`],
    [11, `Subtotal: ${money(l.subtotal)}`],
  ];
  for (const c of l.tax_lines ?? []) lines.push([11, `${c.kind.toUpperCase()} @ ${c.rate}%: ${money(c.amount)}`]);
  lines.push([11, `Total Tax: ${money(l.tax_total)}`], [13, `Total Payable: ${money(l.total)}`]);
  return lines;
}

export function renderPdf(l) {
  let y = 780;
  const text = invoiceLines(l)
    .map(([size, s]) => `BT /F1 ${size} Tf 50 ${(y -= size + 8)} Td (${esc(s)}) Tj ET`)
    .join("\n");
  const objs = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${text.length} >>\nstream\n${text}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let out = "%PDF-1.4\n";
  const offsets = objs.map((o, i) => { const at = out.length; out += `${i + 1} 0 obj\n${o}\nendobj\n`; return at; });
  const xref = out.length;
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  return Buffer.from(`${out}trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`, "latin1");
}

export function makePdfs(labels, outDir) {
  mkdirSync(outDir, { recursive: true });
  for (const { file, expected } of labels) writeFileSync(join(outDir, file), renderPdf(expected));
}
