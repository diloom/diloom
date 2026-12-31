---
id: cap.connectors.init
type: capability
module: connectors
title: "Specs set up for an existing code base"
description: "diloom init recognises the code of a folder, proposes its units and writes openspec/; it can say what it would propose without writing, finds the applications kept side by side in a repository, and writes nothing where there is nothing to describe."
status: draft
scope:
  in: ["recognising the code of a folder and its units", "a dry run, in text or JSON", "applications side by side in one repository", "the size of the units and the one to start with", "what the command answers to a mistake"]
  out: ["reading the code of each framework (cap.profiles.*)", "checking a project already set up (cap.connectors.setup)", "writing requirements (diloom bundle)"]
---
# Specs set up for an existing code base

## Purpose

The first command a team runs decides whether it goes on. It has to say what it
sees before it writes, to work on a repository that holds a back end and a front
end, and never to leave a specs folder with nothing in it to describe.

## Requirements

### Requirement: A dry run says what would be proposed
`connectors.init.001` · **confirmed** · init

With `--dry-run`, the system SHALL say, without writing anything, the kind of code recognised and the units it would propose, in text or, with `--json`, in JSON (profile, label, units and applications below), and exit with 0 when there are units, else 2.

- Code: `diloom/init_project.py::look`, `diloom/init_project.py::said`, `diloom/init_project.py::main`
- Tests: `tests/test_init_estimate.py::TestLookBeforeInit.test_a_dry_run_writes_nothing`
- Roles: `role.developer`

#### Scenario: A web application
- **GIVEN** a FastAPI application with a package app
- **WHEN** the developer asks for a dry run
- **THEN** the answer is "Python web application: 1 unit (app)" and the folder is unchanged

### Requirement: Applications side by side are named
`connectors.init.002` · **confirmed** · init

When a folder has no unit of its own, the system SHALL look for applications up to three levels below it, leaving out dependencies, builds, tests, documentation and examples, and SHALL list each with its kind, its units and the command that sets it up, writing nothing.

- Code: `diloom/init_project.py::applications_below`, `diloom/init_project.py::unit_names`, `diloom/init_project.py::said`, `diloom/init_project.py::main`
- Tests: `tests/test_init_estimate.py::TestLookBeforeInit.test_applications_side_by_side`
- Roles: `role.developer`

#### Scenario: A back end and a front end
- **GIVEN** a repository with a FastAPI application in back/ and a Next.js one in web/front/
- **WHEN** the developer runs diloom init at its top
- **THEN** both are listed with the command to run on each, and no openspec/ is written

### Requirement: Nothing to describe, nothing written
`connectors.init.003` · **confirmed** · init

When the system recognises no code in the folder nor below it, or when the folder does not exist, it SHALL say so, with the code it describes, write nothing and exit with 2.

- Code: `diloom/init_project.py::said`, `diloom/init_project.py::main`
- Tests: `tests/test_init_estimate.py::TestLookBeforeInit.test_nothing_to_describe`
- Roles: `role.developer`

#### Scenario: A Go program
- **GIVEN** a folder that holds only main.go
- **WHEN** the developer runs diloom init with a separate specs folder
- **THEN** the answer names the code diloom describes and the specs folder is not created

### Requirement: A small web application has its units
`connectors.init.004` · **confirmed** · init

For a Python web application without any package, the system SHALL propose one unit per module and per folder of Python code at its top, leaving out tests, documentation, data and the files that set up the project.

- Code: `diloom/init_project.py::propose_python_web_units`
- Tests: `tests/test_init_estimate.py::TestLookBeforeInit.test_a_small_web_application_without_packages`
- Roles: `role.developer`

#### Scenario: main.py and routers/
- **GIVEN** a Flask application made of main.py, routers/ and tests/
- **WHEN** the developer runs diloom init
- **THEN** the units are main and routers

### Requirement: The size of each unit, before extracting it
`connectors.init.005` · **confirmed** · init

`diloom estimate` SHALL give for each unit its files, lines, symbols and tests, and the tokens an extraction takes, from what extractions really took (2,500 tokens and 375 per symbol, tests left out), and SHALL name the unit to start with, the smallest that has at least ten symbols and no requirement yet, with the command that extracts it.

- Code: `diloom/estimate.py::measure`, `diloom/estimate.py::first_unit`, `diloom/estimate.py::main`
- Tests: `tests/test_init_estimate.py::TestInitOdoo.test_the_tokens_of_an_extraction_and_the_unit_to_start_with`, `tests/test_init_estimate.py::TestInitOdoo.test_the_smallest_unit_worth_reading_comes_first`
- Roles: `role.developer`

#### Scenario: Three units
- **GIVEN** units of 90, 12 and 3 symbols, none extracted
- **WHEN** the developer runs diloom estimate
- **THEN** the unit of 12 symbols is the one to start with, at about 7k tokens

### Requirement: What to do after init
`connectors.init.006` · **confirmed** · init

Once `openspec/` is written, `diloom init` SHALL list the files written or kept, then the three commands that follow, ready to paste with the folders it was given: the size of the units, the extraction of one, the check of what was written.

- Code: `diloom/init_project.py::main`
- Tests: `tests/test_init_estimate.py::TestInitOdoo.test_what_to_do_after_init_can_be_pasted`
- Roles: `role.developer`

#### Scenario: Specs in a folder whose name has a space
- **GIVEN** a separate specs folder named "my specs"
- **WHEN** the developer runs diloom init
- **THEN** the commands that follow name both folders, the second one quoted

### Requirement: A word that is no command
`connectors.init.007` · **confirmed** · init

The system SHALL answer a word that is no command in one line on the error output, with the closest command when there is one and how to list them, and exit with 2; `diloom --version` SHALL say the version installed.

- Code: `diloom/cli.py::main`, `diloom/cli.py::nearest`, `diloom/cli.py::version`
- Tests: `tests/test_init_estimate.py::TestTheCommand.test_a_word_that_is_no_command`, `tests/test_init_estimate.py::TestTheCommand.test_its_version`
- Roles: `role.developer`

#### Scenario: A typing mistake
- **GIVEN** diloom installed
- **WHEN** the developer runs diloom estmate
- **THEN** the answer asks whether diloom estimate was meant

### Requirement: A project already on OpenSpec keeps its configuration
`connectors.init.008` · **confirmed** · init

When `openspec/config.yaml` exists without the keys of diloom, `diloom init` SHALL add them at its end, keep everything the file holds, and name the OpenSpec specs already there with the command that takes them in.

- Code: `diloom/init_project.py::complete_config`, `diloom/init_project.py::openspec_specs`, `diloom/init_project.py::main`
- Tests: `tests/test_init_estimate.py::TestInitOnOpenSpec.test_its_configuration_completed`, `tests/test_init_estimate.py::TestInitOnOpenSpec.test_a_configuration_of_diloom_untouched`
- Roles: `role.developer`

#### Scenario: OpenSpec was there first
- **GIVEN** a FastAPI application whose openspec/config.yaml holds only the schema and the context of OpenSpec
- **WHEN** the developer runs diloom init
- **THEN** the file still holds them, followed by the profile and the units of the application
- **AND** the answer names the specs of OpenSpec

#### Scenario: A project already on diloom
- **GIVEN** a configuration that names a profile
- **WHEN** the developer runs diloom init again
- **THEN** the file is unchanged

### Requirement: The changes of OpenSpec stay in git
`connectors.init.009` · **confirmed** · init

The system SHALL never hide from git the changes people write with OpenSpec, and SHALL say when an earlier version did, taking that line out on the next `diloom init`.

- Code: `diloom/init_project.py::show_changes`, `diloom/doctor.py::check_specs`
- Tests: `tests/test_init_estimate.py::TestInitOnOpenSpec.test_its_changes_stay_in_git`
- Roles: `role.developer`

#### Scenario: A change proposed after diloom init
- **GIVEN** a project set up with diloom init
- **WHEN** the developer writes openspec/changes/add-refunds/proposal.md
- **THEN** git shows the file

#### Scenario: Set up with an earlier version
- **GIVEN** an openspec/.gitignore that hides the changes, as an earlier version wrote it
- **WHEN** the developer runs diloom init again
- **THEN** only that line is gone
