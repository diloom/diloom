# Spec tree views and status bar

The VS Code tree views 'This file' and 'To review', the requirements listed under each unit of the 'Specs' view, and a status bar item: they show the requirements of the loaded spec projects and open them.

Module `vscode` · capability `cap.vscode.views` · status draft

**In scope:** loading and reloading spec projects; choosing the project that owns a file; This file and To review tree contents, requirements under a unit of the Specs view; item labels, icons, counts and tooltips; opening a location or a requirement from an item; status bar summary of the active file.

**Out of scope:** building the graph (diloom CLI); the requirement panel and its actions; sending requests to the coding assistant.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Projects are loaded and reloaded on demand](#vscodeviews001) `vscode.views.001` | assumed | up to date | 0 | played |
| [A file belongs to the deepest owning project](#vscodeviews002) `vscode.views.002` | confirmed | up to date | 1 | passed |
| [Workspace error is shown only when no project is usable](#vscodeviews003) `vscode.views.003` | confirmed | up to date | 1 | passed |
| [Capabilities, requirements, code and tests below a module](#vscodeviews004) `vscode.views.004` | confirmed | up to date | 1 | passed |
| [Suspects view lists only requirements with a suspect](#vscodeviews005) `vscode.views.005` | confirmed | up to date | 1 | passed |
| [This file view lists the requirements linked to the active file](#vscodeviews006) `vscode.views.006` | assumed | up to date | 0 | played |
| [This file view explains why it is empty](#vscodeviews007) `vscode.views.007` | confirmed | up to date | 1 | played |
| [Items show counts, status icons and tooltips](#vscodeviews008) `vscode.views.008` | confirmed | up to date | 1 | passed |
| [Clicking an item opens its location or requirement](#vscodeviews009) `vscode.views.009` | assumed | up to date | 0 | played |
| [Status bar summarises the active file](#vscodeviews010) `vscode.views.010` | confirmed | up to date | 1 | played |
| [A side bar that shows what is of use](#vscodeviews011) `vscode.views.011` | confirmed | up to date | 1 | passed |

## Projects are loaded and reloaded on demand
<a id="vscodeviews001"></a>

`vscode.views.001` · assumed · up to date · Project loading

The system SHALL load every spec project when the project list is set, reload either one given project or all of them on request, and notify every view to refresh after each load.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: System.

**Scenario — reload one project**
- *GIVEN* two projects are loaded
- *WHEN* a reload is requested for one project
- *THEN* only that project's graph is reloaded and all views refresh

**Scenario — only loaded projects are shown**
- *GIVEN* one project has no graph
- *WHEN* the views build their roots
- *THEN* only projects with a graph are listed

<details><summary>Code and tests (3)</summary>

- code [`Model.setProjects`](../../editors/vscode/src/views.ts#L23-L27)
- code [`Model.reload`](../../editors/vscode/src/views.ts#L29-L32)
- code [`Model.loaded`](../../editors/vscode/src/views.ts#L49)

</details>

## A file belongs to the deepest owning project
<a id="vscodeviews002"></a>

`vscode.views.002` · confirmed · up to date · Project loading

The system SHALL attribute a file to the project that owns it, preferring among several owners the one whose code root (or spec root when the file is not under the code root) is the longest path, and attribute no project when no file is given.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — nested projects**
- *GIVEN* a file is under the code roots of an outer and an inner project
- *WHEN* the owning project is looked up
- *THEN* the inner project is chosen

**Scenario — no file**
- *GIVEN* no editor is active
- *WHEN* the owning project is looked up
- *THEN* no project is returned

<details><summary>Code and tests (2)</summary>

- code [`Model.projectOf`](../../editors/vscode/src/views.ts#L35-L39)
- test [`TheViewsOfTheExtension.test_a_file_belongs_to_the_deepest_project`](../../tests/test_vscode_views.py#L59-L68)

</details>

## Workspace error is shown only when no project is usable
<a id="vscodeviews003"></a>

`vscode.views.003` · confirmed · up to date · Workspace errors

The system SHALL report "No specs here yet: set them up in the Specs view." when there is no project, report the joined errors of all projects when every project failed, and report no error when at least one project loaded.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — no project**
- *GIVEN* the workspace has no openspec folder
- *WHEN* the views are shown
- *THEN* the message says to set them up in the Specs view

**Scenario — partial failure**
- *GIVEN* one of two projects fails to load
- *WHEN* the views are shown
- *THEN* no workspace error is reported

<details><summary>Code and tests (2)</summary>

- code [`Model.error`](../../editors/vscode/src/views.ts#L41-L47)
- test [`TheViewsOfTheExtension.test_the_workspace_error`](../../tests/test_vscode_views.py#L70-L80)

</details>

## Capabilities, requirements, code and tests below a module
<a id="vscodeviews004"></a>

`vscode.views.004` · confirmed · up to date · Specs view

The system SHALL show, under a module of a project, each capability with its requirements, and under each requirement a "Code" and a "Tests" group listing the linked artifacts, omitting empty groups.

Proof: its tests passed on 2027-01-02.

Roles: Developer, Product owner.

**Scenario — requirement without tests**
- *GIVEN* a requirement has linked code but no test
- *WHEN* it is expanded
- *THEN* only a Code group is shown

<details><summary>Code and tests (2)</summary>

- code [`SpecTree.getChildren`](../../editors/vscode/src/views.ts#L160-L169)
- test [`TheViewsOfTheExtension.test_the_specs_view`](../../tests/test_vscode_views.py#L82-L99)

</details>

## Suspects view lists only requirements with a suspect
<a id="vscodeviews005"></a>

`vscode.views.005` · confirmed · up to date · Suspects view

The system SHALL list under each project only the modules holding at least one suspect requirement and under each module those suspect requirements, labelling projects and modules with "&lt;n> to review", in a view named To review that exists only while there is a suspect.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — module without suspect**
- *GIVEN* a module has no suspect requirement
- *WHEN* the Suspects view opens
- *THEN* the module is not listed

**Scenario — suspect count**
- *GIVEN* a module holds two suspect requirements
- *WHEN* the Suspects view opens
- *THEN* the module description reads "2 suspects"

<details><summary>Code and tests (4)</summary>

- code [`SuspectTree.getChildren`](../../editors/vscode/src/views.ts#L174-L188)
- code [`SuspectTree.projectDescription`](../../editors/vscode/src/views.ts#L190-L192)
- code [`SuspectTree.getTreeItem`](../../editors/vscode/src/views.ts#L194-L201)
- test [`TheViewsOfTheExtension.test_the_suspects_view`](../../tests/test_vscode_views.py#L101-L116)

</details>

## This file view lists the requirements linked to the active file
<a id="vscodeviews006"></a>

`vscode.views.006` · assumed · up to date · This file view

The system SHALL track the active editor file, list the artifacts of that file linked to at least one requirement with their line, and under each artifact the requirements it implements or tests.

Proof: played in a journey on the current code.

Journeys: See what the file I edit implements.

Roles: Developer.

**Scenario — linked file**
- *GIVEN* the active file has a function linked to two requirements
- *WHEN* the This file view opens
- *THEN* the function is listed with its line and the two requirements below it

**Scenario — same file again**
- *GIVEN* the active file is set to the file already shown
- *WHEN* the view is updated
- *THEN* no refresh happens

<details><summary>Code and tests (2)</summary>

- code [`FileTree.setFile`](../../editors/vscode/src/views.ts#L208-L210)
- code [`FileTree.getChildren`](../../editors/vscode/src/views.ts#L212-L223)

</details>

## This file view explains why it is empty
<a id="vscodeviews007"></a>

`vscode.views.007` · confirmed · up to date · This file view

The system SHALL show the workspace error if any, otherwise "Open a code file." when no file is active, "No specs describe this file: it is outside the code they were written for." when no project owns it, the project's load error when its graph is missing, or "No requirement of &lt;project> is about this file." when nothing is linked.

Proof: played in a journey on the current code.

Journeys: Get past what blocks me.

Roles: Developer.

**Scenario — file outside projects**
- *GIVEN* the active file belongs to no project
- *WHEN* the view is shown
- *THEN* the message says that no specs describe it

**Scenario — unlinked file**
- *GIVEN* the active file is owned by project P but nothing links to it
- *WHEN* the view is shown
- *THEN* the message reads "No requirement of P is about this file."

<details><summary>Code and tests (2)</summary>

- code [`FileTree.message`](../../editors/vscode/src/views.ts#L226-L233)
- test [`TheViewsOfTheExtension.test_this_file_view_says_why_it_is_empty`](../../tests/test_vscode_views.py#L118-L133)

</details>

## Items show counts, status icons and tooltips
<a id="vscodeviews008"></a>

`vscode.views.008` · confirmed · up to date · Specs view

The system SHALL label modules and capabilities with "&lt;n> requirement(s)" plus "· &lt;s> to review" when any, a requirement with its title then its id, mark a requirement red when contradictory, yellow when suspect, green when confirmed and with an empty circle otherwise, and give it a tooltip with title, id, status, conformance, code and test counts, statement, contradiction and suspect lines with "&lt;" and ">" escaped.

Proof: its tests passed on 2027-01-02.

Roles: Developer, Product owner.

**Scenario — contradictory and suspect**
- *GIVEN* a requirement is contradictory and has a suspect
- *WHEN* its item is rendered
- *THEN* the red error icon is shown

**Scenario — module counts**
- *GIVEN* a module holds 5 requirements of which 1 is suspect
- *WHEN* the module is rendered
- *THEN* its description reads "5 req · 1 suspect"

<details><summary>Code and tests (5)</summary>

- code [`counts`](../../editors/vscode/src/views.ts#L268-L271)
- code [`requirementIcon`](../../editors/vscode/src/views.ts#L275-L281)
- code [`requirementTooltip`](../../editors/vscode/src/views.ts#L283-L297)
- code [`esc`](../../editors/vscode/src/views.ts#L300-L302)
- test [`TheViewsOfTheExtension.test_items_show_counts_icons_and_tooltips`](../../tests/test_vscode_views.py#L178-L196)

</details>

## Clicking an item opens its location or requirement
<a id="vscodeviews009"></a>

`vscode.views.009` · assumed · up to date · Specs view

The system SHALL open the spec or code location of a capability or artifact item when clicked (no command when the location is unknown), and run diloom.showRequirement with the spec root, the requirement id and the artifact context when a requirement item is clicked.

Proof: played in a journey on the current code.

Journeys: See what the file I edit implements.

Roles: Developer.

**Scenario — open artifact**
- *GIVEN* an artifact item with a known source is shown
- *WHEN* the user clicks it
- *THEN* the file opens at the artifact's line

**Scenario — open requirement**
- *GIVEN* a requirement item is shown under an artifact in This file
- *WHEN* the user clicks it
- *THEN* the requirement is shown with that artifact as context

<details><summary>Code and tests (2)</summary>

- code [`SpecTree.getChildren`](../../editors/vscode/src/views.ts#L160-L169)
- code [`FileTree.getChildren`](../../editors/vscode/src/views.ts#L212-L223)

</details>

## Status bar summarises the active file
<a id="vscodeviews010"></a>

`vscode.views.010` · confirmed · up to date · Status bar

The system SHALL show nothing in a workspace without specs or where none is written yet, "$(warning) diloom" with the error as tooltip when no project could be read, nothing when no file is active, its project has no graph or no requirement is linked to it, and otherwise "$(checklist) &lt;n> requirement(s)" followed by "$(warning) &lt;s>" when some are suspect, focusing the This file view when clicked.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs, See what the file I edit implements.

Roles: Developer.

**Scenario — linked with suspects**
- *GIVEN* the active file is linked to 3 requirements of which 1 is suspect
- *WHEN* the status bar updates
- *THEN* it reads "3 requirements" with a warning count of 1

**Scenario — no spec**
- *GIVEN* the active file is owned but linked to nothing
- *WHEN* the status bar updates
- *THEN* it is hidden, the This file view saying why

**Scenario — click**
- *GIVEN* the status bar item is shown
- *WHEN* the user clicks it
- *THEN* the This file view gets focus

<details><summary>Code and tests (4)</summary>

- code [`StatusBar.constructor`](../../editors/vscode/src/views.ts#L239-L242)
- code [`StatusBar.update`](../../editors/vscode/src/views.ts#L244-L263)
- code [`StatusBar.dispose`](../../editors/vscode/src/views.ts#L265)
- test [`TheViewsOfTheExtension.test_the_status_bar_speaks_when_it_has_something_to_say`](../../tests/test_vscode_views.py#L135-L150)

</details>

## A side bar that shows what is of use
<a id="vscodeviews011"></a>

`vscode.views.011` · confirmed · up to date · Side bar

The system SHALL show Changes first and in every workspace, Specs with how to set them up when there are none, and This file, To review, Journeys and Builds only once the workspace has specs, folded so that Changes has the room; SHALL give each view at most three buttons, its other actions in its menu; and SHALL offer in the command palette only the commands that can run.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Just installed**
- *GIVEN* a repository without specs
- *WHEN* the developer opens the side bar
- *THEN* it holds two views, Changes and Specs

<details><summary>Code and tests (2)</summary>

- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheViewsOfTheExtension.test_the_views_and_their_buttons`](../../tests/test_vscode_views.py#L152-L176)

</details>


---

<!-- sources: cap.vscode.views, vscode.views.001, vscode.views.002, vscode.views.003, vscode.views.004, vscode.views.005, vscode.views.006, vscode.views.007, vscode.views.008, vscode.views.009, vscode.views.010, vscode.views.011 -->
_Generated from the specification graph (version 29fd5dfc8ff3, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
