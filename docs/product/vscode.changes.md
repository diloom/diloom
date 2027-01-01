# Changes view

The first view of the side bar: what the work in progress does to routes, guards, declared rules and responses, from `diloom diff --json`, in any git repository.

Module `vscode` · capability `cap.vscode.changes` · status draft

**In scope:** running `diloom diff --json` per workspace folder; sections, lines and the code they open; comparing again when files change; the requirements, functions and tests of the work in progress, and running those tests; choosing the version to compare with; saying it above the routes, in their code; saying why nothing can be compared.

**Out of scope:** comparing (done by the diloom CLI, cap.review.behaviour); the wording of the sections (diloom's); finding the requirements and tests of a change (cap.review.work).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Shown without specs nor configuration](#vscodechanges001) `vscode.changes.001` | confirmed | up to date | 1 | played |
| [What lets more people in comes first](#vscodechanges002) `vscode.changes.002` | confirmed | up to date | 2 | played |
| [A line opens its code](#vscodechanges003) `vscode.changes.003` | confirmed | up to date | 2 | played |
| [Compared again when files change](#vscodechanges004) `vscode.changes.004` | confirmed | up to date | 1 | played |
| [What cannot be compared is said](#vscodechanges005) `vscode.changes.005` | confirmed | up to date | 1 | played |
| [The version to compare with is chosen](#vscodechanges006) `vscode.changes.006` | confirmed | up to date | 1 | passed |
| [What the work asks to look after](#vscodechanges007) `vscode.changes.007` | confirmed | up to date | 2 | played |
| [The tests of my changes in one click](#vscodechanges008) `vscode.changes.008` | confirmed | up to date | 2 | played |
| [Said above the route, in its code](#vscodechanges009) `vscode.changes.009` | confirmed | up to date | 3 | played |
| [Never above the wrong route](#vscodechanges010) `vscode.changes.010` | confirmed | up to date | 1 | passed |

## Shown without specs nor configuration
<a id="vscodechanges001"></a>

`vscode.changes.001` · confirmed · up to date · comparison

The system SHALL, in any workspace folder, run `diloom diff --json --work --repo <folder>` with neither specs nor configuration, against the start of the branch or the version chosen, and say beside the title of the view which one.

Proof: played in a journey on the current code.

Journeys: See what my change does before I commit it.

Roles: Developer.

**Scenario — A repository without specs**
- *GIVEN* a git repository without an openspec folder
- *WHEN* the developer opens the side bar
- *THEN* the Changes view says what the branch changes

<details><summary>Code and tests (4)</summary>

- code [`ChangesTree.load`](../../editors/vscode/src/changes.ts#L120-L134)
- code [`ChangesTree.compare`](../../editors/vscode/src/changes.ts#L136-L157)
- code [`ChangesTree.say`](../../editors/vscode/src/changes.ts#L159-L169)
- test [`TheChangesView.test_no_configuration_nor_specs`](../../tests/test_vscode_changes.py#L74-L80)

</details>

## What lets more people in comes first
<a id="vscodechanges002"></a>

`vscode.changes.002` · confirmed · up to date · lines

The system SHALL show the sections of `diloom diff` in its order and with its words, those that matter open and coloured and the others folded, the routes one same change touches as one line that unfolds, the headline above them (one node per folder when the workspace has several), and SHALL count on the diloom icon the routes that lost every guard and the access rights widened.

Proof: played in a journey on the current code.

Journeys: Open diloom for the first time, See what my change does before I commit it.

Roles: Developer.

**Scenario — A route opened**
- *GIVEN* a change that removes the guard of a route
- *WHEN* the view is read
- *THEN* the route is in the first section, in red, and the diloom icon shows 1

**Scenario — Nothing opened**
- *GIVEN* a change that only removes a route
- *WHEN* the view is read
- *THEN* the diloom icon shows no count

<details><summary>Code and tests (5)</summary>

- code [`ChangesTree.getChildren`](../../editors/vscode/src/changes.ts#L171-L184)
- code [`ChangesTree.getTreeItem`](../../editors/vscode/src/changes.ts#L198-L245)
- code [`ChangesTree.say`](../../editors/vscode/src/changes.ts#L159-L169)
- test [`TheChangesView.test_what_matters_is_open_and_first`](../../tests/test_vscode_changes.py#L82-L96)
- test [`TheChangesView.test_several_folders`](../../tests/test_vscode_changes.py#L207-L213)

</details>

## A line opens its code
<a id="vscodechanges003"></a>

`vscode.changes.003` · confirmed · up to date · code

When the developer clicks a line, the system SHALL open its file at its line by the path the workspace knows, or the file as it was when the route or rule is gone, and SHALL offer the file before and after the change.

Proof: played in a journey on the current code.

Journeys: See what my change does before I commit it.

Roles: Developer.

**Scenario — A route gone**
- *GIVEN* a route the change removes with its file
- *WHEN* the developer clicks it
- *THEN* the file opens as it was, read-only

<details><summary>Code and tests (6)</summary>

- code [`ChangesTree.opens`](../../editors/vscode/src/changes.ts#L247-L254)
- code [`ChangesTree.diff`](../../editors/vscode/src/changes.ts#L268-L277)
- code [`ChangesTree.before`](../../editors/vscode/src/changes.ts#L256-L259)
- code [`onDisk`](../../editors/vscode/src/changes.ts#L293-L299)
- test [`TheChangesView.test_a_line_opens_its_code`](../../tests/test_vscode_changes.py#L98-L116)
- test [`TheChangesView.test_a_folder_opened_through_a_link`](../../tests/test_vscode_changes.py#L165-L173)

</details>

## Compared again when files change
<a id="vscodechanges004"></a>

`vscode.changes.004` · confirmed · up to date · comparison

When a file diloom reads changes, whoever wrote it, or the branch or commit changes, the system SHALL compare again one second after the last change, one comparison at a time per folder, and SHALL, after a comparison longer than eight seconds, say that the view is out of date instead of starting another by itself.

Proof: played in a journey on the current code.

Journeys: See what my change does before I commit it.

Roles: Developer.

**Scenario — An assistant writes the files**
- *GIVEN* the view open
- *WHEN* an assistant rewrites a router outside the editor
- *THEN* the view shows what it changed

**Scenario — A dependency changes**
- *WHEN* a file under node_modules changes
- *THEN* nothing is compared

<details><summary>Code and tests (4)</summary>

- code [`ChangesTree.touched`](../../editors/vscode/src/changes.ts#L109-L115)
- code [`ChangesTree.refresh`](../../editors/vscode/src/changes.ts#L93-L100)
- code [`ChangesTree.load`](../../editors/vscode/src/changes.ts#L120-L134)
- test [`TheChangesView.test_compared_again_when_files_change`](../../tests/test_vscode_changes.py#L175-L188)

</details>

## What cannot be compared is said
<a id="vscodechanges005"></a>

`vscode.changes.005` · confirmed · up to date · comparison

The system SHALL say in the view, with what to do a click away, that the diloom command is missing or too old, that the folder is not a git repository, that the version to compare with does not exist, or why the comparison failed.

Proof: played in a journey on the current code.

Journeys: Get past what blocks me, Open diloom for the first time.

Roles: Developer.

**Scenario — Not a git repository**
- *GIVEN* a folder outside git
- *WHEN* the view opens
- *THEN* it says that the folder is not in a git repository and offers to start one

<details><summary>Code and tests (3)</summary>

- code [`problem`](../../editors/vscode/src/changes.ts#L54-L69)
- code [`ChangesTree.compare`](../../editors/vscode/src/changes.ts#L136-L157)
- test [`TheChangesView.test_what_cannot_be_compared_is_said`](../../tests/test_vscode_changes.py#L190-L205)

</details>

## The version to compare with is chosen
<a id="vscodechanges006"></a>

`vscode.changes.006` · confirmed · up to date · comparison

The system SHALL let the developer compare with the start of the branch, the last commit, a branch or tag, or a revision typed in, and SHALL keep the choice for the workspace.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — Not committed yet**
- *GIVEN* commits on the branch and files not committed
- *WHEN* the developer chooses the last commit
- *THEN* only what is not committed is said

<details><summary>Code and tests (2)</summary>

- code [`pickBase`](../../editors/vscode/src/changes.ts#L315-L332)
- test [`TheChangesView.test_the_version_to_compare_with`](../../tests/test_vscode_changes.py#L215-L226)

</details>

## What the work asks to look after
<a id="vscodechanges007"></a>

`vscode.changes.007` · confirmed · up to date · work

The system SHALL show, after what the change does to routes and rules, the requirements to keep true, the functions with no test found and the ones with tests as `diloom diff --work` gives them, a requirement opening its sheet and unfolding on the functions changed, a function opening its code and unfolding on its tests, and SHALL give diloom the folder of the specs when the project keeps them apart from its code.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — A computation changed**
- *GIVEN* a change that touches no route and no declared rule
- *WHEN* the view is read
- *THEN* it lists the requirements written on the functions changed and those no test was found for

<details><summary>Code and tests (4)</summary>

- code [`ChangesTree.compare`](../../editors/vscode/src/changes.ts#L136-L157)
- code [`ChangesTree.getTreeItem`](../../editors/vscode/src/changes.ts#L198-L245)
- test [`TheChangesView.test_the_work_in_progress`](../../tests/test_vscode_changes.py#L128-L143)
- test [`TheChangesView.test_specs_kept_apart`](../../tests/test_vscode_changes.py#L145-L150)

</details>

## The tests of my changes in one click
<a id="vscodechanges008"></a>

`vscode.changes.008` · confirmed · up to date · work

When the developer clicks the button of the view, shown when there are tests to run, the system SHALL run them in a terminal at the top of the repository, with the command of the `diloom.testCommand` setting when there is one, `{tests}` replaced by the tests and `{modules}` by the Odoo addons that hold them, else the one diloom found; when there is neither, it SHALL copy the tests and offer to set the command. It SHALL never run them by itself.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — An Odoo project without a command set**
- *GIVEN* changes whose tests are known and no command to run them
- *WHEN* the developer clicks the button
- *THEN* the test tags are in the clipboard and the setting is offered

<details><summary>Code and tests (5)</summary>

- code [`ChangesTree.toRun`](../../editors/vscode/src/changes.ts#L262-L265)
- code [`testCommand`](../../editors/vscode/src/changes.ts#L284-L289)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1033)
- test [`TheChangesView.test_the_tests_to_run`](../../tests/test_vscode_changes.py#L152-L163)
- test [`TheTestsOfMyChanges.test_run_or_copied`](../../tests/test_vscode_extension.py#L757-L769)

</details>

## Said above the route, in its code
<a id="vscodechanges009"></a>

`vscode.changes.009` · confirmed · up to date · code

When a file diloom reads is open, the system SHALL write above each of its routes the change touches, over its decorators, what the Changes view says of it (guard, new route, path or verb, response), with the routes concerned and the file before and after a click away, and SHALL make the comparison this needs without the view being opened. It SHALL write nothing, and compare nothing for it, when the `diloom.changesInCode` setting is off.

Proof: played in a journey on the current code.

Journeys: See what my change does before I commit it.

Roles: Developer.

**Scenario — A guard removed**
- *GIVEN* a route whose guard the change removes
- *WHEN* the developer opens its file, the diloom side bar closed
- *THEN* the line above its decorators says that it lost every guard, and which one

**Scenario — A route gone**
- *GIVEN* a route the change removes
- *WHEN* its file is open
- *THEN* nothing is written in the code: the view lists it

<details><summary>Code and tests (7)</summary>

- code [`ChangeLenses.provideCodeLenses`](../../editors/vscode/src/lenses.ts#L70-L91)
- code [`saidOf`](../../editors/vscode/src/lenses.ts#L19-L34)
- code [`aboveDecorators`](../../editors/vscode/src/lenses.ts#L48-L58)
- code [`ChangesTree.latest`](../../editors/vscode/src/changes.ts#L103-L106)
- test [`TheChangesView.test_said_above_the_route`](../../tests/test_vscode_changes.py#L273-L299)
- test [`TheChangesView.test_nothing_said_in_the_code`](../../tests/test_vscode_changes.py#L313-L319)
- test [`TheChangesView.test_a_failed_comparison_says_nothing`](../../tests/test_vscode_changes.py#L321-L323)

</details>

## Never above the wrong route
<a id="vscodechanges010"></a>

`vscode.changes.010` · confirmed · up to date · code

While a file is edited after the comparison, the system SHALL keep what it says above the same route, and SHALL say nothing of a route that stands among the lines being edited until the file is compared again.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — Lines added above**
- *GIVEN* a route said to have lost its guard
- *WHEN* the developer adds an import at the top of the file, without saving
- *THEN* the line stays above that route

**Scenario — The guard put back**
- *WHEN* the developer edits the route itself
- *THEN* the line goes, until the file is saved and compared again

<details><summary>Code and tests (3)</summary>

- code [`follow`](../../editors/vscode/src/lenses.ts#L37-L45)
- code [`ChangeLenses.provideCodeLenses`](../../editors/vscode/src/lenses.ts#L70-L91)
- test [`TheChangesView.test_the_line_follows_the_code_being_edited`](../../tests/test_vscode_changes.py#L301-L311)

</details>


---

<!-- sources: cap.vscode.changes, vscode.changes.001, vscode.changes.002, vscode.changes.003, vscode.changes.004, vscode.changes.005, vscode.changes.006, vscode.changes.007, vscode.changes.008, vscode.changes.009, vscode.changes.010 -->
_Generated from the specification graph (version 91c35604506d, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
