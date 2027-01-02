# Specs view: the units

A VS Code tree view listing each spec project's units, grouped by product, with extraction state and size estimates from `diloom estimate --json`.

Module `vscode` · capability `cap.vscode.units` · status draft

**In scope:** Running `diloom estimate --json` per project, de-duplicating concurrent runs, and caching the result; Ordering of units; Grouping of units by product with a 'No product' group; Product, unit, project and message labels, icons, context values and tooltips; Compact number formatting (k / M).

**Out of scope:** Running the extraction itself; Creating products or editing config.yaml; Project discovery (projects module).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Estimate loaded once per spec root and shared by concurrent callers](#vscodeunits001) `vscode.units.001` | confirmed | up to date | 1 | passed |
| [CLI failures shown as a message node](#vscodeunits002) `vscode.units.002` | confirmed | up to date | 1 | passed |
| [Refresh on model change clears the cache](#vscodeunits003) `vscode.units.003` | confirmed | up to date | 1 | passed |
| [Units ordered extracted first, then by size](#vscodeunits004) `vscode.units.004` | confirmed | up to date | 1 | passed |
| [Root level depends on the number of projects](#vscodeunits005) `vscode.units.005` | confirmed | up to date | 1 | passed |
| [Units grouped by product with a "No product" group](#vscodeunits006) `vscode.units.006` | assumed | up to date | 0 | played |
| [Product node shows unit counts and flags a missing vision](#vscodeunits007) `vscode.units.007` | assumed | up to date | 0 | played |
| [Unit node shows extraction state and size](#vscodeunits008) `vscode.units.008` | confirmed | up to date | 1 | played |
| [Sizes shown in compact k / M notation](#vscodeunits009) `vscode.units.009` | confirmed | up to date | 1 | passed |
| [A unit opens on its specs](#vscodeunits010) `vscode.units.010` | confirmed | up to date | 1 | passed |
| [Nothing written yet, the view says what to do](#vscodeunits011) `vscode.units.011` | confirmed | up to date | 1 | played |

## Estimate loaded once per spec root and shared by concurrent callers
<a id="vscodeunits001"></a>

`vscode.units.001` · confirmed · up to date · Estimate loading

The system SHALL run `diloom estimate --json` in the project's code root (16 MiB buffer, 180 s timeout) when a project's units are first needed, reuse the in-flight run for concurrent requests on the same spec root, read again when a refresh came meanwhile, cache units, products and product problems per spec root, and expose them to commands via ensure/units/products (empty lists while the cache holds an error).

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — concurrent**
- *GIVEN* the view and a command ask for the same project's units at once
- *WHEN* both wait
- *THEN* a single diloom estimate run is started and both get its result

<details><summary>Code and tests (5)</summary>

- code [`UnitsTree.units`](../../editors/vscode/src/units.ts#L82-L85)
- code [`UnitsTree.products`](../../editors/vscode/src/units.ts#L87-L90)
- code [`UnitsTree.ensure`](../../editors/vscode/src/units.ts#L93-L96)
- code [`UnitsTree.load`](../../editors/vscode/src/units.ts#L105-L134)
- test [`TheUnitsView.test_one_estimate_cached_and_shared`](../../tests/test_vscode_units.py#L60-L72)

</details>

## CLI failures shown as a message node
<a id="vscodeunits002"></a>

`vscode.units.002` · confirmed · up to date · Estimate loading

The system SHALL cache and show one message instead of units: that the diloom command is to be installed, which a click does; that the units could not be read, with the reason; or, when no unit is declared, that the folders to describe are to be named, opening openspec/config.yaml when clicked.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — no CLI**
- *GIVEN* diloom is not installed
- *WHEN* the Specs view opens
- *THEN* an info node offers to install the diloom command

**Scenario — no unit**
- *GIVEN* a config without units
- *WHEN* the Specs view opens
- *THEN* a line asks to name the folders to describe and opens the file

<details><summary>Code and tests (4)</summary>

- code [`UnitsTree.load`](../../editors/vscode/src/units.ts#L105-L134)
- code [`UnitsTree.unitsOf`](../../editors/vscode/src/units.ts#L154-L172)
- code [`UnitsTree.getTreeItem`](../../editors/vscode/src/units.ts#L184-L240)
- test [`TheUnitsView.test_what_fails_is_said_in_the_view`](../../tests/test_vscode_units.py#L86-L99)

</details>

## Refresh on model change clears the cache
<a id="vscodeunits003"></a>

`vscode.units.003` · confirmed · up to date · Estimate loading

The system SHALL clear the estimate cache and redraw the tree whenever the project model changes or refresh is called.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — model change**
- *GIVEN* estimates are cached
- *WHEN* the project model fires a change
- *THEN* the cache is emptied and the tree is redrawn

<details><summary>Code and tests (3)</summary>

- code [`UnitsTree.constructor`](../../editors/vscode/src/units.ts#L70-L73)
- code [`UnitsTree.refresh`](../../editors/vscode/src/units.ts#L75-L80)
- test [`TheUnitsView.test_a_refresh_runs_the_estimate_again`](../../tests/test_vscode_units.py#L101-L112)

</details>

## Units ordered extracted first, then by size
<a id="vscodeunits004"></a>

`vscode.units.004` · confirmed · up to date · Tree structure

The system SHALL list units with at least one requirement before units without, and within each group by decreasing number of symbols.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — ordering**
- *GIVEN* an extracted unit with 10 symbols and an unextracted one with 500
- *WHEN* the list is shown
- *THEN* the extracted unit comes first

<details><summary>Code and tests (2)</summary>

- code [`UnitsTree.load`](../../editors/vscode/src/units.ts#L105-L134)
- test [`TheUnitsView.test_units_extracted_first_then_by_size`](../../tests/test_vscode_units.py#L114-L117)

</details>

## Root level depends on the number of projects
<a id="vscodeunits005"></a>

`vscode.units.005` · confirmed · up to date · Tree structure

The system SHALL show the single project's units (or product groups) directly at the root when exactly one project is open, otherwise one expanded project node per project, labelled with the project name and its spec root as description.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — several projects**
- *GIVEN* two spec projects
- *WHEN* the Specs view opens
- *THEN* two project nodes show name and spec root

<details><summary>Code and tests (3)</summary>

- code [`UnitsTree.getChildren`](../../editors/vscode/src/units.ts#L136-L151)
- code [`UnitsTree.getTreeItem`](../../editors/vscode/src/units.ts#L184-L240)
- test [`TheUnitsView.test_the_root_depends_on_the_number_of_projects`](../../tests/test_vscode_units.py#L119-L129)

</details>

## Units grouped by product with a "No product" group
<a id="vscodeunits006"></a>

`vscode.units.006` · assumed · up to date · Tree structure

The system SHALL when products are declared, show one node per product holding the units whose product is its id, then a "No product" node with units whose product is missing or unknown; when no product is declared, list units flat.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code, Organise units into products.

Roles: Developer, Product owner.

**Scenario — unknown product**
- *GIVEN* a unit referencing an undeclared product
- *WHEN* the tree is shown
- *THEN* the unit appears under "No product"

**Scenario — no products**
- *GIVEN* a config without products
- *WHEN* the tree is shown
- *THEN* units are listed flat

<details><summary>Code and tests (3)</summary>

- code [`UnitsTree.getChildren`](../../editors/vscode/src/units.ts#L136-L151)
- code [`UnitsTree.unitsOf`](../../editors/vscode/src/units.ts#L154-L172)
- code [`UnitsTree.flat`](../../editors/vscode/src/units.ts#L180-L182)

</details>

## Product node shows unit counts and flags a missing vision
<a id="vscodeunits007"></a>

`vscode.units.007` · assumed · up to date · Node display

The system SHALL label a product node with its title, "&lt;n> unit(s)", "· &lt;k> extracted" when some are extracted and "· vision to write" when it has no vision (yellow package icon), expanded by default, opening the product page on click; the "No product" group is collapsed with a question icon and a tooltip asking to move its units to a product.

Proof: played in a journey on the current code.

Journeys: Organise units into products.

Roles: Product owner.

**Scenario — no vision**
- *GIVEN* a product without vision having 3 units of which 1 extracted
- *WHEN* the tree shows it
- *THEN* the description reads "3 units · 1 extracted · vision to write" with a yellow icon

**Scenario — open product**
- *GIVEN* a product node
- *WHEN* the user clicks it
- *THEN* the product page opens at line 1

<details><summary>Code and tests (1)</summary>

- code [`UnitsTree.getTreeItem`](../../editors/vscode/src/units.ts#L184-L240)

</details>

## Unit node shows extraction state and size
<a id="vscodeunits008"></a>

`vscode.units.008` · confirmed · up to date · Node display

The system SHALL label a unit with its name and either "&lt;n> requirement(s)", plus "· &lt;s> to review" when some are suspect (green pass icon, context unit-done), "to split, then extract" when it is too big for one pass (yellow warning, unit-split) or "to extract · ~&lt;tokens> tokens" (outline circle, unit-todo); its tooltip gives files, lines, symbols and tests, the tokens an extraction from the editor takes (connectors.init.005), a split hint above 2,000 symbols and a warning that requirements will be "assumed" when the unit has no tests.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: Developer.

**Scenario — extracted unit**
- *GIVEN* a unit with 5 requirements
- *WHEN* the tree shows it
- *THEN* the description starts "5 requirements" with a green icon

**Scenario — untested unit**
- *GIVEN* a unit without tests
- *WHEN* the tooltip is shown
- *THEN* it warns requirements will be assumed rather than confirmed

<details><summary>Code and tests (3)</summary>

- code [`UnitsTree.getTreeItem`](../../editors/vscode/src/units.ts#L184-L240)
- code [`tokens`](../../editors/vscode/src/units.ts#L54)
- test [`TheUnitsView.test_the_size_of_a_unit`](../../tests/test_vscode_units.py#L157-L170)

</details>

## Sizes shown in compact k / M notation
<a id="vscodeunits009"></a>

`vscode.units.009` · confirmed · up to date · Node display

The system SHALL format counts of at least one million as "&lt;x.y>M", of at least one thousand as rounded "&lt;n>k", and smaller counts as is.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — thousands**
- *GIVEN* 12_400 lines
- *WHEN* the size is shown
- *THEN* it reads "12k"

**Scenario — millions**
- *GIVEN* 2_350_000 tokens
- *WHEN* the size is shown
- *THEN* it reads "2.4M"

<details><summary>Code and tests (2)</summary>

- code [`kilo`](../../editors/vscode/src/units.ts#L56-L59)
- test [`TheUnitsView.test_sizes_in_compact_notation`](../../tests/test_vscode_units.py#L172-L176)

</details>

## A unit opens on its specs
<a id="vscodeunits010"></a>

`vscode.units.010` · confirmed · up to date · Tree structure

The system SHALL open a unit on its capabilities, then their requirements, code and tests, list last the modules with specs that no unit of openspec/config.yaml names, and keep the specs readable when the units cannot be read.

Proof: its tests passed on 2027-01-02.

Roles: Developer, Product owner.

**Scenario — No diloom command**
- *GIVEN* a project with specs on a machine without the diloom command
- *WHEN* the Specs view opens
- *THEN* it says the command is missing and lists the modules with their requirements

<details><summary>Code and tests (3)</summary>

- code [`UnitsTree.getChildren`](../../editors/vscode/src/units.ts#L136-L151)
- code [`UnitsTree.written`](../../editors/vscode/src/units.ts#L175-L178)
- test [`TheUnitsView.test_a_unit_opens_on_its_specs`](../../tests/test_vscode_units.py#L131-L155)

</details>

## Nothing written yet, the view says what to do
<a id="vscodeunits011"></a>

`vscode.units.011` · confirmed · up to date · Tree structure

The system SHALL, as long as no requirement is written in any project, say above the list that extracting a unit writes its requirements and that they are then to be checked.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs.

Roles: Developer, Product owner.

**Scenario — just set up**
- *GIVEN* a project set up, none of its units extracted
- *WHEN* the Specs view opens
- *THEN* a sentence above the units says to extract one, and goes once a requirement is written

<details><summary>Code and tests (3)</summary>

- code [`UnitsTree.advice`](../../editors/vscode/src/units.ts#L99-L103)
- code [`UnitsTree.getChildren`](../../editors/vscode/src/units.ts#L136-L151)
- test [`TheUnitsView.test_what_to_do_when_nothing_is_written`](../../tests/test_vscode_units.py#L74-L84)

</details>


---

<!-- sources: cap.vscode.units, vscode.units.001, vscode.units.002, vscode.units.003, vscode.units.004, vscode.units.005, vscode.units.006, vscode.units.007, vscode.units.008, vscode.units.009, vscode.units.010, vscode.units.011 -->
_Generated from the specification graph (version 3f8cf3d651ee, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
