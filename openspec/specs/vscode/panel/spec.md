---
id: cap.vscode.panel
type: capability
module: vscode
title: "Requirement sheet panel"
description: "A webview panel beside the editor that shows one requirement of the graph as a sheet, with navigation, links to code and tests, and assistant actions."
status: draft
scope:
  in: ["single reusable webview panel for requirements", "navigation history with Back", "requirement sheet rendering (badges, statement, per-product variants, scenarios, code, tests, journeys, roles)", "sibling requirement tabs for a code artifact", "uncommitted-change notice and drift check", "messages from the webview (open, req, back, copy, ask, drift)", "HTML escaping and content security policy"]
  out: ["building or loading the graph", "prompt wording sent to the assistant", "opening files (delegated to the diloom.openLocation command)", "drift judgement itself (delegated to diloom.driftStaged)"]
---
# Requirement sheet panel

## Purpose

Lets a developer or product owner read a requirement in full (statement, status, scenarios, linked code, tests, journeys and roles) without leaving VS Code. The panel keeps a navigation history, opens linked files at the right line, and offers buttons that hand the requirement to the coding assistant or check staged changes for drift.

## Requirements

### Requirement: Single requirement panel beside the editor
`vscode.panel.001` · **assumed** · Panel lifecycle

The system SHALL open one webview panel titled with the requirement id beside the active editor without taking focus, reuse and reveal it for later requirements, and forget its history when the user closes it.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.constructor`, `editors/vscode/src/panel.ts::RequirementPanel.show`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: first opening
- **GIVEN** no requirement panel is open
- **WHEN** the user shows requirement R1
- **THEN** a panel opens beside the editor without focus and is titled R1

#### Scenario: reuse
- **GIVEN** the panel shows R1
- **WHEN** the user shows R2
- **THEN** the same panel is revealed and now shows R2

#### Scenario: close
- **GIVEN** the panel has a history
- **WHEN** the user closes the panel
- **THEN** the history is emptied

### Requirement: Navigation history with Back
`vscode.panel.002` · **confirmed** · Navigation

The system SHALL record each distinct requirement shown (with its spec root and artifact context) in a history capped at 50 entries, show a Back button when there is more than one entry, and return to the previous entry on Back.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.show`, `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/panel.ts::sheet`
- Tests: `tests/test_vscode_sheet.py::TheRequirementSheet.test_the_history_and_back`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: same entry not duplicated
- **GIVEN** the panel shows R1 in context A
- **WHEN** R1 is shown again in context A
- **THEN** the history is unchanged

#### Scenario: back
- **GIVEN** the user went from R1 to R2
- **WHEN** the user clicks Back
- **THEN** the panel shows R1 again

#### Scenario: cap
- **GIVEN** the history holds 50 entries
- **WHEN** a new requirement is shown
- **THEN** the oldest entry is dropped

### Requirement: Re-render on graph change and when entry is missing
`vscode.panel.003` · **confirmed** · Sheet rendering

The system SHALL re-render the sheet whenever the model changes, keep only the latest of concurrent renders, and show the project or model error ("No graph loaded." by default) when no graph is loaded, or a notice when the requirement is no longer in the graph.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.constructor`, `editors/vscode/src/panel.ts::RequirementPanel.current`, `editors/vscode/src/panel.ts::RequirementPanel.render`
- Tests: `tests/test_vscode_sheet.py::TheRequirementSheet.test_renders_follow_the_model_and_only_the_latest_is_kept`
- Roles: `role.system`, `role.developer`

#### Scenario: graph rebuilt
- **GIVEN** the panel shows R1
- **WHEN** the graph is reloaded
- **THEN** the sheet is rendered again from the new graph

#### Scenario: requirement removed
- **GIVEN** the panel shows R1
- **WHEN** R1 disappears from the graph
- **THEN** the panel says R1 is not in the graph any more

#### Scenario: no graph
- **GIVEN** the project graph failed to load
- **WHEN** the panel renders
- **THEN** the project error message is shown

### Requirement: Requirement sheet content
`vscode.panel.004` · **assumed** · Sheet rendering

The system SHALL show the module and capability breadcrumb, the title, badges for status, conformance, feature and suspect, the filled statement (else the raw statement), per-product statements when there are several, not-applicable notices, per-product validation badges, contradiction and suspect lists, and scenarios with their steps.

- Code: `editors/vscode/src/panel.ts::sheet`, `editors/vscode/src/panel.ts::statusDot`, `editors/vscode/src/panel.ts::md`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: filled statement
- **GIVEN** a requirement has statement_filled and statement
- **WHEN** the sheet is shown
- **THEN** statement_filled is displayed

#### Scenario: contradiction
- **GIVEN** a requirement has contradictions
- **WHEN** the sheet is shown
- **THEN** a red Contradiction section lists them

#### Scenario: not applicable
- **GIVEN** a requirement is not applicable in product P
- **WHEN** the sheet is shown
- **THEN** a warning names P and the reason

### Requirement: Linked code, tests, journeys and roles
`vscode.panel.005` · **assumed** · Traceability

The system SHALL list the linked code and tests with symbol, kind, path:line, the count of other requirements sharing the artifact and a modified badge for changed files, warn "No test verifies this requirement." when there are no tests, and list the journeys (with role and step text) and roles that concern the requirement.

- Code: `editors/vscode/src/panel.ts::sheet`, `editors/vscode/src/panel.ts::artifacts`, `editors/vscode/src/panel.ts::link`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: no test
- **GIVEN** a requirement has no verifying test
- **WHEN** the sheet is shown
- **THEN** the warning No test verifies this requirement. is displayed

#### Scenario: shared artifact
- **GIVEN** a function implements three requirements
- **WHEN** the sheet lists it
- **THEN** it shows +2 other req

#### Scenario: journey step
- **GIVEN** a journey encounters the requirement at step 2
- **WHEN** the sheet is shown
- **THEN** the journey is listed with step 2 text and its role

### Requirement: Sibling requirement tabs for an artifact context
`vscode.panel.006` · **confirmed** · Navigation

The system SHALL when the requirement is opened from a code artifact implementing several requirements, show "<symbol> implements N requirements" with one tab per requirement coloured by status (red contradictory, yellow suspect, green confirmed, grey otherwise), and keep that context when switching to a sibling but drop it for a requirement outside the artifact.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/panel.ts::sheet`, `editors/vscode/src/panel.ts::statusDot`
- Tests: `tests/test_vscode_sheet.py::TheRequirementSheet.test_the_tabs_of_an_artifact_and_its_context`
- Roles: `role.developer`

#### Scenario: tabs shown
- **GIVEN** a function implements R1 and R2
- **WHEN** R1 is opened from that function
- **THEN** tabs R1 and R2 are shown with R1 active

#### Scenario: leave context
- **GIVEN** the panel shows R1 in context A
- **WHEN** the user follows a link to R9 not linked to A
- **THEN** R9 is shown without tabs

### Requirement: Open linked locations in the editor
`vscode.panel.007` · **assumed** · Navigation

The system SHALL open the spec source of the requirement (Open in spec) and any linked code, test, scenario, capability, journey or role at its file and line in the first editor column, rendering elements without a location as plain text.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/panel.ts::sheet`, `editors/vscode/src/panel.ts::artifacts`, `editors/vscode/src/panel.ts::link`, `editors/vscode/src/panel.ts::openAttrs`
- Roles: `role.developer`

#### Scenario: open code
- **GIVEN** the sheet lists a function at src/a.ts:12
- **WHEN** the user clicks it
- **THEN** src/a.ts opens at line 12 in column one

#### Scenario: no location
- **GIVEN** a role node has no source
- **WHEN** the sheet is shown
- **THEN** its name is plain text without link

### Requirement: Copy requirement id
`vscode.panel.008` · **assumed** · Panel actions

The system SHALL copy the requirement id to the clipboard when Copy id is clicked and show "Copied <id>" in the status bar for 2 seconds.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/panel.ts::sheet`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: copy
- **GIVEN** the panel shows R1
- **WHEN** the user clicks Copy id
- **THEN** R1 is in the clipboard and the status bar says Copied R1

### Requirement: Ask the assistant about the requirement
`vscode.panel.009` · **assumed** · Panel actions

The system SHALL show the assistant actions applicable to the requirement and, on click, build a prompt for that action from the graph, the requirement and the project rebuild command and send it to the coding assistant; do nothing if the project, graph or requirement is missing.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/panel.ts::RequirementPanel.ask`, `editors/vscode/src/panel.ts::sheet`
- Roles: `role.developer`

#### Scenario: ask
- **GIVEN** the panel shows R1 and an action applies
- **WHEN** the user clicks that action
- **THEN** a prompt about R1 is sent to the coding assistant

#### Scenario: missing requirement
- **GIVEN** the requirement is no longer in the graph
- **WHEN** an ask message arrives
- **THEN** nothing is sent

### Requirement: Uncommitted changes notice and drift check
`vscode.panel.010` · **confirmed** · Traceability

The system SHALL when linked code or test files have uncommitted changes, show how many and which, mark them modified, and offer a "Check drift of staged changes" button that runs diloom.driftStaged for the current project; treat a failure to read changes as no change.

- Code: `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/panel.ts::RequirementPanel.render`, `editors/vscode/src/panel.ts::sheet`, `editors/vscode/src/panel.ts::artifacts`
- Tests: `tests/test_vscode_sheet.py::TheRequirementSheet.test_uncommitted_changes_and_the_drift_check`
- Roles: `role.developer`

#### Scenario: changed file
- **GIVEN** src/a.ts is linked to R1 and modified
- **WHEN** the sheet is shown
- **THEN** a notice says 1 linked file has uncommitted changes with a drift button

#### Scenario: drift
- **GIVEN** the notice is shown
- **WHEN** the user clicks Check drift of staged changes
- **THEN** diloom.driftStaged runs for the project

### Requirement: Safe webview HTML
`vscode.panel.011` · **confirmed** · Safe webview HTML

The system SHALL HTML-escape every graph value (&, <, >, ") before inserting it, allow only backtick code and **bold** markup, and serve the page under a CSP that forbids everything but the webview styles and the single nonce-tagged script that relays clicks as messages.

- Code: `editors/vscode/src/panel.ts::h`, `editors/vscode/src/panel.ts::md`, `editors/vscode/src/panel.ts::page`
- Tests: `tests/test_vscode_sheet.py::TheRequirementSheet.test_the_html_is_escaped_and_the_page_locked`
- Roles: `role.system`

#### Scenario: markup in statement
- **GIVEN** a statement contains <script>
- **WHEN** the sheet is shown
- **THEN** the text is displayed escaped and not executed

#### Scenario: inline code
- **GIVEN** a statement contains `x`
- **WHEN** the sheet is shown
- **THEN** x is rendered as code

### Requirement: What the sheet opens takes the focus
`vscode.panel.012` · **confirmed** · Navigation

When the developer opens a file from the requirement sheet (its spec, its code, its tests), the system SHALL give the focus to the editor of that file, its cursor on the line opened, every time, so that they can type there at once.

- Code: `editors/vscode/src/reveal.ts::revealAt`, `editors/vscode/src/reveal.ts::stolen`, `editors/vscode/src/panel.ts::RequirementPanel.receive`, `editors/vscode/src/extension.ts::openLocation`
- Tests: `tests/test_vscode_panel.py::WhatTheSheetOpensTakesTheFocus.test_open_in_spec`, `tests/test_vscode_panel.py::WhatTheSheetOpensTakesTheFocus.test_the_focus_taken_twice`, `tests/test_vscode_panel.py::WhatTheSheetOpensTakesTheFocus.test_open_in_spec_after_the_code`, `tests/test_vscode_panel.py::WhatTheSheetOpensTakesTheFocus.test_the_window_back_in_front`

#### Scenario: open in spec
- **GIVEN** the sheet of a requirement
- **WHEN** the developer clicks Open in spec
- **THEN** the spec is the active editor, its cursor on the heading of the requirement, and the status bar reads its line

#### Scenario: the window back in front
- **GIVEN** a link of the sheet just clicked
- **WHEN** the window of VS Code comes back to the front and the sheet becomes the active tab
- **THEN** the file opened is made the active editor again
