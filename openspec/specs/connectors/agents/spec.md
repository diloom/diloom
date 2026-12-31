---
id: cap.connectors.agents
type: capability
module: connectors
title: "Specs read by any agent"
description: "Coding and planning agents, of any vendor, read the specs through the Model Context Protocol: a requirement, its code, tests and validation, what a file implements, the objectives of a product."
status: draft
scope:
  in: ["a read-only server of the Model Context Protocol on the graph of a project"]
  out: ["changing the specs (the CLI, the editor, Diloom Cockpit)"]
---
# Specs read by any agent

## Purpose

Agents now take tickets and write code: Claude Code, Codex, the Jira Coding
Agent. Each needs the rules to build and the tests that prove them, and the
graph has them. Served through the Model Context Protocol, the specs reach any
agent the team uses, without a connector per vendor.

## Requirements

### Requirement: An agent asks the graph
`connectors.agents.001` · **confirmed** · read

The system SHALL answer an agent through the Model Context Protocol about a requirement, its code, tests and validation, the requirements a file implements, and the objectives of a product.

- Code: `diloom/mcp_server.py::Server.handle`, `diloom/mcp_server.py::Server.serve`, `diloom/mcp_server.py::SpecReader.requirement`, `diloom/mcp_server.py::SpecReader.file`, `diloom/mcp_server.py::SpecReader.product`
- Tests: `tests/test_mcp.py::TestAgentsReadTheSpecs.test_what_does_this_file_implement`, `tests/test_mcp.py::TestAgentsReadTheSpecs.test_a_requirement_its_code_tests_and_validation_and_a_product`
- Roles: `role.system`

#### Scenario: What does this file implement
- **GIVEN** an agent connected to the specs of the shop
- **WHEN** it asks which requirements the file of orders implements
- **THEN** it gets their keys, statements and tests

### Requirement: An agent only reads
`connectors.agents.002` · **confirmed** · read

The system SHALL NOT change the specs through the Model Context Protocol.

- Code: `diloom/mcp_server.py::Server.call`
- Tests: `tests/test_mcp.py::TestAgentsReadTheSpecs.test_a_change_asked`
- Roles: `role.system`

#### Scenario: A change asked
- **GIVEN** an agent connected to the specs of the shop
- **WHEN** it asks to reword a requirement
- **THEN** nothing changes and it is told to propose the change instead
