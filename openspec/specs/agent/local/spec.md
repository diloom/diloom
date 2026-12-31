---
id: cap.agent.local
type: capability
module: agent
title: "An agent builds a ticket on the developer's machine"
description: "The coding assistant of the developer, run by diloom in its own worktree with the developer's own session, builds a ticket of the tracker; the developer reviews what it did and submits it, or discards it."
status: draft
scope:
  in: ["the tickets waiting for a build", "a run of the assistant on one ticket, in its own worktree", "what the assistant may do during a run", "questions, time limit and failures", "submitting a run as a change request, or discarding it"]
  out: ["opening and following the ticket (cap.connectors.tickets, Diloom Cockpit)", "what the assistant writes and how (the diloom-build skill)", "the editor's view of the runs (cap.vscode.builds)", "an agent running in the CI with an API key (a later step)"]
---
# An agent builds a ticket on the developer's machine

## Purpose

A product owner asked for a build; a ticket waits on the tracker. Rather than
write the code themselves, the developer lets their coding assistant build it,
on their own machine and with their own session, in a worktree of its own so
their work in progress is never touched. The assistant may edit, commit and
run the tests; it may not push. When it is done, the developer reads what it
did and decides: submitted as a change request that closes the ticket, or
discarded and the ticket given back. Nothing reaches the shared code without
that decision.

## Requirements

### Requirement: The tickets waiting for a build are listed
`agent.local.001` · **confirmed** · queue

The system SHALL list the open tickets of the tracker labelled diloom that nobody has taken, with their key, title, kind of work and requirements.

- Code: `diloom/agent.py::queue`, `diloom/connectors.py::GitHubTracker.waiting`, `diloom/connectors.py::GitLabTracker.waiting`, `diloom/connectors.py::JiraTracker.waiting`, `diloom/connectors.py::GiteaTracker.waiting`
- Tests: `tests/test_agent.py::TestAgent.test_the_tickets_waiting`, `tests/test_agent.py::TestAgent.test_no_tracker_no_queue`, `tests/test_agent.py::TestTrackersForTheAgent.test_gitlab`, `tests/test_agent.py::TestTrackersForTheAgent.test_jira`, `tests/test_connectors.py::TestTickets.test_gitea_issue_labelled_by_id_and_the_waiting_ones`
- Roles: `role.developer`

#### Scenario: Two tickets, one taken
- **GIVEN** a project on GitHub with two open diloom issues, one assigned to a developer
- **WHEN** a developer lists the tickets waiting
- **THEN** only the one nobody took is listed, with its kind of work and the keys of its requirements

### Requirement: A run takes the ticket in the developer's name
`agent.local.002` · **confirmed** · run

When a developer starts a run on a ticket, the system SHALL assign the ticket to the account of the developer's token and say on the ticket that their agent is building it.

- Code: `diloom/agent.py::run`, `diloom/connectors.py::GitHubTracker.take`, `diloom/connectors.py::GitLabTracker.take`, `diloom/connectors.py::JiraTracker.take`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`, `tests/test_agent.py::TestTrackersForTheAgent.test_gitlab`, `tests/test_agent.py::TestTrackersForTheAgent.test_jira`
- Roles: `role.developer`

#### Scenario: Taken
- **GIVEN** a ticket nobody took
- **WHEN** the developer starts a run on it
- **THEN** it is assigned to them, with a comment saying their agent builds it

### Requirement: A run works in a worktree of its own
`agent.local.003` · **confirmed** · run

The system SHALL run the assistant in a separate worktree, on a branch named after the ticket and started from the base branch of the project, leaving the developer's checkout as it was.

- Code: `diloom/agent.py::run`, `diloom/agent.py::worktree_of`, `diloom/agent.py::default_base`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`
- Roles: `role.developer`

#### Scenario: Work in progress kept
- **GIVEN** a developer with uncommitted changes in their checkout
- **WHEN** a run builds ticket 12
- **THEN** the run works on a branch build/12-… in its own folder
- **AND** the developer's changes are untouched

### Requirement: The assistant runs with the developer's session and limited tools
`agent.local.004` · **confirmed** · run

The system SHALL start the developer's own assistant command, without prompting, allowed to read, edit, commit, run diloom and the test commands the project names, and refused any push.

- Code: `diloom/agent.py::command_of`, `diloom/agent.py::prompt`, `diloom/agent.py::run`
- Tests: `tests/test_agent.py::TestAgent.test_the_assistant_command_and_its_tools`, `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`
- Roles: `role.developer`

#### Scenario: Claude Code
- **GIVEN** a developer signed in to Claude Code
- **WHEN** a run starts
- **THEN** Claude Code runs in print mode in the worktree, asked to build the ticket with the diloom-build skill
- **AND** git push is refused to it

### Requirement: A run ends ready for review, never pushed
`agent.local.005` · **confirmed** · review

When the assistant ends with commits on its branch, the system SHALL mark the run ready for review with its commits, the files changed and the assistant's summary, and SHALL NOT push anything.

- Code: `diloom/agent.py::finish`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`
- Roles: `role.developer`

#### Scenario: Built
- **GIVEN** a run whose assistant committed the delivery date and its test
- **WHEN** the assistant ends
- **THEN** the run is ready for review, with its commit, the two files changed and the summary
- **AND** nothing was pushed

### Requirement: A question stops the run and goes to the ticket
`agent.local.006` · **confirmed** · question

When the assistant ends with a question instead of commits, the system SHALL post the question on the ticket and mark the run waiting for an answer.

- Code: `diloom/agent.py::finish`, `diloom/connectors.py::GitHubTracker.comment`, `diloom/connectors.py::JiraTracker.comment`
- Tests: `tests/test_agent.py::TestAgent.test_a_question_goes_to_the_ticket`, `tests/test_agent.py::TestTrackersForTheAgent.test_jira`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A rule unclear
- **GIVEN** a ticket whose rule says nothing of the weekends
- **WHEN** the assistant asks whether a delivery date may fall on a Sunday
- **THEN** the question is a comment of the ticket
- **AND** the run waits for an answer

### Requirement: A run failing or too long says why
`agent.local.007` · **confirmed** · limits

If the assistant fails, ends with neither commits nor a question, or runs past the time limit, the system SHALL stop it and mark the run failed with the reason, keeping its worktree for the developer.

- Code: `diloom/agent.py::finish`, `diloom/agent.py::_stop`, `diloom/agent.py::load`
- Tests: `tests/test_agent.py::TestAgent.test_failing_or_too_long`, `tests/test_agent.py::TestAgent.test_an_interrupted_run_is_failed`
- Roles: `role.developer`

#### Scenario: Past the time limit
- **GIVEN** a time limit of 30 minutes
- **WHEN** the assistant still runs after 30 minutes
- **THEN** it is stopped and the run failed, saying the time limit was reached

### Requirement: One run at a time per repository
`agent.local.008` · **confirmed** · limits

While a run is in progress in a repository, the system SHALL refuse to start another one there.

- Code: `diloom/agent.py::run`
- Tests: `tests/test_agent.py::TestAgent.test_one_run_at_a_time`
- Roles: `role.developer`

#### Scenario: Twice
- **GIVEN** a run in progress on ticket 12
- **WHEN** the developer starts a run on ticket 13
- **THEN** it is refused, naming the run in progress

### Requirement: A run submitted becomes the change request
`agent.local.009` · **confirmed** · submit

When the developer submits a run ready for review, the system SHALL push its branch and open on the code host a change request that closes the ticket, or that names its key when the tracker is another tool.

- Code: `diloom/agent.py::submit`, `diloom/connectors.py::GitHubHost.open_change`, `diloom/connectors.py::GitLabHost.open_change`, `diloom/connectors.py::BitbucketHost.open_change`, `diloom/connectors.py::NoCodeHost.open_change`
- Tests: `tests/test_agent.py::TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`, `tests/test_agent.py::TestAgent.test_submitted_with_no_code_host`, `tests/test_agent.py::TestAgent.test_a_jira_ticket_names_its_key`, `tests/test_agent.py::TestTrackersForTheAgent.test_gitlab`
- Roles: `role.developer`

#### Scenario: On GitHub
- **GIVEN** a run of GitHub issue 12 ready for review
- **WHEN** the developer submits it
- **THEN** its branch is pushed and a pull request says "Closes #12"

#### Scenario: A Jira ticket
- **GIVEN** a run of Jira ticket SHOP-12, the code on GitLab
- **WHEN** the developer submits it
- **THEN** a merge request is opened whose title and branch name SHOP-12

#### Scenario: No code host
- **GIVEN** a repository on a server of its own
- **WHEN** the developer submits a run
- **THEN** its branch is pushed and the developer is told to open the change request

### Requirement: A run discarded gives the ticket back
`agent.local.010` · **confirmed** · discard

When the developer discards a run, the system SHALL remove its worktree and branch and give the ticket back, unassigned, with a comment saying so.

- Code: `diloom/agent.py::discard`, `diloom/connectors.py::GitHubTracker.give_back`, `diloom/connectors.py::GitLabTracker.give_back`, `diloom/connectors.py::JiraTracker.give_back`
- Tests: `tests/test_agent.py::TestAgent.test_discarded_gives_the_ticket_back`, `tests/test_agent.py::TestTrackersForTheAgent.test_gitlab`, `tests/test_agent.py::TestTrackersForTheAgent.test_jira`
- Roles: `role.developer`

#### Scenario: Not good enough
- **GIVEN** a run ready for review that the developer rejects
- **WHEN** they discard it
- **THEN** its worktree and branch are gone
- **AND** the ticket is nobody's again, with a comment

### Requirement: The runs are listed for tools
`agent.local.011` · **confirmed** · status

The system SHALL answer, in JSON, the runs of a repository with their ticket, state, branch, worktree, commits, summary or question, and change request.

- Code: `diloom/agent.py::all_runs`, `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_the_cli_answers_json`
- Roles: `role.system`

#### Scenario: For the editor
- **GIVEN** a run ready for review and one failed
- **WHEN** the editor asks for the runs
- **THEN** it gets both, each with its state and what it needs to show it

### Requirement: Specs apart from the code must be a repository
`agent.local.012` · **confirmed** · limits

If the specs of a project are outside its code repository and are not themselves in a git repository, the system SHALL refuse to start a run, saying why, before taking the ticket.

- Code: `diloom/agent.py::check_layout`, `diloom/agent.py::run`
- Tests: `tests/test_agent.py::TestAgent.test_specs_in_a_plain_folder`
- Roles: `role.developer`

#### Scenario: Specs in a plain folder
- **GIVEN** a project whose specs folder names its code with code_root and is not a git repository
- **WHEN** the developer starts a run on a ticket
- **THEN** it is refused, saying the specs must be in a repository for the agent to build them, and the ticket is not taken

### Requirement: The agent signs what it says on the ticket
`agent.local.013` · **assumed** · ticket

The system SHALL sign each comment of a run on the ticket with what happened: taken, question, failed with the reason, built with the summary and the change request, given back.

- Code: `diloom/agent.py::run`, `diloom/agent.py::finish`, `diloom/agent.py::submit`, `diloom/agent.py::discard`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`, `tests/test_agent.py::TestAgent.test_a_question_goes_to_the_ticket`, `tests/test_agent.py::TestAgent.test_failing_or_too_long`, `tests/test_agent.py::TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: Failed
- **GIVEN** a run whose assistant ends with neither commits nor a question
- **WHEN** the run fails
- **THEN** the ticket says it failed and why, signed as a failure

#### Scenario: Built
- **GIVEN** a run ready for review
- **WHEN** it is submitted
- **THEN** the ticket carries the summary of the assistant and the link to the change request, signed as built

### Requirement: An answer resumes the run
`agent.local.014` · **assumed** · question

When the ticket of a run waiting for an answer has been answered, the system SHALL resume the run in its worktree and on its branch, giving the assistant its question and the answers; before an answer, it SHALL refuse to resume it.

- Code: `diloom/agent.py::run`, `diloom/agent.py::answers`, `diloom/agent.py::prompt`
- Tests: `tests/test_agent.py::TestAgent.test_an_answer_resumes_the_run`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: Answered from the cockpit
- **GIVEN** a run waiting for an answer about the weekends
- **WHEN** the product owner answers on the ticket that a Sunday is moved to Monday
- **THEN** the run resumes on the same branch with the question and that answer
- **AND** it ends ready for review

### Requirement: The answered tickets come first
`agent.local.015` · **assumed** · queue

The system SHALL list, before the tickets waiting, the tickets of the runs waiting for an answer that have been answered.

- Code: `diloom/agent.py::queue`
- Tests: `tests/test_agent.py::TestAgent.test_an_answer_resumes_the_run`
- Roles: `role.developer`

#### Scenario: One answered, one new
- **GIVEN** a run waiting for an answer that came, and a new ticket waiting
- **WHEN** the tickets are listed
- **THEN** the answered one comes first, marked to resume

### Requirement: A run ready may be submitted at once
`agent.local.016` · **assumed** · submit

Where the project asks for it, the system SHALL submit a run as soon as it is ready for review, so that the developer reviews it on the change request before merging it; a run that cannot be submitted stays ready for review, saying why.

- Code: `diloom/agent.py::run`, `diloom/agent.py::submits_itself`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_submitted_at_once`, `tests/test_agent.py::TestAgent.test_watch`
- Roles: `role.developer`

#### Scenario: Automatic submission
- **GIVEN** a project whose agent submits by itself
- **WHEN** a run ends ready for review
- **THEN** its change request is opened at once, the summary on the ticket
- **AND** nothing is merged before a developer approves it on the code host

#### Scenario: The push refused
- **GIVEN** a project whose agent submits by itself, and a push refused
- **WHEN** a run ends ready for review
- **THEN** it stays ready for review in its worktree, saying it was not submitted and why

### Requirement: An agent listens to the tickets
`agent.local.017` · **assumed** · watch

While a developer lets their agent listen, the system SHALL, at the interval set, resume the answered runs and build the oldest ticket waiting, one run at a time, without the editor; stopped, it stops the run in progress and says so on its ticket.

- Code: `diloom/agent.py::watch`, `diloom/agent.py::next_ticket`, `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_watch`, `tests/test_agent.py::TestAgent.test_watch_waits_between_two_looks`
- Roles: `role.developer`

#### Scenario: Overnight
- **GIVEN** an agent listening, and two tickets requested in the evening
- **WHEN** the night passes
- **THEN** both are built one after the other and their change requests opened

### Requirement: A ticket says what kind of work it asks
`agent.local.018` · **confirmed** · kinds

The system SHALL tell the assistant the kind of work the ticket asks, to build new requirements, to bring the code in line with requirements that changed, or to fix a defect against a requirement, and how to go about each.

- Code: `diloom/agent.py::WORK`, `diloom/agent.py::kind_of`, `diloom/agent.py::prompt`, `diloom/agent.py::_run`
- Tests: `tests/test_agent.py::TestAgent.test_a_defect`, `tests/test_agent.py::TestAgent.test_the_kinds_of_work`, `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A defect
- **GIVEN** a ticket asking to fix a delivery date that falls on a Sunday
- **WHEN** the agent builds it
- **THEN** it first writes a test that fails on that defect, then the fix

### Requirement: The base branch is a setting of the project
`agent.local.019` · **assumed** · run

The system SHALL start each run from the base branch the project names, and aim its change request at it; with none named, from the default branch of the repository; and SHALL refuse a run whose base branch does not exist.

- Code: `diloom/agent.py::default_base`, `diloom/agent.py::run`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_the_base_branch_of_the_project`
- Roles: `role.developer`

#### Scenario: A series of Odoo
- **GIVEN** a repository whose default branch is an old development branch, and a project that names the series 19.0 as its base
- **WHEN** a run builds ticket 12 and is submitted
- **THEN** its branch starts from 19.0 and its change request is aimed at 19.0

#### Scenario: A base branch that does not exist
- **GIVEN** a project that names 18.0 as its base, absent from the repository
- **WHEN** a run starts
- **THEN** it is refused, naming the branch

### Requirement: Two reports, for two reviews
`agent.local.020` · **assumed** · review

The system SHALL ask the assistant for two reports, one for the product owner in plain language, requirement by requirement, saying what a user can now do and how to check it, and one for the developer reviewing the change, and SHALL put both in the change request and the first on the ticket.

- Code: `diloom/agent.py::prompt`, `diloom/agent.py::finish`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`, `tests/test_agent.py::TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: The delivery date
- **GIVEN** a run that built the delivery date of an order
- **WHEN** it is submitted
- **THEN** its change request says, for the product owner, that an order shows its delivery date and how to see it, and, for the technical review, the code and the test
- **AND** the ticket carries the part for the product owner

### Requirement: A run reports how it was made
`agent.local.021` · **assumed** · trace

The system SHALL keep, for each run, the assistant and its model, its session, how long it took, its turns, what its tokens cost, the files it read and edited and the commands it ran, and SHALL say it in one paragraph on the ticket and the change request.

- Code: `diloom/agent.py::report`, `diloom/agent.py::report_text`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`, `tests/test_agent.py::TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: Three minutes
- **GIVEN** a run of Claude Code that took 3 minutes 16 seconds and 39 turns
- **WHEN** it is submitted
- **THEN** the ticket and the change request say so, with the model and the session

### Requirement: The commits of an agent say so
`agent.local.022` · **assumed** · trace

The system SHALL sign each commit of a run, before anything is pushed, with the agent, its model, its session and the ticket.

- Code: `diloom/agent.py::sign_commits`, `diloom/agent.py::finish`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_ready_for_review`
- Roles: `role.developer`

#### Scenario: Years later
- **GIVEN** a commit built by the agent for ticket 12
- **WHEN** a developer reads its message
- **THEN** it names Claude Code, the model, the session and ticket 12, besides the requirements built

### Requirement: A run discarded is archived
`agent.local.023` · **assumed** · trace

When a run is discarded, the system SHALL keep its record and the log of the assistant, apart from the runs.

- Code: `diloom/agent.py::archive_run`, `diloom/agent.py::discard`
- Tests: `tests/test_agent.py::TestAgent.test_discarded_gives_the_ticket_back`
- Roles: `role.developer`

#### Scenario: What went wrong
- **GIVEN** a run the developer discarded
- **WHEN** they want to know later what the assistant did
- **THEN** its log is still in the archive of the runs

### Requirement: Changes asked by the product review resume the run
`agent.local.024` · **assumed** · review

When the product review of a submitted run asks for changes while its change request is open, the system SHALL list its ticket to resume, then run the assistant again on its branch with the changes asked, and push its new commits to the same change request; with no new commit, the run fails and says so on the ticket.

- Code: `diloom/agent.py::changes_asked`, `diloom/agent.py::in_review`, `diloom/agent.py::rework`, `diloom/agent.py::queue`, `diloom/agent.py::submit`, `diloom/agent.py::finish`
- Tests: `tests/test_agent.py::TestAgent.test_changes_asked_resume_the_run`, `tests/test_agent.py::TestAgent.test_changes_asked_and_nothing_done`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: The order list too
- **GIVEN** a run submitted, its pull request open, and the product owner asking to show the date in the order list too
- **WHEN** the agent takes the next ticket
- **THEN** it builds that change on the same branch
- **AND** the same pull request carries the new commit, and the ticket the new reports

#### Scenario: Merged meanwhile
- **GIVEN** a run submitted whose pull request was merged
- **WHEN** the tickets are listed
- **THEN** nothing is asked of the agent and the run is archived

### Requirement: A ticket merged into the base is closed
`agent.local.027` · **assumed** · review

When the change request of a submitted run is merged and its ticket is still open, the system SHALL close the ticket with a note naming the change request and the base branch, because a forge closes a ticket only on a merge into its default branch; a change request closed without merge SHALL leave the ticket open.

- Code: `diloom/agent.py::close_delivered`, `diloom/agent.py::queue`
- Tests: `tests/test_agent.py::TestAgent.test_changes_asked_resume_the_run`, `tests/test_agent.py::TestAgent.test_closed_unmerged_leaves_the_ticket_open`, `tests/test_agent.py::TestAgent.test_a_base_the_forge_does_not_link`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: Merged into development
- **GIVEN** a project whose default branch is master and whose agent builds on development
- **WHEN** the pull request of a run is merged into development and the tickets are listed
- **THEN** the ticket is closed with "Delivered: <pull request> merged into development"
- **AND** the product owner sees the request delivered

#### Scenario: Closed without merge
- **GIVEN** a run whose pull request was closed without merge
- **WHEN** the tickets are listed
- **THEN** the run is archived and the ticket stays open

### Requirement: The agent proposes, the owner decides
`agent.local.025` · **confirmed** · proposals

The system SHALL let the assistant of a run propose, apart from what the ticket asks, at most three improvements, each a missing rule, a new wording, a contradiction or an idea for the product, with why and its evidence, and SHALL post them on the ticket for the product owner to decide, never changing a validated requirement nor putting them in the change request.

- Code: `diloom/agent.py::proposals`, `diloom/agent.py::post_proposals`, `diloom/agent.py::PROPOSALS`, `diloom/agent.py::KINDS`, `diloom/agent.py::finish`, `diloom/agent.py::prompt`, `diloom/connectors.py::signed`
- Tests: `tests/test_agent.py::TestAgent.test_a_rule_nobody_wrote`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A rule nobody wrote
- **GIVEN** a run building the delivery date, which finds nothing said of public holidays
- **WHEN** the run ends
- **THEN** the ticket carries a proposal of a rule for public holidays, with why
- **AND** the change request holds only what the ticket asked

### Requirement: An agent reviews the specs of a product
`agent.local.026` · **confirmed** · proposals

When a developer asks their agent to review the specs of a product, the system SHALL give it the contradictions, the requirements no test verifies, the rules the code applies that no spec states, the drift and the objectives behind target. (A second requirement: the system SHALL send the proposals of a review to the product owner as those of a run.)

- Code: `diloom/agent.py::review`, `diloom/agent.py::findings_of`, `diloom/agent.py::findings`, `diloom/agent.py::findings_text`, `diloom/agent.py::review_prompt`, `diloom/agent.py::_review_trees`, `diloom/agent.py::FINDINGS`, `diloom/agent.py::REVIEWING`, `diloom/agent.py::command_of`, `diloom/agent.py::post_proposals`, `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_a_rule_only_the_code_knows`, `tests/test_agent.py::TestAgent.test_what_a_review_starts_from`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A rule only the code knows
- **GIVEN** a product whose code refuses orders above 100 items, which no requirement states
- **WHEN** its agent reviews the specs
- **THEN** the product owner receives a proposal of that rule, with the code as evidence

### Requirement: A ticket of an unknown kind of work is refused, not built
`agent.local.028` · **confirmed**

The system SHALL refuse to build a ticket whose kind of work it does not know, without taking it, naming the kinds it knows.

- Code: `diloom/agent.py::kind_of`, `diloom/agent.py::WORK`, `diloom/agent.py::_run`
- Tests: `tests/test_agent.py::TestAgent.test_a_ticket_asks_a_kind_of_work_diloom_does_not_know`

#### Scenario: a ticket asks a kind of work diloom does not know
- **GIVEN** a ticket whose block asks the kind of work "rewrite"
- **WHEN** the developer starts a run on it
- **THEN** the run is refused, naming build, update and fix, and the ticket is not taken

### Requirement: No submission while the specs have errors
`agent.local.030` · **confirmed** · submit

Before it pushes a run, the system SHALL check the specs of its branch and SHALL NOT submit while they have errors its base branch does not have: the run stays ready, its reason naming the errors, and the ticket is told; the errors already on the base are named on the change request; the base is the one the run started from.

- Code: `diloom/agent.py::submit`, `diloom/agent.py::spec_errors`, `diloom/agent.py::base_errors`, `diloom/agent.py::_refuse_errors`, `diloom/agent.py::run`
- Tests: `tests/test_agent.py::TestAgent.test_a_requirement_confirmed_without_a_scenario`, `tests/test_agent.py::TestAgent.test_an_error_already_on_the_base`
- Roles: `role.developer`

#### Scenario: a requirement confirmed without a scenario
- **GIVEN** a run whose commits confirm a requirement that has no scenario
- **WHEN** the run is submitted, by hand or automatically
- **THEN** nothing is pushed and no change request is opened; the run stays ready and its reason names the error

### Requirement: Not submitted is not failed
`agent.local.031` · **confirmed** · submit

When a run is ready but not submitted because the specs of its branch have errors, the system SHALL sign it on the ticket with an event of its own, not as failed, so that the cockpit shows it as waiting for the developer.

- Code: `diloom/agent.py::_refuse_errors`, `diloom/connectors.py::EVENTS`, `diloom/connectors.py::signed`
- Tests: `tests/test_agent.py::TestAgent.test_the_specs_of_the_branch_have_errors`
- Roles: `role.developer`

#### Scenario: the specs of the branch have errors
- **GIVEN** a run ready whose branch confirms a requirement without a scenario
- **WHEN** its submission is refused
- **THEN** the ticket carries a signed event saying it was not submitted, with the errors, and no failed event

### Requirement: Errors of the base named again on a new push
`agent.local.032` · **confirmed** · submit

When a run whose change request is already open is pushed again, the system SHALL name on its change request the errors of the specs already on the base, as when it was opened.

- Code: `diloom/agent.py::submit`, `diloom/connectors.py::NoCodeHost.update_change`, `diloom/connectors.py::GitHubHost.update_change`, `diloom/connectors.py::GitLabHost.update_change`, `diloom/connectors.py::BitbucketHost.update_change`
- Tests: `tests/test_agent.py::TestAgent.test_a_reworked_run`

#### Scenario: a reworked run
- **GIVEN** a run whose change request is open and names an error already on the base
- **WHEN** the run is reworked and pushed again
- **THEN** its change request still names the errors already on the base

### Requirement: A description edited by hand is kept on a new push
`agent.local.033` · **confirmed** · submit

When a run is pushed again, the system SHALL NOT replace what a developer wrote by hand on the description of its change request; it SHALL update only the parts it wrote itself.

- Code: `diloom/agent.py::merge_description`, `diloom/agent.py::submit`, `diloom/connectors.py::NoCodeHost.description`, `diloom/connectors.py::GitHubHost.description`, `diloom/connectors.py::GitLabHost.description`, `diloom/connectors.py::BitbucketHost.description`
- Tests: `tests/test_agent.py::TestAgent.test_a_reviewer_added_a_note`

#### Scenario: a reviewer added a note
- **GIVEN** an open change request whose description a developer completed by hand
- **WHEN** its run is reworked and pushed again
- **THEN** the note of the developer is still there, and the parts written by diloom are up to date

### Requirement: The change request says where notes go
`agent.local.034` · **confirmed** · submit

The system SHALL say on the change request, visibly, that the part written by diloom is replaced on each push and that notes go above or below it.

- Code: `diloom/agent.py::merge_description`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_reviewer_reads_the_change_request`

#### Scenario: a reviewer reads the change request
- **GIVEN** a change request opened by the agent
- **WHEN** a reviewer reads its description
- **THEN** a visible line says the part of diloom is replaced on each push and notes go above or below it

### Requirement: A module changed in its database is versioned
`agent.local.035` · **confirmed** · kinds

When the profile of the project is odoo and a run changes the stored fields, the records loaded as data or the access rules of a module, the system SHALL ask the assistant to raise the version of that module in its manifest.

- Code: `diloom/agent.py::prompt`, `diloom/agent.py::ODOO_VERSION`, `diloom/agent.py::profile_of`, `diloom/agent.py::_run`, `diloom/agent.py::resume`, `diloom/agent.py::rework`, `diloom/agent.py::upgrades`, `diloom/agent.py::upgrades_text`, `diloom/agent.py::_manifest`, `diloom/agent.py::_version_key`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_new_field`, `tests/test_agent.py::TestAgent.test_modules_to_upgrade`, `tests/test_agent.py::TestAgent.test_the_version_asked_of_odoo_projects_only`

#### Scenario: a new field
- **GIVEN** a project of the odoo profile and a ticket whose build adds a stored field to a module
- **WHEN** the agent builds it
- **THEN** the manifest of the module has a higher version, and the technical report names the module to upgrade

### Requirement: The modules to upgrade are named for the review
`agent.local.036` · **confirmed** · kinds

When the profile of the project is odoo, the system SHALL name in the change request, for the technical review, the modules a run changed in their database with their version before and after, and SHALL flag those whose version is not higher than on the base.

- Code: `diloom/agent.py::upgrades`, `diloom/agent.py::upgrades_text`, `diloom/agent.py::_version_key`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_version_forgotten`

#### Scenario: a version forgotten
- **GIVEN** a run that adds a stored field to a module without raising its version
- **WHEN** it is submitted
- **THEN** the change request names the module under the modules to upgrade, flagged as its version not raised

### Requirement: The version is compared with the base at submission
`agent.local.037` · **confirmed** · kinds

When the base branch raised the version of a module after the run started, the system SHALL compare the version of the run with the version on the base at the time of submission, and SHALL flag the module when it is not higher.

- Code: `diloom/agent.py::versions_on_base`, `diloom/agent.py::upgrades_text`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_two_branches_raise_the_same_module`

#### Scenario: two branches raise the same module
- **GIVEN** a run that raised shop to 19.0.1.1.0, while another change merged into the base raised it to 19.0.1.1.0 too
- **WHEN** the run is submitted
- **THEN** the change request flags shop as its version not raised, naming 19.0.1.1.0 on the base

### Requirement: Specs apart are built in a second worktree
`agent.local.038` · **confirmed** · run

When the specs of a project are in a git repository of their own, the system SHALL start the run in a worktree of the code repository and a worktree of the specs repository, each on a branch of the same name started from its base branch (agent.spec_base for the specs, else their default branch), SHALL make the specs of the run name the code of the run rather than the developer's checkout, and SHALL give both worktrees to the assistant; the checks of the specs and the files and commits of the run cover both.

- Code: `diloom/agent.py::run`, `diloom/agent.py::default_base`, `diloom/agent.py::command_of`, `diloom/agent.py::prompt`, `diloom/agent.py::finish`, `diloom/agent.py::sign_commits`, `diloom/agent.py::spec_errors`, `diloom/agent.py::base_errors`, `diloom/agent.py::rework`, `diloom/agent.py::resume`
- Tests: `tests/test_agent.py::TestAgent.test_a_specs_repository_of_its_own`
- Roles: `role.developer`

#### Scenario: a specs repository of its own
- **GIVEN** a project whose specs repository names its code with code_root, and a ticket waiting
- **WHEN** the developer starts a run on the ticket
- **THEN** two worktrees exist on branches of the same name, the assistant may change both, and diloom run in the specs worktree reads the code of the code worktree

### Requirement: Specs apart are submitted as two linked change requests
`agent.local.039` · **confirmed** · submit

When a run on specs apart is submitted, the system SHALL push both branches and open a change request on the specs repository, then one on the code repository that closes the ticket, each naming the other; the built event names both. A run that did not change the specs SHALL open only the change request of the code.

- Code: `diloom/agent.py::submit`, `diloom/agent.py::specs_host`, `diloom/connectors.py::announced`, `diloom/connectors.py::NoCodeHost.other`, `diloom/connectors.py::NoTracker.changes`
- Tests: `tests/test_agent.py::TestAgent.test_both_changed`
- Roles: `role.developer`

#### Scenario: both changed
- **GIVEN** a run ready that committed to the code and to the specs
- **WHEN** it is submitted
- **THEN** the code change request closes the ticket and links the specs change request, which links it back, and the ticket reads both

### Requirement: A run on specs apart is discarded and closed as a whole
`agent.local.040` · **confirmed** · discard

When a run on specs apart is discarded, the system SHALL remove both worktrees and both branches; once submitted, the run SHALL be archived only when both of its change requests are merged or closed.

- Code: `diloom/agent.py::discard`, `diloom/agent.py::queue`, `diloom/agent.py::specs_open`, `diloom/agent.py::in_review`, `diloom/agent.py::close_delivered`, `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_one_merged_one_open`
- Roles: `role.developer`

#### Scenario: one merged, one open
- **GIVEN** a run submitted whose code change request is merged and whose specs change request is open
- **WHEN** the developer lists the queue
- **THEN** the run is not archived and is shown waiting for its specs change request

### Requirement: Specs whose code is closed are told so
`agent.local.041` · **confirmed** · discard

When the change request of the code of a run on specs apart is closed without being merged while the change request of its specs is open, the system SHALL say so on the change request of the specs, once, so that they are not merged alone.

- Code: `diloom/agent.py::queue`, `diloom/agent.py::code_closed`, `diloom/agent.py::tell_code_closed`, `diloom/agent.py::CODE_CLOSED`, `diloom/connectors.py::NoCodeHost.comment_change`, `diloom/connectors.py::GitHubHost.comment_change`, `diloom/connectors.py::GitLabHost.comment_change`, `diloom/connectors.py::BitbucketHost.comment_change`
- Tests: `tests/test_agent.py::TestAgent.test_the_code_closed`, `tests/test_connectors.py::TestTickets.test_a_change_request_commented`

#### Scenario: the code closed
- **GIVEN** a run submitted whose code change request is closed without merge and whose specs change request is open
- **WHEN** the developer lists the queue
- **THEN** the specs change request reads that its code was closed without merge, and the run is not archived

### Requirement: A submitted run forgets why it was held
`agent.local.042` · **confirmed** · submit

When a run held back (its specs had errors, or the code host refused it) is then submitted, the system SHALL clear the reason it was held, so that no tool shows it any more.

- Code: `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_held_then_submitted`

#### Scenario: held, then submitted
- **GIVEN** a run ready but not submitted because its specs had an error
- **WHEN** the developer fixes the specs and submits it
- **THEN** the run is submitted and has no reason left

### Requirement: A run whose code was closed says so
`agent.local.043` · **confirmed** · queue

The system SHALL show, on a run waiting for its specs change request whose code change request was closed without merge, that its code was closed, in the queue and therefore in the Builds view.

- Code: `diloom/agent.py::queue`, `diloom/agent.py::code_closed`, `diloom/agent.py::main`, `editors/vscode/src/runs.ts::withReview`, `editors/vscode/src/runs.ts::runLine`
- Tests: `tests/test_agent.py::TestAgent.test_the_code_closed_seen_by_the_developer`, `tests/test_vscode_builds.py::RunWhoseCodeWasClosed.test_the_code_closed_seen_by_the_developer`

#### Scenario: the code closed, seen by the developer
- **GIVEN** a run on specs apart whose code change request was closed without merge, its specs one open
- **WHEN** the developer lists the queue
- **THEN** the run reads that its code was closed, not only that it waits for its specs

### Requirement: The answer in JSON of watch is JSON only
`agent.local.044` · **confirmed** · watch

When diloom agent watch is asked to answer in JSON, the system SHALL write on its standard output the JSON answer only, and the lines that follow its work on the standard error.

- Code: `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_read_by_a_program`

#### Scenario: read by a program
- **GIVEN** two tickets waiting
- **WHEN** a program runs diloom agent watch --once --json and reads its output
- **THEN** the output parses as one JSON document listing both runs, and the lines of each build went to the standard error

### Requirement: watch answers in JSON when it fails
`agent.local.045` · **confirmed** · watch

When diloom agent watch is asked to answer in JSON and stops on an error of a tool, the system SHALL write on its standard output a JSON answer saying it failed, with the tool and the error, as the other agent commands do.

- Code: `diloom/agent.py::watch`, `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_the_tracker_out_of_reach`

#### Scenario: the tracker out of reach
- **GIVEN** a tracker that does not answer
- **WHEN** a program runs diloom agent watch --once --json
- **THEN** its output parses as JSON with ok false, the tool and the error

### Requirement: A run takes in its base before it is submitted
`agent.local.046` · **confirmed** · submit

When the base branch moved since a run started, the system SHALL merge the base into the branch of the run before submitting it, rebuilding the files diloom generates (the graph, the journeys played) instead of leaving them in conflict; a conflict on any other file SHALL leave the run ready, not submitted, naming the files.

- Code: `diloom/agent.py::submit`, `diloom/agent.py::take_in_base`, `diloom/agent.py::_merge_base`, `diloom/agent.py::_base_ref`, `diloom/agent.py::_played_of_both`, `diloom/agent.py::_refuse_conflicts`, `diloom/agent.py::base_errors`, `diloom/agent.py::upgrades`
- Tests: `tests/test_agent.py::TestAgent.test_the_graph_moved_on_the_base`, `tests/test_agent.py::TestAgent.test_a_conflict_on_another_file`

#### Scenario: the graph moved on the base
- **GIVEN** a run whose branch and base both changed openspec/graph.json
- **WHEN** it is submitted
- **THEN** the change request merges without conflict, its graph rebuilt from both

### Requirement: The rendered views are rebuilt when the base is taken in
`agent.local.047` · **confirmed** · submit

When the system merges the base into the branch of a run, it SHALL rebuild the views it renders from the specs (docs/) the same way as the graph, instead of leaving them in conflict.

- Code: `diloom/agent.py::take_in_base`, `diloom/agent.py::_merge_base`, `diloom/agent.py::_render_views`, `diloom/agent.py::_narrative_of_both`
- Tests: `tests/test_agent.py::TestAgent.test_the_views_moved_on_the_base`

#### Scenario: the views moved on the base
- **GIVEN** a project that commits the views diloom renders, changed on both sides
- **WHEN** a run is submitted
- **THEN** its change request merges without conflict, the views rebuilt from both

### Requirement: The views of a project without capabilities are rendered
`agent.local.048` · **confirmed** · submit

The system SHALL render the views of a project that has a product and roles but no capability yet, writing no capability page instead of stopping on an error.

- Code: `diloom/agent.py::_render_views`
- Tests: `tests/test_agent.py::TestAgent.test_a_new_project`

#### Scenario: a new project
- **GIVEN** a project with a product and two roles and no capability yet
- **WHEN** its views are rendered
- **THEN** the views are written without any capability page, and no error stops them

### Requirement: A merge finished by hand still rebuilds the generated files
`agent.local.049` · **confirmed** · submit

When the developer committed the merge of the base themselves, the system SHALL still rebuild the files it generates from both sides when the run is submitted.

- Code: `diloom/agent.py::take_in_base`, `diloom/agent.py::_taken_by_hand`, `diloom/agent.py::_generated`
- Tests: `tests/test_agent.py::TestAgent.test_merged_by_hand`

#### Scenario: merged by hand
- **GIVEN** a run whose developer merged its base and committed the merge, the graph as their side had it
- **WHEN** the run is submitted
- **THEN** the graph of the change request is rebuilt from the merged specs

### Requirement: A view that cannot be rendered again is told
`agent.local.050` · **confirmed** · submit

When the system cannot render the views again after taking in the base of a run, it SHALL say so on the run, naming the error, instead of submitting views left as one side wrote them.

- Code: `diloom/agent.py::take_in_base`, `diloom/agent.py::_render_views`, `diloom/agent.py::_refuse_render`, `diloom/agent.py::_undo_rebuild`
- Tests: `tests/test_agent.py::TestAgent.test_rendering_fails`

#### Scenario: rendering fails
- **GIVEN** a run taking in its base, and views that fail to render
- **WHEN** the run is submitted
- **THEN** the run says the views could not be rendered again, with the error, and is not submitted

### Requirement: A run held because its views cannot be rendered is told on the ticket
`agent.local.051` · **confirmed** · submit

When a run is not submitted because its views could not be rendered again, the system SHALL say so on the ticket, naming the error, as it does for a conflict with the base or an error of the specs.

- Code: `diloom/agent.py::_refuse_render`, `diloom/agent.py::take_in_base`
- Tests: `tests/test_agent.py::TestAgent.test_views_that_fail_to_render`

#### Scenario: Views that fail to render
- **GIVEN** a run whose views fail to render after the base is merged
- **WHEN** the developer submits it
- **THEN** the run stays ready and the ticket names the rendering error

### Requirement: The report counts the tokens of the run
`agent.local.052` · **confirmed** · report

The system SHALL record in the report of a run the tokens it used, input, output, cache read and cache write, summed over every model and every resumed session of the run, beside its cost, and SHALL state them in the report text.

- Code: `diloom/agent.py::report`, `diloom/agent.py::TOKENS`, `diloom/agent.py::_tokens`, `diloom/agent.py::summed`, `diloom/agent.py::finish`, `diloom/agent.py::report_text`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_resumed_once`

#### Scenario: A run resumed once
- **GIVEN** a run whose assistant was resumed once after a pause
- **WHEN** its report is written
- **THEN** the tokens and the cost cover both sessions and the report text states the total tokens

### Requirement: The time and the turns of a resumed run cover all its sessions
`agent.local.053` · **confirmed** · report

The system SHALL state in the report of a run the time it took and its turns summed over every resumed session of the run, as it does for its cost and its tokens.

- Code: `diloom/agent.py::summed`, `diloom/agent.py::finish`, `diloom/agent.py::report_text`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_resumed_once_time_and_turns`

#### Scenario: A run resumed once
- **GIVEN** a run of 10 minutes and 20 turns resumed for 5 minutes and 8 turns
- **WHEN** its report is written
- **THEN** it states 15 minutes and 28 turns

### Requirement: The cost of a run is signed in its comment
`agent.local.054` · **confirmed** · report

The system SHALL write, in the signed block of the comment the agent posts on the ticket when a run is built, failed or not submitted, the cost in USD and the tokens of the run.

- Code: `diloom/agent.py::cost_fields`, `diloom/agent.py::submit`, `diloom/agent.py::_say_failed`, `diloom/agent.py::_refuse_errors`, `diloom/agent.py::_refuse_conflicts`, `diloom/agent.py::_refuse_render`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_built_signs_its_cost`

#### Scenario: A run built
- **GIVEN** a run that cost 2.01 USD and 3.6 million tokens
- **WHEN** its comment is posted on the ticket
- **THEN** the signed block of the comment holds cost_usd 2.01 and the tokens of the run

### Requirement: A graph ignored by git is rebuilt, never staged
`agent.local.055` · **confirmed** · submit

When the base is merged into a run at its submission, the system SHALL rebuild the graph of the specs and SHALL stage it only when git tracks it.

- Code: `diloom/agent.py::take_in_base`, `diloom/agent.py::_tracked`, `diloom/agent.py::_ignored`
- Tests: `tests/test_agent.py::TestAgent.test_a_project_ignoring_its_graph`

#### Scenario: A project ignoring its graph
- **GIVEN** a spec project whose .gitignore holds openspec/graph.json, and a run held by its base
- **WHEN** the developer merges the base and submits the run
- **THEN** the run is submitted and the graph is not added to the commit

### Requirement: Each run writes its entry of the release notes
`agent.local.056` · **confirmed** · release notes

When the agent builds a ticket, it SHALL write an entry in the Unreleased section of the release notes of the product, drawn from the requirements the run adds or changes and written for the people who use the product, and SHALL commit it with the change request, so that the product review reads it with the rest. When the change request is submitted again, the entry of its ticket SHALL be kept as it is written, reworded on review or not, and never added twice.

- Code: `diloom/agent.py::write_release_notes`, `diloom/agent.py::requirements_of_run`, `diloom/agent.py::requirement_titles`, `diloom/agent.py::release_entry`, `diloom/agent.py::with_entry`, `diloom/agent.py::RELEASE_NOTES`, `diloom/agent.py::UNRELEASED`, `diloom/agent.py::_ticket_tag`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_run_adds_a_requirement`

#### Scenario: a run adds a requirement
- **GIVEN** a ticket asks for a new requirement
- **WHEN** the agent builds it and submits
- **THEN** the change request carries one new entry under Unreleased that names the change in plain words

#### Scenario: an entry reworded on review
- **GIVEN** the entry of a ticket was rewritten in French after the review asked for it
- **WHEN** the agent submits the ticket again
- **THEN** the entry stays as rewritten and is not added a second time

### Requirement: A release gathers the entries of the release notes under its version
`agent.local.057` · **confirmed** · release notes

When a version of the product is released, the system SHALL move the entries of the Unreleased section of the release notes under that version and its date, so that the release notes of a version list every change merged into it.

- Code: `diloom/agent.py::release`, `diloom/agent.py::released`, `diloom/agent.py::main`
- Tests: `tests/test_agent.py::TestAgent.test_release_of_a_version`

#### Scenario: release of a version
- **GIVEN** three entries under Unreleased
- **WHEN** version 1.4.0 is released
- **THEN** the three entries are listed under 1.4.0 with its date and Unreleased is empty

### Requirement: A change that touches a written guide is flagged with the guide
`agent.local.058` · **confirmed** · release notes

When a run changes a capability that a guide written by hand describes (a document under docs/ that the system does not render), the agent SHALL name that guide in its report and propose its update in the change request, instead of leaving the guide out of date.

- Code: `diloom/agent.py::written_guides`, `diloom/agent.py::describes`, `diloom/agent.py::guides_of_run`, `diloom/agent.py::guides_text`, `diloom/agent.py::guides_rule`, `diloom/agent.py::DOCS`, `diloom/agent.py::prompt`, `diloom/agent.py::submit`
- Tests: `tests/test_agent.py::TestAgent.test_a_written_guide_describes_the_changed_capability`, `tests/test_agent.py::TestAgent.test_a_written_guide_left_out_of_date`

#### Scenario: a written guide describes the changed capability
- **GIVEN** docs/installation.md describes the installer
- **WHEN** a run changes how the installer works
- **THEN** the report names docs/installation.md and the change request updates it

### Requirement: Each finding of a review is settled with the line read
`agent.local.059` · **proposed** · review

When an agent reviews the specs of a product, the system SHALL have it settle each finding it is given as applied, rejected or unsettled, applied and rejected with the code or spec location it read to decide, and SHALL record every finding with its outcome in the review; a finding settled without a location SHALL count as unsettled.

#### Scenario: a finding proved wrong
- **GIVEN** a review whose findings say a requirement has no test, while a test of another name verifies it
- **WHEN** the agent reviews the specs of the product
- **THEN** the finding is recorded rejected, with the path and line of that test, and nothing about it reaches the product owner

### Requirement: An absence is proposed only after the search is said
`agent.local.060` · **proposed** · review

When an agent proposes from what the specs or the code lack (a rule no spec states, a requirement no test verifies, a capability nobody calls), the system SHALL require the proposal to say what was searched and where, and SHALL hold back from the product owner a proposal of an absence that does not.

#### Scenario: an absence without its search
- **GIVEN** a review whose agent proposes that a rule has no requirement, without saying where it looked
- **WHEN** diloom reads the proposals of the review
- **THEN** that proposal is held back and listed for the developer as missing its search, and the other proposals reach the product owner

### Requirement: Entries of runs open together merge without conflict
`agent.local.061` · **proposed** · release notes

When two runs are submitted while neither is merged, the system SHALL let their change requests merge one after the other with both entries kept under Unreleased in the release notes, without a conflict to resolve by hand.

#### Scenario: two runs open together
- **GIVEN** two change requests of the agent each adding its entry under Unreleased
- **WHEN** the first is merged, then the second
- **THEN** the second merges without conflict and the release notes hold both entries

### Requirement: Show a review of the specs in the cockpit
`agent.local.062` · **proposed**

The cockpit could list the review tickets of a product (marked as a review of that product) apart from the build requests, with their proposals to accept or refuse.

### Requirement: The proposals of a review go on a ticket of their own
`agent.local.063` · **proposed**

When an agent's review of the specs of a product proposes something, the system SHALL open a ticket for that review, assigned to the developer who asked for it, and SHALL post the proposals on it; a review that proposes nothing SHALL open no ticket.

### Requirement: A run stopped before its end still counts what it spent
`agent.local.064` · **proposed**

When a run is stopped by its time limit or by the developer, the system SHALL sign in its failed comment the cost and the tokens of the sessions it knows, and say that the last one is not counted.

### Requirement: A ticket asking for a draft is answered with requirements
`agent.local.065` · **proposed** · need

When a ticket asks for the draft of a need, the agent SHALL answer it with one to five proposed requirements, each with its statement, an example and the capability of the product it belongs to, posted on the ticket as proposals for the owner, without changing the code nor the specs.

#### Scenario: a need drafted
- **GIVEN** a ticket asking for the draft of "Validate at once every requirement already built in a domain"
- **WHEN** the developer runs the agent on it
- **THEN** the ticket holds the proposed requirements with their examples and capabilities, and no change request is opened

### Requirement: A guide declares what it describes
`agent.local.066` · **proposed**

A guide written by hand MAY name, in a line of its own, the capabilities it describes; the agent SHALL then flag it for any run changing one of them, even when the guide names none of the files changed.

### Requirement: A ticket asking for tests changes no code
`agent.local.067` · **confirmed** · request kinds

When a ticket asks for the tests of built requirements, the system SHALL tell the assistant to write tests checking the scenarios of each requirement against the code as it is, and to change no code; a scenario the code does not meet is reported as a defect, not fixed.

- Code: `diloom/agent.py::WORK`, `diloom/agent.py::kind_of`, `diloom/agent.py::prompt`
- Tests: `tests/test_agent.py::TestAgent.test_a_scenario_the_code_does_not_meet`
- Roles: `role.developer`

#### Scenario: A scenario the code does not meet
- **GIVEN** a ticket asking for the tests of a requirement whose second scenario the code does not meet
- **WHEN** the agent writes its tests
- **THEN** the test of that scenario is marked as expected to fail, and the report names the defect

### Requirement: The agent drafts what a ticket asks to draft
`agent.local.068` · **confirmed** · work kinds

When a ticket asks for a draft (kind draft): a need described in its owner's words, or the rewording of a requirement, the agent SHALL read the specs of the product, write the draft in the form the ticket gives, and post it on the ticket, signed, changing no code and no specs and opening no change request.

- Code: `diloom/agent.py::WORK`, `diloom/agent.py::draft`, `diloom/agent.py::draft_prompt`, `diloom/connectors.py::EVENTS`
- Tests: `tests/test_agent.py::TestAgent.test_a_rewording_drafted_by_the_agent`
- Roles: `role.developer`

#### Scenario: A rewording drafted by the agent
- **GIVEN** a ticket of kind draft asking to reword "Ambiguous ISIN returns the first candidate" as "an ambiguous ISIN must not pick a contract, it must be reported"
- **WHEN** the agent runs on it
- **THEN** a comment on the ticket gives its new title, statement and examples in the form of the ticket, and no branch, commit or change request is made
