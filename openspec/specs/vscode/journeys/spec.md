---
id: cap.vscode.journeys
type: capability
module: vscode
title: "Journeys tree view"
description: "A VS Code tree view listing each spec project's products, their user journeys and the numbered steps of each journey, from `diloom journeys list --json`."
status: draft
scope:
  in: ["Running `diloom journeys list --json` per project and caching its inventory", "Project / product / journey / step hierarchy", "Product coverage labels, colors and tooltips", "Journey and step labels, tooltips and open-at-line commands", "Error and empty-state messages"]
  out: ["Writing or editing journeys", "Computing coverage (done by the diloom CLI)", "Project discovery (projects module)"]
---
# Journeys tree view

## Purpose

Gives developers and product owners a browsable inventory of the user journeys of a spec project, grouped by product, with coverage figures (requirements met by a journey) and per-step requirement citations. Clicking a journey or a step opens the journey file at the right line. The inventory is computed by the diloom CLI and cached per spec root until the next refresh.

## Requirements

### Requirement: Inventory loaded from the diloom CLI and cached per spec root
`vscode.journeys.001` · **confirmed** · Inventory loading

The system SHALL load a project's journey inventory by running `diloom journeys list --json` in the project's code root (32 MiB buffer, 120 s timeout) the first time it is needed, cache the parsed result per spec root, and expose it to other commands via ensure/inventory (inventory returns nothing while the cache holds an error).

- Code: `editors/vscode/src/journeys.ts::JourneysTree.inventory`, `editors/vscode/src/journeys.ts::JourneysTree.ensure`, `editors/vscode/src/journeys.ts::JourneysTree.load`
- Tests: `tests/test_vscode_journeys.py::TheJourneysView.test_the_inventory_loaded_once_and_cached`
- Roles: `role.system`

#### Scenario: first load
- **GIVEN** a project whose inventory is not cached
- **WHEN** the view or a command asks for its journeys
- **THEN** diloom journeys list --json runs once and its JSON is cached under the spec root

#### Scenario: cached
- **GIVEN** the inventory is already cached
- **WHEN** the view is expanded again
- **THEN** no CLI run happens and the cached inventory is used

### Requirement: CLI failures shown as a message node
`vscode.journeys.002` · **confirmed** · Inventory loading

The system SHALL cache and show a single info message instead of the tree: that diloom is not installed, opening the first steps when clicked, or that the journeys could not be read, with the reason.

- Code: `editors/vscode/src/journeys.ts::JourneysTree.load`, `editors/vscode/src/journeys.ts::JourneysTree.productsOf`, `editors/vscode/src/journeys.ts::JourneysTree.getTreeItem`
- Tests: `tests/test_vscode_journeys.py::TheJourneysView.test_what_fails_is_said_in_the_view`
- Roles: `role.developer`

#### Scenario: no CLI
- **GIVEN** diloom is not installed and diloom.path is unset
- **WHEN** the Journeys view opens
- **THEN** one info node says diloom is not installed and opens the first steps

#### Scenario: CLI error
- **GIVEN** diloom exits with an error
- **WHEN** the Journeys view opens
- **THEN** one info node says the journeys could not be read, with the last stderr line

### Requirement: Refresh on model change clears the cache
`vscode.journeys.003` · **confirmed** · Inventory loading

The system SHALL clear the whole inventory cache and redraw the tree whenever the project model changes or refresh is called, so the next expansion re-runs the CLI.

- Code: `editors/vscode/src/journeys.ts::JourneysTree.constructor`, `editors/vscode/src/journeys.ts::JourneysTree.refresh`
- Tests: `tests/test_vscode_journeys.py::TheJourneysView.test_a_refresh_runs_the_cli_again`
- Roles: `role.system`

#### Scenario: model change
- **GIVEN** inventories are cached
- **WHEN** the project model fires a change
- **THEN** the cache is emptied and the view re-queries diloom on next display

### Requirement: Root level depends on the number of projects
`vscode.journeys.004` · **confirmed** · Product tree

The system SHALL show the products of the single project directly at the root when exactly one project is open, otherwise one expanded project node (folder-library icon, project name) per project; products expand to journeys and journeys to their steps numbered from 1.

- Code: `editors/vscode/src/journeys.ts::JourneysTree.getChildren`, `editors/vscode/src/journeys.ts::JourneysTree.getTreeItem`
- Tests: `tests/test_vscode_journeys.py::TheJourneysView.test_the_root_and_the_levels_below`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: single project
- **GIVEN** one spec project in the workspace
- **WHEN** the view opens
- **THEN** its products are listed at the root

#### Scenario: several projects
- **GIVEN** two spec projects
- **WHEN** the view opens
- **THEN** two project nodes are listed and each expands to its products

### Requirement: Products listed with an "In no product" group for orphan journeys
`vscode.journeys.005` · **assumed** · Product tree

The system SHALL list one node per product of the inventory with its journeys, then, when orphan journeys exist, a last "In no product" node holding them; when the inventory has no product, show the message "No product yet: create one in the Specs view.".

- Code: `editors/vscode/src/journeys.ts::JourneysTree.productsOf`, `editors/vscode/src/journeys.ts::JourneysTree.getTreeItem`
- Roles: `role.product-owner`

#### Scenario: orphans
- **GIVEN** a product with two journeys and one journey without product
- **WHEN** the project expands
- **THEN** the product node and an "In no product" node with one journey are shown

#### Scenario: no product
- **GIVEN** an inventory with no product
- **WHEN** the project expands
- **THEN** {'the message "No product yet': 'create one in the Specs view." is shown'}

### Requirement: Product coverage label and warning color
`vscode.journeys.006` · **assumed** · Product tree

The system SHALL label a product node with its title and "<n> journey(s) · <met>/<requirements> requirements met", adding "· <k> technical" when technical requirements exist; color its package icon yellow when it has requirements and fewer than half are met; make it collapsible only when it has journeys; explain in the tooltip that technical requirements are left out and that units must be extracted first when it has no requirement. The orphan group is labelled "<n> journey(s)" with a question icon and a tooltip asking to set `product:` in the front matter.

- Code: `editors/vscode/src/journeys.ts::JourneysTree.getTreeItem`
- Roles: `role.product-owner`

#### Scenario: low coverage
- **GIVEN** a product with 10 requirements of which 3 are met
- **WHEN** the tree shows it
- **THEN** the description reads "... 3/10 requirements met" and the icon is yellow

#### Scenario: no requirement
- **GIVEN** a product whose units are not extracted
- **WHEN** the tree shows it
- **THEN** the tooltip says to extract its units first

### Requirement: Journey node shows role, step count and draft state and opens the file
`vscode.journeys.007` · **assumed** · Journey and step nodes

The system SHALL label a journey with its title and "<role or 'no role'> · <n> step(s)", appending "· draft" for draft journeys, show its id and goal in a markdown tooltip, and open the journey file at line 1 when clicked.

- Code: `editors/vscode/src/journeys.ts::JourneysTree.getTreeItem`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: draft journey
- **GIVEN** a draft journey of role customer with 3 steps
- **WHEN** the tree shows it
- **THEN** the description reads "customer · 3 steps · draft"

#### Scenario: open
- **GIVEN** a journey node
- **WHEN** the user clicks it
- **THEN** the journey file opens at line 1

### Requirement: Step node shows its requirement citations and opens at its line
`vscode.journeys.008` · **confirmed** · Journey and step nodes

The system SHALL label each step "<n>. <text>" with "<r> requirement(s)" or "cites none" as description, list the cited requirement ids in the tooltip (or "This step cites no requirement."), and open the journey file at the step's line when clicked.

- Code: `editors/vscode/src/journeys.ts::JourneysTree.getChildren`, `editors/vscode/src/journeys.ts::JourneysTree.getTreeItem`
- Tests: `tests/test_vscode_journeys.py::TheJourneysView.test_a_step_shows_what_it_cites`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: citing step
- **GIVEN** a second step citing two requirements
- **WHEN** the tree shows it
- **THEN** the label is "2. <text>" and the description "2 requirements"

#### Scenario: no citation
- **GIVEN** a step citing nothing
- **WHEN** the tree shows it
- **THEN** the description is "cites none"

