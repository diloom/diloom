---
id: cap.profiles.python
type: capability
module: profiles
title: "Python"
description: "Read the code of a Python project built on no framework the other profiles know (scripts, data pipelines, command-line tools), so that diloom init and the extraction work on it rather than stop."
status: draft
scope:
  in: []
  out: []
---
# Python

## Purpose

Read the code of a Python project built on no framework the other profiles know (scripts, data pipelines, command-line tools), so that diloom init and the extraction work on it rather than stop.

## Requirements

### Requirement: A plain Python project is recognised
`profiles.python.001` · **confirmed**

When a code base holds Python modules and no framework another profile recognises, the system SHALL choose the python profile at init, rather than stop for want of a profile.

- Code: `diloom/python_profile.py::detect`
- Tests: `tests/test_python.py::TestPython.test_a_data_pipeline_initialised`
- Roles: `role.developer`

#### Scenario: A data pipeline initialised
- **GIVEN** a repository of Python modules under src/, its dependencies pandas and boto3, no web framework
- **WHEN** the developer runs diloom init
- **THEN** the python profile is chosen and openspec/ is written

### Requirement: The units of a Python project are its packages
`profiles.python.002` · **confirmed** · python profile

When it initialises a Python project, the system SHALL propose as units its packages and the modules of its source folder, and SHALL leave out its tests, documentation, data and deployment folders.

- Code: `diloom/python_profile.py::propose_units`, `diloom/python_profile.py::source_root`
- Tests: `tests/test_python.py::TestPython.test_units_of_a_pipeline`
- Roles: `role.developer`

#### Scenario: Units of a pipeline
- **GIVEN** a src/ folder of seven modules beside data/, deploy/ and docs/
- **WHEN** the developer runs diloom init
- **THEN** the modules of src/ are proposed as units, and data/, deploy/ and docs/ are not

### Requirement: The code anchors of a Python project
`profiles.python.003` · **confirmed** · python profile

The system SHALL take as code anchors of a Python project its functions, classes and methods, and SHALL mark as entry points its main blocks and declared console scripts, where an operator starts it.

- Code: `diloom/python_profile.py::parse_python`, `diloom/python_profile.py::_main_block`, `diloom/python_profile.py::console_scripts`, `diloom/python_profile.py::context`, `diloom/python_profile.py::module_name`
- Tests: `tests/test_python.py::TestPython.test_an_entry_point_found`
- Roles: `role.developer`

#### Scenario: An entry point found
- **GIVEN** a module with a function collect and a main block calling it
- **WHEN** the graph is built
- **THEN** collect is an anchor and the module is an entry point

### Requirement: Tests of a Python project are recognised
`profiles.python.004` · **confirmed** · python profile

The system SHALL count as tests of a Python project its pytest and unittest test modules, each linked to the functions it exercises.

- Code: `diloom/python_profile.py::is_test`, `diloom/python_profile.py::exercises`, `diloom/python_profile.py::graph_exercises`, `diloom/python_profile.py::_refs`, `diloom/python_profile.py::_dotted`, `diloom/python_profile.py::_imports`
- Tests: `tests/test_python.py::TestPython.test_a_pytest_test_linked`
- Roles: `role.developer`

#### Scenario: A pytest test linked
- **GIVEN** tests/test_scoring.py calling scoring.rank
- **WHEN** the graph is built
- **THEN** the test is linked to scoring.rank
