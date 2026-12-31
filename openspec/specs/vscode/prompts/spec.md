---
id: cap.vscode.prompts
type: capability
module: vscode
title: "Requests to the coding assistant"
description: "Builds the text requests sent to the coding assistant about a requirement or a drift check, and sends them to Claude Code or the clipboard."
status: draft
scope:
  in: ["requirement context in the request", "per-action instructions (suspect, test, confirm, explain)", "drift check request", "delivery to Claude Code or the clipboard"]
  out: ["choosing the action in the panel", "finding pending drift requests and collecting answers", "building the graph"]
---
# Requests to the coding assistant

## Purpose

Turns a requirement of the graph into a self-contained request (context plus an instruction for one action: suspect, test, confirm or explain), and the pending drift-check requests into one instruction to answer them. The request is always copied to the clipboard and, when Claude Code is the configured assistant and installed, opened directly in it.

## Requirements

### Requirement: Request carries the requirement context
`vscode.prompts.001` · **assumed** · Request context

The system SHALL start every requirement request with its id, title and status (unknown when missing), its spec file and line relative to the code root, its statement ("(none)" when missing), then its contradiction lines, suspect lines, scenarios as "keyword text" steps, linked code with path, lines, symbol and kind, and linked tests, saying "No code is linked to it yet." or "No test verifies it yet." when there are none.

- Code: `editors/vscode/src/prompts.ts::buildPrompt`
- Roles: `role.developer`, `role.system`

#### Scenario: requirement without links
- **GIVEN** a requirement has no linked code nor test
- **WHEN** a request is built
- **THEN** it says no code is linked yet and no test verifies it yet

#### Scenario: requirement with suspects
- **GIVEN** a requirement has two suspect lines
- **WHEN** a request is built
- **THEN** a "Suspect" section lists both lines

### Requirement: Suspect action asks to settle each suspect
`vscode.prompts.002` · **confirmed** · Action prompts

The system SHALL ask, for the suspect action, to check each suspect line against the code, propose for a real defect the smallest fix with a failing-then-passing test and show the plan before editing, explain false alarms, update the requirement block in the spec file then rebuild the graph, and remove only the settled suspect lines.

- Code: `editors/vscode/src/prompts.ts::buildPrompt`
- Tests: `tests/test_vscode_prompts.py::RequestsToTheAssistant.test_the_suspect_action_asks_to_settle_each_suspect`
- Roles: `role.developer`

#### Scenario: suspect request
- **GIVEN** a requirement with a spec location has suspects
- **WHEN** the suspect action is chosen
- **THEN** the request asks to check each suspect

### Requirement: Test action asks for a test without changing the code
`vscode.prompts.003` · **assumed** · Action prompts

The system SHALL ask, for the test action, to write and run a test following the scenarios and the existing test conventions, to stop and report instead of changing the code when the requirement is not met, then to update the spec, rebuild the graph and add the test to the requirement's links.

- Code: `editors/vscode/src/prompts.ts::buildPrompt`
- Roles: `role.developer`

#### Scenario: test request
- **GIVEN** a requirement has scenarios
- **WHEN** the test action is chosen
- **THEN** the request asks for a test following them and forbids changing the code

### Requirement: Confirm action asks to verify the statement against the code
`vscode.prompts.004` · **confirmed** · Action prompts

The system SHALL ask, for the confirm action, to compare the statement and scenarios point by point with the linked code quoting lines, to set the status to confirmed when they match or correct the statement or add a suspect otherwise, to keep a contradictory status with "- Contradiction:" lines when code, tests or docs disagree, then update the spec and rebuild.

- Code: `editors/vscode/src/prompts.ts::buildPrompt`
- Tests: `tests/test_vscode_prompts.py::RequestsToTheAssistant.test_the_confirm_action_checks_the_statement_against_the_code`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: confirm request
- **GIVEN** an assumed requirement is selected
- **WHEN** the confirm action is chosen
- **THEN** the request asks to quote the code and set the status to confirmed if it matches

### Requirement: Explain action is read-only
`vscode.prompts.005` · **confirmed** · Action prompts

The system SHALL ask, for the explain action, to walk through how the linked code meets the requirement (entry point, checks, data written, uncovered cases) without editing anything and without asking to update the spec or rebuild.

- Code: `editors/vscode/src/prompts.ts::buildPrompt`
- Tests: `tests/test_vscode_prompts.py::RequestsToTheAssistant.test_the_explain_action_edits_nothing`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: explain request
- **GIVEN** a requirement is selected
- **WHEN** the explain action is chosen
- **THEN** the request asks for a walkthrough and says not to edit anything

### Requirement: Spec update instruction depends on a known spec location
`vscode.prompts.006` · **confirmed** · Spec update

The system SHALL ask to update the requirement block in its spec file at its line and then rebuild the graph with the given command when the spec location is known, and only to rebuild the graph otherwise.

- Code: `editors/vscode/src/prompts.ts::buildPrompt`
- Tests: `tests/test_vscode_prompts.py::RequestsToTheAssistant.test_the_spec_update_depends_on_a_known_location`
- Roles: `role.system`

#### Scenario: no spec location
- **GIVEN** the requirement's source cannot be located
- **WHEN** a suspect request is built
- **THEN** it only asks to rebuild the graph with the given command

### Requirement: Drift check request lists every pending request
`vscode.prompts.007` · **confirmed** · Drift check

The system SHALL build a drift check request that states the number of requests and the spec root their paths are relative to, asks to read each request and write only its answer to the given answer path, then to run the collect command and report in a short table which requirements drift and why, pointing to the line to fix for a violation and the proposed amendment for an evolution, without editing code or specs.

- Code: `editors/vscode/src/prompts.ts::buildDriftPrompt`
- Tests: `tests/test_vscode_prompts.py::RequestsToTheAssistant.test_the_drift_request_lists_every_pending_request`
- Roles: `role.developer`, `role.system`

#### Scenario: two pending requests
- **GIVEN** two drift requests are pending
- **WHEN** the drift request is built
- **THEN** it lists two read-and-answer lines and the collect command

### Requirement: Requests go to Claude Code or the clipboard
`vscode.prompts.008` · **assumed** · Request delivery

The system SHALL always copy the request to the clipboard, then when the diloom.assistant setting is "claude-code" (the default) and the anthropic.claude-code extension is installed open it in Claude Code and show "diloom: request sent to Claude Code (also in the clipboard)" for 4 seconds, and otherwise, or when opening Claude Code fails, show "diloom: the request is copied: paste it into your coding assistant.".

- Code: `editors/vscode/src/prompts.ts::sendToAssistant`
- Roles: `role.developer`

#### Scenario: Claude Code installed
- **GIVEN** the assistant setting is claude-code and the extension is installed
- **WHEN** a request is sent
- **THEN** it opens in Claude Code and is also in the clipboard

#### Scenario: other assistant
- **GIVEN** the assistant setting names another assistant
- **WHEN** a request is sent
- **THEN** it is copied and the user is told to paste it

#### Scenario: opening fails
- **GIVEN** Claude Code is installed but its open command throws
- **WHEN** a request is sent
- **THEN** the user is told the request was copied

