#!/usr/bin/env node
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import { basename } from "node:path";
import { LOCAL_LIMITS, parseReviewBundle } from "./local-validator.generated.mjs";

const usage = "Usage: node local-bundle.mjs limits | validate <bundle.json> | pdf-metadata <file.pdf> [file.pdf ...]";

async function validate(path) {
  const info = await stat(path);
  if (!info.isFile() || info.size > LOCAL_LIMITS.jsonBytes) {
    throw new Error("Choose a regular bundle file within the 5 MB limit.");
  }
  const review = parseReviewBundle(await readFile(path, "utf8"));
  console.log(`Valid bundle: ${review.invoices.length} invoice(s) for ${review.month}.`);
}

async function metadata(paths) {
  if (paths.length > LOCAL_LIMITS.invoices) {
    throw new Error(`Choose up to ${LOCAL_LIMITS.invoices} PDFs.`);
  }
  const files = [];
  let total = 0;
  for (const path of paths) {
    const info = await stat(path);
    const name = basename(path);
    if (!info.isFile() || info.size < 5 || info.size + total > LOCAL_LIMITS.pdfBytes) {
      throw new Error("Choose regular PDFs totalling at most 100 MB.");
    }
    const hash = createHash("sha256");
    let size = 0;
    for await (const chunk of createReadStream(path)) {
      if (size === 0 && chunk.subarray(0, 5).toString("ascii") !== "%PDF-") {
        throw new Error(`${name} is not a PDF.`);
      }
      size += chunk.length;
      if (size + total > LOCAL_LIMITS.pdfBytes) throw new Error("The PDFs exceed 100 MB.");
      hash.update(chunk);
    }
    if (size !== info.size) throw new Error(`${name} changed while reading it. Try again.`);
    total += size;
    files.push({ name, size, sha256: hash.digest("hex") });
  }
  console.log(JSON.stringify(files, null, 2));
}

try {
  const [command, ...paths] = process.argv.slice(2);
  if (command === "limits" && !paths.length) console.log(JSON.stringify(LOCAL_LIMITS));
  else if (command === "validate" && paths.length === 1) await validate(paths[0]);
  else if (command === "pdf-metadata" && paths.length) await metadata(paths);
  else throw new Error(usage);
} catch (failure) {
  console.error(failure.message);
  process.exitCode = 1;
}
