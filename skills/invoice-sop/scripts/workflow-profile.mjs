#!/usr/bin/env node
// Validates a Bonsen Finance workflow profile. Node stdlib only.
//   node workflow-profile.mjs validate <profile.json>
// Keep the enums in step with ../references/workflow-profile.schema.json (a test compares them).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const SOURCES = ["upload", "google_drive", "gmail", "outlook", "sharepoint_onedrive", "notion", "dropbox", "box", "other"];
const OUTPUTS = ["csv_excel", "zoho_books", "xero", "quickbooks", "other"];
const FREQUENCY = ["ad_hoc", "daily", "weekly", "biweekly", "monthly", "other"];
const ORGANISATION = ["month_folder", "vendor_folder", "flat", "label_or_query", "other"];
const MODES = ["local", "connected", "connected-v2"];
const isObject = (v) => typeof v === "object" && v !== null && !Array.isArray(v);

function only(errors, path, obj, allowed) {
  for (const k of Object.keys(obj)) if (!allowed.includes(k)) errors.push(`${path}: unexpected key "${k}"`);
}

function items(errors, path, list, kinds, extra) {
  if (!Array.isArray(list) || list.length === 0) return errors.push(`${path}: needs at least one entry`);
  list.forEach((item, i) => {
    const at = `${path}[${i}]`;
    if (!isObject(item)) return errors.push(`${at}: must be an object`);
    only(errors, at, item, ["kind", "label", ...extra]);
    if (!kinds.includes(item.kind)) errors.push(`${at}.kind: must be one of ${kinds.join(", ")}`);
    if (item.kind === "other" && !(typeof item.label === "string" && item.label.trim())) errors.push(`${at}.label: required when kind is other`);
    for (const k of ["label", ...extra]) if (item[k] !== undefined && typeof item[k] !== "string") errors.push(`${at}.${k}: must be a string`);
  });
}

export function validateProfile(p) {
  const errors = [];
  if (!isObject(p)) return ["profile: must be a JSON object"];
  only(errors, "profile", p, ["format", "updated", "mode", "sources", "outputs", "workflow"]);
  if (p.format !== "bonsen.finance.profile/v1") errors.push('format: must be "bonsen.finance.profile/v1"');
  if (typeof p.updated !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(p.updated)) errors.push("updated: must be a YYYY-MM-DD date");
  if (p.mode !== undefined && !MODES.includes(p.mode)) errors.push(`mode: must be one of ${MODES.join(", ")}`);
  items(errors, "sources", p.sources, SOURCES, ["location"]);
  items(errors, "outputs", p.outputs, OUTPUTS, []);
  const w = p.workflow;
  if (!isObject(w)) errors.push("workflow: must be an object");
  else {
    only(errors, "workflow", w, ["reviewer", "approver", "frequency", "organisation", "notes"]);
    if (!ORGANISATION.includes(w.organisation)) errors.push(`workflow.organisation: must be one of ${ORGANISATION.join(", ")}`);
    if (w.frequency !== undefined && !FREQUENCY.includes(w.frequency)) errors.push(`workflow.frequency: must be one of ${FREQUENCY.join(", ")}`);
    for (const k of ["reviewer", "approver", "notes"]) if (w[k] !== undefined && typeof w[k] !== "string") errors.push(`workflow.${k}: must be a string`);
  }
  if ((p.mode === "connected" || p.mode === "connected-v2") && Array.isArray(p.sources) && !p.sources.some((s) => s?.kind === "sharepoint_onedrive")) {
    errors.push("mode: connected Bonsen mode supports SharePoint or OneDrive only, so sources needs a sharepoint_onedrive entry");
  }
  return errors;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [cmd, file] = process.argv.slice(2);
  if (cmd !== "validate" || !file) {
    console.error("Usage: workflow-profile.mjs validate <profile.json>");
    process.exit(2);
  }
  let json;
  try {
    json = JSON.parse(readFileSync(file, "utf8"));
  } catch (e) {
    console.error(`profile: cannot read ${file} (${e.message})`);
    process.exit(1);
  }
  const errors = validateProfile(json);
  if (errors.length) {
    console.error(errors.map((e) => `- ${e}`).join("\n"));
    process.exit(1);
  }
  console.log("Profile is valid.");
}
