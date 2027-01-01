# A project ready, checked in one command

One command says whether a project is ready for diloom: Python and its packages, the specs folder, the packages of the profile, the skills of the coding assistants, the MCP server, the model, the graph; and for each problem, what to do.

Module `connectors` · capability `cap.connectors.setup` · status draft

**In scope:** checking a project without changing it; what to do for each problem; an answer in JSON for a script or an agent.

**Out of scope:** installing or fixing anything (diloom init, diloom update, diloom graph do); checking the tracker, code host and documentation tools (diloom connectors --check).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A project ready is said ready](#connectorssetup001) `connectors.setup.001` | confirmed | up to date | 2 | anchored |
| [What fails says what to run](#connectorssetup002) `connectors.setup.002` | confirmed | up to date | 3 | anchored |
| [Skills left behind by an upgrade are found](#connectorssetup003) `connectors.setup.003` | confirmed | up to date | 1 | passed |
| [The MCP server declared for an agent is found](#connectorssetup004) `connectors.setup.004` | confirmed | up to date | 1 | anchored |
| [Proofs that no longer hold are said](#connectorssetup005) `connectors.setup.005` | confirmed | up to date | 1 | passed |

## A project ready is said ready
<a id="connectorssetup001"></a>

`connectors.setup.001` · confirmed · up to date · doctor

When a developer checks a project, the system SHALL check, without changing anything, the version of Python and the packages diloom reads with, the openspec/ folder and its config.yaml, the packages the profile needs, the skills installed for the coding assistants, the MCP server declared for an agent, the model diloom would call and the graph built in memory, and SHALL say for each one ok, info, warn or fail, in text or in JSON.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A project set up**
- *GIVEN* a project with its specs, a valid graph written and the skills installed for Claude Code
- *WHEN* the developer checks it
- *THEN* every check is ok or info, the answer says ready and the exit code is 0

<details><summary>Code and tests (7)</summary>

- code [`run`](../../diloom/doctor.py#L242-L264)
- code [`main`](../../diloom/doctor.py#L267-L284)
- code [`check_python`](../../diloom/doctor.py#L45-L54)
- code [`check_specs`](../../diloom/doctor.py#L57-L85)
- code [`check_model`](../../diloom/doctor.py#L189-L197)
- test [`DoctorTest.test_a_project_ready`](../../tests/test_doctor.py#L58-L73)
- test [`DoctorTest.test_an_old_python_fails_first`](../../tests/test_doctor.py#L172-L174)

</details>

## What fails says what to run
<a id="connectorssetup002"></a>

`connectors.setup.002` · confirmed · up to date · doctor

The system SHALL give, for each check that is not ok, the command or the change that fixes it, SHALL NOT check the skills and the graph of a project without an openspec/ folder, and SHALL exit with 1 when one check fails.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A code base never set up**
- *GIVEN* a code base without an openspec/ folder
- *WHEN* the developer checks it
- *THEN* the specs check fails with diloom init to run, the skills and the graph are not checked, and the exit code is 1

<details><summary>Code and tests (7)</summary>

- code [`check_specs`](../../diloom/doctor.py#L57-L85)
- code [`check_profile`](../../diloom/doctor.py#L88-L96)
- code [`check_graph`](../../diloom/doctor.py#L200-L215)
- code [`run`](../../diloom/doctor.py#L242-L264)
- test [`DoctorTest.test_a_project_without_specs`](../../tests/test_doctor.py#L75-L87)
- test [`DoctorTest.test_a_graph_with_errors`](../../tests/test_doctor.py#L89-L97)
- test [`DoctorTest.test_a_graph_not_written_again`](../../tests/test_doctor.py#L136-L141)

</details>

## Skills left behind by an upgrade are found
<a id="connectorssetup003"></a>

`connectors.setup.003` · confirmed · up to date · doctor

The system SHALL warn when the skills installed for an assistant are not those this version of diloom writes, or are not linked where that assistant reads them, and SHALL say to run diloom update.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — diloom upgraded, skills not refreshed**
- *GIVEN* skills installed for Claude Code, one of them changed since
- *WHEN* the developer checks the project
- *THEN* the skills check warns that it is not as this diloom writes it and says diloom update

<details><summary>Code and tests (3)</summary>

- code [`check_skills`](../../diloom/doctor.py#L108-L129)
- code [`_same_tree`](../../diloom/doctor.py#L99-L105)
- test [`DoctorTest.test_skills_left_behind`](../../tests/test_doctor.py#L143-L154)

</details>

## The MCP server declared for an agent is found
<a id="connectorssetup004"></a>

`connectors.setup.004` · confirmed · up to date · doctor

The system SHALL find a declaration starting diloom mcp in the .mcp.json of the project, in the settings of Claude Code for the user or the project, or in the settings of Codex, and SHALL otherwise give the command that declares it, as information.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — Declared for Claude Code in the project**
- *GIVEN* a project whose .mcp.json starts diloom mcp
- *WHEN* the developer checks it
- *THEN* the mcp check is ok and names .mcp.json

<details><summary>Code and tests (4)</summary>

- code [`check_mcp`](../../diloom/doctor.py#L181-L186)
- code [`mcp_declarations`](../../diloom/doctor.py#L143-L178)
- code [`_declares`](../../diloom/doctor.py#L132-L140)
- test [`DoctorTest.test_the_mcp_server_declared`](../../tests/test_doctor.py#L156-L170)

</details>

## Proofs that no longer hold are said
<a id="connectorssetup005"></a>

`connectors.setup.005` · confirmed · up to date · doctor

When the graph builds without error, the system SHALL check the proofs it records and SHALL warn, naming the first requirements or journeys concerned, of the proofs gone stale because their code or wording changed, of the requirements whose tests failed on the current code and of the journeys played on other code, saying to run the tests again and stamp them or to play the journeys again; it SHALL say ok with the requirements proved by a run on the current code and the journeys played on it, and give as information how to record a first test run when none was recorded. A proof to run again fails nothing.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — The code changed since the tests passed**
- *GIVEN* a requirement whose tests passed in a run recorded before its code changed
- *WHEN* the developer checks the project
- *THEN* the proofs check warns that its proof is stale, names it and says to run the tests again and stamp them

**Scenario — Nothing recorded yet**
- *GIVEN* a project whose tests never wrote a recorded run and whose journeys were never played
- *WHEN* the developer checks it
- *THEN* the proofs check says so as information, with the command that records a run

<details><summary>Code and tests (3)</summary>

- code [`check_proofs`](../../diloom/doctor.py#L218-L239)
- code [`run`](../../diloom/doctor.py#L242-L264)
- test [`DoctorTest.test_proofs_that_no_longer_hold`](../../tests/test_doctor.py#L99-L134)

</details>


---

<!-- sources: cap.connectors.setup, connectors.setup.001, connectors.setup.002, connectors.setup.003, connectors.setup.004, connectors.setup.005 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
