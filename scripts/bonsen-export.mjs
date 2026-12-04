// Compatibility entry point for the Finance 2.1 shell commands.
import { spawnSync } from 'node:child_process';
import { mkdir, readFile, stat } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { isLegacyBills, legacyBills, LOCAL_LIMITS, parseReviewBundle } from '../skills/invoice-sop/scripts/local-validator.generated.mjs';

const usage = 'Usage: bonsen-export validate <bundle.json> | --to csv|xlsx [--all] [--out dir] <bundle.json>';

async function run(args) {
  const { values, positionals } = parseArgs({ args, allowPositionals: true, options: {
    to: { type: 'string' }, all: { type: 'boolean' }, out: { type: 'string' }, help: { type: 'boolean' },
    'tax-codes': { type: 'string' },
  } });
  if (values.help) return console.log(usage);

  const [first, second, ...extra] = positionals;
  const validate = first === 'validate';
  const input = validate ? second : first;
  if (!input || extra.length || (!validate && second)) throw new Error(usage);
  const { to: format, out = '.' } = values;
  if (format === 'zoho' || format === 'xero' || format === 'quickbooks' || values['tax-codes']) {
    throw new Error('This command writes CSV and Excel results only. For Xero, QuickBooks or Zoho Books files, open the bundle in local review (https://platform.bonsen.ai/invoice/try) and use Export.');
  }

  const file = await stat(input);
  if (!file.isFile() || file.size > LOCAL_LIMITS.jsonBytes) throw new Error('Choose a review bundle file of at most 5 MB.');
  const data = await readFile(input, 'utf8');
  if (validate) {
    const bundle = parseReviewBundle(data);
    return console.log(`Valid bundle for ${bundle.month}: ${bundle.invoices.length} invoices.`);
  }
  if (format !== 'csv' && format !== 'xlsx') throw new Error(usage);

  const json = JSON.parse(data);
  const { month } = isLegacyBills(json) ? legacyBills.parse(json) : parseReviewBundle(data);
  await mkdir(out, { recursive: true });
  const output = join(out, `bills-${month}.${format}`);
  const exporter = fileURLToPath(new URL('../skills/invoice-sop/scripts/local-results.generated.mjs', import.meta.url));
  const result = spawnSync(process.execPath, [exporter, format, input, output], { stdio: 'inherit' });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exitCode = 1;
  else console.log(output);
}

run(process.argv.slice(2)).catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
