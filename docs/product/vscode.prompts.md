# Requests to the coding assistant

Builds the text requests sent to the coding assistant about a requirement or a drift check, and sends them to Claude Code or the clipboard.

Module `vscode` · capability `cap.vscode.prompts` · status draft

**In scope:** requirement context in the request; per-action instructions (suspect, test, confirm, explain); drift check request; delivery to Claude Code or the clipboard.

**Out of scope:** choosing the action in the panel; finding pending drift requests and collecting answers; building the graph.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Request carries the requirement context](#vscodeprompts001) `vscode.prompts.001` | assumed | up to date | 0 | played |
| [Suspect action asks to settle each suspect](#vscodeprompts002) `vscode.prompts.002` | confirmed | up to date | 1 | passed |
| [Test action asks for a test without changing the code](#vscodeprompts003) `vscode.prompts.003` | assumed | up to date | 0 | played |
| [Confirm action asks to verify the statement against the code](#vscodeprompts004) `vscode.prompts.004` | confirmed | up to date | 1 | passed |
| [Explain action is read-only](#vscodeprompts005) `vscode.prompts.005` | confirmed | up to date | 1 | passed |
| [Spec update instruction depends on a known spec location](#vscodeprompts006) `vscode.prompts.006` | confirmed | up to date | 1 | passed |
| [Drift check request lists every pending request](#vscodeprompts007) `vscode.prompts.007` | confirmed | up to date | 1 | passed |
| [Requests go to Claude Code or the clipboard](#vscodeprompts008) `vscode.prompts.008` | assumed | up to date | 0 | played |

## Request carries the requirement context
<a id="vscodeprompts001"></a>

`vscode.prompts.001` · assumed · up to date · Request context

The system SHALL start every requirement request with its id, title and status (unknown when missing), its spec file and line relative to the code root, its statement ("(none)" when missing), then its contradiction lines, suspect lines, scenarios as "keyword text" steps, linked code with path, lines, symbol and kind, and linked tests, saying "No code is linked to it yet." or "No test verifies it yet." when there are none.

Proof: played in a journey on the current code.

Journeys: Ask my coding assistant for a test of a requirement.

Roles: Developer, System.

**Scenario — requirement without links**
- *GIVEN* a requirement has no linked code nor test
- *WHEN* a request is built
- *THEN* it says no code is linked yet and no test verifies it yet

**Scenario — requirement with suspects**
- *GIVEN* a requirement has two suspect lines
- *WHEN* a request is built
- *THEN* a "Suspect" section lists both lines

<details><summary>Code and tests (1)</summary>

- code [`buildPrompt`](../../editors/vscode/src/prompts.ts#L28-L75)

</details>

## Suspect action asks to settle each suspect
<a id="vscodeprompts002"></a>

`vscode.prompts.002` · confirmed · up to date · Action prompts

The system SHALL ask, for the suspect action, to check each suspect line against the code, propose for a real defect the smallest fix with a failing-then-passing test and show the plan before editing, explain false alarms, update the requirement block in the spec file then rebuild the graph, and remove only the settled suspect lines.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — suspect request**
- *GIVEN* a requirement with a spec location has suspects
- *WHEN* the suspect action is chosen
- *THEN* the request asks to check each suspect

<details><summary>Code and tests (2)</summary>

- code [`buildPrompt`](../../editors/vscode/src/prompts.ts#L28-L75)
- test [`RequestsToTheAssistant.test_the_suspect_action_asks_to_settle_each_suspect`](../../tests/test_vscode_prompts.py#L45-L52)

</details>

## Test action asks for a test without changing the code
<a id="vscodeprompts003"></a>

`vscode.prompts.003` · assumed · up to date · Action prompts

The system SHALL ask, for the test action, to write and run a test following the scenarios and the existing test conventions, to stop and report instead of changing the code when the requirement is not met, then to update the spec, rebuild the graph and add the test to the requirement's links.

Proof: played in a journey on the current code.

Journeys: Ask my coding assistant for a test of a requirement.

Roles: Developer.

**Scenario — test request**
- *GIVEN* a requirement has scenarios
- *WHEN* the test action is chosen
- *THEN* the request asks for a test following them and forbids changing the code

<details><summary>Code and tests (1)</summary>

- code [`buildPrompt`](../../editors/vscode/src/prompts.ts#L28-L75)

</details>

## Confirm action asks to verify the statement against the code
<a id="vscodeprompts004"></a>

`vscode.prompts.004` · confirmed · up to date · Action prompts

The system SHALL ask, for the confirm action, to compare the statement and scenarios point by point with the linked code quoting lines, to set the status to confirmed when they match or correct the statement or add a suspect otherwise, to keep a contradictory status with "- Contradiction:" lines when code, tests or docs disagree, then update the spec and rebuild.

Proof: its tests passed on 2027-01-01.

Roles: Developer, Product owner.

**Scenario — confirm request**
- *GIVEN* an assumed requirement is selected
- *WHEN* the confirm action is chosen
- *THEN* the request asks to quote the code and set the status to confirmed if it matches

<details><summary>Code and tests (2)</summary>

- code [`buildPrompt`](../../editors/vscode/src/prompts.ts#L28-L75)
- test [`RequestsToTheAssistant.test_the_confirm_action_checks_the_statement_against_the_code`](../../tests/test_vscode_prompts.py#L54-L60)

</details>

## Explain action is read-only
<a id="vscodeprompts005"></a>

`vscode.prompts.005` · confirmed · up to date · Action prompts

The system SHALL ask, for the explain action, to walk through how the linked code meets the requirement (entry point, checks, data written, uncovered cases) without editing anything and without asking to update the spec or rebuild.

Proof: its tests passed on 2027-01-01.

Roles: Developer, Product owner.

**Scenario — explain request**
- *GIVEN* a requirement is selected
- *WHEN* the explain action is chosen
- *THEN* the request asks for a walkthrough and says not to edit anything

<details><summary>Code and tests (2)</summary>

- code [`buildPrompt`](../../editors/vscode/src/prompts.ts#L28-L75)
- test [`RequestsToTheAssistant.test_the_explain_action_edits_nothing`](../../tests/test_vscode_prompts.py#L62-L67)

</details>

## Spec update instruction depends on a known spec location
<a id="vscodeprompts006"></a>

`vscode.prompts.006` · confirmed · up to date · Spec update

The system SHALL ask to update the requirement block in its spec file at its line and then rebuild the graph with the given command when the spec location is known, and only to rebuild the graph otherwise.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — no spec location**
- *GIVEN* the requirement's source cannot be located
- *WHEN* a suspect request is built
- *THEN* it only asks to rebuild the graph with the given command

<details><summary>Code and tests (2)</summary>

- code [`buildPrompt`](../../editors/vscode/src/prompts.ts#L28-L75)
- test [`RequestsToTheAssistant.test_the_spec_update_depends_on_a_known_location`](../../tests/test_vscode_prompts.py#L69-L75)

</details>

## Drift check request lists every pending request
<a id="vscodeprompts007"></a>

`vscode.prompts.007` · confirmed · up to date · Drift check

The system SHALL build a drift check request that states the number of requests and the spec root their paths are relative to, asks to read each request and write only its answer to the given answer path, then to run the collect command and report in a short table which requirements drift and why, pointing to the line to fix for a violation and the proposed amendment for an evolution, without editing code or specs.

Proof: its tests passed on 2027-01-01.

Roles: Developer, System.

**Scenario — two pending requests**
- *GIVEN* two drift requests are pending
- *WHEN* the drift request is built
- *THEN* it lists two read-and-answer lines and the collect command

<details><summary>Code and tests (2)</summary>

- code [`buildDriftPrompt`](../../editors/vscode/src/prompts.ts#L94-L107)
- test [`RequestsToTheAssistant.test_the_drift_request_lists_every_pending_request`](../../tests/test_vscode_prompts.py#L77-L88)

</details>

## Requests go to Claude Code or the clipboard
<a id="vscodeprompts008"></a>

`vscode.prompts.008` · assumed · up to date · Request delivery

The system SHALL always copy the request to the clipboard, then when the diloom.assistant setting is "claude-code" (the default) and the anthropic.claude-code extension is installed open it in Claude Code and show "diloom: request sent to Claude Code (also in the clipboard)" for 4 seconds, and otherwise, or when opening Claude Code fails, show "diloom: the request is copied: paste it into your coding assistant.".

Proof: played in a journey on the current code.

Journeys: Ask my coding assistant for a test of a requirement.

Roles: Developer.

**Scenario — Claude Code installed**
- *GIVEN* the assistant setting is claude-code and the extension is installed
- *WHEN* a request is sent
- *THEN* it opens in Claude Code and is also in the clipboard

**Scenario — other assistant**
- *GIVEN* the assistant setting names another assistant
- *WHEN* a request is sent
- *THEN* it is copied and the user is told to paste it

**Scenario — opening fails**
- *GIVEN* Claude Code is installed but its open command throws
- *WHEN* a request is sent
- *THEN* the user is told the request was copied

<details><summary>Code and tests (1)</summary>

- code [`sendToAssistant`](../../editors/vscode/src/prompts.ts#L79-L90)

</details>


---

<!-- sources: cap.vscode.prompts, vscode.prompts.001, vscode.prompts.002, vscode.prompts.003, vscode.prompts.004, vscode.prompts.005, vscode.prompts.006, vscode.prompts.007, vscode.prompts.008 -->
_Generated from the specification graph (version 174dd35ff9e8, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
