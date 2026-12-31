---
id: cap.connectors.imports
type: capability
module: connectors
title: "Specs written before diloom, taken in"
description: "A project that already has OpenSpec specs takes them in as diloom capabilities of a unit: the text, the requirements and the scenarios kept, each requirement given an id and proposed until it is anchored in the code, without a model."
status: draft
scope:
  in: ["OpenSpec specs (openspec/specs/<capability>/spec.md) of this project or of another folder", "a plan shown before anything is written", "the original files removed on request"]
  out: ["anchoring the imported requirements in the code (the coding assistant, diloom edit)", "the changes of OpenSpec still open (openspec archive first)", "other formats: Gherkin, Word, wiki pages (Confluence: diloom import-page)"]
---
# Specs written before diloom, taken in

## Purpose

A team often starts with specs already written. OpenSpec writes the same
requirements and scenarios as diloom, without the id line, the anchors in the
code and the unit above each capability, so the graph rejects them. One command
rewrites them in diloom's layout, word for word, and leaves to the team what
only the code can tell: where each requirement is implemented and tested.

## Requirements

### Requirement: An OpenSpec spec becomes a capability of a unit
`connectors.imports.001` · **confirmed** · openspec

When a developer imports OpenSpec specs into a unit, the system SHALL write each spec.md found under the folder given (or the one file given) to openspec/specs/<unit>/<capability>/spec.md, the capability named after the spec's folder, with a front matter giving its id, title and description, its Purpose and its text kept, each requirement given the id line `<unit>.<capability>.NNN` · **proposed**, its statement and scenarios kept, the steps written GIVEN, WHEN, THEN or AND (BUT read as AND), and an id already written in the source for that capability kept, without calling a model.

- Code: `diloom/import_specs.py::convert`, `diloom/import_specs.py::run`, `diloom/import_specs.py::main`
- Tests: `tests/test_import_specs.py::ImportOpenSpecTest.test_the_specs_of_a_project_taken_in`
- Roles: `role.developer`

#### Scenario: The specs of a project taken in
- **GIVEN** a project whose OpenSpec folder holds the specs of login and of orders
- **WHEN** the developer imports them into the unit shop and writes them
- **THEN** openspec/specs/shop/login/spec.md and openspec/specs/shop/orders/spec.md hold the same requirements, each proposed with an id shop.login.001 or shop.orders.001 and the next
- **AND** the graph builds them without error

### Requirement: Nothing is written without asking, nothing overwritten
`connectors.imports.002` · **confirmed** · openspec

The system SHALL only show what it would write until the developer asks to write, SHALL keep a capability that already exists in the unit unless asked to overwrite it, and SHALL leave out, saying why, a spec already in diloom's layout and a file that holds no requirement.

- Code: `diloom/import_specs.py::run`, `diloom/import_specs.py::report`, `diloom/import_specs.py::spec_files`
- Tests: `tests/test_import_specs.py::ImportOpenSpecTest.test_a_first_look`, `tests/test_import_specs.py::ImportOpenSpecTest.test_a_spec_already_in_diloom_layout`, `tests/test_import_specs.py::ImportOpenSpecTest.test_a_wrong_unit_refused`
- Roles: `role.developer`

#### Scenario: A first look
- **GIVEN** OpenSpec specs and a unit that already has the capability login
- **WHEN** the developer imports them without asking to write
- **THEN** each capability is listed with its requirements, scenarios and target, login said kept because it exists
- **AND** no file is written

#### Scenario: A spec already in diloom's layout
- **GIVEN** a folder holding a diloom spec next to an OpenSpec one
- **WHEN** the developer imports the folder
- **THEN** the diloom spec is left out and said already in diloom's layout

### Requirement: The original removed only on request, open changes named
`connectors.imports.003` · **confirmed** · openspec

When the developer asks to move the specs, the system SHALL remove each original it wrote again, and its folder when left empty, so the old file no longer breaks the graph, and SHALL never remove one it did not write; it SHALL name the OpenSpec changes still open next to the specs, which it does not import, so they are archived first.

- Code: `diloom/import_specs.py::run`, `diloom/import_specs.py::locate`, `diloom/import_specs.py::open_changes`
- Tests: `tests/test_import_specs.py::ImportOpenSpecTest.test_specs_moved_in_place`, `tests/test_import_specs.py::ImportOpenSpecTest.test_an_original_kept_when_not_written`, `tests/test_import_specs.py::ImportOpenSpecTest.test_a_change_still_open`
- Roles: `role.developer`

#### Scenario: Specs moved in place
- **GIVEN** OpenSpec specs in the project's own openspec/specs/login
- **WHEN** the developer imports them into the unit shop, writing and moving them
- **THEN** openspec/specs/shop/login/spec.md exists and openspec/specs/login no longer does

#### Scenario: A change still open
- **GIVEN** an OpenSpec change add-refunds still under openspec/changes
- **WHEN** the developer imports the specs
- **THEN** the change add-refunds is named as not imported, to archive first
