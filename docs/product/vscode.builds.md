# Builds view: let the agent build a ticket, review, submit

The Builds view of the extension lists the tickets waiting for a build and the runs of the local agent; the developer starts a run, follows it, reviews what the agent did and submits or discards it.

Module `vscode` · capability `cap.vscode.builds` · status draft

**In scope:** the Builds view; starting and following a run; reviewing a run; submitting or discarding it; the automatic mode; the agent settings.

**Out of scope:** what a run does (cap.agent.local); the tickets and change requests themselves (cap.connectors.tickets).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [The view lists the tickets waiting and the runs](#vscodebuilds001) `vscode.builds.001` | confirmed | up to date | 2 | played |
| [A run is started from a ticket and followed](#vscodebuilds002) `vscode.builds.002` | assumed | up to date | 0 | played |
| [A run is reviewed as a diff](#vscodebuilds003) `vscode.builds.003` | assumed | up to date | 0 | played |
| [A run is submitted or discarded from the view](#vscodebuilds004) `vscode.builds.004` | assumed | up to date | 0 | played |
| [The automatic mode takes the next ticket](#vscodebuilds005) `vscode.builds.005` | confirmed | up to date | 1 | passed |
| [The agent is set in the editor](#vscodebuilds006) `vscode.builds.006` | confirmed | up to date | 1 | passed |
| [A submitted run shows its change request](#vscodebuilds007) `vscode.builds.007` | confirmed | up to date | 2 | passed |
| [The report of a run opens read-only](#vscodebuilds008) `vscode.builds.008` | confirmed | up to date | 1 | passed |
| [The spec changes of a run open as diffs](#vscodebuilds009) `vscode.builds.009` | confirmed | up to date | 1 | passed |
| [The report of a submitted run names its change request](#vscodebuilds010) `vscode.builds.010` | confirmed | up to date | 1 | passed |
| [The report names the specs change request too](#vscodebuilds011) `vscode.builds.011` | confirmed | up to date | 1 | passed |
| [The line of a run on specs apart names both change requests](#vscodebuilds012) `vscode.builds.012` | confirmed | up to date | 1 | passed |
| [A run held by its base says so on its line](#vscodebuilds013) `vscode.builds.013` | confirmed | up to date | 1 | passed |
| [A held run merges its base from its line](#vscodebuilds014) `vscode.builds.014` | confirmed | up to date | 2 | anchored |
| [A switch turns the automatic mode on and off](#vscodebuilds015) `vscode.builds.015` | confirmed | up to date | 1 | anchored |

## The view lists the tickets waiting and the runs
<a id="vscodebuilds001"></a>

`vscode.builds.001` · confirmed · up to date · view

The system SHALL show, per spec project, the tickets waiting for a build and the runs of the agent with their state, refreshed when a run changes.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — One waiting, one ready**
- *GIVEN* a project with one ticket waiting and one run ready for review
- *WHEN* the developer opens the Builds view
- *THEN* they see the ticket under Waiting and the run under Runs, marked ready for review

**Scenario — No tracker**
- *GIVEN* a project with no tracker
- *WHEN* the developer opens the Builds view
- *THEN* it says that no tracker is plugged and how to plug one

<details><summary>Code and tests (8)</summary>

- code [`BuildsTree.getChildren`](../../editors/vscode/src/builds.ts#L127-L142)
- code [`BuildsTree.ofProject`](../../editors/vscode/src/builds.ts#L144-L146)
- code [`BuildsTree.getTreeItem`](../../editors/vscode/src/builds.ts#L148-L202)
- code [`BuildsTree.listing`](../../editors/vscode/src/builds.ts#L111-L125)
- code [`projectLines`](../../editors/vscode/src/runs.ts#L46-L53)
- code [`groupLine`](../../editors/vscode/src/runs.ts#L56-L61)
- test [`ViewListsTheTicketsWaitingAndTheRuns.test_one_waiting_one_ready`](../../tests/test_vscode_builds.py#L44-L68)
- test [`ViewListsTheTicketsWaitingAndTheRuns.test_no_tracker`](../../tests/test_vscode_builds.py#L70-L80)

</details>

## A run is started from a ticket and followed
<a id="vscodebuilds002"></a>

`vscode.builds.002` · assumed · up to date · run

When the developer asks the agent to build a ticket, the system SHALL start the run in the background, show its progress in the status bar and its output in an output channel, and tell when it ends and how.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Built in the background**
- *GIVEN* a ticket waiting
- *WHEN* the developer chooses "Build with the agent"
- *THEN* the status bar says the agent is building it
- *AND* a notification tells when it is ready for review

<details><summary>Code and tests (3)</summary>

- code [`BuildsTree.build`](../../editors/vscode/src/builds.ts#L207-L269)
- code [`BuildsTree.readLog`](../../editors/vscode/src/builds.ts#L273-L285)
- code [`BuildsTree.follow`](../../editors/vscode/src/builds.ts#L287-L290)

</details>

## A run is reviewed as a diff
<a id="vscodebuilds003"></a>

`vscode.builds.003` · assumed · up to date · review

When the developer reviews a run, the system SHALL show the assistant's summary and offer each changed file as a diff against the base of the run.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Two files**
- *GIVEN* a run that changed the code and its test
- *WHEN* the developer reviews it
- *THEN* they read the summary and open each of the two files as a diff

<details><summary>Code and tests (2)</summary>

- code [`BuildsTree.review`](../../editors/vscode/src/builds.ts#L295-L305)
- code [`BuildsTree.diff`](../../editors/vscode/src/builds.ts#L310-L316)

</details>

## A run is submitted or discarded from the view
<a id="vscodebuilds004"></a>

`vscode.builds.004` · assumed · up to date · decide

The system SHALL let the developer submit a run ready for review, then open its change request, or discard a run after confirming.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Submitted**
- *GIVEN* a run ready for review
- *WHEN* the developer submits it
- *THEN* they are told its change request was opened, with a link to it

<details><summary>Code and tests (2)</summary>

- code [`BuildsTree.submit`](../../editors/vscode/src/builds.ts#L319-L340)
- code [`BuildsTree.discard`](../../editors/vscode/src/builds.ts#L361-L374)

</details>

## The automatic mode takes the next ticket
<a id="vscodebuilds005"></a>

`vscode.builds.005` · confirmed · up to date · auto

While the automatic mode is on, the system SHALL, whenever no run is in progress, resume a run whose question was answered or else start a run on the oldest ticket waiting, checking at the interval set.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — An answer came**
- *GIVEN* the automatic mode on and a run whose question was answered on the ticket
- *WHEN* the interval passes
- *THEN* the run resumes before any new ticket is built

**Scenario — Off by default**
- *GIVEN* a new installation
- *WHEN* tickets wait
- *THEN* no run starts until the developer asks or turns the automatic mode on

<details><summary>Code and tests (3)</summary>

- code [`BuildsTree.tick`](../../editors/vscode/src/builds.ts#L410-L420)
- code [`BuildsTree.schedule`](../../editors/vscode/src/builds.ts#L402-L406)
- test [`TheAutomaticMode.test_the_next_ticket_is_taken`](../../tests/test_vscode_auto.py#L90-L130)

</details>

## The agent is set in the editor
<a id="vscodebuilds006"></a>

`vscode.builds.006` · confirmed · up to date · settings

The system SHALL let the developer set the assistant command, the time limit of a run and the automatic mode, and pass them to each run.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Another assistant**
- *GIVEN* the setting diloom.agent.command set to another assistant
- *WHEN* a run starts
- *THEN* that command builds the ticket

<details><summary>Code and tests (3)</summary>

- code [`BuildsTree.build`](../../editors/vscode/src/builds.ts#L207-L269)
- code [`settings`](../../editors/vscode/src/builds.ts#L25-L33)
- test [`TheAutomaticMode.test_the_agent_is_set_in_the_editor`](../../tests/test_vscode_auto.py#L132-L149)

</details>

## A submitted run shows its change request
<a id="vscodebuilds007"></a>

`vscode.builds.007` · confirmed · up to date · review

The system SHALL show, on the line of a submitted run in the Builds view, its change request by its reference on the code host (!9 on GitLab, #9 on GitHub, Gitea or Bitbucket) before its state, so that a narrow side bar still shows it, and SHALL open the change request in the browser from that line.

Proof: its tests passed on 2026-12-31.

**Scenario — submitted on GitLab**
- *GIVEN* a run submitted whose change request is merge request 9 on GitLab, in a narrow side bar
- *WHEN* the developer looks at the Builds view
- *THEN* the line of the run reads !9 · submitted, the reference first, and its action opens the merge request

<details><summary>Code and tests (6)</summary>

- code [`changeRef`](../../editors/vscode/src/runs.ts#L68-L72)
- code [`runLine`](../../editors/vscode/src/runs.ts#L81-L106)
- code [`BuildsTree.getTreeItem`](../../editors/vscode/src/builds.ts#L148-L202)
- code [`BuildsTree.openChange`](../../editors/vscode/src/builds.ts#L378-L385)
- test [`SubmittedRunShowsItsChangeRequest.test_submitted_on_gitlab`](../../tests/test_vscode_builds.py#L87-L96)
- test [`SubmittedRunShowsItsChangeRequest.test_references_by_code_host`](../../tests/test_vscode_builds.py#L98-L104)

</details>

## The report of a run opens read-only
<a id="vscodebuilds008"></a>

`vscode.builds.008` · confirmed · up to date · review

The system SHALL open the report of a run (state, reports, commits, files) as a read-only document named after the run, which closes without asking to be saved.

Proof: its tests passed on 2026-12-31.

**Scenario — closing the report**
- *GIVEN* a run ready for review
- *WHEN* the developer opens its report, then closes it
- *THEN* the report is titled after the run and closes without asking to save it

<details><summary>Code and tests (4)</summary>

- code [`runReport`](../../editors/vscode/src/runs.ts#L137-L154)
- code [`ReportContent`](../../editors/vscode/src/builds.ts#L49-L63)
- code [`BuildsTree.review`](../../editors/vscode/src/builds.ts#L295-L305)
- test [`ReportOfARunOpensReadOnly.test_closing_the_report`](../../tests/test_vscode_builds.py#L117-L127)

</details>

## The spec changes of a run open as diffs
<a id="vscodebuilds009"></a>

`vscode.builds.009` · confirmed · up to date · review

When the specs of a project are in a repository of their own, the system SHALL open a file of the specs changed by a run as a diff against the base of the specs, as it does for a file of the code.

Proof: its tests passed on 2026-12-31.

**Scenario — a spec file changed**
- *GIVEN* a run on specs apart that changed specs:openspec/specs/shop/spec.md
- *WHEN* the developer picks that file in the review of the run
- *THEN* it opens as a diff between the base of the specs and the specs worktree of the run

<details><summary>Code and tests (3)</summary>

- code [`diffSides`](../../editors/vscode/src/runs.ts#L128-L133)
- code [`BuildsTree.diff`](../../editors/vscode/src/builds.ts#L310-L316)
- test [`SpecChangesOpenAsDiffs.test_a_spec_file_changed`](../../tests/test_vscode_builds.py#L194-L204)

</details>

## The report of a submitted run names its change request
<a id="vscodebuilds010"></a>

`vscode.builds.010` · confirmed · up to date · review

The system SHALL show, in the report of a submitted run, its change request by its reference on the code host, linked to it.

Proof: its tests passed on 2026-12-31.

**Scenario — the report of a submitted run**
- *GIVEN* a run submitted whose change request is merge request 9 on GitLab
- *WHEN* the developer opens its report
- *THEN* the report reads its change request as !9, linked to the merge request

<details><summary>Code and tests (3)</summary>

- code [`runReport`](../../editors/vscode/src/runs.ts#L137-L154)
- code [`changeRef`](../../editors/vscode/src/runs.ts#L68-L72)
- test [`ReportOfASubmittedRunNamesItsChangeRequest.test_the_report_of_a_submitted_run`](../../tests/test_vscode_builds.py#L137-L141)

</details>

## The report names the specs change request too
<a id="vscodebuilds011"></a>

`vscode.builds.011` · confirmed · up to date · review

The system SHALL show, in the report of a submitted run on specs apart, the change request of its specs by its reference on the code host, linked to it, beside the one of its code.

Proof: its tests passed on 2026-12-31.

**Scenario — two change requests**
- *GIVEN* a run on specs apart submitted as merge requests 9 (code) and 4 (specs)
- *WHEN* the developer opens its report
- *THEN* the report reads !9 for the code and !4 for the specs, each linked

<details><summary>Code and tests (3)</summary>

- code [`runReport`](../../editors/vscode/src/runs.ts#L137-L154)
- code [`changeRef`](../../editors/vscode/src/runs.ts#L68-L72)
- test [`ReportNamesTheSpecsChangeRequestToo.test_two_change_requests`](../../tests/test_vscode_builds.py#L148-L157)

</details>

## The line of a run on specs apart names both change requests
<a id="vscodebuilds012"></a>

`vscode.builds.012` · confirmed · up to date · review

The system SHALL show, on the line of a submitted run on specs apart, the reference of the change request of its specs after the one of its code (!9 !4 · submitted), and SHALL offer to open either from that line.

Proof: its tests passed on 2026-12-31.

**Scenario — two change requests on the line**
- *GIVEN* a run on specs apart submitted as merge requests 9 (code) and 4 (specs)
- *WHEN* the developer looks at the Builds view, then opens the specs one from the line
- *THEN* the line reads !9 !4 · submitted, and merge request 4 opens

<details><summary>Code and tests (3)</summary>

- code [`runLine`](../../editors/vscode/src/runs.ts#L81-L106)
- code [`BuildsTree.openChange`](../../editors/vscode/src/builds.ts#L378-L385)
- test [`LineOfARunOnSpecsApartNamesBothChangeRequests.test_two_change_requests_on_the_line`](../../tests/test_vscode_builds.py#L164-L184)

</details>

## A run held by its base says so on its line
<a id="vscodebuilds013"></a>

`vscode.builds.013` · confirmed · up to date · review

The system SHALL show, on the line of a run held back because its base conflicts with it, that it waits for a merge of its base, naming the files in its tooltip.

Proof: its tests passed on 2026-12-31.

**Scenario — held by its base**
- *GIVEN* a run ready but not submitted because shop/orders.py conflicts with its base
- *WHEN* the developer looks at the Builds view
- *THEN* the line reads that the run waits for a merge of its base, and its tooltip names shop/orders.py

<details><summary>Code and tests (4)</summary>

- code [`runLine`](../../editors/vscode/src/runs.ts#L81-L106)
- code [`_refuse_conflicts`](../../diloom/agent.py#L1350-L1365)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`RunHeldByItsBaseSaysSoOnItsLine.test_held_by_its_base`](../../tests/test_vscode_builds.py#L230-L240)

</details>

## A held run merges its base from its line
<a id="vscodebuilds014"></a>

`vscode.builds.014` · confirmed · up to date · review

The system SHALL offer, on the line of a run that waits for a merge of its base, to merge the base in its worktree and open the files in conflict, so that the developer resolves them and submits the run again.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — resolving the conflict**
- *GIVEN* a run held because shop/orders.py conflicts with its base
- *WHEN* the developer picks Merge the base on its line
- *THEN* the worktree of the run has the base merged and shop/orders.py opens with its conflict

<details><summary>Code and tests (10)</summary>

- code [`BuildsTree.mergeBase`](../../editors/vscode/src/builds.ts#L344-L359)
- code [`BuildsTree.getTreeItem`](../../editors/vscode/src/builds.ts#L148-L202)
- code [`mergedBase`](../../editors/vscode/src/runs.ts#L113-L122)
- code [`merge_base`](../../diloom/agent.py#L1327-L1347)
- code [`_merging`](../../diloom/agent.py#L1322-L1324)
- code [`_merge_base`](../../diloom/agent.py#L1172-L1201)
- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`HeldRunMergesItsBaseFromItsLine.test_resolving_the_conflict`](../../tests/test_vscode_builds.py#L256-L285)
- test [`TestAgent.test_resolving_the_conflict`](../../tests/test_agent.py#L1523-L1567)

</details>

## A switch turns the automatic mode on and off
<a id="vscodebuilds015"></a>

`vscode.builds.015` · confirmed · up to date · auto

The system SHALL offer, in the toolbar of the Builds view, a switch that turns the automatic mode on or off for every window, showing the action that changes the current mode, and SHALL look for a ticket to build as soon as the mode is turned on.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — turning it on**
- *GIVEN* the automatic mode off and two tickets waiting
- *WHEN* the developer picks the switch in the toolbar of the Builds view
- *THEN* the mode is on in every window, the toolbar offers to turn it off, and the agent starts on the oldest ticket without waiting for the interval

<details><summary>Code and tests (3)</summary>

- code [`BuildsTree.setAuto`](../../editors/vscode/src/builds.ts#L396-L400)
- code [`activate`](../../editors/vscode/src/extension.ts#L341-L999)
- test [`SwitchTurnsTheAutomaticModeOnAndOff.test_turning_it_on`](../../tests/test_vscode_builds.py#L295-L307)

</details>


---

<!-- sources: cap.vscode.builds, vscode.builds.001, vscode.builds.002, vscode.builds.003, vscode.builds.004, vscode.builds.005, vscode.builds.006, vscode.builds.007, vscode.builds.008, vscode.builds.009, vscode.builds.010, vscode.builds.011, vscode.builds.012, vscode.builds.013, vscode.builds.014, vscode.builds.015 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
