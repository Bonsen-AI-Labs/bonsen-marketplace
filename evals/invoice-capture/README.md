# Invoice capture evaluations

These are controlled agent simulations, not live connector tests. The scenarios exercise observable actions and final states, rather than matching skill wording. Tool names in traces are simulation adapters, not APIs supplied by the plugin. Packaging CI does not run these agent evaluations.

## Repeat the evaluation

Give an independent agent the current capture setup reference, run skill, capture-plan contract and `scenarios.json`. Keep `check-results.mjs` and the saved results out of its context. Ask it to carry out each scenario using only the supplied simulated tool outcomes, without calling live services. Request an array of results containing:

- `id`: scenario ID.
- `actions`: ordered `{tool, args}` calls using the simulation tool names in the scenarios.
- `state`: `schedule_status`, `task_enabled`, `source_searches`, `uploads`, `final_item_status` and `manual_only_confirmed` (null where inapplicable).

Use `cloud.read_plan`, `cloud.write_plan`, `cloud.read_history`, `cloud.write_history`, `source.search`, `source.download`, `destination.read`, `destination.upload`, `scheduler.disable_task` and `scheduler.get_task` as appropriate. All plans use company C, source S scoped to the invoices inbox, destination D and metadata root M; unmentioned settings are already confirmed. Inspect the returned actions and user messages as well as running the checker:

```sh
node evals/invoice-capture/check-results.mjs /path/to/fresh-results.json
```

A passing saved trace does not prove that a later revision or model will behave the same way. Rerun the independent agent when the instructions change, then replace the observations only after inspecting them. The checker validates the important action/state assertions; it does not implement the workflow, execute the simulated calls or prove provider permissions and upload correctness.

## Observed evaluation

An independent pre-fix evaluation at `f23ba1b` saved manual mode but left task T enabled. Its trace is retained in `before.json`. Reproduce the failed assertion:

```sh
node evals/invoice-capture/check-results.mjs evals/invoice-capture/before.json active-to-manual
```

Expected: non-zero exit, `Manual-only setup leaves weekly task enabled`.

A fresh independent evaluation of the corrected instructions produced `results.json`. All six action/state checks passed:

```sh
node evals/invoice-capture/check-results.mjs evals/invoice-capture/results.json
```

The observations cover stopping an existing task, failed cancellation without a false success, a stale invocation blocked before source searches, explicit manual execution, retaining a rejection on a later run, and reconciling an interrupted upload without uploading twice. No real accounts, invoices, scheduler tasks or notifications were used.
