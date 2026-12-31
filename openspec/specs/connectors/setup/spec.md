---
id: cap.connectors.setup
type: capability
module: connectors
title: "A project ready, checked in one command"
description: "One command says whether a project is ready for diloom: Python and its packages, the specs folder, the packages of the profile, the skills of the coding assistants, the MCP server, the model, the graph; and for each problem, what to do."
status: draft
scope:
  in: ["checking a project without changing it", "what to do for each problem", "an answer in JSON for a script or an agent"]
  out: ["installing or fixing anything (diloom init, diloom update, diloom graph do)", "checking the tracker, code host and documentation tools (diloom connectors --check)"]
---
# A project ready, checked in one command

## Purpose

diloom is set up in several places: a Python package and its extras, the
openspec/ folder and its config.yaml, skills written for each coding assistant,
an MCP server an agent starts, a model, and a graph that must build. When one
is missing, the first command that needs it fails far from the cause. One
command checks them all, changes nothing, and says what to run for each problem.

## Requirements

### Requirement: A project ready is said ready
`connectors.setup.001` · **confirmed** · doctor

When a developer checks a project, the system SHALL check, without changing anything, the version of Python and the packages diloom reads with, the openspec/ folder and its config.yaml, the packages the profile needs, the skills installed for the coding assistants, the MCP server declared for an agent, the model diloom would call and the graph built in memory, and SHALL say for each one ok, info, warn or fail, in text or in JSON.

- Code: `diloom/doctor.py::run`, `diloom/doctor.py::main`, `diloom/doctor.py::check_python`, `diloom/doctor.py::check_specs`, `diloom/doctor.py::check_model`
- Tests: `tests/test_doctor.py::DoctorTest.test_a_project_ready`, `tests/test_doctor.py::DoctorTest.test_an_old_python_fails_first`
- Roles: `role.developer`

#### Scenario: A project set up
- **GIVEN** a project with its specs, a valid graph written and the skills installed for Claude Code
- **WHEN** the developer checks it
- **THEN** every check is ok or info, the answer says ready and the exit code is 0

### Requirement: What fails says what to run
`connectors.setup.002` · **confirmed** · doctor

The system SHALL give, for each check that is not ok, the command or the change that fixes it, SHALL NOT check the skills and the graph of a project without an openspec/ folder, and SHALL exit with 1 when one check fails.

- Code: `diloom/doctor.py::check_specs`, `diloom/doctor.py::check_profile`, `diloom/doctor.py::check_graph`, `diloom/doctor.py::run`
- Tests: `tests/test_doctor.py::DoctorTest.test_a_project_without_specs`, `tests/test_doctor.py::DoctorTest.test_a_graph_with_errors`, `tests/test_doctor.py::DoctorTest.test_a_graph_not_written_again`
- Roles: `role.developer`

#### Scenario: A code base never set up
- **GIVEN** a code base without an openspec/ folder
- **WHEN** the developer checks it
- **THEN** the specs check fails with diloom init to run, the skills and the graph are not checked, and the exit code is 1

### Requirement: Skills left behind by an upgrade are found
`connectors.setup.003` · **confirmed** · doctor

The system SHALL warn when the skills installed for an assistant are not those this version of diloom writes, or are not linked where that assistant reads them, and SHALL say to run diloom update.

- Code: `diloom/doctor.py::check_skills`, `diloom/doctor.py::_same_tree`
- Tests: `tests/test_doctor.py::DoctorTest.test_skills_left_behind`
- Roles: `role.developer`

#### Scenario: diloom upgraded, skills not refreshed
- **GIVEN** skills installed for Claude Code, one of them changed since
- **WHEN** the developer checks the project
- **THEN** the skills check warns that it is not as this diloom writes it and says diloom update

### Requirement: The MCP server declared for an agent is found
`connectors.setup.004` · **confirmed** · doctor

The system SHALL find a declaration starting diloom mcp in the .mcp.json of the project, in the settings of Claude Code for the user or the project, or in the settings of Codex, and SHALL otherwise give the command that declares it, as information.

- Code: `diloom/doctor.py::check_mcp`, `diloom/doctor.py::mcp_declarations`, `diloom/doctor.py::_declares`
- Tests: `tests/test_doctor.py::DoctorTest.test_the_mcp_server_declared`
- Roles: `role.developer`

#### Scenario: Declared for Claude Code in the project
- **GIVEN** a project whose .mcp.json starts diloom mcp
- **WHEN** the developer checks it
- **THEN** the mcp check is ok and names .mcp.json

### Requirement: Proofs that no longer hold are said
`connectors.setup.005` · **confirmed** · doctor

When the graph builds without error, the system SHALL check the proofs it records and SHALL warn, naming the first requirements or journeys concerned, of the proofs gone stale because their code or wording changed, of the requirements whose tests failed on the current code and of the journeys played on other code, saying to run the tests again and stamp them or to play the journeys again; it SHALL say ok with the requirements proved by a run on the current code and the journeys played on it, and give as information how to record a first test run when none was recorded. A proof to run again fails nothing.

- Code: `diloom/doctor.py::check_proofs`, `diloom/doctor.py::run`
- Tests: `tests/test_doctor.py::DoctorTest.test_proofs_that_no_longer_hold`
- Roles: `role.developer`

#### Scenario: The code changed since the tests passed
- **GIVEN** a requirement whose tests passed in a run recorded before its code changed
- **WHEN** the developer checks the project
- **THEN** the proofs check warns that its proof is stale, names it and says to run the tests again and stamp them

#### Scenario: Nothing recorded yet
- **GIVEN** a project whose tests never wrote a recorded run and whose journeys were never played
- **WHEN** the developer checks it
- **THEN** the proofs check says so as information, with the command that records a run
