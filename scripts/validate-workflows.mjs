// Offline declaration checks only. These checks never grant app authority or run scripts.
import { lstatSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { isDeepStrictEqual } from "node:util";

// The workflow schema uses this small JSON Schema subset to keep validation stdlib-only.
// Fail on unsupported keywords so future schema changes cannot silently lose validation.
function checkSchema(value, rule, schema, at, errors) {
  const supported = new Set(["$schema", "$defs", "$ref", "title", "description", "type", "const", "enum", "required", "properties", "additionalProperties", "items", "minItems", "maxItems", "uniqueItems", "minLength", "pattern", "allOf", "if", "then", "else"]);
  for (const key of Object.keys(rule)) if (!supported.has(key)) throw new Error(`Unsupported workflow schema keyword: ${key}`);
  if (rule.$ref) {
    if (!/^#\/\$defs\/[^/]+$/.test(rule.$ref)) throw new Error(`Unsupported schema reference: ${rule.$ref}`);
    const target = schema.$defs[rule.$ref.split("/").at(-1)];
    if (!target) throw new Error(`Missing schema reference: ${rule.$ref}`);
    checkSchema(value, target, schema, at, errors);
  }
  if (rule.allOf) for (const part of rule.allOf) checkSchema(value, part, schema, at, errors);
  if (rule.if) {
    const condition = [];
    checkSchema(value, rule.if, schema, at, condition);
    const branch = condition.length ? rule.else : rule.then;
    if (branch) checkSchema(value, branch, schema, at, errors);
  }
  const type = Array.isArray(value) ? "array" : value === null ? "null" : typeof value;
  if (rule.type && type !== rule.type) { errors.push(`${at}: expected ${rule.type}`); return; }
  if ("const" in rule && !isDeepStrictEqual(value, rule.const)) errors.push(`${at}: differs from required constant`);
  if (rule.enum && !rule.enum.some((candidate) => isDeepStrictEqual(value, candidate))) errors.push(`${at}: not in enum`);
  if (type === "object") {
    for (const key of rule.required ?? []) if (!(key in value)) errors.push(`${at}.${key}: required`);
    for (const [key, item] of Object.entries(value)) {
      if (Object.hasOwn(rule.properties ?? {}, key)) checkSchema(item, rule.properties[key], schema, `${at}.${key}`, errors);
      else if (rule.additionalProperties === false) errors.push(`${at}.${key}: unknown field`);
    }
  }
  if (type === "array") {
    if (value.length < (rule.minItems ?? 0)) errors.push(`${at}: too few items`);
    if (rule.maxItems !== undefined && value.length > rule.maxItems) errors.push(`${at}: too many items`);
    if (rule.uniqueItems && value.some((item, i) => value.slice(0, i).some((before) => isDeepStrictEqual(item, before)))) errors.push(`${at}: duplicate items`);
    if (rule.items) value.forEach((item, i) => checkSchema(item, rule.items, schema, `${at}[${i}]`, errors));
  }
  if (type === "string") {
    if (value.length < (rule.minLength ?? 0)) errors.push(`${at}: too short`);
    if (rule.pattern && !new RegExp(rule.pattern).test(value)) errors.push(`${at}: invalid pattern`);
  }
}

export function validateWorkflows(root, manifest) {
  const read = (path) => readFileSync(join(root, path), "utf8");
  const schema = JSON.parse(read("schemas/workflows.schema.json"));
  const errors = [];
  checkSchema(manifest, schema, schema, "workflows.json", errors);
  if (errors.length) return errors;
  const fail = (message) => errors.push(`workflows.json: ${message}`);
  const statuses = JSON.parse(read("schemas/close.schema.json")).properties.tasks.additionalProperties.properties.status.enum;
  if (!isDeepStrictEqual(Object.values(manifest.outcomes).sort(), [...statuses].sort())) fail("outcomes must use the existing close status vocabulary");
  function pathExists(path) {
    if (!/^[A-Za-z0-9_./-]+\.(md|json|py)$/.test(path) || path.split("/").some((part) => part === ".." || part === "." || !part)) {
      fail(`unsafe path ${path}`); return false;
    }
    try {
      const parts = path.split("/");
      for (let i = 1; i <= parts.length; i++) {
        const stat = lstatSync(join(root, ...parts.slice(0, i)));
        if (stat.isSymbolicLink() || (i === parts.length ? !stat.isFile() : !stat.isDirectory())) throw new Error("not a regular path");
      }
      return true;
    } catch { fail(`missing, symlinked or non-file path ${path}`); return false; }
  }
  function unique(items, label) {
    if (new Set(items).size !== items.length) fail(`duplicate ${label}`);
  }
  const modules = JSON.parse(read("engine/modules.json"));
  unique(manifest.workflows.map((w) => w.id), "workflow ids");
  if (!isDeepStrictEqual(manifest.workflows.map((w) => w.id).sort(), ["ap-bills", "bank-and-recon", "setup"])) fail("declare setup, ap-bills and bank-and-recon exactly once");
  for (const workflow of manifest.workflows) {
    const skill = `skills/${workflow.id}/SKILL.md`;
    if (workflow.entry_skill !== skill) fail(`${workflow.id}: entry skill must be ${skill}`);
    if (!pathExists(workflow.entry_skill)) continue;
    const expectedShared = ["skills/composio/SKILL.md", ...(workflow.id === "setup" ? [] : ["skills/setup/SKILL.md"])];
    if (!isDeepStrictEqual(workflow.shared_skills, expectedShared)) fail(`${workflow.id}: shared skill dependencies differ`);
    workflow.shared_skills.forEach(pathExists);
    // Read mode routing from the real skill table, keeping the skill as source of truth.
    const routing = workflow.id === "setup" ? { setup: ["skills/setup/references/state.md", "skills/setup/references/profile.md"] } : {};
    for (const line of read(skill).split("\n")) {
      const match = line.match(/^\| `([a-z-]+)` \|.*\| (.*) \|$/);
      if (match) routing[match[1]] = [...match[2].matchAll(/`REFS\/([^`]+)`/g)].map((m) => `skills/${workflow.id}/references/${m[1]}`);
    }
    unique(workflow.modes.map((m) => m.id), `${workflow.id} mode ids`);
    if (!isDeepStrictEqual(workflow.modes.map((m) => m.id).sort(), Object.keys(routing).sort())) fail(`${workflow.id}: modes must match the entry skill`);
    for (const mode of workflow.modes) {
      const id = `${workflow.id}.${mode.id}`;
      if (!isDeepStrictEqual(mode.references, routing[mode.id])) fail(`${id}: ordered references must match skill routing`);
      mode.references.forEach(pathExists);
      const enabled = ["setup.setup", "ap-bills.extract"].includes(id);
      if (mode.hosted.enabled !== enabled) fail(`${id}: hosted runs enable only setup.setup and ap-bills.extract`);
      if (mode.accounting_write !== (id === "ap-bills.post")) fail(`${id}: incorrect accounting-write flag`);
      if (!mode.accounting_write && mode.permissions.some((p) => p.app === "accounting" && p.write.length)) fail(`${id}: accounting mutations require accounting_write`);
      unique(mode.inputs.map((i) => i.id), `${id} input ids`);
      unique(mode.permissions.map((p) => p.app), `${id} app permissions`);
      unique(mode.acceptance.map((c) => c.id), `${id} criterion ids`);
      unique(mode.engine_capabilities.map((c) => c.module), `${id} engine modules`);
      const entity = mode.inputs.find((i) => i.id === "entity");
      if (!entity?.required || entity.type !== "string" || entity.pattern !== "^[a-z0-9]+(-[a-z0-9]+)*$") fail(`${id}: require one canonical entity input`);
      if (["extract", "post", "summary", "code", "reconcile"].includes(mode.id)) {
        const month = mode.inputs.find((i) => i.id === "month");
        if (!month?.required || month.type !== "string" || month.pattern !== "^[0-9]{4}-(0[1-9]|1[0-2])$") fail(`${id}: require calendar month input`);
      }
      for (const input of mode.inputs) {
        if (input.schema) pathExists(input.schema);
        if (input.type === "array" && input.items !== "string") fail(`${id}.${input.id}: array items must be typed`);
        if (input.pattern) {
          if (input.type !== "string") fail(`${id}.${input.id}: patterns require string input`);
          try { new RegExp(input.pattern); } catch { fail(`${id}.${input.id}: invalid input pattern`); }
        }
        if (input.enum && input.type !== "string") fail(`${id}.${input.id}: string enums require string input`);
        if (input.items && input.type !== "array") fail(`${id}.${input.id}: items require array input`);
        if (input.schema && input.type !== "object") fail(`${id}.${input.id}: schema references require object input`);
      }
      for (const capability of mode.engine_capabilities) {
        if (!modules[capability.module]?.includes(workflow.id)) fail(`${id}: engine module ${capability.module} is not owned by this skill`);
        else {
          const enginePath = `engine/${capability.module}`;
          const copyPath = `skills/${workflow.id}/scripts/${capability.module.split("/").at(-1)}`;
          if (pathExists(enginePath) && pathExists(copyPath) && read(enginePath) !== read(copyPath)) fail(`${id}: generated script differs from engine source`);
        }
      }
      if (id === "setup.setup") {
        const inputs = ["entity", "settings", "company_name", "gstin", "currency", "storage_app", "storage_folder", "storage_layout", "storage_example", "accounting_app", "accounting_org", "review_spreadsheet"];
        if (!isDeepStrictEqual(mode.inputs.map((i) => i.id).sort(), inputs.sort())) fail(`${id}: declare exactly the supported interactive setup inputs`);
        const required = ["setup-inputs", "setup-bindings", "setup-checklist", "setup-proof", "setup-outcome", "permission-boundary"];
        if (!isDeepStrictEqual(mode.acceptance.map((c) => c.id).sort(), required.sort())) fail(`${id}: all setup host criteria are required`);
      }
      if (id === "ap-bills.extract") {
        if (!isDeepStrictEqual(mode.inputs.map((i) => i.id).sort(), ["entity", "month"])) fail(`${id}: runner accepts exactly entity and month`);
        // IDs select host checks, never executable predicates/evidence inferred from prose.
        const required = ["trusted-preflight", "complete-inventory", "all-pdfs-accounted", "validated-results-and-review", "validated-close-status", "permission-boundary", "skip-only-rerun"];
        if (!isDeepStrictEqual(mode.acceptance.map((c) => c.id).sort(), required.sort())) fail(`${id}: all extract criteria, including skip-only rerun evidence, are required`);
      }
    }
  }
  return errors;
}
