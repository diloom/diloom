# Tickets of builds on the team's tracker

A build request becomes a ticket on the tracker of the project (GitHub, GitLab, Gitea issues or Jira work items); diloom reads it back with the change requests of the code host that deliver it, and closes it when withdrawn.

Module `connectors` · capability `cap.connectors.tickets` · status draft

**In scope:** opening, reading and closing a ticket; GitHub, GitLab and Gitea issues, Jira work items; change requests of GitHub, GitLab, Gitea and Bitbucket; the block a program reads back; answers as JSON for applications.

**Out of scope:** what a build request is and when it is made (Diloom Cockpit, cap.specs.build); writing the code (the diloom-build skill).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A ticket is opened on the tracker](#connectorstickets001) `connectors.tickets.001` | confirmed | up to date | 4 | passed |
| [The block survives every tracker](#connectorstickets002) `connectors.tickets.002` | confirmed | up to date | 2 | passed |
| [A ticket is read back](#connectorstickets003) `connectors.tickets.003` | confirmed | up to date | 3 | passed |
| [The change requests delivering a ticket are found](#connectorstickets004) `connectors.tickets.004` | confirmed | up to date | 2 | passed |
| [On a forge, the closing change requests](#connectorstickets005) `connectors.tickets.005` | confirmed | up to date | 3 | passed |
| [Across two tools, the key names the change](#connectorstickets006) `connectors.tickets.006` | confirmed | up to date | 2 | passed |
| [A ticket is closed with a note](#connectorstickets007) `connectors.tickets.007` | confirmed | up to date | 2 | passed |
| [Answers are JSON for applications](#connectorstickets008) `connectors.tickets.008` | confirmed | up to date | 2 | passed |
| [What an agent says on a ticket is read back as events](#connectorstickets009) `connectors.tickets.009` | assumed | up to date | 3 | passed |
| [An application comments a ticket](#connectorstickets010) `connectors.tickets.010` | assumed | up to date | 1 | passed |
| [The change request an agent announced counts](#connectorstickets011) `connectors.tickets.011` | assumed | up to date | 1 | passed |
| [A change request opened and read on demand](#connectorstickets012) `connectors.tickets.012` | confirmed | up to date | 3 | passed |

## A ticket is opened on the tracker
<a id="connectorstickets001"></a>

`connectors.tickets.001` · confirmed · up to date · open

When asked to open a ticket, the system SHALL create it on the tracker of the project and give back its reference and its address.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — On GitHub**
- *GIVEN* a project whose tracker is GitHub
- *WHEN* a ticket is opened
- *THEN* an issue exists and its number and address are given back

**Scenario — On GitLab**
- *GIVEN* a project whose tracker is GitLab
- *WHEN* a ticket is opened
- *THEN* an issue exists and its number and address are given back

**Scenario — On Jira**
- *GIVEN* a project whose tracker is the Jira project SHOP
- *WHEN* a ticket is opened
- *THEN* a work item exists and its key, such as SHOP-12, and address are given back

**Scenario — On Gitea**
- *GIVEN* a project whose tracker is Gitea and has no label diloom yet
- *WHEN* a ticket is opened
- *THEN* the label is created, the issue carries it by its id, and its number and address are given back

<details><summary>Code and tests (8)</summary>

- code [`GitHubTracker.open`](../../diloom/connectors.py#L567-L570)
- code [`GitLabTracker.open`](../../diloom/connectors.py#L645-L647)
- code [`JiraTracker.open`](../../diloom/connectors.py#L709-L713)
- code [`GiteaTracker.open`](../../diloom/connectors.py#L617-L627)
- test [`TestTickets.test_gitlab_issue_open_read_close`](../../tests/test_connectors.py#L194-L211)
- test [`TestTickets.test_github_issue_and_its_closing_pull_request`](../../tests/test_connectors.py#L213-L226)
- test [`TestTickets.test_jira_work_item_with_its_block_as_code`](../../tests/test_connectors.py#L246-L275)
- test [`TestTickets.test_gitea_issue_labelled_by_id_and_the_waiting_ones`](../../tests/test_connectors.py#L228-L244)

</details>

## The block survives every tracker
<a id="connectorstickets002"></a>

`connectors.tickets.002` · confirmed · up to date · block

The system SHALL keep the block a program reads back intact on every tracker, hidden from readers where the tracker allows it.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — Hidden on GitLab**
- *GIVEN* a ticket opened on GitLab with its block
- *WHEN* a developer reads the issue
- *THEN* the block is not shown, and the issue's text holds it

**Scenario — A code block on Jira**
- *GIVEN* a ticket opened on Jira with its block
- *WHEN* a tool reads the work item back
- *THEN* it finds the block as a code block of the language diloom

<details><summary>Code and tests (4)</summary>

- code [`to_adf`](../../diloom/connectors.py#L791-L825)
- code [`read_block`](../../diloom/connectors.py#L854-L866)
- test [`TestTickets.test_jira_work_item_with_its_block_as_code`](../../tests/test_connectors.py#L246-L275)
- test [`TestTickets.test_gitlab_issue_open_read_close`](../../tests/test_connectors.py#L194-L211)

</details>

## A ticket is read back
<a id="connectorstickets003"></a>

`connectors.tickets.003` · confirmed · up to date · read

The system SHALL read back from a ticket whether it is open, who it is assigned to, and its last comment written by a person.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — A Jira work item in progress**
- *GIVEN* a work item assigned to a developer and moved to In Progress
- *WHEN* it is read
- *THEN* it is open and assigned to that developer

**Scenario — Done on Jira**
- *GIVEN* a work item moved to a status of the done category
- *WHEN* it is read
- *THEN* it is closed

<details><summary>Code and tests (7)</summary>

- code [`GitHubTracker.read`](../../diloom/connectors.py#L572-L578)
- code [`GitLabTracker.read`](../../diloom/connectors.py#L649-L656)
- code [`JiraTracker.read`](../../diloom/connectors.py#L715-L723)
- code [`adf_markdown`](../../diloom/connectors.py#L828-L851)
- test [`TestTickets.test_gitlab_issue_open_read_close`](../../tests/test_connectors.py#L194-L211)
- test [`TestTickets.test_github_issue_and_its_closing_pull_request`](../../tests/test_connectors.py#L213-L226)
- test [`TestTickets.test_jira_work_item_with_its_block_as_code`](../../tests/test_connectors.py#L246-L275)

</details>

## The change requests delivering a ticket are found
<a id="connectorstickets004"></a>

`connectors.tickets.004` · confirmed · up to date · changes

The system SHALL give, with a ticket, the change requests of the code host that deliver it, each open, merged or closed.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — A merged pull request**
- *GIVEN* a ticket whose pull request was merged
- *WHEN* the ticket is read
- *THEN* that pull request is given as merged

<details><summary>Code and tests (3)</summary>

- code [`NoTracker.changes`](../../diloom/connectors.py#L542-L552)
- test [`TestTickets.test_gitlab_issue_open_read_close`](../../tests/test_connectors.py#L194-L211)
- test [`TestTickets.test_jira_and_github_joined_by_the_key`](../../tests/test_connectors.py#L277-L288)

</details>

## On a forge, the closing change requests
<a id="connectorstickets005"></a>

`connectors.tickets.005` · confirmed · up to date · changes

When the tracker is a forge (GitHub, GitLab, Gitea), the system SHALL take the change requests of that forge that close the ticket, whatever the code host.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — Closes #12**
- *GIVEN* a GitLab issue 12 and a merge request saying it closes #12
- *WHEN* the issue is read
- *THEN* that merge request is given

<details><summary>Code and tests (6)</summary>

- code [`GitHubHost.closing`](../../diloom/connectors.py#L309-L316)
- code [`GitLabHost.closing`](../../diloom/connectors.py#L411-L413)
- code [`GiteaHost.closing`](../../diloom/connectors.py#L379-L381)
- test [`TestTickets.test_gitlab_issue_open_read_close`](../../tests/test_connectors.py#L194-L211)
- test [`TestTickets.test_github_issue_and_its_closing_pull_request`](../../tests/test_connectors.py#L213-L226)
- test [`TestTickets.test_a_gitlab_tracker_with_no_code_host`](../../tests/test_connectors.py#L290-L296)

</details>

## Across two tools, the key names the change
<a id="connectorstickets006"></a>

`connectors.tickets.006` · confirmed · up to date · changes

When the ticket is on another tool than the code, the system SHALL take the change requests naming the ticket's key in their title, description or branch.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — Jira and GitHub**
- *GIVEN* the Jira work item SHOP-12 and a GitHub pull request from the branch build/SHOP-12-delivery
- *WHEN* the work item is read
- *THEN* that pull request is given

**Scenario — Jira and Bitbucket**
- *GIVEN* the Jira work item SHOP-12 and a Bitbucket pull request titled SHOP-12 delivery date
- *WHEN* the work item is read
- *THEN* that pull request is given

<details><summary>Code and tests (6)</summary>

- code [`GitHubHost.naming`](../../diloom/connectors.py#L342-L352)
- code [`GitLabHost.naming`](../../diloom/connectors.py#L435-L438)
- code [`BitbucketHost.naming`](../../diloom/connectors.py#L477-L482)
- code [`NoTracker.key`](../../diloom/connectors.py#L554-L555)
- test [`TestTickets.test_jira_and_github_joined_by_the_key`](../../tests/test_connectors.py#L277-L288)
- test [`TestTickets.test_jira_and_bitbucket_joined_by_the_key`](../../tests/test_connectors.py#L298-L305)

</details>

## A ticket is closed with a note
<a id="connectorstickets007"></a>

`connectors.tickets.007` · confirmed · up to date · close

When asked to close a ticket, the system SHALL comment it with the note given, then close it.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — On Jira**
- *GIVEN* a Jira work item To Do whose workflow has a transition to Done
- *WHEN* it is closed with a note
- *THEN* it carries the note and its status is Done

<details><summary>Code and tests (5)</summary>

- code [`GitLabTracker.close`](../../diloom/connectors.py#L658-L660)
- code [`GitHubTracker.close`](../../diloom/connectors.py#L580-L582)
- code [`JiraTracker.close`](../../diloom/connectors.py#L725-L731)
- test [`TestTickets.test_gitlab_issue_open_read_close`](../../tests/test_connectors.py#L194-L211)
- test [`TestTickets.test_jira_work_item_with_its_block_as_code`](../../tests/test_connectors.py#L246-L275)

</details>

## Answers are JSON for applications
<a id="connectorstickets008"></a>

`connectors.tickets.008` · confirmed · up to date · cli

The system SHALL give each answer about tickets as one JSON object, refusals included, for the applications that call it.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — No tracker**
- *GIVEN* a project with no tracker
- *WHEN* an application asks to open a ticket
- *THEN* it gets a JSON object saying the project has no tracker

<details><summary>Code and tests (3)</summary>

- code [`main`](../../diloom/connectors.py#L992-L1047)
- test [`TestTickets.test_the_cli_answers_json`](../../tests/test_connectors.py#L343-L354)
- test [`TestRoles.test_no_tracker_says_so`](../../tests/test_connectors.py#L172-L176)

</details>

## What an agent says on a ticket is read back as events
<a id="connectorstickets009"></a>

`connectors.tickets.009` · assumed · up to date · events

The system SHALL give, with a ticket, its comments in order as events: those signed by diloom with their kind (taken, question, answer, failed, not submitted, built, given back, product review, proposal), those of people as plain comments, without their signature.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — A question, then its answer**
- *GIVEN* a ticket on which an agent asked a question and the product owner answered it from Diloom Cockpit
- *WHEN* the ticket is read
- *THEN* its last two events are the question and the answer, each with its text
- *AND* the last comment of a person is not the signed answer

<details><summary>Code and tests (8)</summary>

- code [`events`](../../diloom/connectors.py#L898-L914)
- code [`signed`](../../diloom/connectors.py#L874-L880)
- code [`GitHubTracker.read`](../../diloom/connectors.py#L572-L578)
- code [`GitLabTracker.read`](../../diloom/connectors.py#L649-L656)
- code [`JiraTracker.read`](../../diloom/connectors.py#L715-L723)
- test [`TestEvents.test_events_on_github`](../../tests/test_connectors.py#L410-L421)
- test [`TestEvents.test_events_on_gitlab`](../../tests/test_connectors.py#L423-L433)
- test [`TestEvents.test_events_on_jira`](../../tests/test_connectors.py#L435-L448)

</details>

## An application comments a ticket
<a id="connectorstickets010"></a>

`connectors.tickets.010` · assumed · up to date · cli

The system SHALL add to a ticket a comment given by an application, signed with the kind of event it names and the fields it gives, which the events read back.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — The answer of a product owner**
- *GIVEN* a ticket whose agent asked a question
- *WHEN* Diloom Cockpit comments it with the answer, as an answer
- *THEN* the ticket carries the answer, signed as an answer

**Scenario — A product review**
- *GIVEN* a ticket in review
- *WHEN* Diloom Cockpit comments it with the changes the product owner asks, as a product review with the verdict changes
- *THEN* a program reading the ticket finds the product review, its verdict and its text

<details><summary>Code and tests (4)</summary>

- code [`main`](../../diloom/connectors.py#L992-L1047)
- code [`signed`](../../diloom/connectors.py#L874-L880)
- code [`events`](../../diloom/connectors.py#L898-L914)
- test [`TestEvents.test_the_cli_comments_a_ticket`](../../tests/test_connectors.py#L450-L469)

</details>

## The change request an agent announced counts
<a id="connectorstickets011"></a>

`connectors.tickets.011` · assumed · up to date · events

The system SHALL count among the change requests of a ticket the one its signed `built` events name, read from the code host, when the forge links none to it: a forge links a change request closing a ticket only when it targets the default branch, and a project may build on another one.

Proof: its tests passed on 2027-01-01.

Roles: System, Product owner.

**Scenario — Built on development, the default branch is master**
- *GIVEN* a GitLab project whose default branch is master, and an agent whose merge request targets development and closes the ticket
- *WHEN* Diloom Cockpit or the agent reads the change requests of the ticket
- *THEN* they find the merge request the agent announced on the ticket, and its state

<details><summary>Code and tests (8)</summary>

- code [`announced`](../../diloom/connectors.py#L883-L895)
- code [`NoTracker.changes`](../../diloom/connectors.py#L542-L552)
- code [`GitLabHost.change`](../../diloom/connectors.py#L430-L433)
- code [`GitHubHost.change`](../../diloom/connectors.py#L335-L340)
- code [`GiteaHost.change`](../../diloom/connectors.py#L374-L377)
- code [`BitbucketHost.change`](../../diloom/connectors.py#L487-L490)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_base_the_forge_does_not_link`](../../tests/test_agent.py#L1914-L1929)

</details>

## A change request opened and read on demand
<a id="connectorstickets012"></a>

`connectors.tickets.012` · confirmed · up to date · change requests

The system SHALL let a tool open a change request on the code host of a project, from a branch to a base with a title and a body, and read one by its address, each answered in JSON like the tickets, so that a tool reaching no forge itself can propose and follow a change.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — The cockpit proposes its initialisation**
- *GIVEN* a project on GitLab whose main branch refuses the push of the cockpit
- *WHEN* the cockpit asks to open a change request from diloom/init-specs to main
- *THEN* the change request is opened and its address and state are answered in JSON

<details><summary>Code and tests (5)</summary>

- code [`change_main`](../../diloom/connectors.py#L965-L989)
- code [`read_change`](../../diloom/connectors.py#L952-L962)
- test [`TestChangeRequests.test_the_cockpit_proposes_its_initialisation`](../../tests/test_connectors.py#L368-L380)
- test [`TestChangeRequests.test_a_change_request_read_by_its_address`](../../tests/test_connectors.py#L382-L389)
- test [`TestChangeRequests.test_no_code_host_says_so`](../../tests/test_connectors.py#L391-L395)

</details>


---

<!-- sources: cap.connectors.tickets, connectors.tickets.001, connectors.tickets.002, connectors.tickets.003, connectors.tickets.004, connectors.tickets.005, connectors.tickets.006, connectors.tickets.007, connectors.tickets.008, connectors.tickets.009, connectors.tickets.010, connectors.tickets.011, connectors.tickets.012 -->
_Generated from the specification graph (version 91c35604506d, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
