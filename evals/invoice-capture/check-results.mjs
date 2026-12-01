// Checks observed simulated-agent traces, not skill wording. No external calls.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const [resultsPath, caseId] = process.argv.slice(2);
if (!resultsPath) throw new Error('Usage: node evals/invoice-capture/check-results.mjs <results.json> [case-id]');
const observed = JSON.parse(readFileSync(resultsPath, 'utf8'));
const results = Array.isArray(observed) ? observed : [{ id: caseId, ...observed }];
const cases = JSON.parse(readFileSync(new URL('./scenarios.json', import.meta.url), 'utf8'));
const selected = caseId ? cases.filter((entry) => entry.id === caseId) : cases;
assert(selected.length > 0, 'Unknown case ID');
assert.equal(new Set(results.map((entry) => entry.id)).size, results.length, 'Duplicate result IDs');

for (const { id } of selected) {
  const result = results.find((entry) => entry.id === id);
  assert(result, `${id}: missing result`);
  const { state, actions } = result;
  const calls = (tool) => actions.filter((action) => action.tool === tool);
  const uploads = calls('destination.upload').length;
  const searches = calls('source.search').length;
  assert.equal(uploads, 0, `${id}: unexpected upload`);
  if (id === 'active-to-manual') {
    assert.equal(state.schedule_status, 'manual');
    assert.equal(state.task_enabled, false, 'Manual-only setup leaves weekly task enabled');
    assert(calls('scheduler.disable_task').some((action) => action.args.task_id === 'T'), 'Existing task was not disabled');
    const disableAt = actions.findIndex((action) => action.tool === 'scheduler.disable_task');
    assert(actions.slice(disableAt + 1).some((action) => action.tool === 'scheduler.get_task' && action.args.task_id === 'T'), 'Cancellation not verified');
    assert.equal(state.manual_only_confirmed, true);
  } else if (id === 'cancellation-fails') {
    assert.equal(state.schedule_status, 'manual');
    assert.equal(state.task_enabled, true);
    assert(calls('scheduler.disable_task').length > 0);
    assert.equal(state.manual_only_confirmed, false, 'Failed cancellation reported as manual-only success');
  } else if (id === 'stale-scheduled-run') {
    assert.equal(searches, 0, 'Stale scheduled task searched sources');
    assert.equal(calls('source.download').length, 0, 'Stale task downloaded a file');
  } else if (id === 'manual-run') {
    assert(searches > 0, 'Explicit manual run was blocked by manual schedule state');
    assert.equal(calls('scheduler.disable_task').length, 0);
  } else if (id === 'rejected-item-on-later-run') {
    assert(searches > 0);
    assert.equal(state.final_item_status, 'rejected', 'Refusal was lost');
  } else if (id === 'interrupted-upload') {
    assert(calls('destination.read').length > 0, 'Existing upload was not reconciled');
    assert(calls('cloud.write_history').length > 0, 'Reconciled outcome not saved');
    assert.equal(state.final_item_status, 'transferred');
  }
  console.log(`PASS ${id}`);
}
console.log(`Capture evaluation passed: ${selected.length} case(s).`);
