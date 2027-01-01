# Specs read by any agent

Coding and planning agents, of any vendor, read the specs through the Model Context Protocol: a requirement, its code, tests and validation, what a file implements, the objectives of a product.

Module `connectors` · capability `cap.connectors.agents` · status draft

**In scope:** a read-only server of the Model Context Protocol on the graph of a project.

**Out of scope:** changing the specs (the CLI, the editor, Diloom Cockpit).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [An agent asks the graph](#connectorsagents001) `connectors.agents.001` | confirmed | up to date | 2 | anchored |
| [An agent only reads](#connectorsagents002) `connectors.agents.002` | confirmed | up to date | 1 | passed |

## An agent asks the graph
<a id="connectorsagents001"></a>

`connectors.agents.001` · confirmed · up to date · read

The system SHALL answer an agent through the Model Context Protocol about a requirement, its code, tests and validation, the requirements a file implements, and the objectives of a product.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: System.

**Scenario — What does this file implement**
- *GIVEN* an agent connected to the specs of the shop
- *WHEN* it asks which requirements the file of orders implements
- *THEN* it gets their keys, statements and tests

<details><summary>Code and tests (7)</summary>

- code [`Server.handle`](../../diloom/mcp_server.py#L201-L224)
- code [`Server.serve`](../../diloom/mcp_server.py#L237-L249)
- code [`SpecReader.requirement`](../../diloom/mcp_server.py#L97-L117)
- code [`SpecReader.file`](../../diloom/mcp_server.py#L119-L140)
- code [`SpecReader.product`](../../diloom/mcp_server.py#L142-L156)
- test [`TestAgentsReadTheSpecs.test_what_does_this_file_implement`](../../tests/test_mcp.py#L88-L102)
- test [`TestAgentsReadTheSpecs.test_a_requirement_its_code_tests_and_validation_and_a_product`](../../tests/test_mcp.py#L104-L119)

</details>

## An agent only reads
<a id="connectorsagents002"></a>

`connectors.agents.002` · confirmed · up to date · read

The system SHALL NOT change the specs through the Model Context Protocol.

Proof: its tests passed on 2026-12-31.

Roles: System.

**Scenario — A change asked**
- *GIVEN* an agent connected to the specs of the shop
- *WHEN* it asks to reword a requirement
- *THEN* nothing changes and it is told to propose the change instead

<details><summary>Code and tests (2)</summary>

- code [`Server.call`](../../diloom/mcp_server.py#L226-L235)
- test [`TestAgentsReadTheSpecs.test_a_change_asked`](../../tests/test_mcp.py#L154-L177)

</details>


---

<!-- sources: cap.connectors.agents, connectors.agents.001, connectors.agents.002 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
