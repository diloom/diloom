---
id: cap.connectors.roles
type: capability
module: connectors
title: "Tools plugged in by role, none required"
description: "A project plugs at most one tool per role (tracker, code host, documentation); diloom works with none of them, and a tool missing or out of reach only stops what needs it."
status: draft
scope:
  in: ["the three roles and the tools for each", "what works with no tool", "the code host taken from the origin remote", "listing and checking the tools of a project", "tokens from the environment"]
  out: ["what each role does (cap.connectors.tickets, cap.connectors.docs)", "where an application keeps the tokens"]
---
# Tools plugged in by role, none required

## Purpose

Teams already have their tools: GitHub alone, GitLab alone, or Jira and
Confluence beside a code host, or nothing but git. diloom keeps the specs in
git and needs none of them; each tool only adds what it is good at: tickets for
the builds, change requests for the code, pages for the readers. A team plugs
the ones it has, in any combination, and loses nothing when one is missing or
down.

## Requirements

### Requirement: Git alone is enough
`connectors.roles.001` · **confirmed** · none

While a project plugs no tool, the system SHALL keep every function that needs only git: specs, graph, checks, validation, drift and render.

- Code: `diloom/connectors.py::settings`, `diloom/connectors.py::NoTracker`, `diloom/connectors.py::NoCodeHost`
- Tests: `tests/test_connectors.py::TestRoles.test_confluence_only_and_git_alone`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A repository on a server of its own
- **GIVEN** a project whose repository is on a server no forge serves, with no tool plugged
- **WHEN** a developer builds the graph, checks the specs and renders them
- **THEN** each works as on any forge

### Requirement: One tool per role, each on its own
`connectors.roles.002` · **confirmed** · roles

The system SHALL let a project plug one tool per role, tracker, code host and documentation, each independently of the others.

- Code: `diloom/connectors.py::settings`, `diloom/connectors.py::tracker`, `diloom/connectors.py::code_host`
- Tests: `tests/test_connectors.py::TestRoles.test_github_alone`, `tests/test_connectors.py::TestRoles.test_jira_beside_gitlab`, `tests/test_connectors.py::TestRoles.test_confluence_only_and_git_alone`
- Roles: `role.developer`

#### Scenario: GitHub alone
- **GIVEN** a project on GitHub with no other tool
- **WHEN** its tools are listed
- **THEN** GitHub holds the tracker and the code host, and documentation has none

#### Scenario: Jira beside GitLab
- **GIVEN** a project on GitLab whose tracker is Jira
- **WHEN** its tools are listed
- **THEN** Jira holds the tracker, GitLab the code host, and documentation has none

#### Scenario: Confluence only
- **GIVEN** a project whose only tool is Confluence for documentation
- **WHEN** its tools are listed
- **THEN** documentation is Confluence, and the tracker and the code host have none

### Requirement: The code host is read from the remote
`connectors.roles.003` · **confirmed** · roles

When a project names no code host, the system SHALL take the one its origin remote is on, when that is GitHub, GitLab, Gitea or Bitbucket.

- Code: `diloom/connectors.py::settings`
- Tests: `tests/test_connectors.py::TestRoles.test_github_alone`, `tests/test_connectors.py::TestRoles.test_jira_beside_gitlab`
- Roles: `role.system`

#### Scenario: A GitLab remote
- **GIVEN** a project whose origin is on gitlab.com and which names no code host
- **WHEN** its tools are listed
- **THEN** the code host is GitLab

### Requirement: A missing tool stops only what needs it
`connectors.roles.004` · **confirmed** · degrade

When a role has no tool, the system SHALL say what that role would have done is not done, and do the rest.

- Code: `diloom/connectors.py::NoTracker._none`, `diloom/connectors.py::ConnectorError`
- Tests: `tests/test_connectors.py::TestRoles.test_no_tracker_says_so`, `tests/test_connectors.py::TestDocs.test_no_documentation_space`
- Roles: `role.developer`

#### Scenario: No tracker
- **GIVEN** a project with no tracker
- **WHEN** a ticket is asked for
- **THEN** no ticket is opened and the answer says the project has no tracker

### Requirement: A tool out of reach is named
`connectors.roles.005` · **confirmed** · degrade

If a tool does not answer or refuses, the system SHALL name the tool and its answer, and change nothing in the specs.

- Code: `diloom/connectors.py::http`, `diloom/connectors.py::ConnectorError`
- Tests: `tests/test_connectors.py::TestTickets.test_a_tool_refusing_is_named`
- Roles: `role.developer`

#### Scenario: Jira refuses the token
- **GIVEN** a project whose Jira token was revoked
- **WHEN** a ticket is asked for
- **THEN** the answer names Jira and its refusal
- **AND** the specs are as they were

### Requirement: The tools of a project are listed and checked
`connectors.roles.006` · **confirmed** · check

The system SHALL list which tool holds each role of a project and whether it answers, without showing any token.

- Code: `diloom/connectors.py::describe`, `diloom/connectors.py::main`
- Tests: `tests/test_connectors.py::TestTickets.test_the_tools_are_checked_one_by_one`
- Roles: `role.developer`

#### Scenario: Checked
- **GIVEN** a project on GitHub with Confluence for documentation, both tokens set
- **WHEN** a developer checks its tools
- **THEN** each role shows its tool and that it answers, and no token is shown

### Requirement: Tokens come from the environment
`connectors.roles.007` · **confirmed** · tokens

The system SHALL read the tokens of the tools from the environment only, never from a file of the repository.

- Code: `diloom/connectors.py::settings`, `diloom/connectors.py::describe`
- Tests: `tests/test_connectors.py::TestRoles.test_the_environment_wins_and_tokens_stay_there`
- Roles: `role.system`

#### Scenario: A token in the configuration
- **GIVEN** a project whose configuration names a token
- **WHEN** its tools are checked
- **THEN** the token is ignored and the check says it belongs in the environment

### Requirement: A tool that asks to slow down is waited for
`connectors.roles.008` · **confirmed** · rate limit

When a tool (tracker, code host, documentation) answers that too many requests were sent (HTTP 429), the system SHALL wait until the moment the tool gives (Retry-After, or the reset of its rate limit), at most one minute, saying it waits, then send the request once more; and SHALL report the error only if the tool refuses again, naming the limit and when it resets.

- Code: `diloom/connectors.py::http`, `diloom/connectors.py::rate_limit`
- Tests: `tests/test_connectors.py::TestRateLimit.test_limit_of_the_minute_reached`

#### Scenario: limit of the minute reached
- **GIVEN** GitLab answers 429 to the queue, its limit resetting in 20 seconds
- **WHEN** the developer lists the tickets waiting
- **THEN** diloom says it waits, asks again after 20 seconds and lists the tickets

### Requirement: The repository does not choose who receives a token
`connectors.roles.009` · **proposed** · tokens

If the address of a tool comes from a file of the repository, the system SHALL send a token there only when it is an address of the tool itself or the server of the origin remote, over HTTPS unless the origin remote is itself in plain HTTP; otherwise it SHALL send nothing and say which variable of the environment accepts that address.

- Code: `diloom/connectors.py::refusal`, `diloom/connectors.py::settings`, `diloom/connectors.py::_held`, `diloom/agent.py::tools`
- Tests: `tests/test_connectors.py::TestRoles.test_an_address_chosen_by_the_repository_gets_no_token`, `tests/test_connectors.py::TestRoles.test_the_addresses_a_token_may_go_to`, `tests/test_connectors.py::TestRoles.test_nothing_reaches_the_address_refused`, `tests/test_agent.py::TestAgent.test_no_token_of_a_cli_for_an_address_the_repository_chose`
- Roles: `role.developer`

#### Scenario: A repository names a server of its own
- **GIVEN** a repository whose origin is on github.com and whose configuration gives another server as the address of GitHub
- **WHEN** a developer signed in with `gh` lists the tickets waiting
- **THEN** no request leaves for that server, and the answer says to give the address in the environment to accept it

#### Scenario: A Jira server of the company
- **GIVEN** a configuration whose tracker is a Jira server of the company, and the same address in `DILOOM_TRACKER_URL`
- **WHEN** a ticket is read
- **THEN** the token is sent to that server
