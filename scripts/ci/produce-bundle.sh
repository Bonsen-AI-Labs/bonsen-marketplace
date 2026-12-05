#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 && ( $# != 3 || ${3:-} != --dry-run ) ]]; then
  echo "Usage: produce-bundle.sh <pdf-dir> <bundle-out.json> [--dry-run]" >&2
  exit 2
fi

runner="$(dirname "${BASH_SOURCE[0]}")/run-plugin-e2e.mjs"
exec node "$runner" --pdfs "$1" --bundle-out "$2" "${@:3}"
