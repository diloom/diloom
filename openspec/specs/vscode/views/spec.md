---
id: cap.vscode.views
type: capability
module: vscode
title: "Spec tree views and status bar"
description: "The VS Code tree views 'This file' and 'To review', the requirements listed under each unit of the 'Specs' view, and a status bar item: they show the requirements of the loaded spec projects and open them."
status: draft
scope:
  in: ["loading and reloading spec projects", "choosing the project that owns a file", "This file and To review tree contents, requirements under a unit of the Specs view", "item labels, icons, counts and tooltips", "opening a location or a requirement from an item", "status bar summary of the active file"]
  out: ["building the graph (diloom CLI)", "the requirement panel and its actions", "sending requests to the coding assistant"]
---
# Spec tree views and status bar

## Purpose

Lets a developer browse the requirement graph of every spec project in the workspace from the editor. Under a unit, the "Specs" view lists capabilities, requirements and their linked code and tests; the "To review" view keeps only requirements with a suspect; the "This file" view and the status bar show the requirements linked to the active code file. Clicking an item opens its spec or code location.

## Requirements

### Requirement: Projects are loaded and reloaded on demand
`vscode.views.001` · **assumed** · Project loading

The system SHALL load every spec project when the project list is set, reload either one given project or all of them on request, and notify every view to refresh after each load.

- Code: `editors/vscode/src/views.ts::Model.setProjects`, `editors/vscode/src/views.ts::Model.reload`, `editors/vscode/src/views.ts::Model.loaded`
- Roles: `role.system`

#### Scenario: reload one project
- **GIVEN** two projects are loaded
- **WHEN** a reload is requested for one project
- **THEN** only that project's graph is reloaded and all views refresh

#### Scenario: only loaded projects are shown
- **GIVEN** one project has no graph
- **WHEN** the views build their roots
- **THEN** only projects with a graph are listed

### Requirement: A file belongs to the deepest owning project
`vscode.views.002` · **confirmed** · Project loading

The system SHALL attribute a file to the project that owns it, preferring among several owners the one whose code root (or spec root when the file is not under the code root) is the longest path, and attribute no project when no file is given.

- Code: `editors/vscode/src/views.ts::Model.projectOf`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_a_file_belongs_to_the_deepest_project`
- Roles: `role.system`

#### Scenario: nested projects
- **GIVEN** a file is under the code roots of an outer and an inner project
- **WHEN** the owning project is looked up
- **THEN** the inner project is chosen

#### Scenario: no file
- **GIVEN** no editor is active
- **WHEN** the owning project is looked up
- **THEN** no project is returned

### Requirement: Workspace error is shown only when no project is usable
`vscode.views.003` · **confirmed** · Workspace errors

The system SHALL report "No specs here yet: set them up in the Specs view." when there is no project, report the joined errors of all projects when every project failed, and report no error when at least one project loaded.

- Code: `editors/vscode/src/views.ts::Model.error`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_the_workspace_error`
- Roles: `role.developer`

#### Scenario: no project
- **GIVEN** the workspace has no openspec folder
- **WHEN** the views are shown
- **THEN** the message says to set them up in the Specs view

#### Scenario: partial failure
- **GIVEN** one of two projects fails to load
- **WHEN** the views are shown
- **THEN** no workspace error is reported

### Requirement: Capabilities, requirements, code and tests below a module
`vscode.views.004` · **confirmed** · Specs view

The system SHALL show, under a module of a project, each capability with its requirements, and under each requirement a "Code" and a "Tests" group listing the linked artifacts, omitting empty groups.

- Code: `editors/vscode/src/views.ts::SpecTree.getChildren`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_the_specs_view`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: requirement without tests
- **GIVEN** a requirement has linked code but no test
- **WHEN** it is expanded
- **THEN** only a Code group is shown

### Requirement: Suspects view lists only requirements with a suspect
`vscode.views.005` · **confirmed** · Suspects view

The system SHALL list under each project only the modules holding at least one suspect requirement and under each module those suspect requirements, labelling projects and modules with "<n> to review", in a view named To review that exists only while there is a suspect.

- Code: `editors/vscode/src/views.ts::SuspectTree.getChildren`, `editors/vscode/src/views.ts::SuspectTree.projectDescription`, `editors/vscode/src/views.ts::SuspectTree.getTreeItem`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_the_suspects_view`
- Roles: `role.developer`

#### Scenario: module without suspect
- **GIVEN** a module has no suspect requirement
- **WHEN** the Suspects view opens
- **THEN** the module is not listed

#### Scenario: suspect count
- **GIVEN** a module holds two suspect requirements
- **WHEN** the Suspects view opens
- **THEN** the module description reads "2 suspects"

### Requirement: This file view lists the requirements linked to the active file
`vscode.views.006` · **assumed** · This file view

The system SHALL track the active editor file, list the artifacts of that file linked to at least one requirement with their line, and under each artifact the requirements it implements or tests.

- Code: `editors/vscode/src/views.ts::FileTree.setFile`, `editors/vscode/src/views.ts::FileTree.getChildren`
- Roles: `role.developer`

#### Scenario: linked file
- **GIVEN** the active file has a function linked to two requirements
- **WHEN** the This file view opens
- **THEN** the function is listed with its line and the two requirements below it

#### Scenario: same file again
- **GIVEN** the active file is set to the file already shown
- **WHEN** the view is updated
- **THEN** no refresh happens

### Requirement: This file view explains why it is empty
`vscode.views.007` · **confirmed** · This file view

The system SHALL show the workspace error if any, otherwise "Open a code file." when no file is active, "No specs describe this file: it is outside the code they were written for." when no project owns it, the project's load error when its graph is missing, or "No requirement of <project> is about this file." when nothing is linked.

- Code: `editors/vscode/src/views.ts::FileTree.message`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_this_file_view_says_why_it_is_empty`
- Roles: `role.developer`

#### Scenario: file outside projects
- **GIVEN** the active file belongs to no project
- **WHEN** the view is shown
- **THEN** the message says that no specs describe it

#### Scenario: unlinked file
- **GIVEN** the active file is owned by project P but nothing links to it
- **WHEN** the view is shown
- **THEN** the message reads "No requirement of P is about this file."

### Requirement: Items show counts, status icons and tooltips
`vscode.views.008` · **confirmed** · Specs view

The system SHALL label modules and capabilities with "<n> requirement(s)" plus "· <s> to review" when any, a requirement with its title then its id, mark a requirement red when contradictory, yellow when suspect, green when confirmed and with an empty circle otherwise, and give it a tooltip with title, id, status, conformance, code and test counts, statement, contradiction and suspect lines with "<" and ">" escaped.

- Code: `editors/vscode/src/views.ts::counts`, `editors/vscode/src/views.ts::requirementIcon`, `editors/vscode/src/views.ts::requirementTooltip`, `editors/vscode/src/views.ts::esc`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_items_show_counts_icons_and_tooltips`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: contradictory and suspect
- **GIVEN** a requirement is contradictory and has a suspect
- **WHEN** its item is rendered
- **THEN** the red error icon is shown

#### Scenario: module counts
- **GIVEN** a module holds 5 requirements of which 1 is suspect
- **WHEN** the module is rendered
- **THEN** its description reads "5 req · 1 suspect"

### Requirement: Clicking an item opens its location or requirement
`vscode.views.009` · **assumed** · Specs view

The system SHALL open the spec or code location of a capability or artifact item when clicked (no command when the location is unknown), and run diloom.showRequirement with the spec root, the requirement id and the artifact context when a requirement item is clicked.

- Code: `editors/vscode/src/views.ts::SpecTree.getChildren`, `editors/vscode/src/views.ts::FileTree.getChildren`
- Roles: `role.developer`

#### Scenario: open artifact
- **GIVEN** an artifact item with a known source is shown
- **WHEN** the user clicks it
- **THEN** the file opens at the artifact's line

#### Scenario: open requirement
- **GIVEN** a requirement item is shown under an artifact in This file
- **WHEN** the user clicks it
- **THEN** the requirement is shown with that artifact as context

### Requirement: Status bar summarises the active file
`vscode.views.010` · **confirmed** · Status bar

The system SHALL show nothing in a workspace without specs or where none is written yet, "$(warning) diloom" with the error as tooltip when no project could be read, nothing when no file is active, its project has no graph or no requirement is linked to it, and otherwise "$(checklist) <n> requirement(s)" followed by "$(warning) <s>" when some are suspect, focusing the This file view when clicked.

- Code: `editors/vscode/src/views.ts::StatusBar.constructor`, `editors/vscode/src/views.ts::StatusBar.update`, `editors/vscode/src/views.ts::StatusBar.dispose`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_the_status_bar_speaks_when_it_has_something_to_say`
- Roles: `role.developer`

#### Scenario: linked with suspects
- **GIVEN** the active file is linked to 3 requirements of which 1 is suspect
- **WHEN** the status bar updates
- **THEN** it reads "3 requirements" with a warning count of 1

#### Scenario: no spec
- **GIVEN** the active file is owned but linked to nothing
- **WHEN** the status bar updates
- **THEN** it is hidden, the This file view saying why

#### Scenario: click
- **GIVEN** the status bar item is shown
- **WHEN** the user clicks it
- **THEN** the This file view gets focus

### Requirement: A side bar that shows what is of use
`vscode.views.011` · **confirmed** · Side bar

The system SHALL show Changes first and in every workspace, Specs with how to set them up when there are none, and This file, To review, Journeys and Builds only once the workspace has specs, folded so that Changes has the room; SHALL give each view at most three buttons, its other actions in its menu; and SHALL offer in the command palette only the commands that can run.

- Code: `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_views.py::TheViewsOfTheExtension.test_the_views_and_their_buttons`
- Roles: `role.developer`

#### Scenario: Just installed
- **GIVEN** a repository without specs
- **WHEN** the developer opens the side bar
- **THEN** it holds two views, Changes and Specs
