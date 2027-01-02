# Requirement sheet panel

A webview panel beside the editor that shows one requirement of the graph as a sheet, with navigation, links to code and tests, and assistant actions.

Module `vscode` · capability `cap.vscode.panel` · status draft

**In scope:** single reusable webview panel for requirements; navigation history with Back; requirement sheet rendering (badges, statement, per-product variants, scenarios, code, tests, journeys, roles); sibling requirement tabs for a code artifact; uncommitted-change notice and drift check; messages from the webview (open, req, back, copy, ask, drift); HTML escaping and content security policy.

**Out of scope:** building or loading the graph; prompt wording sent to the assistant; opening files (delegated to the diloom.openLocation command); drift judgement itself (delegated to diloom.driftStaged).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Single requirement panel beside the editor](#vscodepanel001) `vscode.panel.001` | assumed | up to date | 0 | played |
| [Navigation history with Back](#vscodepanel002) `vscode.panel.002` | confirmed | up to date | 1 | passed |
| [Re-render on graph change and when entry is missing](#vscodepanel003) `vscode.panel.003` | confirmed | up to date | 1 | passed |
| [Requirement sheet content](#vscodepanel004) `vscode.panel.004` | assumed | up to date | 0 | played |
| [Linked code, tests, journeys and roles](#vscodepanel005) `vscode.panel.005` | assumed | up to date | 0 | played |
| [Sibling requirement tabs for an artifact context](#vscodepanel006) `vscode.panel.006` | confirmed | up to date | 1 | passed |
| [Open linked locations in the editor](#vscodepanel007) `vscode.panel.007` | assumed | up to date | 0 | played |
| [Copy requirement id](#vscodepanel008) `vscode.panel.008` | assumed | up to date | 0 | played |
| [Ask the assistant about the requirement](#vscodepanel009) `vscode.panel.009` | assumed | up to date | 0 | played |
| [Uncommitted changes notice and drift check](#vscodepanel010) `vscode.panel.010` | confirmed | up to date | 1 | passed |
| [Safe webview HTML](#vscodepanel011) `vscode.panel.011` | confirmed | up to date | 1 | passed |
| [What the sheet opens takes the focus](#vscodepanel012) `vscode.panel.012` | confirmed | up to date | 4 | played |

## Single requirement panel beside the editor
<a id="vscodepanel001"></a>

`vscode.panel.001` · assumed · up to date · Panel lifecycle

The system SHALL open one webview panel titled with the requirement id beside the active editor without taking focus, reuse and reveal it for later requirements, and forget its history when the user closes it.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: Developer, Product owner.

**Scenario — first opening**
- *GIVEN* no requirement panel is open
- *WHEN* the user shows requirement R1
- *THEN* a panel opens beside the editor without focus and is titled R1

**Scenario — reuse**
- *GIVEN* the panel shows R1
- *WHEN* the user shows R2
- *THEN* the same panel is revealed and now shows R2

**Scenario — close**
- *GIVEN* the panel has a history
- *WHEN* the user closes the panel
- *THEN* the history is emptied

<details><summary>Code and tests (2)</summary>

- code [`RequirementPanel.constructor`](../../editors/vscode/src/panel.ts#L31-L33)
- code [`RequirementPanel.show`](../../editors/vscode/src/panel.ts#L36-L50)

</details>

## Navigation history with Back
<a id="vscodepanel002"></a>

`vscode.panel.002` · confirmed · up to date · Navigation

The system SHALL record each distinct requirement shown (with its spec root and artifact context) in a history capped at 50 entries, show a Back button when there is more than one entry, and return to the previous entry on Back.

Proof: its tests passed on 2027-01-02.

Roles: Developer, Product owner.

**Scenario — same entry not duplicated**
- *GIVEN* the panel shows R1 in context A
- *WHEN* R1 is shown again in context A
- *THEN* the history is unchanged

**Scenario — back**
- *GIVEN* the user went from R1 to R2
- *WHEN* the user clicks Back
- *THEN* the panel shows R1 again

**Scenario — cap**
- *GIVEN* the history holds 50 entries
- *WHEN* a new requirement is shown
- *THEN* the oldest entry is dropped

<details><summary>Code and tests (4)</summary>

- code [`RequirementPanel.show`](../../editors/vscode/src/panel.ts#L36-L50)
- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)
- test [`TheRequirementSheet.test_the_history_and_back`](../../tests/test_vscode_sheet.py#L83-L108)

</details>

## Re-render on graph change and when entry is missing
<a id="vscodepanel003"></a>

`vscode.panel.003` · confirmed · up to date · Sheet rendering

The system SHALL re-render the sheet whenever the model changes, keep only the latest of concurrent renders, and show the project or model error ("No graph loaded." by default) when no graph is loaded, or a notice when the requirement is no longer in the graph.

Proof: its tests passed on 2027-01-02.

Roles: System, Developer.

**Scenario — graph rebuilt**
- *GIVEN* the panel shows R1
- *WHEN* the graph is reloaded
- *THEN* the sheet is rendered again from the new graph

**Scenario — requirement removed**
- *GIVEN* the panel shows R1
- *WHEN* R1 disappears from the graph
- *THEN* the panel says R1 is not in the graph any more

**Scenario — no graph**
- *GIVEN* the project graph failed to load
- *WHEN* the panel renders
- *THEN* the project error message is shown

<details><summary>Code and tests (4)</summary>

- code [`RequirementPanel.constructor`](../../editors/vscode/src/panel.ts#L31-L33)
- code [`RequirementPanel.current`](../../editors/vscode/src/panel.ts#L84-L89)
- code [`RequirementPanel.render`](../../editors/vscode/src/panel.ts#L97-L109)
- test [`TheRequirementSheet.test_renders_follow_the_model_and_only_the_latest_is_kept`](../../tests/test_vscode_sheet.py#L110-L144)

</details>

## Requirement sheet content
<a id="vscodepanel004"></a>

`vscode.panel.004` · assumed · up to date · Sheet rendering

The system SHALL show the module and capability breadcrumb, the title, badges for status, conformance, feature and suspect, the filled statement (else the raw statement), per-product statements when there are several, not-applicable notices, per-product validation badges, contradiction and suspect lists, and scenarios with their steps.

Proof: played in a journey on the current code.

Journeys: Ask my coding assistant for a test of a requirement, Describe a code base that has no specs, Find a requirement and go to its code, See what the file I edit implements.

Roles: Developer, Product owner.

**Scenario — filled statement**
- *GIVEN* a requirement has statement_filled and statement
- *WHEN* the sheet is shown
- *THEN* statement_filled is displayed

**Scenario — contradiction**
- *GIVEN* a requirement has contradictions
- *WHEN* the sheet is shown
- *THEN* a red Contradiction section lists them

**Scenario — not applicable**
- *GIVEN* a requirement is not applicable in product P
- *WHEN* the sheet is shown
- *THEN* a warning names P and the reason

<details><summary>Code and tests (3)</summary>

- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)
- code [`statusDot`](../../editors/vscode/src/panel.ts#L233-L236)
- code [`md`](../../editors/vscode/src/panel.ts#L243-L245)

</details>

## Linked code, tests, journeys and roles
<a id="vscodepanel005"></a>

`vscode.panel.005` · assumed · up to date · Traceability

The system SHALL list the linked code and tests with symbol, kind, path:line, the count of other requirements sharing the artifact and a modified badge for changed files, warn "No test verifies this requirement." when there are no tests, and list the journeys (with role and step text) and roles that concern the requirement.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: Developer, Product owner.

**Scenario — no test**
- *GIVEN* a requirement has no verifying test
- *WHEN* the sheet is shown
- *THEN* the warning No test verifies this requirement. is displayed

**Scenario — shared artifact**
- *GIVEN* a function implements three requirements
- *WHEN* the sheet lists it
- *THEN* it shows +2 other req

**Scenario — journey step**
- *GIVEN* a journey encounters the requirement at step 2
- *WHEN* the sheet is shown
- *THEN* the journey is listed with step 2 text and its role

<details><summary>Code and tests (3)</summary>

- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)
- code [`artifacts`](../../editors/vscode/src/panel.ts#L213-L222)
- code [`link`](../../editors/vscode/src/panel.ts#L224-L227)

</details>

## Sibling requirement tabs for an artifact context
<a id="vscodepanel006"></a>

`vscode.panel.006` · confirmed · up to date · Navigation

The system SHALL when the requirement is opened from a code artifact implementing several requirements, show "&lt;symbol> implements N requirements" with one tab per requirement coloured by status (red contradictory, yellow suspect, green confirmed, grey otherwise), and keep that context when switching to a sibling but drop it for a requirement outside the artifact.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — tabs shown**
- *GIVEN* a function implements R1 and R2
- *WHEN* R1 is opened from that function
- *THEN* tabs R1 and R2 are shown with R1 active

**Scenario — leave context**
- *GIVEN* the panel shows R1 in context A
- *WHEN* the user follows a link to R9 not linked to A
- *THEN* R9 is shown without tabs

<details><summary>Code and tests (4)</summary>

- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)
- code [`statusDot`](../../editors/vscode/src/panel.ts#L233-L236)
- test [`TheRequirementSheet.test_the_tabs_of_an_artifact_and_its_context`](../../tests/test_vscode_sheet.py#L146-L167)

</details>

## Open linked locations in the editor
<a id="vscodepanel007"></a>

`vscode.panel.007` · assumed · up to date · Navigation

The system SHALL open the spec source of the requirement (Open in spec) and any linked code, test, scenario, capability, journey or role at its file and line in the first editor column, rendering elements without a location as plain text.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: Developer.

**Scenario — open code**
- *GIVEN* the sheet lists a function at src/a.ts:12
- *WHEN* the user clicks it
- *THEN* src/a.ts opens at line 12 in column one

**Scenario — no location**
- *GIVEN* a role node has no source
- *WHEN* the sheet is shown
- *THEN* its name is plain text without link

<details><summary>Code and tests (5)</summary>

- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)
- code [`artifacts`](../../editors/vscode/src/panel.ts#L213-L222)
- code [`link`](../../editors/vscode/src/panel.ts#L224-L227)
- code [`openAttrs`](../../editors/vscode/src/panel.ts#L229-L231)

</details>

## Copy requirement id
<a id="vscodepanel008"></a>

`vscode.panel.008` · assumed · up to date · Panel actions

The system SHALL copy the requirement id to the clipboard when Copy id is clicked and show "Copied &lt;id>" in the status bar for 2 seconds.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: Developer, Product owner.

**Scenario — copy**
- *GIVEN* the panel shows R1
- *WHEN* the user clicks Copy id
- *THEN* R1 is in the clipboard and the status bar says Copied R1

<details><summary>Code and tests (2)</summary>

- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)

</details>

## Ask the assistant about the requirement
<a id="vscodepanel009"></a>

`vscode.panel.009` · assumed · up to date · Panel actions

The system SHALL show the assistant actions applicable to the requirement and, on click, build a prompt for that action from the graph, the requirement and the project rebuild command and send it to the coding assistant; do nothing if the project, graph or requirement is missing.

Proof: played in a journey on the current code.

Journeys: Ask my coding assistant for a test of a requirement.

Roles: Developer.

**Scenario — ask**
- *GIVEN* the panel shows R1 and an action applies
- *WHEN* the user clicks that action
- *THEN* a prompt about R1 is sent to the coding assistant

**Scenario — missing requirement**
- *GIVEN* the requirement is no longer in the graph
- *WHEN* an ask message arrives
- *THEN* nothing is sent

<details><summary>Code and tests (3)</summary>

- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`RequirementPanel.ask`](../../editors/vscode/src/panel.ts#L91-L95)
- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)

</details>

## Uncommitted changes notice and drift check
<a id="vscodepanel010"></a>

`vscode.panel.010` · confirmed · up to date · Traceability

The system SHALL when linked code or test files have uncommitted changes, show how many and which, mark them modified, and offer a "Check drift of staged changes" button that runs diloom.driftStaged for the current project; treat a failure to read changes as no change.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — changed file**
- *GIVEN* src/a.ts is linked to R1 and modified
- *WHEN* the sheet is shown
- *THEN* a notice says 1 linked file has uncommitted changes with a drift button

**Scenario — drift**
- *GIVEN* the notice is shown
- *WHEN* the user clicks Check drift of staged changes
- *THEN* diloom.driftStaged runs for the project

<details><summary>Code and tests (5)</summary>

- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`RequirementPanel.render`](../../editors/vscode/src/panel.ts#L97-L109)
- code [`sheet`](../../editors/vscode/src/panel.ts#L112-L211)
- code [`artifacts`](../../editors/vscode/src/panel.ts#L213-L222)
- test [`TheRequirementSheet.test_uncommitted_changes_and_the_drift_check`](../../tests/test_vscode_sheet.py#L169-L189)

</details>

## Safe webview HTML
<a id="vscodepanel011"></a>

`vscode.panel.011` · confirmed · up to date · Safe webview HTML

The system SHALL HTML-escape every graph value (&, &lt;, >, ") before inserting it, allow only backtick code and **bold** markup, and serve the page under a CSP that forbids everything but the webview styles and the single nonce-tagged script that relays clicks as messages.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — markup in statement**
- *GIVEN* a statement contains &lt;script>
- *WHEN* the sheet is shown
- *THEN* the text is displayed escaped and not executed

**Scenario — inline code**
- *GIVEN* a statement contains `x`
- *WHEN* the sheet is shown
- *THEN* x is rendered as code

<details><summary>Code and tests (4)</summary>

- code [`h`](../../editors/vscode/src/panel.ts#L238-L240)
- code [`md`](../../editors/vscode/src/panel.ts#L243-L245)
- code [`page`](../../editors/vscode/src/panel.ts#L247-L311)
- test [`TheRequirementSheet.test_the_html_is_escaped_and_the_page_locked`](../../tests/test_vscode_sheet.py#L191-L206)

</details>

## What the sheet opens takes the focus
<a id="vscodepanel012"></a>

`vscode.panel.012` · confirmed · up to date · Navigation

When the developer opens a file from the requirement sheet (its spec, its code, its tests), the system SHALL give the focus to the editor of that file, its cursor on the line opened, every time, so that they can type there at once.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

**Scenario — open in spec**
- *GIVEN* the sheet of a requirement
- *WHEN* the developer clicks Open in spec
- *THEN* the spec is the active editor, its cursor on the heading of the requirement, and the status bar reads its line

**Scenario — the window back in front**
- *GIVEN* a link of the sheet just clicked
- *WHEN* the window of VS Code comes back to the front and the sheet becomes the active tab
- *THEN* the file opened is made the active editor again

<details><summary>Code and tests (8)</summary>

- code [`revealAt`](../../editors/vscode/src/reveal.ts#L34-L55)
- code [`stolen`](../../editors/vscode/src/reveal.ts#L63-L85)
- code [`RequirementPanel.receive`](../../editors/vscode/src/panel.ts#L52-L82)
- code [`openLocation`](../../editors/vscode/src/extension.ts#L341-L343)
- test [`WhatTheSheetOpensTakesTheFocus.test_open_in_spec`](../../tests/test_vscode_panel.py#L105-L116)
- test [`WhatTheSheetOpensTakesTheFocus.test_the_focus_taken_twice`](../../tests/test_vscode_panel.py#L118-L123)
- test [`WhatTheSheetOpensTakesTheFocus.test_open_in_spec_after_the_code`](../../tests/test_vscode_panel.py#L133-L150)
- test [`WhatTheSheetOpensTakesTheFocus.test_the_window_back_in_front`](../../tests/test_vscode_panel.py#L125-L131)

</details>


---

<!-- sources: cap.vscode.panel, vscode.panel.001, vscode.panel.002, vscode.panel.003, vscode.panel.004, vscode.panel.005, vscode.panel.006, vscode.panel.007, vscode.panel.008, vscode.panel.009, vscode.panel.010, vscode.panel.011, vscode.panel.012 -->
_Generated from the specification graph (version 3f8cf3d651ee, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
