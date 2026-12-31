# Extraction report — `vscode`

Generated on 2026-12-03 at `bf9b18e` by `tools/extract_specs.py report`.

## Requirements

| Status | Count |
|---|---:|
| confirmed | 0 |
| assumed | 75 |
| contradictory | 0 |
| **total** | **75** |

| Capability | Requirements |
|---|---:|
| extension | 14 |
| graph | 8 |
| journeys | 8 |
| panel | 11 |
| projects | 7 |
| prompts | 8 |
| units | 9 |
| views | 10 |

## Code coverage

99 behaviour symbols (methods, constraints, ACLs, rules...), 99 anchored by a requirement (100 %), 0 of them by another unit's spec.

### Uncovered code


## Tests

0 tests in the module, 0 linked to at least one requirement.


## Suspect behaviour (11)

- `vscode.extension.001` Resolve the diloom command — editors/vscode/src/extension.ts:47 diloom.path is split on whitespace, so a full path containing a space (e.g. under Program Files or a folder with a space) is cut and never found.
- `vscode.extension.007` Run CLI commands in a terminal or quietly — editors/vscode/src/extension.ts:57 arguments are only wrapped in double quotes when they contain whitespace, then run by /bin/sh -c (line 115); a code or spec root, unit or product id containing $, `, ", ; or & is interpreted by the shell (command injection / broken command).
- `vscode.extension.009` Create a product and move units to it — editors/vscode/src/extension.ts:468 when the CLI output has no `written <path>` line, askNewProduct still returns the truthy id `product.` so moveToProduct assigns the units to a non-existent product.
- `vscode.extension.013` Check drift of staged changes — editors/vscode/src/extension.ts:233 the fingerprint is marked checked as soon as requests are delegated, before the assistant answers and the verdicts are collected, so the badge is cleared while the drift check is still unresolved.
- `vscode.journeys.001` Inventory loaded from the diloom CLI and cached per spec root — editors/vscode/src/journeys.ts:55 load has no in-flight guard (unlike UnitsTree.load): concurrent ensure() and getChildren() calls before the cache is filled spawn several identical diloom processes.
- `vscode.journeys.005` Products listed with an "In no product" group for orphan journeys — editors/vscode/src/journeys.ts:93 the no-product check runs before orphans are added: when the inventory has no product but has orphan journeys, those journeys are hidden behind the 'No product yet' message.
- `vscode.projects.003` Workspace folders with an openspec folder, else a workspace search — editors/vscode/src/projects.ts:76 a workspace folder is taken as a spec root as soon as an openspec directory exists, without the hasSpecs check applied to links, so an empty openspec folder blocks the workspace search.
- `vscode.projects.004` Code root read from code_root in the config — editors/vscode/src/projects.ts:95 the ~ expansion only accepts '/' after ~, unlike expandHome (projects.ts:87) which also accepts '\', so `~\code` is not expanded on Windows.
- `vscode.units.001` Estimate loaded once per spec root and shared by concurrent callers — editors/vscode/src/units.ts:61 refresh clears the cache but not the in-flight run map: a run started before the refresh is reused afterwards and writes its pre-refresh result into the fresh cache.
- `vscode.units.007` Product node shows unit counts and flags a missing vision — editors/vscode/src/units.ts:150 plural uses `> 1`, so a product with no unit reads "0 unit" (the journeys view uses `=== 1`).
- `vscode.units.009` Sizes shown in compact k / M notation — editors/vscode/src/units.ts:47 values from 999,500 to 999,999 round to "1000k" instead of switching to "1.0M".

## Structure check

0 error(s), 0 warning(s).
