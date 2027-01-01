# Journeys tree view

A VS Code tree view listing each spec project's products, their user journeys and the numbered steps of each journey, from `diloom journeys list --json`.

Module `vscode` · capability `cap.vscode.journeys` · status draft

**In scope:** Running `diloom journeys list --json` per project and caching its inventory; Project / product / journey / step hierarchy; Product coverage labels, colors and tooltips; Journey and step labels, tooltips and open-at-line commands; Error and empty-state messages.

**Out of scope:** Writing or editing journeys; Computing coverage (done by the diloom CLI); Project discovery (projects module).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Inventory loaded from the diloom CLI and cached per spec root](#vscodejourneys001) `vscode.journeys.001` | confirmed | up to date | 1 | passed |
| [CLI failures shown as a message node](#vscodejourneys002) `vscode.journeys.002` | confirmed | up to date | 1 | passed |
| [Refresh on model change clears the cache](#vscodejourneys003) `vscode.journeys.003` | confirmed | up to date | 1 | passed |
| [Root level depends on the number of projects](#vscodejourneys004) `vscode.journeys.004` | confirmed | up to date | 1 | passed |
| [Products listed with an "In no product" group for orphan journeys](#vscodejourneys005) `vscode.journeys.005` | assumed | up to date | 0 | played |
| [Product coverage label and warning color](#vscodejourneys006) `vscode.journeys.006` | assumed | up to date | 0 | played |
| [Journey node shows role, step count and draft state and opens the file](#vscodejourneys007) `vscode.journeys.007` | assumed | up to date | 0 | played |
| [Step node shows its requirement citations and opens at its line](#vscodejourneys008) `vscode.journeys.008` | confirmed | up to date | 1 | passed |

## Inventory loaded from the diloom CLI and cached per spec root
<a id="vscodejourneys001"></a>

`vscode.journeys.001` · confirmed · up to date · Inventory loading

The system SHALL load a project's journey inventory by running `diloom journeys list --json` in the project's code root (32 MiB buffer, 120 s timeout) the first time it is needed, cache the parsed result per spec root, and expose it to other commands via ensure/inventory (inventory returns nothing while the cache holds an error).

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — first load**
- *GIVEN* a project whose inventory is not cached
- *WHEN* the view or a command asks for its journeys
- *THEN* diloom journeys list --json runs once and its JSON is cached under the spec root

**Scenario — cached**
- *GIVEN* the inventory is already cached
- *WHEN* the view is expanded again
- *THEN* no CLI run happens and the cached inventory is used

<details><summary>Code and tests (4)</summary>

- code [`JourneysTree.inventory`](../../editors/vscode/src/journeys.ts#L46-L49)
- code [`JourneysTree.ensure`](../../editors/vscode/src/journeys.ts#L51-L54)
- code [`JourneysTree.load`](../../editors/vscode/src/journeys.ts#L58-L79)
- test [`TheJourneysView.test_the_inventory_loaded_once_and_cached`](../../tests/test_vscode_journeys.py#L59-L73)

</details>

## CLI failures shown as a message node
<a id="vscodejourneys002"></a>

`vscode.journeys.002` · confirmed · up to date · Inventory loading

The system SHALL cache and show a single info message instead of the tree: that the diloom command is to be installed, which a click does, or that the journeys could not be read, with the reason.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — no CLI**
- *GIVEN* diloom is not installed and diloom.path is unset
- *WHEN* the Journeys view opens
- *THEN* one info node offers to install the diloom command

**Scenario — CLI error**
- *GIVEN* diloom exits with an error
- *WHEN* the Journeys view opens
- *THEN* one info node says the journeys could not be read, with the last stderr line

<details><summary>Code and tests (4)</summary>

- code [`JourneysTree.load`](../../editors/vscode/src/journeys.ts#L58-L79)
- code [`JourneysTree.productsOf`](../../editors/vscode/src/journeys.ts#L96-L107)
- code [`JourneysTree.getTreeItem`](../../editors/vscode/src/journeys.ts#L109-L162)
- test [`TheJourneysView.test_what_fails_is_said_in_the_view`](../../tests/test_vscode_journeys.py#L75-L83)

</details>

## Refresh on model change clears the cache
<a id="vscodejourneys003"></a>

`vscode.journeys.003` · confirmed · up to date · Inventory loading

The system SHALL clear the whole inventory cache and redraw the tree whenever the project model changes or refresh is called, so the next expansion re-runs the CLI.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — model change**
- *GIVEN* inventories are cached
- *WHEN* the project model fires a change
- *THEN* the cache is emptied and the view re-queries diloom on next display

<details><summary>Code and tests (3)</summary>

- code [`JourneysTree.constructor`](../../editors/vscode/src/journeys.ts#L37-L39)
- code [`JourneysTree.refresh`](../../editors/vscode/src/journeys.ts#L41-L44)
- test [`TheJourneysView.test_a_refresh_runs_the_cli_again`](../../tests/test_vscode_journeys.py#L85-L89)

</details>

## Root level depends on the number of projects
<a id="vscodejourneys004"></a>

`vscode.journeys.004` · confirmed · up to date · Product tree

The system SHALL show the products of the single project directly at the root when exactly one project is open, otherwise one expanded project node (folder-library icon, project name) per project; products expand to journeys and journeys to their steps numbered from 1.

Proof: its tests passed on 2027-01-01.

Roles: Developer, Product owner.

**Scenario — single project**
- *GIVEN* one spec project in the workspace
- *WHEN* the view opens
- *THEN* its products are listed at the root

**Scenario — several projects**
- *GIVEN* two spec projects
- *WHEN* the view opens
- *THEN* two project nodes are listed and each expands to its products

<details><summary>Code and tests (3)</summary>

- code [`JourneysTree.getChildren`](../../editors/vscode/src/journeys.ts#L81-L94)
- code [`JourneysTree.getTreeItem`](../../editors/vscode/src/journeys.ts#L109-L162)
- test [`TheJourneysView.test_the_root_and_the_levels_below`](../../tests/test_vscode_journeys.py#L91-L103)

</details>

## Products listed with an "In no product" group for orphan journeys
<a id="vscodejourneys005"></a>

`vscode.journeys.005` · assumed · up to date · Product tree

The system SHALL list one node per product of the inventory with its journeys, then, when orphan journeys exist, a last "In no product" node holding them; when the inventory has no product, show the message "No product yet: create one in the Specs view.".

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code, Start a user journey.

Roles: Product owner.

**Scenario — orphans**
- *GIVEN* a product with two journeys and one journey without product
- *WHEN* the project expands
- *THEN* the product node and an "In no product" node with one journey are shown

**Scenario — no product**
- *GIVEN* an inventory with no product
- *WHEN* the project expands
- *THEN* {'the message "No product yet': 'create one in the Specs view." is shown'}

<details><summary>Code and tests (2)</summary>

- code [`JourneysTree.productsOf`](../../editors/vscode/src/journeys.ts#L96-L107)
- code [`JourneysTree.getTreeItem`](../../editors/vscode/src/journeys.ts#L109-L162)

</details>

## Product coverage label and warning color
<a id="vscodejourneys006"></a>

`vscode.journeys.006` · assumed · up to date · Product tree

The system SHALL label a product node with its title and "&lt;n> journey(s) · &lt;met>/&lt;requirements> requirements met", adding "· &lt;k> technical" when technical requirements exist; color its package icon yellow when it has requirements and fewer than half are met; make it collapsible only when it has journeys; explain in the tooltip that technical requirements are left out and that units must be extracted first when it has no requirement. The orphan group is labelled "&lt;n> journey(s)" with a question icon and a tooltip asking to set `product:` in the front matter.

Proof: played in a journey on the current code.

Journeys: Start a user journey.

Roles: Product owner.

**Scenario — low coverage**
- *GIVEN* a product with 10 requirements of which 3 are met
- *WHEN* the tree shows it
- *THEN* the description reads "... 3/10 requirements met" and the icon is yellow

**Scenario — no requirement**
- *GIVEN* a product whose units are not extracted
- *WHEN* the tree shows it
- *THEN* the tooltip says to extract its units first

<details><summary>Code and tests (1)</summary>

- code [`JourneysTree.getTreeItem`](../../editors/vscode/src/journeys.ts#L109-L162)

</details>

## Journey node shows role, step count and draft state and opens the file
<a id="vscodejourneys007"></a>

`vscode.journeys.007` · assumed · up to date · Journey and step nodes

The system SHALL label a journey with its title and "&lt;role or 'no role'> · &lt;n> step(s)", appending "· draft" for draft journeys, show its id and goal in a markdown tooltip, and open the journey file at line 1 when clicked.

Proof: played in a journey on the current code.

Journeys: Start a user journey.

Roles: Developer, Product owner.

**Scenario — draft journey**
- *GIVEN* a draft journey of role customer with 3 steps
- *WHEN* the tree shows it
- *THEN* the description reads "customer · 3 steps · draft"

**Scenario — open**
- *GIVEN* a journey node
- *WHEN* the user clicks it
- *THEN* the journey file opens at line 1

<details><summary>Code and tests (1)</summary>

- code [`JourneysTree.getTreeItem`](../../editors/vscode/src/journeys.ts#L109-L162)

</details>

## Step node shows its requirement citations and opens at its line
<a id="vscodejourneys008"></a>

`vscode.journeys.008` · confirmed · up to date · Journey and step nodes

The system SHALL label each step "&lt;n>. &lt;text>" with "&lt;r> requirement(s)" or "cites none" as description, list the cited requirement ids in the tooltip (or "This step cites no requirement."), and open the journey file at the step's line when clicked.

Proof: its tests passed on 2027-01-01.

Roles: Developer, Product owner.

**Scenario — citing step**
- *GIVEN* a second step citing two requirements
- *WHEN* the tree shows it
- *THEN* the label is "2. &lt;text>" and the description "2 requirements"

**Scenario — no citation**
- *GIVEN* a step citing nothing
- *WHEN* the tree shows it
- *THEN* the description is "cites none"

<details><summary>Code and tests (3)</summary>

- code [`JourneysTree.getChildren`](../../editors/vscode/src/journeys.ts#L81-L94)
- code [`JourneysTree.getTreeItem`](../../editors/vscode/src/journeys.ts#L109-L162)
- test [`TheJourneysView.test_a_step_shows_what_it_cites`](../../tests/test_vscode_journeys.py#L105-L114)

</details>


---

<!-- sources: cap.vscode.journeys, vscode.journeys.001, vscode.journeys.002, vscode.journeys.003, vscode.journeys.004, vscode.journeys.005, vscode.journeys.006, vscode.journeys.007, vscode.journeys.008 -->
_Generated from the specification graph (version 86275eafd240, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
