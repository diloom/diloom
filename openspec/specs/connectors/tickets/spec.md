---
id: cap.connectors.tickets
type: capability
module: connectors
title: "Tickets of builds on the team's tracker"
description: "A build request becomes a ticket on the tracker of the project (GitHub, GitLab, Gitea issues or Jira work items); diloom reads it back with the change requests of the code host that deliver it, and closes it when withdrawn."
status: draft
scope:
  in: ["opening, reading and closing a ticket", "GitHub, GitLab and Gitea issues, Jira work items", "change requests of GitHub, GitLab, Gitea and Bitbucket", "the block a program reads back", "answers as JSON for applications"]
  out: ["what a build request is and when it is made (Diloom Cockpit, cap.specs.build)", "writing the code (the diloom-build skill)"]
---
# Tickets of builds on the team's tracker

## Purpose

A build asked for by a product owner must land where the developers or the
agents of the team already take their work: issues on GitHub or GitLab, or
work items on Jira. The ticket and the change request that delivers it may live
in two tools, Jira and GitHub for instance; diloom joins them by the ticket's
key, so that whoever follows the request needs neither tool.

## Requirements

### Requirement: A ticket is opened on the tracker
`connectors.tickets.001` · **confirmed** · open

When asked to open a ticket, the system SHALL create it on the tracker of the project and give back its reference and its address.

- Code: `diloom/connectors.py::GitHubTracker.open`, `diloom/connectors.py::GitLabTracker.open`, `diloom/connectors.py::JiraTracker.open`, `diloom/connectors.py::GiteaTracker.open`
- Tests: `tests/test_connectors.py::TestTickets.test_gitlab_issue_open_read_close`, `tests/test_connectors.py::TestTickets.test_github_issue_and_its_closing_pull_request`, `tests/test_connectors.py::TestTickets.test_jira_work_item_with_its_block_as_code`, `tests/test_connectors.py::TestTickets.test_gitea_issue_labelled_by_id_and_the_waiting_ones`
- Roles: `role.system`

#### Scenario: On GitHub
- **GIVEN** a project whose tracker is GitHub
- **WHEN** a ticket is opened
- **THEN** an issue exists and its number and address are given back

#### Scenario: On GitLab
- **GIVEN** a project whose tracker is GitLab
- **WHEN** a ticket is opened
- **THEN** an issue exists and its number and address are given back

#### Scenario: On Jira
- **GIVEN** a project whose tracker is the Jira project SHOP
- **WHEN** a ticket is opened
- **THEN** a work item exists and its key, such as SHOP-12, and address are given back

#### Scenario: On Gitea
- **GIVEN** a project whose tracker is Gitea and has no label diloom yet
- **WHEN** a ticket is opened
- **THEN** the label is created, the issue carries it by its id, and its number and address are given back

### Requirement: The block survives every tracker
`connectors.tickets.002` · **confirmed** · block

The system SHALL keep the block a program reads back intact on every tracker, hidden from readers where the tracker allows it.

- Code: `diloom/connectors.py::to_adf`, `diloom/connectors.py::read_block`
- Tests: `tests/test_connectors.py::TestTickets.test_jira_work_item_with_its_block_as_code`, `tests/test_connectors.py::TestTickets.test_gitlab_issue_open_read_close`
- Roles: `role.system`

#### Scenario: Hidden on GitLab
- **GIVEN** a ticket opened on GitLab with its block
- **WHEN** a developer reads the issue
- **THEN** the block is not shown, and the issue's text holds it

#### Scenario: A code block on Jira
- **GIVEN** a ticket opened on Jira with its block
- **WHEN** a tool reads the work item back
- **THEN** it finds the block as a code block of the language diloom

### Requirement: A ticket is read back
`connectors.tickets.003` · **confirmed** · read

The system SHALL read back from a ticket whether it is open, who it is assigned to, and its last comment written by a person.

- Code: `diloom/connectors.py::GitHubTracker.read`, `diloom/connectors.py::GitLabTracker.read`, `diloom/connectors.py::JiraTracker.read`, `diloom/connectors.py::adf_markdown`
- Tests: `tests/test_connectors.py::TestTickets.test_gitlab_issue_open_read_close`, `tests/test_connectors.py::TestTickets.test_github_issue_and_its_closing_pull_request`, `tests/test_connectors.py::TestTickets.test_jira_work_item_with_its_block_as_code`
- Roles: `role.system`

#### Scenario: A Jira work item in progress
- **GIVEN** a work item assigned to a developer and moved to In Progress
- **WHEN** it is read
- **THEN** it is open and assigned to that developer

#### Scenario: Done on Jira
- **GIVEN** a work item moved to a status of the done category
- **WHEN** it is read
- **THEN** it is closed

### Requirement: The change requests delivering a ticket are found
`connectors.tickets.004` · **confirmed** · changes

The system SHALL give, with a ticket, the change requests of the code host that deliver it, each open, merged or closed.

- Code: `diloom/connectors.py::NoTracker.changes`
- Tests: `tests/test_connectors.py::TestTickets.test_gitlab_issue_open_read_close`, `tests/test_connectors.py::TestTickets.test_jira_and_github_joined_by_the_key`
- Roles: `role.system`

#### Scenario: A merged pull request
- **GIVEN** a ticket whose pull request was merged
- **WHEN** the ticket is read
- **THEN** that pull request is given as merged

### Requirement: On a forge, the closing change requests
`connectors.tickets.005` · **confirmed** · changes

When the tracker is a forge (GitHub, GitLab, Gitea), the system SHALL take the change requests of that forge that close the ticket, whatever the code host.

- Code: `diloom/connectors.py::GitHubHost.closing`, `diloom/connectors.py::GitLabHost.closing`, `diloom/connectors.py::GiteaHost.closing`
- Tests: `tests/test_connectors.py::TestTickets.test_gitlab_issue_open_read_close`, `tests/test_connectors.py::TestTickets.test_github_issue_and_its_closing_pull_request`, `tests/test_connectors.py::TestTickets.test_a_gitlab_tracker_with_no_code_host`
- Roles: `role.system`

#### Scenario: Closes #12
- **GIVEN** a GitLab issue 12 and a merge request saying it closes #12
- **WHEN** the issue is read
- **THEN** that merge request is given

### Requirement: Across two tools, the key names the change
`connectors.tickets.006` · **confirmed** · changes

When the ticket is on another tool than the code, the system SHALL take the change requests naming the ticket's key in their title, description or branch.

- Code: `diloom/connectors.py::GitHubHost.naming`, `diloom/connectors.py::GitLabHost.naming`, `diloom/connectors.py::BitbucketHost.naming`, `diloom/connectors.py::NoTracker.key`
- Tests: `tests/test_connectors.py::TestTickets.test_jira_and_github_joined_by_the_key`, `tests/test_connectors.py::TestTickets.test_jira_and_bitbucket_joined_by_the_key`
- Roles: `role.system`

#### Scenario: Jira and GitHub
- **GIVEN** the Jira work item SHOP-12 and a GitHub pull request from the branch build/SHOP-12-delivery
- **WHEN** the work item is read
- **THEN** that pull request is given

#### Scenario: Jira and Bitbucket
- **GIVEN** the Jira work item SHOP-12 and a Bitbucket pull request titled SHOP-12 delivery date
- **WHEN** the work item is read
- **THEN** that pull request is given

### Requirement: A ticket is closed with a note
`connectors.tickets.007` · **confirmed** · close

When asked to close a ticket, the system SHALL comment it with the note given, then close it.

- Code: `diloom/connectors.py::GitLabTracker.close`, `diloom/connectors.py::GitHubTracker.close`, `diloom/connectors.py::JiraTracker.close`
- Tests: `tests/test_connectors.py::TestTickets.test_gitlab_issue_open_read_close`, `tests/test_connectors.py::TestTickets.test_jira_work_item_with_its_block_as_code`
- Roles: `role.system`

#### Scenario: On Jira
- **GIVEN** a Jira work item To Do whose workflow has a transition to Done
- **WHEN** it is closed with a note
- **THEN** it carries the note and its status is Done

### Requirement: Answers are JSON for applications
`connectors.tickets.008` · **confirmed** · cli

The system SHALL give each answer about tickets as one JSON object, refusals included, for the applications that call it.

- Code: `diloom/connectors.py::main`
- Tests: `tests/test_connectors.py::TestTickets.test_the_cli_answers_json`, `tests/test_connectors.py::TestRoles.test_no_tracker_says_so`
- Roles: `role.system`

#### Scenario: No tracker
- **GIVEN** a project with no tracker
- **WHEN** an application asks to open a ticket
- **THEN** it gets a JSON object saying the project has no tracker

### Requirement: What an agent says on a ticket is read back as events
`connectors.tickets.009` · **assumed** · events

The system SHALL give, with a ticket, its comments in order as events: those signed by diloom with their kind (taken, question, answer, failed, not submitted, built, given back, product review, proposal), those of people as plain comments, without their signature.

- Code: `diloom/connectors.py::events`, `diloom/connectors.py::signed`, `diloom/connectors.py::GitHubTracker.read`, `diloom/connectors.py::GitLabTracker.read`, `diloom/connectors.py::JiraTracker.read`
- Tests: `tests/test_connectors.py::TestEvents.test_events_on_github`, `tests/test_connectors.py::TestEvents.test_events_on_gitlab`, `tests/test_connectors.py::TestEvents.test_events_on_jira`
- Roles: `role.system`

#### Scenario: A question, then its answer
- **GIVEN** a ticket on which an agent asked a question and the product owner answered it from Diloom Cockpit
- **WHEN** the ticket is read
- **THEN** its last two events are the question and the answer, each with its text
- **AND** the last comment of a person is not the signed answer

### Requirement: An application comments a ticket
`connectors.tickets.010` · **assumed** · cli

The system SHALL add to a ticket a comment given by an application, signed with the kind of event it names and the fields it gives, which the events read back.

- Code: `diloom/connectors.py::main`, `diloom/connectors.py::signed`, `diloom/connectors.py::events`
- Tests: `tests/test_connectors.py::TestEvents.test_the_cli_comments_a_ticket`
- Roles: `role.system`

#### Scenario: The answer of a product owner
- **GIVEN** a ticket whose agent asked a question
- **WHEN** Diloom Cockpit comments it with the answer, as an answer
- **THEN** the ticket carries the answer, signed as an answer

#### Scenario: A product review
- **GIVEN** a ticket in review
- **WHEN** Diloom Cockpit comments it with the changes the product owner asks, as a product review with the verdict changes
- **THEN** a program reading the ticket finds the product review, its verdict and its text

### Requirement: The change request an agent announced counts
`connectors.tickets.011` · **assumed** · events

The system SHALL count among the change requests of a ticket the one its signed `built` events name, read from the code host, when the forge links none to it: a forge links a change request closing a ticket only when it targets the default branch, and a project may build on another one.

- Code: `diloom/connectors.py::announced`, `diloom/connectors.py::NoTracker.changes`, `diloom/connectors.py::GitLabHost.change`, `diloom/connectors.py::GitHubHost.change`, `diloom/connectors.py::GiteaHost.change`, `diloom/connectors.py::BitbucketHost.change`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_base_the_forge_does_not_link`
- Roles: `role.system`, `role.product-owner`

#### Scenario: Built on development, the default branch is master
- **GIVEN** a GitLab project whose default branch is master, and an agent whose merge request targets development and closes the ticket
- **WHEN** Diloom Cockpit or the agent reads the change requests of the ticket
- **THEN** they find the merge request the agent announced on the ticket, and its state

### Requirement: A change request opened and read on demand
`connectors.tickets.012` · **confirmed** · change requests

The system SHALL let a tool open a change request on the code host of a project, from a branch to a base with a title and a body, and read one by its address, each answered in JSON like the tickets, so that a tool reaching no forge itself can propose and follow a change.

- Code: `diloom/connectors.py::change_main`, `diloom/connectors.py::read_change`
- Tests: `tests/test_connectors.py::TestChangeRequests.test_the_cockpit_proposes_its_initialisation`, `tests/test_connectors.py::TestChangeRequests.test_a_change_request_read_by_its_address`, `tests/test_connectors.py::TestChangeRequests.test_no_code_host_says_so`
- Roles: `role.system`

#### Scenario: The cockpit proposes its initialisation
- **GIVEN** a project on GitLab whose main branch refuses the push of the cockpit
- **WHEN** the cockpit asks to open a change request from diloom/init-specs to main
- **THEN** the change request is opened and its address and state are answered in JSON
