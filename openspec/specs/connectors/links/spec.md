---
id: cap.connectors.links
type: capability
module: connectors
title: "Specs of OpenSpec linked to the code"
description: "A project on OpenSpec keeps its specs as OpenSpec writes them: the ids, the code and the tests of each requirement live in a file apart, and follow the requirement when a change is archived."
status: draft
scope:
  in: ["the specs of OpenSpec in this project", "ids, code and tests kept apart", "requirements reworded, renamed, added or removed by a change", "editing a linked requirement", "code and tests proposed for a requirement, and accepted by a person"]
  out: ["specs moved into the layout of diloom (cap.connectors.imports)", "archiving a change (openspec archive)"]
---
# Specs of OpenSpec linked to the code

## Purpose

OpenSpec replaces the whole text of a requirement when a change is archived. An
id or a link to the code written there is lost, and with it what tells that a
later change breaks the rule. The specs therefore stay as OpenSpec writes them,
and what diloom adds is kept beside them.

## Requirements

### Requirement: The files of OpenSpec are left as they are
`connectors.links.001` · **confirmed** · links

When a developer links the specs of OpenSpec, the system SHALL keep the id, status, code and tests of each requirement in a file apart, refuse a link to code that does not exist, and leave every spec unchanged.

- Code: `diloom/links.py::main`, `diloom/links.py::sync`, `diloom/links.py::set_links`, `diloom/links.py::rows`, `diloom/links.py::divide`
- Tests: `tests/test_links.py::TestLinks.test_a_spec_linked_and_its_file_untouched`, `tests/test_links.py::TestLinks.test_the_whole_text_and_back`, `tests/test_links.py::TestLinks.test_a_link_to_nothing_refused`, `tests/test_links.py::TestLinks.test_the_unit_asked_for_when_there_are_several`
- Roles: `role.developer`

#### Scenario: A first spec linked
- **GIVEN** a spec of OpenSpec with two requirements
- **WHEN** the developer links each to a function and a test
- **THEN** both count as tested in the graph
- **AND** the spec has not changed by one byte

#### Scenario: Code that does not exist
- **GIVEN** a requirement not linked yet
- **WHEN** the developer links it to a function the code does not hold
- **THEN** the link is refused, and the function named

### Requirement: A requirement reworded keeps its links
`connectors.links.002` · **confirmed** · links

When a change archived with OpenSpec rewords a requirement, the system SHALL keep it linked to its code without any command, and say that its links are to check again until someone accepts them.

- Code: `diloom/links.py::entry`, `diloom/links.py::to_link`, `diloom/links.py::accept`
- Tests: `tests/test_links.py::TestLinks.test_a_requirement_reworded_keeps_its_links`, `tests/test_links.py::TestWithOpenSpec.test_two_changes_archived`
- Roles: `role.developer`

#### Scenario: The rule asks for more
- **GIVEN** the cancellation of an order linked to its function
- **WHEN** a change that asks for a reason is archived
- **THEN** a change of that function still finds the requirement
- **AND** the graph says it was reworded since it was linked

#### Scenario: Checked by someone
- **GIVEN** a requirement reworded since it was linked
- **WHEN** the developer accepts its links
- **THEN** nothing is asked about it any more

### Requirement: Renamed and removed requirements are followed
`connectors.links.003` · **confirmed** · links

When the specs are read again, the system SHALL give a requirement renamed by a change its former id, and never give the id of a requirement removed to another one.

- Code: `diloom/links.py::sync`, `diloom/links.py::archived_renames`
- Tests: `tests/test_links.py::TestLinks.test_renamed_and_removed`, `tests/test_links.py::TestWithOpenSpec.test_two_changes_archived`
- Roles: `role.developer`

#### Scenario: Another title for the same rule
- **GIVEN** the requirement "Order list" linked to its code
- **WHEN** a change renames it "Orders of a customer"
- **THEN** it keeps its id and its links

#### Scenario: A requirement removed
- **GIVEN** a requirement shop.orders.002 removed by a change
- **WHEN** a requirement is added
- **THEN** it is given shop.orders.003

### Requirement: Each part of a change goes where it belongs
`connectors.links.004` · **confirmed** · links

When a linked requirement is edited or an amendment is proposed for it, the system SHALL write its words in the spec of OpenSpec, without id nor link, and the rest in the file apart.

- Code: `diloom/links.py::rewrite`, `diloom/links.py::plain`, `diloom/links.py::key_of`
- Tests: `tests/test_links.py::TestLinks.test_an_edit_goes_where_it_belongs`, `tests/test_links.py::TestLinks.test_an_amendment_openspec_can_merge`
- Roles: `role.developer`

#### Scenario: A role added
- **GIVEN** a linked requirement
- **WHEN** a person says which role it concerns
- **THEN** the spec of OpenSpec is unchanged and the role is kept apart

#### Scenario: An amendment
- **GIVEN** a change of the code that changes the rule on purpose
- **WHEN** an amendment is proposed
- **THEN** it names the folder of the spec and holds no id, so that OpenSpec merges it

### Requirement: Candidates for a requirement not linked yet
`connectors.links.005` · **confirmed** · proposed links

When a requirement of OpenSpec waits to be linked, the system SHALL show the functions and tests it could be linked to, what its archived change wrote before what is closest to its words, without a model.

- Code: `diloom/link_search.py::Search.candidates`, `diloom/link_search.py::written`, `diloom/link_search.py::span`, `diloom/link_search.py::told`
- Tests: `tests/test_links.py::TestCandidates.test_what_the_change_wrote`, `tests/test_links.py::TestCandidates.test_a_change_in_several_commits`, `tests/test_links.py::TestCandidates.test_a_file_not_added_yet`, `tests/test_links.py::TestCandidates.test_tests_no_unit_holds`, `tests/test_links.py::TestCandidates.test_a_rule_the_code_already_held`, `tests/test_links.py::TestCandidates.test_without_a_change_nor_git`, `tests/test_links.py::TestCandidates.test_the_unit_the_change_wrote_in`, `tests/test_links.py::TestCandidates.test_what_a_reworded_requirement_brought`
- Roles: `role.developer`

#### Scenario: A change just archived
- **GIVEN** a change that added the cancellation of an order, its function and its test
- **WHEN** the developer reads what is left to link
- **THEN** that function and that test come first for the requirement

#### Scenario: A rule the code already held
- **GIVEN** a change that also describes the list of orders, written long before
- **WHEN** the developer reads what is left to link
- **THEN** the function that lists the orders comes first for that requirement

#### Scenario: Tests diloom does not read
- **GIVEN** a change that wrote the first tests of the project, in a folder no unit holds
- **WHEN** the developer reads what is left to link
- **THEN** the answer names those files and where to declare them

### Requirement: Proposed links wait for a person
`connectors.links.006` · **confirmed** · proposed links

When the coding assistant or a model chooses the links of a requirement, the system SHALL keep only code and tests among its candidates, and count the requirement as confirmed only once a person has accepted them.

- Code: `diloom/link_search.py::choose`, `diloom/link_search.py::check_answer`, `diloom/link_search.py::keep`, `diloom/links.py::set_links`, `diloom/links.py::accept`
- Tests: `tests/test_links.py::TestProposed.test_chosen_by_the_assistant_accepted_by_a_person`, `tests/test_links.py::TestProposed.test_an_answer_refused`, `tests/test_links.py::TestProposed.test_chosen_by_a_model`, `tests/test_links.py::TestProposed.test_a_change_written_later_replaces_a_proposal`
- Roles: `role.developer`

#### Scenario: Accepted
- **GIVEN** a function and a test proposed for a requirement
- **WHEN** the developer accepts them
- **THEN** the requirement counts as confirmed

#### Scenario: Something that does not exist
- **WHEN** the assistant names a function that is not among the candidates
- **THEN** that function is left out

### Requirement: The assistant told to propose links after an archive
`connectors.links.007` · **confirmed** · proposed links

When diloom is set up in a project on OpenSpec that gives no guidance to its assistant, the system SHALL add the guidance that makes the assistant propose the links after each archive.

- Code: `diloom/init_project.py::complete_config`
- Tests: `tests/test_links.py::TestWithOpenSpec.test_the_assistant_told_to_link_after_an_archive`, `tests/test_init_estimate.py::TestInitOnOpenSpec.test_its_own_guidance_kept`
- Roles: `role.developer`

#### Scenario: The next archive
- **GIVEN** a project on OpenSpec where diloom was just set up
- **WHEN** its assistant asks OpenSpec how to archive a change
- **THEN** OpenSpec tells it to propose the links and to wait for the person's agreement
