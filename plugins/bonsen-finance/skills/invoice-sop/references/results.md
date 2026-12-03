# Give the user invoice results

## Local review

When the user asks for a CSV or Excel file, use the already assembled local JSON bundle. Finish the [bundle hand-off](local.md) as well. The file captures the extracted values and review status before edits in the browser. After reviewing or correcting values, export the updated results from the browser. For accounting files, use the browser's accounting preview with approved bills and the required mappings.

If the host can run Node 22 and read the installed plugin files, run the packaged exporter once for each requested format. Use the same validated bundle from the hand-off and new filenames in the user's chosen workspace or the host's private output directory.

```sh
node "<invoice-sop directory>/scripts/local-results.generated.mjs" csv "<path to bundle.json>" "<output directory>/invoice-results-YYYY-MM.csv"
node "<invoice-sop directory>/scripts/local-results.generated.mjs" xlsx "<path to bundle.json>" "<output directory>/invoice-results-YYYY-MM.xlsx"
```

- When the command succeeds, use the host's file delivery mechanism if available. Otherwise give the path if the user can access the workspace. Confirm a download only when the host exposes the actual file.
- If Node or the installed script is unavailable, the command fails, or the user cannot access output files, give the JSON bundle as a file or complete pasteable JSON. Tell the user to open it in [local invoice review](https://platform.bonsen.ai/invoice/local), then use **Export → Results CSV** or **Export → Excel workbook**. Say why a file could not be delivered here. You can retry an existing-filename error with a new filename.
- If the host cannot return the complete JSON and the user cannot access the bundle file, explain which capability is missing. Use a smaller batch when the output limit is the blocker. Keep invoice data out of links, external converters and Bonsen connectors.

## Connected workspace

Use the existing month results from `show_results`. When the host renders the results table, its export actions open the authenticated review page. If those actions are unavailable, give the connected review link returned by the tool and direct the user to **Export**. The review page uses the current saved values. Keep sign-in, access and workspace recovery in connected mode.
