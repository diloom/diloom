---
id: cap.vscode.graph
type: capability
module: vscode
title: "Traceability graph reading and indexing"
description: "Loads openspec/graph.json and indexes its nodes and edges so the extension can navigate between requirements, code, tests, scenarios, journeys and roles."
status: draft
scope:
  in: ["parsing graph.json", "indexes by type and by edge type", "sorting of capabilities, requirements, suspects and artifacts", "module ordering", "resolution of node locations", "requirements linked to a file or a spec line", "suspect detection"]
  out: ["building graph.json (done by the diloom CLI)", "error reporting when the file is unreadable (handled by the project loader)", "rendering"]
---
# Traceability graph reading and indexing

## Purpose

Turns the graph produced by diloom into in-memory indexes used by every view of the extension. It resolves graph paths against the code root, finds the requirement declared at a spec line, lists the requirements linked to a source file, orders modules and flags suspect requirements.

## Requirements

### Requirement: Index graph nodes by type
`vscode.graph.001` · **confirmed** · graph loading

The system SHALL read graph.json and index every node by id, collecting products, capabilities by module ("(none)" when absent), artifacts with a path by path, requirements, and suspect requirements.

- Code: `editors/vscode/src/graph.ts::Graph.constructor`, `editors/vscode/src/graph.ts::push`
- Tests: `tests/test_vscode_graph.py::TheGraphTheExtensionReads.test_nodes_indexed_by_type`
- Roles: `role.system`

#### Scenario: capability without module
- **GIVEN** a capability has no module
- **WHEN** the graph is loaded
- **THEN** it is listed under module (none)

#### Scenario: suspect requirement
- **GIVEN** a requirement has a non-empty suspect list
- **WHEN** the graph is loaded
- **THEN** it is in the suspects list

### Requirement: Index traceability edges
`vscode.graph.002` · **confirmed** · graph loading

The system SHALL ignore edges whose ends are unknown and index contains (capability to requirements), implements (requirement to code), verifies (requirement to tests), both implements and verifies (artifact to requirements), has_scenario, concerns (requirement to roles), performed_by (journey to role) and encounters (requirement to journeys with step), without duplicate entries in the lists.

- Code: `editors/vscode/src/graph.ts::Graph.constructor`, `editors/vscode/src/graph.ts::push`
- Tests: `tests/test_vscode_graph.py::TheGraphTheExtensionReads.test_traceability_edges_indexed`
- Roles: `role.system`

#### Scenario: dangling edge
- **GIVEN** an edge points to a missing node
- **WHEN** the graph is loaded
- **THEN** the edge is ignored

#### Scenario: implements
- **GIVEN** function F implements R1
- **WHEN** the graph is loaded
- **THEN** F is in the code of R1 and R1 in the requirements of F

#### Scenario: encounters
- **GIVEN** journey J encounters R1 at step 3
- **WHEN** the graph is loaded
- **THEN** R1 lists J with step 3

### Requirement: Stable ordering
`vscode.graph.003` · **confirmed** · graph loading

The system SHALL sort capabilities per module, requirements per capability, all requirements and suspects by id in natural numeric order, and artifacts of a file by their first line.

- Code: `editors/vscode/src/graph.ts::Graph.constructor`
- Tests: `tests/test_vscode_graph.py::TheGraphTheExtensionReads.test_stable_ordering`
- Roles: `role.system`

#### Scenario: numeric order
- **GIVEN** requirements R2 and R10 exist
- **WHEN** the graph is loaded
- **THEN** R2 comes before R10

#### Scenario: artifacts by line
- **GIVEN** a file has functions at lines 40 and 5
- **WHEN** the graph is loaded
- **THEN** the function at line 5 comes first

### Requirement: Module ordering
`vscode.graph.004` · **confirmed** · modules

The system SHALL list modules in the order declared by the products, then the other modules alphabetically, without duplicates and keeping only modules that have capabilities.

- Code: `editors/vscode/src/graph.ts::Graph.modules`
- Tests: `tests/test_vscode_graph.py::TheGraphTheExtensionReads.test_module_ordering`
- Roles: `role.product-owner`, `role.system`

#### Scenario: declared first
- **GIVEN** products declare modules b then a and module c exists
- **WHEN** modules are listed
- **THEN** the order is b

#### Scenario: empty declared module
- **GIVEN** a product declares module x without capabilities
- **WHEN** modules are listed
- **THEN** x is omitted

### Requirement: Resolve node locations against the code root
`vscode.graph.005` · **confirmed** · navigation

The system SHALL locate an artifact at its path resolved against the code root and its first line (1 by default), locate other nodes from their source "path[:line]" resolved against the code root (line 1 by default), and give no location to nodes without source.

- Code: `editors/vscode/src/graph.ts::Graph.location`
- Tests: `tests/test_vscode_graph.py::TheGraphTheExtensionReads.test_node_locations`
- Roles: `role.system`, `role.developer`

#### Scenario: artifact
- **GIVEN** an artifact has path src/a.ts and lines 12-20
- **WHEN** its location is asked
- **THEN** it is <root>/src/a.ts line 12

#### Scenario: source with line
- **GIVEN** a requirement has source openspec/specs/x/spec.md:42
- **WHEN** its location is asked
- **THEN** it is that file line 42

#### Scenario: no source
- **GIVEN** a role has no source
- **WHEN** its location is asked
- **THEN** there is none

### Requirement: Requirement declared at a spec line
`vscode.graph.006` · **assumed** · navigation

The system SHALL return the requirement whose source location is exactly the given file and line, if any.

- Code: `editors/vscode/src/graph.ts::Graph.requirementAt`, `editors/vscode/src/graph.ts::Graph.location`
- Roles: `role.developer`

#### Scenario: match
- **GIVEN** R1 is declared at spec.md:42
- **WHEN** requirementAt spec.md 42 is asked
- **THEN** R1 is returned

#### Scenario: other line
- **GIVEN** no requirement starts at line 43
- **WHEN** requirementAt spec.md 43 is asked
- **THEN** nothing is returned

### Requirement: Requirements linked to a source file
`vscode.graph.007` · **assumed** · traceability

The system SHALL convert a file to its code-root relative path with forward slashes, return its artifacts that implement or verify at least one requirement, and the distinct requirements they are linked to.

- Code: `editors/vscode/src/graph.ts::Graph.linkedArtifacts`, `editors/vscode/src/graph.ts::Graph.requirementsOfFile`
- Roles: `role.developer`

#### Scenario: linked file
- **GIVEN** src/a.ts holds F implementing R1 and T verifying R1
- **WHEN** requirementsOfFile is asked
- **THEN** R1 is returned once

#### Scenario: unlinked artifact
- **GIVEN** a function of the file has no requirement
- **WHEN** linkedArtifacts is asked
- **THEN** it is not returned

### Requirement: Suspect detection
`vscode.graph.008` · **confirmed** · suspects

The system SHALL treat a node as suspect when its suspect field is a non-empty list or, if not a list, a truthy value.

- Code: `editors/vscode/src/graph.ts::isSuspect`
- Tests: `tests/test_vscode_graph.py::TheGraphTheExtensionReads.test_suspect_detection`
- Roles: `role.system`

#### Scenario: list
- **GIVEN** suspect is a list of one issue
- **WHEN** isSuspect is asked
- **THEN** it is true

#### Scenario: empty list
- **GIVEN** suspect is an empty list
- **WHEN** isSuspect is asked
- **THEN** it is false

#### Scenario: flag
- **GIVEN** suspect is true
- **WHEN** isSuspect is asked
- **THEN** it is true

