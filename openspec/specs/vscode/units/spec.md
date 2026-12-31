---
id: cap.vscode.units
type: capability
module: vscode
title: "Specs view: the units"
description: "A VS Code tree view listing each spec project's units, grouped by product, with extraction state and size estimates from `diloom estimate --json`."
status: draft
scope:
  in: ["Running `diloom estimate --json` per project, de-duplicating concurrent runs, and caching the result", "Ordering of units", "Grouping of units by product with a 'No product' group", "Product, unit, project and message labels, icons, context values and tooltips", "Compact number formatting (k / M)"]
  out: ["Running the extraction itself", "Creating products or editing config.yaml", "Project discovery (projects module)"]
---
# Specs view: the units

## Purpose

Shows developers which units of a codebase are already extracted into requirements, which are still to do and which are too big for one pass, with their size in lines and estimated agent tokens. Units are grouped by the products declared in the spec project, and products without a vision are flagged. Data comes from the diloom CLI and is cached per spec root.

## Requirements

### Requirement: Estimate loaded once per spec root and shared by concurrent callers
`vscode.units.001` · **confirmed** · Estimate loading

The system SHALL run `diloom estimate --json` in the project's code root (16 MiB buffer, 180 s timeout) when a project's units are first needed, reuse the in-flight run for concurrent requests on the same spec root, read again when a refresh came meanwhile, cache units, products and product problems per spec root, and expose them to commands via ensure/units/products (empty lists while the cache holds an error).

- Code: `editors/vscode/src/units.ts::UnitsTree.units`, `editors/vscode/src/units.ts::UnitsTree.products`, `editors/vscode/src/units.ts::UnitsTree.ensure`, `editors/vscode/src/units.ts::UnitsTree.load`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_one_estimate_cached_and_shared`
- Roles: `role.system`

#### Scenario: concurrent
- **GIVEN** the view and a command ask for the same project's units at once
- **WHEN** both wait
- **THEN** a single diloom estimate run is started and both get its result

### Requirement: CLI failures shown as a message node
`vscode.units.002` · **confirmed** · Estimate loading

The system SHALL cache and show one message instead of units: that diloom is not installed, opening the first steps when clicked; that the units could not be read, with the reason; or, when no unit is declared, that the folders to describe are to be named, opening openspec/config.yaml when clicked.

- Code: `editors/vscode/src/units.ts::UnitsTree.load`, `editors/vscode/src/units.ts::UnitsTree.unitsOf`, `editors/vscode/src/units.ts::UnitsTree.getTreeItem`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_what_fails_is_said_in_the_view`
- Roles: `role.developer`

#### Scenario: no CLI
- **GIVEN** diloom is not installed
- **WHEN** the Specs view opens
- **THEN** an info node says diloom is not installed and opens the first steps

#### Scenario: no unit
- **GIVEN** a config without units
- **WHEN** the Specs view opens
- **THEN** a line asks to name the folders to describe and opens the file

### Requirement: Refresh on model change clears the cache
`vscode.units.003` · **confirmed** · Estimate loading

The system SHALL clear the estimate cache and redraw the tree whenever the project model changes or refresh is called.

- Code: `editors/vscode/src/units.ts::UnitsTree.constructor`, `editors/vscode/src/units.ts::UnitsTree.refresh`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_a_refresh_runs_the_estimate_again`
- Roles: `role.system`

#### Scenario: model change
- **GIVEN** estimates are cached
- **WHEN** the project model fires a change
- **THEN** the cache is emptied and the tree is redrawn

### Requirement: Units ordered extracted first, then by size
`vscode.units.004` · **confirmed** · Tree structure

The system SHALL list units with at least one requirement before units without, and within each group by decreasing number of symbols.

- Code: `editors/vscode/src/units.ts::UnitsTree.load`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_units_extracted_first_then_by_size`
- Roles: `role.developer`

#### Scenario: ordering
- **GIVEN** an extracted unit with 10 symbols and an unextracted one with 500
- **WHEN** the list is shown
- **THEN** the extracted unit comes first

### Requirement: Root level depends on the number of projects
`vscode.units.005` · **confirmed** · Tree structure

The system SHALL show the single project's units (or product groups) directly at the root when exactly one project is open, otherwise one expanded project node per project, labelled with the project name and its spec root as description.

- Code: `editors/vscode/src/units.ts::UnitsTree.getChildren`, `editors/vscode/src/units.ts::UnitsTree.getTreeItem`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_the_root_depends_on_the_number_of_projects`
- Roles: `role.developer`

#### Scenario: several projects
- **GIVEN** two spec projects
- **WHEN** the Specs view opens
- **THEN** two project nodes show name and spec root

### Requirement: Units grouped by product with a "No product" group
`vscode.units.006` · **assumed** · Tree structure

The system SHALL when products are declared, show one node per product holding the units whose product is its id, then a "No product" node with units whose product is missing or unknown; when no product is declared, list units flat.

- Code: `editors/vscode/src/units.ts::UnitsTree.getChildren`, `editors/vscode/src/units.ts::UnitsTree.unitsOf`, `editors/vscode/src/units.ts::UnitsTree.flat`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: unknown product
- **GIVEN** a unit referencing an undeclared product
- **WHEN** the tree is shown
- **THEN** the unit appears under "No product"

#### Scenario: no products
- **GIVEN** a config without products
- **WHEN** the tree is shown
- **THEN** units are listed flat

### Requirement: Product node shows unit counts and flags a missing vision
`vscode.units.007` · **assumed** · Node display

The system SHALL label a product node with its title, "<n> unit(s)", "· <k> extracted" when some are extracted and "· vision to write" when it has no vision (yellow package icon), expanded by default, opening the product page on click; the "No product" group is collapsed with a question icon and a tooltip asking to move its units to a product.

- Code: `editors/vscode/src/units.ts::UnitsTree.getTreeItem`
- Roles: `role.product-owner`

#### Scenario: no vision
- **GIVEN** a product without vision having 3 units of which 1 extracted
- **WHEN** the tree shows it
- **THEN** the description reads "3 units · 1 extracted · vision to write" with a yellow icon

#### Scenario: open product
- **GIVEN** a product node
- **WHEN** the user clicks it
- **THEN** the product page opens at line 1

### Requirement: Unit node shows extraction state and size
`vscode.units.008` · **confirmed** · Node display

The system SHALL label a unit with its name and either "<n> requirement(s)", plus "· <s> to review" when some are suspect (green pass icon, context unit-done), "to split, then extract" when it is too big for one pass (yellow warning, unit-split) or "to extract · ~<tokens> tokens" (outline circle, unit-todo); its tooltip gives files, lines, symbols and tests, the tokens an extraction from the editor takes (connectors.init.005), a split hint above 2,000 symbols and a warning that requirements will be "assumed" when the unit has no tests.

- Code: `editors/vscode/src/units.ts::UnitsTree.getTreeItem`, `editors/vscode/src/units.ts::tokens`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_the_size_of_a_unit`
- Roles: `role.developer`

#### Scenario: extracted unit
- **GIVEN** a unit with 5 requirements
- **WHEN** the tree shows it
- **THEN** the description starts "5 requirements" with a green icon

#### Scenario: untested unit
- **GIVEN** a unit without tests
- **WHEN** the tooltip is shown
- **THEN** it warns requirements will be assumed rather than confirmed

### Requirement: Sizes shown in compact k / M notation
`vscode.units.009` · **confirmed** · Node display

The system SHALL format counts of at least one million as "<x.y>M", of at least one thousand as rounded "<n>k", and smaller counts as is.

- Code: `editors/vscode/src/units.ts::kilo`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_sizes_in_compact_notation`
- Roles: `role.developer`

#### Scenario: thousands
- **GIVEN** 12_400 lines
- **WHEN** the size is shown
- **THEN** it reads "12k"

#### Scenario: millions
- **GIVEN** 2_350_000 tokens
- **WHEN** the size is shown
- **THEN** it reads "2.4M"

### Requirement: A unit opens on its specs
`vscode.units.010` · **confirmed** · Tree structure

The system SHALL open a unit on its capabilities, then their requirements, code and tests, list last the modules with specs that no unit of openspec/config.yaml names, and keep the specs readable when the units cannot be read.

- Code: `editors/vscode/src/units.ts::UnitsTree.getChildren`, `editors/vscode/src/units.ts::UnitsTree.written`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_a_unit_opens_on_its_specs`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: No diloom command
- **GIVEN** a project with specs on a machine without the diloom command
- **WHEN** the Specs view opens
- **THEN** it says the command is missing and lists the modules with their requirements

### Requirement: Nothing written yet, the view says what to do
`vscode.units.011` · **confirmed** · Tree structure

The system SHALL, as long as no requirement is written in any project, say above the list that extracting a unit writes its requirements and that they are then to be checked.

- Code: `editors/vscode/src/units.ts::UnitsTree.advice`, `editors/vscode/src/units.ts::UnitsTree.getChildren`
- Tests: `tests/test_vscode_units.py::TheUnitsView.test_what_to_do_when_nothing_is_written`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: just set up
- **GIVEN** a project set up, none of its units extracted
- **WHEN** the Specs view opens
- **THEN** a sentence above the units says to extract one, and goes once a requirement is written
