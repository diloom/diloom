---
id: cap.vscode.builds
type: capability
module: vscode
title: "Builds view: let the agent build a ticket, review, submit"
description: "The Builds view of the extension lists the tickets waiting for a build and the runs of the local agent; the developer starts a run, follows it, reviews what the agent did and submits or discards it."
status: draft
scope:
  in: ["the Builds view", "starting and following a run", "reviewing a run", "submitting or discarding it", "the automatic mode", "the agent settings"]
  out: ["what a run does (cap.agent.local)", "the tickets and change requests themselves (cap.connectors.tickets)"]
---
# Builds view: let the agent build a ticket, review, submit

## Purpose

The developer stays in the editor: they see what product owners asked to build,
hand a ticket to their assistant, keep working while it builds in a worktree of
its own, then read its changes like any diff and decide. The extension only
shows and asks; `diloom agent` does the work.

## Requirements

### Requirement: The view lists the tickets waiting and the runs
`vscode.builds.001` · **confirmed** · view

The system SHALL show, per spec project, the tickets waiting for a build and the runs of the agent with their state, refreshed when a run changes.

- Code: `editors/vscode/src/builds.ts::BuildsTree.getChildren`, `editors/vscode/src/builds.ts::BuildsTree.ofProject`, `editors/vscode/src/builds.ts::BuildsTree.getTreeItem`, `editors/vscode/src/builds.ts::BuildsTree.listing`, `editors/vscode/src/builds.ts::BuildsTree.refresh`, `editors/vscode/src/runs.ts::projectLines`, `editors/vscode/src/runs.ts::groupLine`
- Tests: `tests/test_vscode_builds.py::ViewListsTheTicketsWaitingAndTheRuns.test_one_waiting_one_ready`, `tests/test_vscode_builds.py::ViewListsTheTicketsWaitingAndTheRuns.test_no_tracker`, `tests/test_vscode_auto.py::TheViewRefreshed.test_an_answer_asked_before_the_end`, `tests/test_vscode_auto.py::TheViewRefreshed.test_a_line_stays_there_to_be_clicked`, `tests/test_vscode_auto.py::TheViewRefreshed.test_a_view_never_opened`
- Roles: `role.developer`

#### Scenario: One waiting, one ready
- **GIVEN** a project with one ticket waiting and one run ready for review
- **WHEN** the developer opens the Builds view
- **THEN** they see the ticket under Waiting and the run under Runs, marked ready for review

#### Scenario: No tracker
- **GIVEN** a project with no tracker
- **WHEN** the developer opens the Builds view
- **THEN** it says that no tracker is plugged and how to plug one

#### Scenario: A line clicked while the view refreshes
- **GIVEN** the Builds view open, its lines being read again
- **WHEN** the developer clicks an action of a run
- **THEN** the action is done on that run

#### Scenario: A run ended while the view was read
- **GIVEN** the Builds view reading a run in progress
- **WHEN** the run ends before the answer comes
- **THEN** the view shows the run ended

### Requirement: A run is started from a ticket and followed
`vscode.builds.002` · **assumed** · run

When the developer asks the agent to build a ticket, the system SHALL start the run in the background, show its progress in the status bar and its output in an output channel, and tell when it ends and how.

- Code: `editors/vscode/src/builds.ts::BuildsTree.build`, `editors/vscode/src/builds.ts::BuildsTree.readLog`, `editors/vscode/src/builds.ts::BuildsTree.follow`
- Roles: `role.developer`

#### Scenario: Built in the background
- **GIVEN** a ticket waiting
- **WHEN** the developer chooses "Build with the agent"
- **THEN** the status bar says the agent is building it
- **AND** a notification tells when it is ready for review

### Requirement: A run is reviewed as a diff
`vscode.builds.003` · **assumed** · review

When the developer reviews a run, the system SHALL show the assistant's summary and offer each changed file as a diff against the base of the run.

- Code: `editors/vscode/src/builds.ts::BuildsTree.review`, `editors/vscode/src/builds.ts::BuildsTree.diff`
- Roles: `role.developer`

#### Scenario: Two files
- **GIVEN** a run that changed the code and its test
- **WHEN** the developer reviews it
- **THEN** they read the summary and open each of the two files as a diff

### Requirement: A run is submitted or discarded from the view
`vscode.builds.004` · **assumed** · decide

The system SHALL let the developer submit a run ready for review, then open its change request, or discard a run after confirming.

- Code: `editors/vscode/src/builds.ts::BuildsTree.submit`, `editors/vscode/src/builds.ts::BuildsTree.discard`
- Roles: `role.developer`

#### Scenario: Submitted
- **GIVEN** a run ready for review
- **WHEN** the developer submits it
- **THEN** they are told its change request was opened, with a link to it

### Requirement: The automatic mode takes the next ticket
`vscode.builds.005` · **confirmed** · auto

While the automatic mode is on, the system SHALL, whenever no run is in progress, resume a run whose question was answered or else start a run on the oldest ticket waiting, checking at the interval set.

- Code: `editors/vscode/src/builds.ts::BuildsTree.tick`, `editors/vscode/src/builds.ts::BuildsTree.schedule`
- Tests: `tests/test_vscode_auto.py::TheAutomaticMode.test_the_next_ticket_is_taken`
- Roles: `role.developer`

#### Scenario: An answer came
- **GIVEN** the automatic mode on and a run whose question was answered on the ticket
- **WHEN** the interval passes
- **THEN** the run resumes before any new ticket is built

#### Scenario: Off by default
- **GIVEN** a new installation
- **WHEN** tickets wait
- **THEN** no run starts until the developer asks or turns the automatic mode on

### Requirement: The agent is set in the editor
`vscode.builds.006` · **confirmed** · settings

The system SHALL let the developer set the assistant command, the time limit of a run and the automatic mode, and pass them to each run.

- Code: `editors/vscode/src/builds.ts::BuildsTree.build`, `editors/vscode/src/builds.ts::settings`
- Tests: `tests/test_vscode_auto.py::TheAutomaticMode.test_the_agent_is_set_in_the_editor`
- Roles: `role.developer`

#### Scenario: Another assistant
- **GIVEN** the setting diloom.agent.command set to another assistant
- **WHEN** a run starts
- **THEN** that command builds the ticket

### Requirement: A submitted run shows its change request
`vscode.builds.007` · **confirmed** · review

The system SHALL show, on the line of a submitted run in the Builds view, its change request by its reference on the code host (!9 on GitLab, #9 on GitHub, Gitea or Bitbucket) before its state, so that a narrow side bar still shows it, and SHALL open the change request in the browser from that line.

- Code: `editors/vscode/src/runs.ts::changeRef`, `editors/vscode/src/runs.ts::runLine`, `editors/vscode/src/builds.ts::BuildsTree.getTreeItem`, `editors/vscode/src/builds.ts::BuildsTree.openChange`
- Tests: `tests/test_vscode_builds.py::SubmittedRunShowsItsChangeRequest.test_submitted_on_gitlab`, `tests/test_vscode_builds.py::SubmittedRunShowsItsChangeRequest.test_references_by_code_host`

#### Scenario: submitted on GitLab
- **GIVEN** a run submitted whose change request is merge request 9 on GitLab, in a narrow side bar
- **WHEN** the developer looks at the Builds view
- **THEN** the line of the run reads !9 · submitted, the reference first, and its action opens the merge request

### Requirement: The report of a run opens read-only
`vscode.builds.008` · **confirmed** · review

The system SHALL open the report of a run (state, reports, commits, files) as a read-only document named after the run, which closes without asking to be saved.

- Code: `editors/vscode/src/runs.ts::runReport`, `editors/vscode/src/builds.ts::ReportContent`, `editors/vscode/src/builds.ts::BuildsTree.review`
- Tests: `tests/test_vscode_builds.py::ReportOfARunOpensReadOnly.test_closing_the_report`

#### Scenario: closing the report
- **GIVEN** a run ready for review
- **WHEN** the developer opens its report, then closes it
- **THEN** the report is titled after the run and closes without asking to save it

### Requirement: The spec changes of a run open as diffs
`vscode.builds.009` · **confirmed** · review

When the specs of a project are in a repository of their own, the system SHALL open a file of the specs changed by a run as a diff against the base of the specs, as it does for a file of the code.

- Code: `editors/vscode/src/runs.ts::diffSides`, `editors/vscode/src/builds.ts::BuildsTree.diff`
- Tests: `tests/test_vscode_builds.py::SpecChangesOpenAsDiffs.test_a_spec_file_changed`

#### Scenario: a spec file changed
- **GIVEN** a run on specs apart that changed specs:openspec/specs/shop/spec.md
- **WHEN** the developer picks that file in the review of the run
- **THEN** it opens as a diff between the base of the specs and the specs worktree of the run

### Requirement: The report of a submitted run names its change request
`vscode.builds.010` · **confirmed** · review

The system SHALL show, in the report of a submitted run, its change request by its reference on the code host, linked to it.

- Code: `editors/vscode/src/runs.ts::runReport`, `editors/vscode/src/runs.ts::changeRef`
- Tests: `tests/test_vscode_builds.py::ReportOfASubmittedRunNamesItsChangeRequest.test_the_report_of_a_submitted_run`

#### Scenario: the report of a submitted run
- **GIVEN** a run submitted whose change request is merge request 9 on GitLab
- **WHEN** the developer opens its report
- **THEN** the report reads its change request as !9, linked to the merge request

### Requirement: The report names the specs change request too
`vscode.builds.011` · **confirmed** · review

The system SHALL show, in the report of a submitted run on specs apart, the change request of its specs by its reference on the code host, linked to it, beside the one of its code.

- Code: `editors/vscode/src/runs.ts::runReport`, `editors/vscode/src/runs.ts::changeRef`
- Tests: `tests/test_vscode_builds.py::ReportNamesTheSpecsChangeRequestToo.test_two_change_requests`

#### Scenario: two change requests
- **GIVEN** a run on specs apart submitted as merge requests 9 (code) and 4 (specs)
- **WHEN** the developer opens its report
- **THEN** the report reads !9 for the code and !4 for the specs, each linked

### Requirement: The line of a run on specs apart names both change requests
`vscode.builds.012` · **confirmed** · review

The system SHALL show, on the line of a submitted run on specs apart, the reference of the change request of its specs after the one of its code (!9 !4 · submitted), and SHALL offer to open either from that line.

- Code: `editors/vscode/src/runs.ts::runLine`, `editors/vscode/src/builds.ts::BuildsTree.openChange`
- Tests: `tests/test_vscode_builds.py::LineOfARunOnSpecsApartNamesBothChangeRequests.test_two_change_requests_on_the_line`

#### Scenario: two change requests on the line
- **GIVEN** a run on specs apart submitted as merge requests 9 (code) and 4 (specs)
- **WHEN** the developer looks at the Builds view, then opens the specs one from the line
- **THEN** the line reads !9 !4 · submitted, and merge request 4 opens

### Requirement: A run held by its base says so on its line
`vscode.builds.013` · **confirmed** · review

The system SHALL show, on the line of a run held back because its base conflicts with it, that it waits for a merge of its base, naming the files in its tooltip.

- Code: `editors/vscode/src/runs.ts::runLine`, `diloom/agent.py::_refuse_conflicts`, `diloom/agent.py::submit`
- Tests: `tests/test_vscode_builds.py::RunHeldByItsBaseSaysSoOnItsLine.test_held_by_its_base`

#### Scenario: held by its base
- **GIVEN** a run ready but not submitted because shop/orders.py conflicts with its base
- **WHEN** the developer looks at the Builds view
- **THEN** the line reads that the run waits for a merge of its base, and its tooltip names shop/orders.py

### Requirement: A held run merges its base from its line
`vscode.builds.014` · **confirmed** · review

The system SHALL offer, on the line of a run that waits for a merge of its base, to merge the base in its worktree and open the files in conflict, so that the developer resolves them and submits the run again.

- Code: `editors/vscode/src/builds.ts::BuildsTree.mergeBase`, `editors/vscode/src/builds.ts::BuildsTree.getTreeItem`, `editors/vscode/src/runs.ts::mergedBase`, `diloom/agent.py::merge_base`, `diloom/agent.py::_merging`, `diloom/agent.py::_merge_base`, `diloom/agent.py::take_in_base`, `diloom/agent.py::main`
- Tests: `tests/test_vscode_builds.py::HeldRunMergesItsBaseFromItsLine.test_resolving_the_conflict`, `tests/test_agent.py::TestAgent.test_resolving_the_conflict`

#### Scenario: resolving the conflict
- **GIVEN** a run held because shop/orders.py conflicts with its base
- **WHEN** the developer picks Merge the base on its line
- **THEN** the worktree of the run has the base merged and shop/orders.py opens with its conflict

### Requirement: A switch turns the automatic mode on and off
`vscode.builds.015` · **confirmed** · auto

The system SHALL offer, in the toolbar of the Builds view, a switch that turns the automatic mode on or off for every window, showing the action that changes the current mode, and SHALL look for a ticket to build as soon as the mode is turned on.

- Code: `editors/vscode/src/builds.ts::BuildsTree.setAuto`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_builds.py::SwitchTurnsTheAutomaticModeOnAndOff.test_turning_it_on`
- Roles: `role.developer`

#### Scenario: turning it on
- **GIVEN** the automatic mode off and two tickets waiting
- **WHEN** the developer picks the switch in the toolbar of the Builds view
- **THEN** the mode is on in every window, the toolbar offers to turn it off, and the agent starts on the oldest ticket without waiting for the interval
