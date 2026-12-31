---
id: cap.review.proofs
type: capability
module: review
title: "Proofs bound to the code they checked"
description: "A played journey, a test run and the tests linked to a requirement hold for the code and the wording they checked. When either changes, the graph says the proof no longer holds, without a model."
status: draft
scope:
  in: ["fingerprint of the code of a requirement", "played journeys recorded with the fingerprints of the requirements they meet", "test runs and linked tests recorded with the fingerprints of what they proved", "proofs that no longer hold, in the graph and in the indicators"]
  out: ["running the tests or the journeys", "choosing which tests prove a requirement (diloom prove)", "the business validation of a requirement (diloom validate)"]
---
# Proofs bound to the code they checked

## Purpose

A journey played last week and a test that passed last month say nothing about
the code of today. Without a link to what they checked, a requirement stays
confirmed and a journey stays passed while the code under them is rewritten.
Each proof keeps the fingerprint of the code and of the wording it checked; the
graph compares them with the current ones and says which proofs no longer hold.

## Requirements

### Requirement: The fingerprint of the code of a requirement
`review.proofs.001` · **confirmed** · fingerprint

The system SHALL compute for each requirement a fingerprint of the source of its Code anchors, spaces ignored, an anchor that no longer resolves counted as absent, so that the fingerprint changes when that code changes and only then.

- Code: `diloom/proofs.py::code_print`, `diloom/proofs.py::current`
- Tests: `tests/test_proofs.py::ProofsTest.test_the_fingerprint_follows_the_code`
- Roles: `role.developer`

#### Scenario: The code of a requirement changes
- **GIVEN** a requirement anchored on one function
- **WHEN** only the spaces of that function change, then its body changes
- **THEN** the fingerprint is the same after the first change and differs after the second

### Requirement: A played journey keeps the code it played
`review.proofs.002` · **confirmed** · journeys

When a journey is played, the system SHALL give the runner the fingerprints of the requirements the journey meets, and the graph SHALL say that a journey was played on other code when one of them has changed since, or when it meets a requirement it did not meet then, and SHALL NOT count such a journey as passed in the indicators. A run recorded without fingerprints SHALL be read as it is.

- Code: `diloom/proofs.py::journey_prints`, `diloom/proofs.py::check_journeys`, `diloom/proofs.py::main`
- Tests: `tests/test_proofs.py::ProofsTest.test_a_journey_played_on_other_code`, `tests/test_proofs.py::ProofsTest.test_a_run_without_fingerprints_is_read_as_it_is`, `tests/test_proofs.py::ProofsTest.test_a_journey_meeting_a_requirement_it_did_not_meet_then`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A journey played before its code changed
- **GIVEN** a journey that passed, recorded with the fingerprints of its requirements
- **WHEN** the code of one of those requirements changes and the graph is built
- **THEN** the journey is said played on other code, the changed requirement named, and the journeys passed indicator no longer counts it

### Requirement: A test run proves the requirements whose tests passed
`review.proofs.003` · **confirmed** · tests

When test results are given (JUnit XML or a log the framework pack reads), the system SHALL record in openspec/proofs.yml, for each requirement whose tests all appear in them, whether they passed or one failed, with the tests, the date and the fingerprints of its code and wording, and SHALL leave a requirement some of whose tests did not run as it is.

- Code: `diloom/proofs.py::stamp`, `diloom/proofs.py::outcomes`, `diloom/proofs.py::write`, `diloom/proofs.py::main`
- Tests: `tests/test_proofs.py::ProofsTest.test_a_test_run_is_recorded`, `tests/test_proofs.py::ProofsTest.test_a_requirement_some_tests_of_which_did_not_run_is_left`
- Roles: `role.developer`

#### Scenario: A run where one requirement's test failed
- **GIVEN** two requirements, each with one test, and the JUnit results of a run where the first passed and the second failed
- **WHEN** the developer records the run
- **THEN** openspec/proofs.yml holds the first as passed and the second as failed, each with its fingerprints

### Requirement: Linked tests keep the code they were chosen for
`review.proofs.004` · **confirmed** · tests

When diloom prove links tests to a requirement, the system SHALL record them in openspec/proofs.yml as linked, not run, with the date and the fingerprints of the code and wording they were chosen for.

- Code: `diloom/proofs.py::record`
- Tests: `tests/test_proofs.py::ProofsTest.test_prove_records_the_linked_tests`
- Roles: `role.developer`

#### Scenario: Tests linked by a model
- **GIVEN** an assumed requirement and a test that checks its rule
- **WHEN** diloom prove links that test
- **THEN** openspec/proofs.yml holds the requirement as linked to that test, with its fingerprints

### Requirement: A proof that no longer holds is said
`review.proofs.005` · **confirmed** · graph

When the code or the wording of a requirement has changed since its recorded proof, the graph SHALL mark the proof stale, say what changed and when the proof was made, and SHALL count the requirement in the stale measure of the indicators; a current failed run SHALL be said as well. An entry for a requirement that does not exist SHALL be a warning.

- Code: `diloom/proofs.py::check_requirements`
- Tests: `tests/test_proofs.py::ProofsTest.test_a_proof_goes_stale_when_the_code_changes`, `tests/test_proofs.py::ProofsTest.test_a_proof_goes_stale_when_the_requirement_is_reworded`, `tests/test_proofs.py::ProofsTest.test_an_entry_for_no_requirement_is_a_warning`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: The code changes after a passing run
- **GIVEN** a requirement recorded as passed with the fingerprint of its code
- **WHEN** its code changes and the graph is built
- **THEN** its proof is stale because of the code, a warning gives the date of the run, and the stale indicator counts it

#### Scenario: The requirement is reworded after a passing run
- **GIVEN** a requirement recorded as passed
- **WHEN** its statement is reworded and the graph is built
- **THEN** its proof is stale because of the wording

### Requirement: Each requirement has the level of its strongest proof that holds
`review.proofs.006` · **confirmed** · strength

The system SHALL give each requirement in the graph the level of its strongest proof that still holds, from the weakest: none (no anchor that resolves), anchored, stated (a Stated fragment still in its code), tested (linked tests whose proof is neither stale nor a failed run), passed (its tests passed in a run recorded on the current code and wording) and played (a journey meeting it passed on the current code); a proof that no longer holds SHALL NOT count.

- Code: `diloom/proofs.py::level`, `diloom/proofs.py::check_levels`
- Tests: `tests/test_proofs.py::ProofsTest.test_each_requirement_gets_the_level_of_its_strongest_proof`, `tests/test_proofs.py::ProofsTest.test_a_failed_run_is_no_proof`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A requirement goes down when its code changes
- **GIVEN** a requirement whose tests passed in a recorded run and that a journey played on the same code
- **WHEN** its code changes and the graph is built
- **THEN** its level goes down from played to anchored, the run and the journey no longer counting

### Requirement: The weakest proved requirements are listed
`review.proofs.007` · **confirmed** · strength

The system SHALL count the requirements of the graph by level and SHALL list, weakest first, those under a level the developer gives, in text or in JSON, and SHALL give the level and the recorded proof of a requirement to an agent asking for it.

- Code: `diloom/proofs.py::at_least`, `diloom/mcp_server.py::SpecReader.requirement`
- Tests: `tests/test_proofs.py::ProofsTest.test_the_requirements_under_a_level_are_listed`
- Roles: `role.developer`

#### Scenario: The requirements not tested yet
- **GIVEN** one requirement tested and one only anchored
- **WHEN** the developer lists the requirements below tested
- **THEN** the counts by level are given and only the anchored requirement is listed

### Requirement: A product measures how strongly its requirements are proved
`review.proofs.008` · **confirmed** · strength

The graph SHALL give each product the number of its requirements at each level, and the proved measure of its indicators SHALL be the share of its requirements whose level is tested or above, unmeasured when the product has no requirement.

- Code: `diloom/proofs.py::at_least`
- Tests: `tests/test_proofs.py::ProofsTest.test_a_product_measures_how_strongly_it_is_proved`
- Roles: `role.product-owner`

#### Scenario: Half of the requirements proved
- **GIVEN** a product of two requirements, one tested and one only anchored, and an indicator measuring proved
- **WHEN** the graph is built
- **THEN** the product counts one requirement tested and one anchored, and the indicator is 50 %

### Requirement: How a requirement is proved is said where it is read
`review.proofs.009` · **confirmed** · strength

The system SHALL say how each requirement is proved, in words, its level first, then a proof that no longer holds and what changed, or a run that failed: on the published capability page, in the generated views, in the hover of the editor and on the requirement sheet and tooltip of the VS Code extension, marking there a stale or failed proof; and SHALL give on the published page and the overview of a product the number of its requirements at each level.

- Code: `diloom/proofs.py::says`, `diloom/proofs.py::counts`, `diloom/docs_publish.py::product_page`, `diloom/docs_publish.py::capability_page`, `editors/vscode/src/graph.ts::proofSays`, `editors/vscode/src/graph.ts::proofWeak`
- Tests: `tests/test_proofs.py::ProofsTest.test_how_a_requirement_is_proved_is_said_where_it_is_read`, `tests/test_proofs.py::ProofsTest.test_the_extension_says_the_same`
- Roles: `role.product-owner`, `role.developer`

#### Scenario: A product owner reads a capability whose code changed
- **GIVEN** a requirement whose tests passed in a recorded run, its code changed since
- **WHEN** the capability page is published and the views are generated
- **THEN** both say that the proof of that day no longer holds because its code changed, and the product page counts its requirements by level

### Requirement: An agent asks what to test first
`review.proofs.010` · **confirmed** · strength

The system SHALL answer an agent asking for the requirements proved the least with those under a level it gives (tested by default), weakest first, each with its level, how it is proved, its statement and its code, at most a number it may give, with the count of requirements at each level, for the whole project or one capability; and SHALL give the level of each requirement a file implements.

- Code: `diloom/mcp_server.py::SpecReader.weakest`, `diloom/mcp_server.py::SpecReader.file`
- Tests: `tests/test_mcp.py::TestAgentsReadTheSpecs.test_the_requirements_proved_the_least`
- Roles: `role.developer`

#### Scenario: An agent looks for what to test
- **GIVEN** three requirements, played, tested on a stale proof, and only anchored
- **WHEN** an agent asks for the requirements below played
- **THEN** it gets the anchored one, then the tested one with its stale proof said, and the count at each level

### Requirement: The requirements without a negative case are listed
`review.proofs.011` · **confirmed** · cases

The system SHALL, on `diloom query cases`, list the requirements, not proposed, that have scenarios none of which describes a refusal, an error or what does not happen (a word of refusal, failure or negation in the title of a scenario or in its WHEN and THEN steps, an AND or BUT continuing the step before it), with how many requirements with scenarios were read, for the whole project or one capability, as text or JSON; the list is information for whoever writes the scenarios: the graph raises no warning for it.

- Code: `diloom/proofs.py::negative`, `diloom/proofs.py::without_negative`
- Tests: `tests/test_proofs.py::NegativeCasesTest.test_the_requirements_without_a_negative_case`
- Roles: `role.product-owner`, `role.developer`

#### Scenario: Only the happy path
- **GIVEN** a requirement whose only scenario saves an order, and another one with a scenario where an empty cart is refused
- **WHEN** the product owner asks for the requirements without a negative case
- **THEN** only the first is listed, out of two read

#### Scenario: A negation in the setting only
- **GIVEN** a requirement whose scenario starts from no order and ends with the order saved
- **WHEN** the requirements without a negative case are asked for
- **THEN** it is listed: what is given does not make a case negative
