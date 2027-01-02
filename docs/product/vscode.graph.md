# Traceability graph reading and indexing

Loads openspec/graph.json and indexes its nodes and edges so the extension can navigate between requirements, code, tests, scenarios, journeys and roles.

Module `vscode` · capability `cap.vscode.graph` · status draft

**In scope:** parsing graph.json; indexes by type and by edge type; sorting of capabilities, requirements, suspects and artifacts; module ordering; resolution of node locations; requirements linked to a file or a spec line; suspect detection.

**Out of scope:** building graph.json (done by the diloom CLI); error reporting when the file is unreadable (handled by the project loader); rendering.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Index graph nodes by type](#vscodegraph001) `vscode.graph.001` | confirmed | up to date | 1 | passed |
| [Index traceability edges](#vscodegraph002) `vscode.graph.002` | confirmed | up to date | 1 | passed |
| [Stable ordering](#vscodegraph003) `vscode.graph.003` | confirmed | up to date | 1 | passed |
| [Module ordering](#vscodegraph004) `vscode.graph.004` | confirmed | up to date | 1 | passed |
| [Resolve node locations against the code root](#vscodegraph005) `vscode.graph.005` | confirmed | up to date | 1 | passed |
| [Requirement declared at a spec line](#vscodegraph006) `vscode.graph.006` | assumed | up to date | 0 | played |
| [Requirements linked to a source file](#vscodegraph007) `vscode.graph.007` | assumed | up to date | 0 | played |
| [Suspect detection](#vscodegraph008) `vscode.graph.008` | confirmed | up to date | 1 | passed |

## Index graph nodes by type
<a id="vscodegraph001"></a>

`vscode.graph.001` · confirmed · up to date · graph loading

The system SHALL read graph.json and index every node by id, collecting products, capabilities by module ("(none)" when absent), artifacts with a path by path, requirements, and suspect requirements.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — capability without module**
- *GIVEN* a capability has no module
- *WHEN* the graph is loaded
- *THEN* it is listed under module (none)

**Scenario — suspect requirement**
- *GIVEN* a requirement has a non-empty suspect list
- *WHEN* the graph is loaded
- *THEN* it is in the suspects list

<details><summary>Code and tests (3)</summary>

- code [`Graph.constructor`](../../editors/vscode/src/graph.ts#L57-L87)
- code [`push`](../../editors/vscode/src/graph.ts#L157-L160)
- test [`TheGraphTheExtensionReads.test_nodes_indexed_by_type`](../../tests/test_vscode_graph.py#L90-L98)

</details>

## Index traceability edges
<a id="vscodegraph002"></a>

`vscode.graph.002` · confirmed · up to date · graph loading

The system SHALL ignore edges whose ends are unknown and index contains (capability to requirements), implements (requirement to code), verifies (requirement to tests), both implements and verifies (artifact to requirements), has_scenario, concerns (requirement to roles), performed_by (journey to role) and encounters (requirement to journeys with step), without duplicate entries in the lists.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — dangling edge**
- *GIVEN* an edge points to a missing node
- *WHEN* the graph is loaded
- *THEN* the edge is ignored

**Scenario — implements**
- *GIVEN* function F implements R1
- *WHEN* the graph is loaded
- *THEN* F is in the code of R1 and R1 in the requirements of F

**Scenario — encounters**
- *GIVEN* journey J encounters R1 at step 3
- *WHEN* the graph is loaded
- *THEN* R1 lists J with step 3

<details><summary>Code and tests (3)</summary>

- code [`Graph.constructor`](../../editors/vscode/src/graph.ts#L57-L87)
- code [`push`](../../editors/vscode/src/graph.ts#L157-L160)
- test [`TheGraphTheExtensionReads.test_traceability_edges_indexed`](../../tests/test_vscode_graph.py#L100-L113)

</details>

## Stable ordering
<a id="vscodegraph003"></a>

`vscode.graph.003` · confirmed · up to date · graph loading

The system SHALL sort capabilities per module, requirements per capability, all requirements and suspects by id in natural numeric order, and artifacts of a file by their first line.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — numeric order**
- *GIVEN* requirements R2 and R10 exist
- *WHEN* the graph is loaded
- *THEN* R2 comes before R10

**Scenario — artifacts by line**
- *GIVEN* a file has functions at lines 40 and 5
- *WHEN* the graph is loaded
- *THEN* the function at line 5 comes first

<details><summary>Code and tests (2)</summary>

- code [`Graph.constructor`](../../editors/vscode/src/graph.ts#L57-L87)
- test [`TheGraphTheExtensionReads.test_stable_ordering`](../../tests/test_vscode_graph.py#L115-L124)

</details>

## Module ordering
<a id="vscodegraph004"></a>

`vscode.graph.004` · confirmed · up to date · modules

The system SHALL list modules in the order declared by the products, then the other modules alphabetically, without duplicates and keeping only modules that have capabilities.

Proof: its tests passed on 2027-01-02.

Roles: Product owner, System.

**Scenario — declared first**
- *GIVEN* products declare modules b then a and module c exists
- *WHEN* modules are listed
- *THEN* the order is b

**Scenario — empty declared module**
- *GIVEN* a product declares module x without capabilities
- *WHEN* modules are listed
- *THEN* x is omitted

<details><summary>Code and tests (2)</summary>

- code [`Graph.modules`](../../editors/vscode/src/graph.ts#L97-L101)
- test [`TheGraphTheExtensionReads.test_module_ordering`](../../tests/test_vscode_graph.py#L126-L129)

</details>

## Resolve node locations against the code root
<a id="vscodegraph005"></a>

`vscode.graph.005` · confirmed · up to date · navigation

The system SHALL locate an artifact at its path resolved against the code root and its first line (1 by default), locate other nodes from their source "path[:line]" resolved against the code root (line 1 by default), and give no location to nodes without source.

Proof: its tests passed on 2027-01-02.

Roles: System, Developer.

**Scenario — artifact**
- *GIVEN* an artifact has path src/a.ts and lines 12-20
- *WHEN* its location is asked
- *THEN* it is &lt;root>/src/a.ts line 12

**Scenario — source with line**
- *GIVEN* a requirement has source openspec/specs/x/spec.md:42
- *WHEN* its location is asked
- *THEN* it is that file line 42

**Scenario — no source**
- *GIVEN* a role has no source
- *WHEN* its location is asked
- *THEN* there is none

<details><summary>Code and tests (2)</summary>

- code [`Graph.location`](../../editors/vscode/src/graph.ts#L104-L111)
- test [`TheGraphTheExtensionReads.test_node_locations`](../../tests/test_vscode_graph.py#L131-L138)

</details>

## Requirement declared at a spec line
<a id="vscodegraph006"></a>

`vscode.graph.006` · assumed · up to date · navigation

The system SHALL return the requirement whose source location is exactly the given file and line, if any.

Proof: played in a journey on the current code.

Journeys: Find a requirement and go to its code.

Roles: Developer.

**Scenario — match**
- *GIVEN* R1 is declared at spec.md:42
- *WHEN* requirementAt spec.md 42 is asked
- *THEN* R1 is returned

**Scenario — other line**
- *GIVEN* no requirement starts at line 43
- *WHEN* requirementAt spec.md 43 is asked
- *THEN* nothing is returned

<details><summary>Code and tests (2)</summary>

- code [`Graph.requirementAt`](../../editors/vscode/src/graph.ts#L90-L95)
- code [`Graph.location`](../../editors/vscode/src/graph.ts#L104-L111)

</details>

## Requirements linked to a source file
<a id="vscodegraph007"></a>

`vscode.graph.007` · assumed · up to date · traceability

The system SHALL convert a file to its code-root relative path with forward slashes, return its artifacts that implement or verify at least one requirement, and the distinct requirements they are linked to.

Proof: played in a journey on the current code.

Journeys: See what the file I edit implements.

Roles: Developer.

**Scenario — linked file**
- *GIVEN* src/a.ts holds F implementing R1 and T verifying R1
- *WHEN* requirementsOfFile is asked
- *THEN* R1 is returned once

**Scenario — unlinked artifact**
- *GIVEN* a function of the file has no requirement
- *WHEN* linkedArtifacts is asked
- *THEN* it is not returned

<details><summary>Code and tests (2)</summary>

- code [`Graph.linkedArtifacts`](../../editors/vscode/src/graph.ts#L114-L117)
- code [`Graph.requirementsOfFile`](../../editors/vscode/src/graph.ts#L119-L125)

</details>

## Suspect detection
<a id="vscodegraph008"></a>

`vscode.graph.008` · confirmed · up to date · suspects

The system SHALL treat a node as suspect when its suspect field is a non-empty list or, if not a list, a truthy value.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — list**
- *GIVEN* suspect is a list of one issue
- *WHEN* isSuspect is asked
- *THEN* it is true

**Scenario — empty list**
- *GIVEN* suspect is an empty list
- *WHEN* isSuspect is asked
- *THEN* it is false

**Scenario — flag**
- *GIVEN* suspect is true
- *WHEN* isSuspect is asked
- *THEN* it is true

<details><summary>Code and tests (2)</summary>

- code [`isSuspect`](../../editors/vscode/src/graph.ts#L153-L155)
- test [`TheGraphTheExtensionReads.test_suspect_detection`](../../tests/test_vscode_graph.py#L140-L142)

</details>


---

<!-- sources: cap.vscode.graph, vscode.graph.001, vscode.graph.002, vscode.graph.003, vscode.graph.004, vscode.graph.005, vscode.graph.006, vscode.graph.007, vscode.graph.008 -->
_Generated from the specification graph (version 3f8cf3d651ee, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
