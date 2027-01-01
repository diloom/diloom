# An agent builds a ticket on the developer's machine

The coding assistant of the developer, run by diloom in its own worktree with the developer's own session, builds a ticket of the tracker; the developer reviews what it did and submits it, or discards it.

Module `agent` · capability `cap.agent.local` · status draft

**In scope:** the tickets waiting for a build; a run of the assistant on one ticket, in its own worktree; what the assistant may do during a run; questions, time limit and failures; submitting a run as a change request, or discarding it.

**Out of scope:** opening and following the ticket (cap.connectors.tickets, Diloom Cockpit); what the assistant writes and how (the diloom-build skill); the editor's view of the runs (cap.vscode.builds); an agent running in the CI with an API key (a later step).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [The tickets waiting for a build are listed](#agentlocal001) `agent.local.001` | confirmed | up to date | 5 | played |
| [A run takes the ticket in the developer's name](#agentlocal002) `agent.local.002` | confirmed | up to date | 3 | played |
| [A run works in a worktree of its own](#agentlocal003) `agent.local.003` | confirmed | up to date | 1 | played |
| [The assistant runs with the developer's session and limited tools](#agentlocal004) `agent.local.004` | confirmed | up to date | 2 | played |
| [A run ends ready for review, never pushed](#agentlocal005) `agent.local.005` | confirmed | up to date | 1 | played |
| [A question stops the run and goes to the ticket](#agentlocal006) `agent.local.006` | confirmed | up to date | 2 | played |
| [A run failing or too long says why](#agentlocal007) `agent.local.007` | confirmed | up to date | 2 | passed |
| [One run at a time per repository](#agentlocal008) `agent.local.008` | confirmed | up to date | 1 | passed |
| [A run submitted becomes the change request](#agentlocal009) `agent.local.009` | confirmed | up to date | 4 | played |
| [A run discarded gives the ticket back](#agentlocal010) `agent.local.010` | confirmed | up to date | 3 | played |
| [The runs are listed for tools](#agentlocal011) `agent.local.011` | confirmed | up to date | 1 | played |
| [Specs apart from the code must be a repository](#agentlocal012) `agent.local.012` | confirmed | up to date | 1 | anchored |
| [The agent signs what it says on the ticket](#agentlocal013) `agent.local.013` | assumed | up to date | 4 | passed |
| [An answer resumes the run](#agentlocal014) `agent.local.014` | assumed | up to date | 1 | passed |
| [The answered tickets come first](#agentlocal015) `agent.local.015` | assumed | up to date | 1 | passed |
| [A run ready may be submitted at once](#agentlocal016) `agent.local.016` | assumed | up to date | 2 | passed |
| [An agent listens to the tickets](#agentlocal017) `agent.local.017` | assumed | up to date | 2 | passed |
| [A ticket says what kind of work it asks](#agentlocal018) `agent.local.018` | confirmed | up to date | 3 | passed |
| [The base branch is a setting of the project](#agentlocal019) `agent.local.019` | assumed | up to date | 1 | passed |
| [Two reports, for two reviews](#agentlocal020) `agent.local.020` | assumed | up to date | 2 | passed |
| [A run reports how it was made](#agentlocal021) `agent.local.021` | assumed | up to date | 2 | passed |
| [The commits of an agent say so](#agentlocal022) `agent.local.022` | assumed | up to date | 1 | passed |
| [A run discarded is archived](#agentlocal023) `agent.local.023` | assumed | up to date | 1 | passed |
| [Changes asked by the product review resume the run](#agentlocal024) `agent.local.024` | assumed | up to date | 2 | passed |
| [A ticket merged into the base is closed](#agentlocal027) `agent.local.027` | assumed | up to date | 3 | passed |
| [The agent proposes, the owner decides](#agentlocal025) `agent.local.025` | confirmed | up to date | 1 | passed |
| [An agent reviews the specs of a product](#agentlocal026) `agent.local.026` | confirmed | up to date | 2 | anchored |
| [A ticket of an unknown kind of work is refused, not built](#agentlocal028) `agent.local.028` | confirmed | up to date | 1 | passed |
| [No submission while the specs have errors](#agentlocal030) `agent.local.030` | confirmed | up to date | 2 | anchored |
| [Not submitted is not failed](#agentlocal031) `agent.local.031` | confirmed | up to date | 1 | passed |
| [Errors of the base named again on a new push](#agentlocal032) `agent.local.032` | confirmed | up to date | 1 | passed |
| [A description edited by hand is kept on a new push](#agentlocal033) `agent.local.033` | confirmed | up to date | 1 | passed |
| [The change request says where notes go](#agentlocal034) `agent.local.034` | confirmed | up to date | 1 | passed |
| [A module changed in its database is versioned](#agentlocal035) `agent.local.035` | confirmed | up to date | 3 | passed |
| [The modules to upgrade are named for the review](#agentlocal036) `agent.local.036` | confirmed | up to date | 1 | passed |
| [The version is compared with the base at submission](#agentlocal037) `agent.local.037` | confirmed | up to date | 1 | passed |
| [Specs apart are built in a second worktree](#agentlocal038) `agent.local.038` | confirmed | up to date | 1 | anchored |
| [Specs apart are submitted as two linked change requests](#agentlocal039) `agent.local.039` | confirmed | up to date | 1 | passed |
| [A run on specs apart is discarded and closed as a whole](#agentlocal040) `agent.local.040` | confirmed | up to date | 1 | passed |
| [Specs whose code is closed are told so](#agentlocal041) `agent.local.041` | confirmed | up to date | 2 | passed |
| [A submitted run forgets why it was held](#agentlocal042) `agent.local.042` | confirmed | up to date | 1 | passed |
| [A run whose code was closed says so](#agentlocal043) `agent.local.043` | confirmed | up to date | 2 | passed |
| [The answer in JSON of watch is JSON only](#agentlocal044) `agent.local.044` | confirmed | up to date | 1 | passed |
| [watch answers in JSON when it fails](#agentlocal045) `agent.local.045` | confirmed | up to date | 1 | passed |
| [A run takes in its base before it is submitted](#agentlocal046) `agent.local.046` | confirmed | up to date | 2 | anchored |
| [The rendered views are rebuilt when the base is taken in](#agentlocal047) `agent.local.047` | confirmed | up to date | 1 | anchored |
| [The views of a project without capabilities are rendered](#agentlocal048) `agent.local.048` | confirmed | up to date | 1 | passed |
| [A merge finished by hand still rebuilds the generated files](#agentlocal049) `agent.local.049` | confirmed | up to date | 1 | anchored |
| [A view that cannot be rendered again is told](#agentlocal050) `agent.local.050` | confirmed | up to date | 1 | anchored |
| [A run held because its views cannot be rendered is told on the ticket](#agentlocal051) `agent.local.051` | confirmed | up to date | 1 | anchored |
| [The report counts the tokens of the run](#agentlocal052) `agent.local.052` | confirmed | up to date | 1 | passed |
| [The time and the turns of a resumed run cover all its sessions](#agentlocal053) `agent.local.053` | confirmed | up to date | 1 | passed |
| [The cost of a run is signed in its comment](#agentlocal054) `agent.local.054` | confirmed | up to date | 1 | passed |
| [A graph ignored by git is rebuilt, never staged](#agentlocal055) `agent.local.055` | confirmed | up to date | 1 | anchored |
| [Each run writes its entry of the release notes](#agentlocal056) `agent.local.056` | confirmed | up to date | 1 | anchored |
| [A release gathers the entries of the release notes under its version](#agentlocal057) `agent.local.057` | confirmed | up to date | 1 | passed |
| [A change that touches a written guide is flagged with the guide](#agentlocal058) `agent.local.058` | confirmed | up to date | 2 | passed |
| [Each finding of a review is settled with the line read](#agentlocal059) `agent.local.059` | proposed | up to date | 0 | none |
| [An absence is proposed only after the search is said](#agentlocal060) `agent.local.060` | proposed | up to date | 0 | none |
| [Entries of runs open together merge without conflict](#agentlocal061) `agent.local.061` | proposed | up to date | 0 | none |
| [Show a review of the specs in the cockpit](#agentlocal062) `agent.local.062` | proposed | up to date | 0 | none |
| [The proposals of a review go on a ticket of their own](#agentlocal063) `agent.local.063` | proposed | up to date | 0 | none |
| [A run stopped before its end still counts what it spent](#agentlocal064) `agent.local.064` | proposed | up to date | 0 | none |
| [A ticket asking for a draft is answered with requirements](#agentlocal065) `agent.local.065` | proposed | up to date | 0 | none |
| [A guide declares what it describes](#agentlocal066) `agent.local.066` | proposed | up to date | 0 | none |
| [A ticket asking for tests changes no code](#agentlocal067) `agent.local.067` | confirmed | up to date | 1 | passed |
| [The agent drafts what a ticket asks to draft](#agentlocal068) `agent.local.068` | confirmed | up to date | 1 | passed |

## The tickets waiting for a build are listed
<a id="agentlocal001"></a>

`agent.local.001` · confirmed · up to date · queue

The system SHALL list the open tickets of the tracker labelled diloom that nobody has taken, with their key, title, kind of work and requirements.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Two tickets, one taken**
- *GIVEN* a project on GitHub with two open diloom issues, one assigned to a developer
- *WHEN* a developer lists the tickets waiting
- *THEN* only the one nobody took is listed, with its kind of work and the keys of its requirements

<details><summary>Code and tests (10)</summary>

- code [`queue`](../../diloom/agent.py#L317-L356)
- code [`GitHubTracker.waiting`](../../diloom/connectors.py#L588-L591)
- code [`GitLabTracker.waiting`](../../diloom/connectors.py#L666-L669)
- code [`JiraTracker.waiting`](../../diloom/connectors.py#L739-L743)
- code [`GiteaTracker.waiting`](../../diloom/connectors.py#L629-L633)
- test [`TestAgent.test_the_tickets_waiting`](../../tests/test_agent.py#L330-L338)
- test [`TestAgent.test_no_tracker_no_queue`](../../tests/test_agent.py#L350-L354)
- test [`TestTrackersForTheAgent.test_gitlab`](../../tests/test_agent.py#L2097-L2120)
- test [`TestTrackersForTheAgent.test_jira`](../../tests/test_agent.py#L2122-L2139)
- test [`TestTickets.test_gitea_issue_labelled_by_id_and_the_waiting_ones`](../../tests/test_connectors.py#L228-L244)

</details>

## A run takes the ticket in the developer's name
<a id="agentlocal002"></a>

`agent.local.002` · confirmed · up to date · run

When a developer starts a run on a ticket, the system SHALL assign the ticket to the account of the developer's token and say on the ticket that their agent is building it.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Taken**
- *GIVEN* a ticket nobody took
- *WHEN* the developer starts a run on it
- *THEN* it is assigned to them, with a comment saying their agent builds it

<details><summary>Code and tests (7)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- code [`GitHubTracker.take`](../../diloom/connectors.py#L596-L599)
- code [`GitLabTracker.take`](../../diloom/connectors.py#L674-L677)
- code [`JiraTracker.take`](../../diloom/connectors.py#L748-L751)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)
- test [`TestTrackersForTheAgent.test_gitlab`](../../tests/test_agent.py#L2097-L2120)
- test [`TestTrackersForTheAgent.test_jira`](../../tests/test_agent.py#L2122-L2139)

</details>

## A run works in a worktree of its own
<a id="agentlocal003"></a>

`agent.local.003` · confirmed · up to date · run

The system SHALL run the assistant in a separate worktree, on a branch named after the ticket and started from the base branch of the project, leaving the developer's checkout as it was.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Work in progress kept**
- *GIVEN* a developer with uncommitted changes in their checkout
- *WHEN* a run builds ticket 12
- *THEN* the run works on a branch build/12-… in its own folder
- *AND* the developer's changes are untouched

<details><summary>Code and tests (4)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- code [`worktree_of`](../../diloom/agent.py#L253-L258)
- code [`default_base`](../../diloom/agent.py#L207-L228)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)

</details>

## The assistant runs with the developer's session and limited tools
<a id="agentlocal004"></a>

`agent.local.004` · confirmed · up to date · run

The system SHALL start the developer's own assistant command, without prompting, allowed to read, edit, commit, run diloom and the test commands the project names, and refused any push.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Claude Code**
- *GIVEN* a developer signed in to Claude Code
- *WHEN* a run starts
- *THEN* Claude Code runs in print mode in the worktree, asked to build the ticket with the diloom-build skill
- *AND* git push is refused to it

<details><summary>Code and tests (5)</summary>

- code [`command_of`](../../diloom/agent.py#L173-L189)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`run`](../../diloom/agent.py#L602-L614)
- test [`TestAgent.test_the_assistant_command_and_its_tools`](../../tests/test_agent.py#L736-L754)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)

</details>

## A run ends ready for review, never pushed
<a id="agentlocal005"></a>

`agent.local.005` · confirmed · up to date · review

When the assistant ends with commits on its branch, the system SHALL mark the run ready for review with its commits, the files changed and the assistant's summary, and SHALL NOT push anything.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Built**
- *GIVEN* a run whose assistant committed the delivery date and its test
- *WHEN* the assistant ends
- *THEN* the run is ready for review, with its commit, the two files changed and the summary
- *AND* nothing was pushed

<details><summary>Code and tests (2)</summary>

- code [`finish`](../../diloom/agent.py#L834-L868)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)

</details>

## A question stops the run and goes to the ticket
<a id="agentlocal006"></a>

`agent.local.006` · confirmed · up to date · question

When the assistant ends with a question instead of commits, the system SHALL post the question on the ticket and mark the run waiting for an answer.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer, Product owner.

**Scenario — A rule unclear**
- *GIVEN* a ticket whose rule says nothing of the weekends
- *WHEN* the assistant asks whether a delivery date may fall on a Sunday
- *THEN* the question is a comment of the ticket
- *AND* the run waits for an answer

<details><summary>Code and tests (5)</summary>

- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`GitHubTracker.comment`](../../diloom/connectors.py#L604-L605)
- code [`JiraTracker.comment`](../../diloom/connectors.py#L756-L757)
- test [`TestAgent.test_a_question_goes_to_the_ticket`](../../tests/test_agent.py#L756-L764)
- test [`TestTrackersForTheAgent.test_jira`](../../tests/test_agent.py#L2122-L2139)

</details>

## A run failing or too long says why
<a id="agentlocal007"></a>

`agent.local.007` · confirmed · up to date · limits

If the assistant fails, ends with neither commits nor a question, or runs past the time limit, the system SHALL stop it and mark the run failed with the reason, keeping its worktree for the developer.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Past the time limit**
- *GIVEN* a time limit of 30 minutes
- *WHEN* the assistant still runs after 30 minutes
- *THEN* it is stopped and the run failed, saying the time limit was reached

<details><summary>Code and tests (5)</summary>

- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`_stop`](../../diloom/agent.py#L792-L802)
- code [`load`](../../diloom/agent.py#L265-L274)
- test [`TestAgent.test_failing_or_too_long`](../../tests/test_agent.py#L846-L865)
- test [`TestAgent.test_an_interrupted_run_is_failed`](../../tests/test_agent.py#L1046-L1048)

</details>

## One run at a time per repository
<a id="agentlocal008"></a>

`agent.local.008` · confirmed · up to date · limits

While a run is in progress in a repository, the system SHALL refuse to start another one there.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Twice**
- *GIVEN* a run in progress on ticket 12
- *WHEN* the developer starts a run on ticket 13
- *THEN* it is refused, naming the run in progress

<details><summary>Code and tests (2)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- test [`TestAgent.test_one_run_at_a_time`](../../tests/test_agent.py#L1035-L1044)

</details>

## A run submitted becomes the change request
<a id="agentlocal009"></a>

`agent.local.009` · confirmed · up to date · submit

When the developer submits a run ready for review, the system SHALL push its branch and open on the code host a change request that closes the ticket, or that names its key when the tracker is another tool.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — On GitHub**
- *GIVEN* a run of GitHub issue 12 ready for review
- *WHEN* the developer submits it
- *THEN* its branch is pushed and a pull request says "Closes #12"

**Scenario — A Jira ticket**
- *GIVEN* a run of Jira ticket SHOP-12, the code on GitLab
- *WHEN* the developer submits it
- *THEN* a merge request is opened whose title and branch name SHOP-12

**Scenario — No code host**
- *GIVEN* a repository on a server of its own
- *WHEN* the developer submits a run
- *THEN* its branch is pushed and the developer is told to open the change request

<details><summary>Code and tests (9)</summary>

- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`GitHubHost.open_change`](../../diloom/connectors.py#L318-L321)
- code [`GitLabHost.open_change`](../../diloom/connectors.py#L415-L418)
- code [`BitbucketHost.open_change`](../../diloom/connectors.py#L457-L461)
- code [`NoCodeHost.open_change`](../../diloom/connectors.py#L243-L245)
- test [`TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`](../../tests/test_agent.py#L1050-L1072)
- test [`TestAgent.test_submitted_with_no_code_host`](../../tests/test_agent.py#L2032-L2038)
- test [`TestAgent.test_a_jira_ticket_names_its_key`](../../tests/test_agent.py#L2040-L2051)
- test [`TestTrackersForTheAgent.test_gitlab`](../../tests/test_agent.py#L2097-L2120)

</details>

## A run discarded gives the ticket back
<a id="agentlocal010"></a>

`agent.local.010` · confirmed · up to date · discard

When the developer discards a run, the system SHALL remove its worktree and branch and give the ticket back, unassigned, with a comment saying so.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: Developer.

**Scenario — Not good enough**
- *GIVEN* a run ready for review that the developer rejects
- *WHEN* they discard it
- *THEN* its worktree and branch are gone
- *AND* the ticket is nobody's again, with a comment

<details><summary>Code and tests (7)</summary>

- code [`discard`](../../diloom/agent.py#L1754-L1774)
- code [`GitHubTracker.give_back`](../../diloom/connectors.py#L601-L602)
- code [`GitLabTracker.give_back`](../../diloom/connectors.py#L679-L680)
- code [`JiraTracker.give_back`](../../diloom/connectors.py#L753-L754)
- test [`TestAgent.test_discarded_gives_the_ticket_back`](../../tests/test_agent.py#L2053-L2065)
- test [`TestTrackersForTheAgent.test_gitlab`](../../tests/test_agent.py#L2097-L2120)
- test [`TestTrackersForTheAgent.test_jira`](../../tests/test_agent.py#L2122-L2139)

</details>

## The runs are listed for tools
<a id="agentlocal011"></a>

`agent.local.011` · confirmed · up to date · status

The system SHALL answer, in JSON, the runs of a repository with their ticket, state, branch, worktree, commits, summary or question, and change request.

Proof: played in a journey on the current code.

Journeys: Let the agent build a ticket.

Roles: System.

**Scenario — For the editor**
- *GIVEN* a run ready for review and one failed
- *WHEN* the editor asks for the runs
- *THEN* it gets both, each with its state and what it needs to show it

<details><summary>Code and tests (3)</summary>

- code [`all_runs`](../../diloom/agent.py#L296-L306)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_the_cli_answers_json`](../../tests/test_agent.py#L2067-L2077)

</details>

## Specs apart from the code must be a repository
<a id="agentlocal012"></a>

`agent.local.012` · confirmed · up to date · limits

If the specs of a project are outside its code repository and are not themselves in a git repository, the system SHALL refuse to start a run, saying why, before taking the ticket.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — Specs in a plain folder**
- *GIVEN* a project whose specs folder names its code with code_root and is not a git repository
- *WHEN* the developer starts a run on a ticket
- *THEN* it is refused, saying the specs must be in a repository for the agent to build them, and the ticket is not taken

<details><summary>Code and tests (3)</summary>

- code [`check_layout`](../../diloom/agent.py#L544-L558)
- code [`run`](../../diloom/agent.py#L602-L614)
- test [`TestAgent.test_specs_in_a_plain_folder`](../../tests/test_agent.py#L873-L884)

</details>

## The agent signs what it says on the ticket
<a id="agentlocal013"></a>

`agent.local.013` · assumed · up to date · ticket

The system SHALL sign each comment of a run on the ticket with what happened: taken, question, failed with the reason, built with the summary and the change request, given back.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — Failed**
- *GIVEN* a run whose assistant ends with neither commits nor a question
- *WHEN* the run fails
- *THEN* the ticket says it failed and why, signed as a failure

**Scenario — Built**
- *GIVEN* a run ready for review
- *WHEN* it is submitted
- *THEN* the ticket carries the summary of the assistant and the link to the change request, signed as built

<details><summary>Code and tests (8)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`discard`](../../diloom/agent.py#L1754-L1774)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)
- test [`TestAgent.test_a_question_goes_to_the_ticket`](../../tests/test_agent.py#L756-L764)
- test [`TestAgent.test_failing_or_too_long`](../../tests/test_agent.py#L846-L865)
- test [`TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`](../../tests/test_agent.py#L1050-L1072)

</details>

## An answer resumes the run
<a id="agentlocal014"></a>

`agent.local.014` · assumed · up to date · question

When the ticket of a run waiting for an answer has been answered, the system SHALL resume the run in its worktree and on its branch, giving the assistant its question and the answers; before an answer, it SHALL refuse to resume it.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — Answered from the cockpit**
- *GIVEN* a run waiting for an answer about the weekends
- *WHEN* the product owner answers on the ticket that a Sunday is moved to Monday
- *THEN* the run resumes on the same branch with the question and that answer
- *AND* it ends ready for review

<details><summary>Code and tests (4)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- code [`answers`](../../diloom/agent.py#L427-L436)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- test [`TestAgent.test_an_answer_resumes_the_run`](../../tests/test_agent.py#L766-L788)

</details>

## The answered tickets come first
<a id="agentlocal015"></a>

`agent.local.015` · assumed · up to date · queue

The system SHALL list, before the tickets waiting, the tickets of the runs waiting for an answer that have been answered.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — One answered, one new**
- *GIVEN* a run waiting for an answer that came, and a new ticket waiting
- *WHEN* the tickets are listed
- *THEN* the answered one comes first, marked to resume

<details><summary>Code and tests (2)</summary>

- code [`queue`](../../diloom/agent.py#L317-L356)
- test [`TestAgent.test_an_answer_resumes_the_run`](../../tests/test_agent.py#L766-L788)

</details>

## A run ready may be submitted at once
<a id="agentlocal016"></a>

`agent.local.016` · assumed · up to date · submit

Where the project asks for it, the system SHALL submit a run as soon as it is ready for review, so that the developer reviews it on the change request before merging it; a run that cannot be submitted stays ready for review, saying why.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Automatic submission**
- *GIVEN* a project whose agent submits by itself
- *WHEN* a run ends ready for review
- *THEN* its change request is opened at once, the summary on the ticket
- *AND* nothing is merged before a developer approves it on the code host

**Scenario — The push refused**
- *GIVEN* a project whose agent submits by itself, and a push refused
- *WHEN* a run ends ready for review
- *THEN* it stays ready for review in its worktree, saying it was not submitted and why

<details><summary>Code and tests (5)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- code [`submits_itself`](../../diloom/agent.py#L165-L170)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_submitted_at_once`](../../tests/test_agent.py#L1210-L1228)
- test [`TestAgent.test_watch`](../../tests/test_agent.py#L1951-L1973)

</details>

## An agent listens to the tickets
<a id="agentlocal017"></a>

`agent.local.017` · assumed · up to date · watch

While a developer lets their agent listen, the system SHALL, at the interval set, resume the answered runs and build the oldest ticket waiting, one run at a time, without the editor; stopped, it stops the run in progress and says so on its ticket.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Overnight**
- *GIVEN* an agent listening, and two tickets requested in the evening
- *WHEN* the night passes
- *THEN* both are built one after the other and their change requests opened

<details><summary>Code and tests (5)</summary>

- code [`watch`](../../diloom/agent.py#L2142-L2177)
- code [`next_ticket`](../../diloom/agent.py#L2129-L2139)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_watch`](../../tests/test_agent.py#L1951-L1973)
- test [`TestAgent.test_watch_waits_between_two_looks`](../../tests/test_agent.py#L2026-L2030)

</details>

## A ticket says what kind of work it asks
<a id="agentlocal018"></a>

`agent.local.018` · confirmed · up to date · kinds

The system SHALL tell the assistant the kind of work the ticket asks, to build new requirements, to bring the code in line with requirements that changed, or to fix a defect against a requirement, and how to go about each.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — A defect**
- *GIVEN* a ticket asking to fix a delivery date that falls on a Sunday
- *WHEN* the agent builds it
- *THEN* it first writes a test that fails on that defect, then the fix

<details><summary>Code and tests (7)</summary>

- code [`WORK`](../../diloom/agent.py#L47-L73)
- code [`kind_of`](../../diloom/agent.py#L439-L445)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`_run`](../../diloom/agent.py#L617-L674)
- test [`TestAgent.test_a_defect`](../../tests/test_agent.py#L398-L414)
- test [`TestAgent.test_the_kinds_of_work`](../../tests/test_agent.py#L416-L429)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)

</details>

## The base branch is a setting of the project
<a id="agentlocal019"></a>

`agent.local.019` · assumed · up to date · run

The system SHALL start each run from the base branch the project names, and aim its change request at it; with none named, from the default branch of the repository; and SHALL refuse a run whose base branch does not exist.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A series of Odoo**
- *GIVEN* a repository whose default branch is an old development branch, and a project that names the series 19.0 as its base
- *WHEN* a run builds ticket 12 and is submitted
- *THEN* its branch starts from 19.0 and its change request is aimed at 19.0

**Scenario — A base branch that does not exist**
- *GIVEN* a project that names 18.0 as its base, absent from the repository
- *WHEN* a run starts
- *THEN* it is refused, naming the branch

<details><summary>Code and tests (4)</summary>

- code [`default_base`](../../diloom/agent.py#L207-L228)
- code [`run`](../../diloom/agent.py#L602-L614)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_the_base_branch_of_the_project`](../../tests/test_agent.py#L671-L692)

</details>

## Two reports, for two reviews
<a id="agentlocal020"></a>

`agent.local.020` · assumed · up to date · review

The system SHALL ask the assistant for two reports, one for the product owner in plain language, requirement by requirement, saying what a user can now do and how to check it, and one for the developer reviewing the change, and SHALL put both in the change request and the first on the ticket.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — The delivery date**
- *GIVEN* a run that built the delivery date of an order
- *WHEN* it is submitted
- *THEN* its change request says, for the product owner, that an order shows its delivery date and how to see it, and, for the technical review, the code and the test
- *AND* the ticket carries the part for the product owner

<details><summary>Code and tests (5)</summary>

- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)
- test [`TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`](../../tests/test_agent.py#L1050-L1072)

</details>

## A run reports how it was made
<a id="agentlocal021"></a>

`agent.local.021` · assumed · up to date · trace

The system SHALL keep, for each run, the assistant and its model, its session, how long it took, its turns, what its tokens cost, the files it read and edited and the commands it ran, and SHALL say it in one paragraph on the ticket and the change request.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — Three minutes**
- *GIVEN* a run of Claude Code that took 3 minutes 16 seconds and 39 turns
- *WHEN* it is submitted
- *THEN* the ticket and the change request say so, with the model and the session

<details><summary>Code and tests (5)</summary>

- code [`report`](../../diloom/agent.py#L917-L954)
- code [`report_text`](../../diloom/agent.py#L995-L1011)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)
- test [`TestAgent.test_submitted_as_a_pull_request_closing_the_ticket`](../../tests/test_agent.py#L1050-L1072)

</details>

## The commits of an agent say so
<a id="agentlocal022"></a>

`agent.local.022` · assumed · up to date · trace

The system SHALL sign each commit of a run, before anything is pushed, with the agent, its model, its session and the ticket.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Years later**
- *GIVEN* a commit built by the agent for ticket 12
- *WHEN* a developer reads its message
- *THEN* it names Claude Code, the model, the session and ticket 12, besides the requirements built

<details><summary>Code and tests (3)</summary>

- code [`sign_commits`](../../diloom/agent.py#L1014-L1034)
- code [`finish`](../../diloom/agent.py#L834-L868)
- test [`TestAgent.test_a_run_built_ready_for_review`](../../tests/test_agent.py#L356-L396)

</details>

## A run discarded is archived
<a id="agentlocal023"></a>

`agent.local.023` · assumed · up to date · trace

When a run is discarded, the system SHALL keep its record and the log of the assistant, apart from the runs.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — What went wrong**
- *GIVEN* a run the developer discarded
- *WHEN* they want to know later what the assistant did
- *THEN* its log is still in the archive of the runs

<details><summary>Code and tests (3)</summary>

- code [`archive_run`](../../diloom/agent.py#L1777-L1785)
- code [`discard`](../../diloom/agent.py#L1754-L1774)
- test [`TestAgent.test_discarded_gives_the_ticket_back`](../../tests/test_agent.py#L2053-L2065)

</details>

## Changes asked by the product review resume the run
<a id="agentlocal024"></a>

`agent.local.024` · assumed · up to date · review

When the product review of a submitted run asks for changes while its change request is open, the system SHALL list its ticket to resume, then run the assistant again on its branch with the changes asked, and push its new commits to the same change request; with no new commit, the run fails and says so on the ticket.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — The order list too**
- *GIVEN* a run submitted, its pull request open, and the product owner asking to show the date in the order list too
- *WHEN* the agent takes the next ticket
- *THEN* it builds that change on the same branch
- *AND* the same pull request carries the new commit, and the ticket the new reports

**Scenario — Merged meanwhile**
- *GIVEN* a run submitted whose pull request was merged
- *WHEN* the tickets are listed
- *THEN* nothing is asked of the agent and the run is archived

<details><summary>Code and tests (8)</summary>

- code [`changes_asked`](../../diloom/agent.py#L407-L416)
- code [`in_review`](../../diloom/agent.py#L419-L424)
- code [`rework`](../../diloom/agent.py#L703-L735)
- code [`queue`](../../diloom/agent.py#L317-L356)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`finish`](../../diloom/agent.py#L834-L868)
- test [`TestAgent.test_changes_asked_resume_the_run`](../../tests/test_agent.py#L1875-L1912)
- test [`TestAgent.test_changes_asked_and_nothing_done`](../../tests/test_agent.py#L1940-L1949)

</details>

## A ticket merged into the base is closed
<a id="agentlocal027"></a>

`agent.local.027` · assumed · up to date · review

When the change request of a submitted run is merged and its ticket is still open, the system SHALL close the ticket with a note naming the change request and the base branch, because a forge closes a ticket only on a merge into its default branch; a change request closed without merge SHALL leave the ticket open.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — Merged into development**
- *GIVEN* a project whose default branch is master and whose agent builds on development
- *WHEN* the pull request of a run is merged into development and the tickets are listed
- *THEN* the ticket is closed with "Delivered: &lt;pull request> merged into development"
- *AND* the product owner sees the request delivered

**Scenario — Closed without merge**
- *GIVEN* a run whose pull request was closed without merge
- *WHEN* the tickets are listed
- *THEN* the run is archived and the ticket stays open

<details><summary>Code and tests (5)</summary>

- code [`close_delivered`](../../diloom/agent.py#L392-L404)
- code [`queue`](../../diloom/agent.py#L317-L356)
- test [`TestAgent.test_changes_asked_resume_the_run`](../../tests/test_agent.py#L1875-L1912)
- test [`TestAgent.test_closed_unmerged_leaves_the_ticket_open`](../../tests/test_agent.py#L1931-L1938)
- test [`TestAgent.test_a_base_the_forge_does_not_link`](../../tests/test_agent.py#L1914-L1929)

</details>

## The agent proposes, the owner decides
<a id="agentlocal025"></a>

`agent.local.025` · confirmed · up to date · proposals

The system SHALL let the assistant of a run propose, apart from what the ticket asks, at most three improvements, each a missing rule, a new wording, a contradiction or an idea for the product, with why and its evidence, and SHALL post them on the ticket for the product owner to decide, never changing a validated requirement nor putting them in the change request.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — A rule nobody wrote**
- *GIVEN* a run building the delivery date, which finds nothing said of public holidays
- *WHEN* the run ends
- *THEN* the ticket carries a proposal of a rule for public holidays, with why
- *AND* the change request holds only what the ticket asked

<details><summary>Code and tests (8)</summary>

- code [`proposals`](../../diloom/agent.py#L871-L890)
- code [`post_proposals`](../../diloom/agent.py#L893-L914)
- code [`PROPOSALS`](../../diloom/agent.py#L44)
- code [`KINDS`](../../diloom/agent.py#L45-L46)
- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`signed`](../../diloom/connectors.py#L874-L880)
- test [`TestAgent.test_a_rule_nobody_wrote`](../../tests/test_agent.py#L532-L561)

</details>

## An agent reviews the specs of a product
<a id="agentlocal026"></a>

`agent.local.026` · confirmed · up to date · proposals

When a developer asks their agent to review the specs of a product, the system SHALL give it the contradictions, the requirements no test verifies, the rules the code applies that no spec states, the drift and the objectives behind target. (A second requirement: the system SHALL send the proposals of a review to the product owner as those of a run.)

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer, Product owner.

**Scenario — A rule only the code knows**
- *GIVEN* a product whose code refuses orders above 100 items, which no requirement states
- *WHEN* its agent reviews the specs
- *THEN* the product owner receives a proposal of that rule, with the code as evidence

<details><summary>Code and tests (13)</summary>

- code [`review`](../../diloom/agent.py#L2051-L2122)
- code [`findings_of`](../../diloom/agent.py#L1914-L1963)
- code [`findings`](../../diloom/agent.py#L1966-L1976)
- code [`findings_text`](../../diloom/agent.py#L1979-L1996)
- code [`review_prompt`](../../diloom/agent.py#L1999-L2023)
- code [`_review_trees`](../../diloom/agent.py#L2026-L2048)
- code [`FINDINGS`](../../diloom/agent.py#L1906-L1911)
- code [`REVIEWING`](../../diloom/agent.py#L76-L77)
- code [`command_of`](../../diloom/agent.py#L173-L189)
- code [`post_proposals`](../../diloom/agent.py#L893-L914)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_a_rule_only_the_code_knows`](../../tests/test_agent.py#L595-L629)
- test [`TestAgent.test_what_a_review_starts_from`](../../tests/test_agent.py#L631-L669)

</details>

## A ticket of an unknown kind of work is refused, not built
<a id="agentlocal028"></a>

`agent.local.028` · confirmed · up to date · 

The system SHALL refuse to build a ticket whose kind of work it does not know, without taking it, naming the kinds it knows.

Proof: its tests passed on 2026-12-31.

**Scenario — a ticket asks a kind of work diloom does not know**
- *GIVEN* a ticket whose block asks the kind of work "rewrite"
- *WHEN* the developer starts a run on it
- *THEN* the run is refused, naming build, update and fix, and the ticket is not taken

<details><summary>Code and tests (4)</summary>

- code [`kind_of`](../../diloom/agent.py#L439-L445)
- code [`WORK`](../../diloom/agent.py#L47-L73)
- code [`_run`](../../diloom/agent.py#L617-L674)
- test [`TestAgent.test_a_ticket_asks_a_kind_of_work_diloom_does_not_know`](../../tests/test_agent.py#L517-L530)

</details>

## No submission while the specs have errors
<a id="agentlocal030"></a>

`agent.local.030` · confirmed · up to date · submit

Before it pushes a run, the system SHALL check the specs of its branch and SHALL NOT submit while they have errors its base branch does not have: the run stays ready, its reason naming the errors, and the ticket is told; the errors already on the base are named on the change request; the base is the one the run started from.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — a requirement confirmed without a scenario**
- *GIVEN* a run whose commits confirm a requirement that has no scenario
- *WHEN* the run is submitted, by hand or automatically
- *THEN* nothing is pushed and no change request is opened; the run stays ready and its reason names the error

<details><summary>Code and tests (7)</summary>

- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`spec_errors`](../../diloom/agent.py#L1050-L1061)
- code [`base_errors`](../../diloom/agent.py#L1064-L1088)
- code [`_refuse_errors`](../../diloom/agent.py#L1091-L1104)
- code [`run`](../../diloom/agent.py#L602-L614)
- test [`TestAgent.test_a_requirement_confirmed_without_a_scenario`](../../tests/test_agent.py#L1230-L1256)
- test [`TestAgent.test_an_error_already_on_the_base`](../../tests/test_agent.py#L1258-L1279)

</details>

## Not submitted is not failed
<a id="agentlocal031"></a>

`agent.local.031` · confirmed · up to date · submit

When a run is ready but not submitted because the specs of its branch have errors, the system SHALL sign it on the ticket with an event of its own, not as failed, so that the cockpit shows it as waiting for the developer.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — the specs of the branch have errors**
- *GIVEN* a run ready whose branch confirms a requirement without a scenario
- *WHEN* its submission is refused
- *THEN* the ticket carries a signed event saying it was not submitted, with the errors, and no failed event

<details><summary>Code and tests (4)</summary>

- code [`_refuse_errors`](../../diloom/agent.py#L1091-L1104)
- code [`EVENTS`](../../diloom/connectors.py#L870-L871)
- code [`signed`](../../diloom/connectors.py#L874-L880)
- test [`TestAgent.test_the_specs_of_the_branch_have_errors`](../../tests/test_agent.py#L1839-L1853)

</details>

## Errors of the base named again on a new push
<a id="agentlocal032"></a>

`agent.local.032` · confirmed · up to date · submit

When a run whose change request is already open is pushed again, the system SHALL name on its change request the errors of the specs already on the base, as when it was opened.

Proof: its tests passed on 2026-12-31.

**Scenario — a reworked run**
- *GIVEN* a run whose change request is open and names an error already on the base
- *WHEN* the run is reworked and pushed again
- *THEN* its change request still names the errors already on the base

<details><summary>Code and tests (6)</summary>

- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`NoCodeHost.update_change`](../../diloom/connectors.py#L247-L249)
- code [`GitHubHost.update_change`](../../diloom/connectors.py#L323-L325)
- code [`GitLabHost.update_change`](../../diloom/connectors.py#L420-L421)
- code [`BitbucketHost.update_change`](../../diloom/connectors.py#L463-L465)
- test [`TestAgent.test_a_reworked_run`](../../tests/test_agent.py#L1648-L1676)

</details>

## A description edited by hand is kept on a new push
<a id="agentlocal033"></a>

`agent.local.033` · confirmed · up to date · submit

When a run is pushed again, the system SHALL NOT replace what a developer wrote by hand on the description of its change request; it SHALL update only the parts it wrote itself.

Proof: its tests passed on 2026-12-31.

**Scenario — a reviewer added a note**
- *GIVEN* an open change request whose description a developer completed by hand
- *WHEN* its run is reworked and pushed again
- *THEN* the note of the developer is still there, and the parts written by diloom are up to date

<details><summary>Code and tests (7)</summary>

- code [`merge_description`](../../diloom/agent.py#L1374-L1386)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`NoCodeHost.description`](../../diloom/connectors.py#L251-L253)
- code [`GitHubHost.description`](../../diloom/connectors.py#L327-L329)
- code [`GitLabHost.description`](../../diloom/connectors.py#L423-L425)
- code [`BitbucketHost.description`](../../diloom/connectors.py#L467-L468)
- test [`TestAgent.test_a_reviewer_added_a_note`](../../tests/test_agent.py#L1678-L1701)

</details>

## The change request says where notes go
<a id="agentlocal034"></a>

`agent.local.034` · confirmed · up to date · submit

The system SHALL say on the change request, visibly, that the part written by diloom is replaced on each push and that notes go above or below it.

Proof: its tests passed on 2026-12-31.

**Scenario — a reviewer reads the change request**
- *GIVEN* a change request opened by the agent
- *WHEN* a reviewer reads its description
- *THEN* a visible line says the part of diloom is replaced on each push and notes go above or below it

<details><summary>Code and tests (3)</summary>

- code [`merge_description`](../../diloom/agent.py#L1374-L1386)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_reviewer_reads_the_change_request`](../../tests/test_agent.py#L1713-L1731)

</details>

## A module changed in its database is versioned
<a id="agentlocal035"></a>

`agent.local.035` · confirmed · up to date · kinds

When the profile of the project is odoo and a run changes the stored fields, the records loaded as data or the access rules of a module, the system SHALL ask the assistant to raise the version of that module in its manifest.

Proof: its tests passed on 2026-12-31.

**Scenario — a new field**
- *GIVEN* a project of the odoo profile and a ticket whose build adds a stored field to a module
- *WHEN* the agent builds it
- *THEN* the manifest of the module has a higher version, and the technical report names the module to upgrade

<details><summary>Code and tests (14)</summary>

- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`ODOO_VERSION`](../../diloom/agent.py#L464-L466)
- code [`profile_of`](../../diloom/agent.py#L448-L450)
- code [`_run`](../../diloom/agent.py#L617-L674)
- code [`resume`](../../diloom/agent.py#L677-L700)
- code [`rework`](../../diloom/agent.py#L703-L735)
- code [`upgrades`](../../diloom/agent.py#L1401-L1433)
- code [`upgrades_text`](../../diloom/agent.py#L1449-L1460)
- code [`_manifest`](../../diloom/agent.py#L1389-L1394)
- code [`_version_key`](../../diloom/agent.py#L1397-L1398)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_new_field`](../../tests/test_agent.py#L1749-L1763)
- test [`TestAgent.test_modules_to_upgrade`](../../tests/test_agent.py#L1765-L1785)
- test [`TestAgent.test_the_version_asked_of_odoo_projects_only`](../../tests/test_agent.py#L1827-L1837)

</details>

## The modules to upgrade are named for the review
<a id="agentlocal036"></a>

`agent.local.036` · confirmed · up to date · kinds

When the profile of the project is odoo, the system SHALL name in the change request, for the technical review, the modules a run changed in their database with their version before and after, and SHALL flag those whose version is not higher than on the base.

Proof: its tests passed on 2026-12-31.

**Scenario — a version forgotten**
- *GIVEN* a run that adds a stored field to a module without raising its version
- *WHEN* it is submitted
- *THEN* the change request names the module under the modules to upgrade, flagged as its version not raised

<details><summary>Code and tests (5)</summary>

- code [`upgrades`](../../diloom/agent.py#L1401-L1433)
- code [`upgrades_text`](../../diloom/agent.py#L1449-L1460)
- code [`_version_key`](../../diloom/agent.py#L1397-L1398)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_version_forgotten`](../../tests/test_agent.py#L1787-L1799)

</details>

## The version is compared with the base at submission
<a id="agentlocal037"></a>

`agent.local.037` · confirmed · up to date · kinds

When the base branch raised the version of a module after the run started, the system SHALL compare the version of the run with the version on the base at the time of submission, and SHALL flag the module when it is not higher.

Proof: its tests passed on 2026-12-31.

**Scenario — two branches raise the same module**
- *GIVEN* a run that raised shop to 19.0.1.1.0, while another change merged into the base raised it to 19.0.1.1.0 too
- *WHEN* the run is submitted
- *THEN* the change request flags shop as its version not raised, naming 19.0.1.1.0 on the base

<details><summary>Code and tests (4)</summary>

- code [`versions_on_base`](../../diloom/agent.py#L1436-L1446)
- code [`upgrades_text`](../../diloom/agent.py#L1449-L1460)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_two_branches_raise_the_same_module`](../../tests/test_agent.py#L1801-L1825)

</details>

## Specs apart are built in a second worktree
<a id="agentlocal038"></a>

`agent.local.038` · confirmed · up to date · run

When the specs of a project are in a git repository of their own, the system SHALL start the run in a worktree of the code repository and a worktree of the specs repository, each on a branch of the same name started from its base branch (agent.spec_base for the specs, else their default branch), SHALL make the specs of the run name the code of the run rather than the developer's checkout, and SHALL give both worktrees to the assistant; the checks of the specs and the files and commits of the run cover both.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — a specs repository of its own**
- *GIVEN* a project whose specs repository names its code with code_root, and a ticket waiting
- *WHEN* the developer starts a run on the ticket
- *THEN* two worktrees exist on branches of the same name, the assistant may change both, and diloom run in the specs worktree reads the code of the code worktree

<details><summary>Code and tests (11)</summary>

- code [`run`](../../diloom/agent.py#L602-L614)
- code [`default_base`](../../diloom/agent.py#L207-L228)
- code [`command_of`](../../diloom/agent.py#L173-L189)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`sign_commits`](../../diloom/agent.py#L1014-L1034)
- code [`spec_errors`](../../diloom/agent.py#L1050-L1061)
- code [`base_errors`](../../diloom/agent.py#L1064-L1088)
- code [`rework`](../../diloom/agent.py#L703-L735)
- code [`resume`](../../diloom/agent.py#L677-L700)
- test [`TestAgent.test_a_specs_repository_of_its_own`](../../tests/test_agent.py#L906-L937)

</details>

## Specs apart are submitted as two linked change requests
<a id="agentlocal039"></a>

`agent.local.039` · confirmed · up to date · submit

When a run on specs apart is submitted, the system SHALL push both branches and open a change request on the specs repository, then one on the code repository that closes the ticket, each naming the other; the built event names both. A run that did not change the specs SHALL open only the change request of the code.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — both changed**
- *GIVEN* a run ready that committed to the code and to the specs
- *WHEN* it is submitted
- *THEN* the code change request closes the ticket and links the specs change request, which links it back, and the ticket reads both

<details><summary>Code and tests (6)</summary>

- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`specs_host`](../../diloom/agent.py#L1718-L1724)
- code [`announced`](../../diloom/connectors.py#L883-L895)
- code [`NoCodeHost.other`](../../diloom/connectors.py#L276-L284)
- code [`NoTracker.changes`](../../diloom/connectors.py#L542-L552)
- test [`TestAgent.test_both_changed`](../../tests/test_agent.py#L939-L970)

</details>

## A run on specs apart is discarded and closed as a whole
<a id="agentlocal040"></a>

`agent.local.040` · confirmed · up to date · discard

When a run on specs apart is discarded, the system SHALL remove both worktrees and both branches; once submitted, the run SHALL be archived only when both of its change requests are merged or closed.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — one merged, one open**
- *GIVEN* a run submitted whose code change request is merged and whose specs change request is open
- *WHEN* the developer lists the queue
- *THEN* the run is not archived and is shown waiting for its specs change request

<details><summary>Code and tests (7)</summary>

- code [`discard`](../../diloom/agent.py#L1754-L1774)
- code [`queue`](../../diloom/agent.py#L317-L356)
- code [`specs_open`](../../diloom/agent.py#L359-L365)
- code [`in_review`](../../diloom/agent.py#L419-L424)
- code [`close_delivered`](../../diloom/agent.py#L392-L404)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_one_merged_one_open`](../../tests/test_agent.py#L972-L996)

</details>

## Specs whose code is closed are told so
<a id="agentlocal041"></a>

`agent.local.041` · confirmed · up to date · discard

When the change request of the code of a run on specs apart is closed without being merged while the change request of its specs is open, the system SHALL say so on the change request of the specs, once, so that they are not merged alone.

Proof: its tests passed on 2026-12-31.

**Scenario — the code closed**
- *GIVEN* a run submitted whose code change request is closed without merge and whose specs change request is open
- *WHEN* the developer lists the queue
- *THEN* the specs change request reads that its code was closed without merge, and the run is not archived

<details><summary>Code and tests (10)</summary>

- code [`queue`](../../diloom/agent.py#L317-L356)
- code [`code_closed`](../../diloom/agent.py#L372-L376)
- code [`tell_code_closed`](../../diloom/agent.py#L379-L389)
- code [`CODE_CLOSED`](../../diloom/agent.py#L368-L369)
- code [`NoCodeHost.comment_change`](../../diloom/connectors.py#L255-L257)
- code [`GitHubHost.comment_change`](../../diloom/connectors.py#L331-L333)
- code [`GitLabHost.comment_change`](../../diloom/connectors.py#L427-L428)
- code [`BitbucketHost.comment_change`](../../diloom/connectors.py#L470-L472)
- test [`TestAgent.test_the_code_closed`](../../tests/test_agent.py#L998-L1015)
- test [`TestTickets.test_a_change_request_commented`](../../tests/test_connectors.py#L307-L321)

</details>

## A submitted run forgets why it was held
<a id="agentlocal042"></a>

`agent.local.042` · confirmed · up to date · submit

When a run held back (its specs had errors, or the code host refused it) is then submitted, the system SHALL clear the reason it was held, so that no tool shows it any more.

Proof: its tests passed on 2026-12-31.

**Scenario — held, then submitted**
- *GIVEN* a run ready but not submitted because its specs had an error
- *WHEN* the developer fixes the specs and submits it
- *THEN* the run is submitted and has no reason left

<details><summary>Code and tests (2)</summary>

- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_held_then_submitted`](../../tests/test_agent.py#L1855-L1873)

</details>

## A run whose code was closed says so
<a id="agentlocal043"></a>

`agent.local.043` · confirmed · up to date · queue

The system SHALL show, on a run waiting for its specs change request whose code change request was closed without merge, that its code was closed, in the queue and therefore in the Builds view.

Proof: its tests passed on 2026-12-31.

**Scenario — the code closed, seen by the developer**
- *GIVEN* a run on specs apart whose code change request was closed without merge, its specs one open
- *WHEN* the developer lists the queue
- *THEN* the run reads that its code was closed, not only that it waits for its specs

<details><summary>Code and tests (7)</summary>

- code [`queue`](../../diloom/agent.py#L317-L356)
- code [`code_closed`](../../diloom/agent.py#L372-L376)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- code [`withReview`](../../editors/vscode/src/runs.ts#L18-L21)
- code [`runLine`](../../editors/vscode/src/runs.ts#L81-L106)
- test [`TestAgent.test_the_code_closed_seen_by_the_developer`](../../tests/test_agent.py#L1017-L1033)
- test [`RunWhoseCodeWasClosed.test_the_code_closed_seen_by_the_developer`](../../tests/test_vscode_builds.py#L211-L222)

</details>

## The answer in JSON of watch is JSON only
<a id="agentlocal044"></a>

`agent.local.044` · confirmed · up to date · watch

When diloom agent watch is asked to answer in JSON, the system SHALL write on its standard output the JSON answer only, and the lines that follow its work on the standard error.

Proof: its tests passed on 2026-12-31.

**Scenario — read by a program**
- *GIVEN* two tickets waiting
- *WHEN* a program runs diloom agent watch --once --json and reads its output
- *THEN* the output parses as one JSON document listing both runs, and the lines of each build went to the standard error

<details><summary>Code and tests (2)</summary>

- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_read_by_a_program`](../../tests/test_agent.py#L1996-L2009)

</details>

## watch answers in JSON when it fails
<a id="agentlocal045"></a>

`agent.local.045` · confirmed · up to date · watch

When diloom agent watch is asked to answer in JSON and stops on an error of a tool, the system SHALL write on its standard output a JSON answer saying it failed, with the tool and the error, as the other agent commands do.

Proof: its tests passed on 2026-12-31.

**Scenario — the tracker out of reach**
- *GIVEN* a tracker that does not answer
- *WHEN* a program runs diloom agent watch --once --json
- *THEN* its output parses as JSON with ok false, the tool and the error

<details><summary>Code and tests (3)</summary>

- code [`watch`](../../diloom/agent.py#L2142-L2177)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_the_tracker_out_of_reach`](../../tests/test_agent.py#L2011-L2024)

</details>

## A run takes in its base before it is submitted
<a id="agentlocal046"></a>

`agent.local.046` · confirmed · up to date · submit

When the base branch moved since a run started, the system SHALL merge the base into the branch of the run before submitting it, rebuilding the files diloom generates (the graph, the journeys played) instead of leaving them in conflict; a conflict on any other file SHALL leave the run ready, not submitted, naming the files.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — the graph moved on the base**
- *GIVEN* a run whose branch and base both changed openspec/graph.json
- *WHEN* it is submitted
- *THEN* the change request merges without conflict, its graph rebuilt from both

<details><summary>Code and tests (10)</summary>

- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- code [`_merge_base`](../../diloom/agent.py#L1172-L1201)
- code [`_base_ref`](../../diloom/agent.py#L1112-L1119)
- code [`_played_of_both`](../../diloom/agent.py#L1122-L1135)
- code [`_refuse_conflicts`](../../diloom/agent.py#L1350-L1365)
- code [`base_errors`](../../diloom/agent.py#L1064-L1088)
- code [`upgrades`](../../diloom/agent.py#L1401-L1433)
- test [`TestAgent.test_the_graph_moved_on_the_base`](../../tests/test_agent.py#L1303-L1338)
- test [`TestAgent.test_a_conflict_on_another_file`](../../tests/test_agent.py#L1620-L1646)

</details>

## The rendered views are rebuilt when the base is taken in
<a id="agentlocal047"></a>

`agent.local.047` · confirmed · up to date · submit

When the system merges the base into the branch of a run, it SHALL rebuild the views it renders from the specs (docs/) the same way as the graph, instead of leaving them in conflict.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — the views moved on the base**
- *GIVEN* a project that commits the views diloom renders, changed on both sides
- *WHEN* a run is submitted
- *THEN* its change request merges without conflict, the views rebuilt from both

<details><summary>Code and tests (5)</summary>

- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- code [`_merge_base`](../../diloom/agent.py#L1172-L1201)
- code [`_render_views`](../../diloom/agent.py#L1153-L1169)
- code [`_narrative_of_both`](../../diloom/agent.py#L1138-L1150)
- test [`TestAgent.test_the_views_moved_on_the_base`](../../tests/test_agent.py#L1348-L1393)

</details>

## The views of a project without capabilities are rendered
<a id="agentlocal048"></a>

`agent.local.048` · confirmed · up to date · submit

The system SHALL render the views of a project that has a product and roles but no capability yet, writing no capability page instead of stopping on an error.

Proof: its tests passed on 2026-12-31.

**Scenario — a new project**
- *GIVEN* a project with a product and two roles and no capability yet
- *WHEN* its views are rendered
- *THEN* the views are written without any capability page, and no error stops them

<details><summary>Code and tests (2)</summary>

- code [`_render_views`](../../diloom/agent.py#L1153-L1169)
- test [`TestAgent.test_a_new_project`](../../tests/test_agent.py#L1499-L1521)

</details>

## A merge finished by hand still rebuilds the generated files
<a id="agentlocal049"></a>

`agent.local.049` · confirmed · up to date · submit

When the developer committed the merge of the base themselves, the system SHALL still rebuild the files it generates from both sides when the run is submitted.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — merged by hand**
- *GIVEN* a run whose developer merged its base and committed the merge, the graph as their side had it
- *WHEN* the run is submitted
- *THEN* the graph of the change request is rebuilt from the merged specs

<details><summary>Code and tests (4)</summary>

- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- code [`_taken_by_hand`](../../diloom/agent.py#L1204-L1215)
- code [`_generated`](../../diloom/agent.py#L1226-L1231)
- test [`TestAgent.test_merged_by_hand`](../../tests/test_agent.py#L1407-L1442)

</details>

## A view that cannot be rendered again is told
<a id="agentlocal050"></a>

`agent.local.050` · confirmed · up to date · submit

When the system cannot render the views again after taking in the base of a run, it SHALL say so on the run, naming the error, instead of submitting views left as one side wrote them.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — rendering fails**
- *GIVEN* a run taking in its base, and views that fail to render
- *WHEN* the run is submitted
- *THEN* the run says the views could not be rendered again, with the error, and is not submitted

<details><summary>Code and tests (5)</summary>

- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- code [`_render_views`](../../diloom/agent.py#L1153-L1169)
- code [`_refuse_render`](../../diloom/agent.py#L1234-L1248)
- code [`_undo_rebuild`](../../diloom/agent.py#L1218-L1223)
- test [`TestAgent.test_rendering_fails`](../../tests/test_agent.py#L1444-L1470)

</details>

## A run held because its views cannot be rendered is told on the ticket
<a id="agentlocal051"></a>

`agent.local.051` · confirmed · up to date · submit

When a run is not submitted because its views could not be rendered again, the system SHALL say so on the ticket, naming the error, as it does for a conflict with the base or an error of the specs.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — Views that fail to render**
- *GIVEN* a run whose views fail to render after the base is merged
- *WHEN* the developer submits it
- *THEN* the run stays ready and the ticket names the rendering error

<details><summary>Code and tests (3)</summary>

- code [`_refuse_render`](../../diloom/agent.py#L1234-L1248)
- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- test [`TestAgent.test_views_that_fail_to_render`](../../tests/test_agent.py#L1472-L1497)

</details>

## The report counts the tokens of the run
<a id="agentlocal052"></a>

`agent.local.052` · confirmed · up to date · report

The system SHALL record in the report of a run the tokens it used, input, output, cache read and cache write, summed over every model and every resumed session of the run, beside its cost, and SHALL state them in the report text.

Proof: its tests passed on 2026-12-31.

**Scenario — A run resumed once**
- *GIVEN* a run whose assistant was resumed once after a pause
- *WHEN* its report is written
- *THEN* the tokens and the cost cover both sessions and the report text states the total tokens

<details><summary>Code and tests (7)</summary>

- code [`report`](../../diloom/agent.py#L917-L954)
- code [`TOKENS`](../../diloom/agent.py#L82-L85)
- code [`_tokens`](../../diloom/agent.py#L957-L964)
- code [`summed`](../../diloom/agent.py#L967-L978)
- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`report_text`](../../diloom/agent.py#L995-L1011)
- test [`TestAgent.test_a_run_resumed_once`](../../tests/test_agent.py#L790-L805)

</details>

## The time and the turns of a resumed run cover all its sessions
<a id="agentlocal053"></a>

`agent.local.053` · confirmed · up to date · report

The system SHALL state in the report of a run the time it took and its turns summed over every resumed session of the run, as it does for its cost and its tokens.

Proof: its tests passed on 2026-12-31.

**Scenario — A run resumed once**
- *GIVEN* a run of 10 minutes and 20 turns resumed for 5 minutes and 8 turns
- *WHEN* its report is written
- *THEN* it states 15 minutes and 28 turns

<details><summary>Code and tests (4)</summary>

- code [`summed`](../../diloom/agent.py#L967-L978)
- code [`finish`](../../diloom/agent.py#L834-L868)
- code [`report_text`](../../diloom/agent.py#L995-L1011)
- test [`TestAgent.test_a_run_resumed_once_time_and_turns`](../../tests/test_agent.py#L807-L819)

</details>

## The cost of a run is signed in its comment
<a id="agentlocal054"></a>

`agent.local.054` · confirmed · up to date · report

The system SHALL write, in the signed block of the comment the agent posts on the ticket when a run is built, failed or not submitted, the cost in USD and the tokens of the run.

Proof: its tests passed on 2026-12-31.

**Scenario — A run built**
- *GIVEN* a run that cost 2.01 USD and 3.6 million tokens
- *WHEN* its comment is posted on the ticket
- *THEN* the signed block of the comment holds cost_usd 2.01 and the tokens of the run

<details><summary>Code and tests (7)</summary>

- code [`cost_fields`](../../diloom/agent.py#L981-L992)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- code [`_say_failed`](../../diloom/agent.py#L1037-L1047)
- code [`_refuse_errors`](../../diloom/agent.py#L1091-L1104)
- code [`_refuse_conflicts`](../../diloom/agent.py#L1350-L1365)
- code [`_refuse_render`](../../diloom/agent.py#L1234-L1248)
- test [`TestAgent.test_a_run_built_signs_its_cost`](../../tests/test_agent.py#L821-L844)

</details>

## A graph ignored by git is rebuilt, never staged
<a id="agentlocal055"></a>

`agent.local.055` · confirmed · up to date · submit

When the base is merged into a run at its submission, the system SHALL rebuild the graph of the specs and SHALL stage it only when git tracks it.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — A project ignoring its graph**
- *GIVEN* a spec project whose .gitignore holds openspec/graph.json, and a run held by its base
- *WHEN* the developer merges the base and submits the run
- *THEN* the run is submitted and the graph is not added to the commit

<details><summary>Code and tests (4)</summary>

- code [`take_in_base`](../../diloom/agent.py#L1251-L1308)
- code [`_tracked`](../../diloom/agent.py#L1311-L1314)
- code [`_ignored`](../../diloom/agent.py#L1317-L1319)
- test [`TestAgent.test_a_project_ignoring_its_graph`](../../tests/test_agent.py#L1569-L1618)

</details>

## Each run writes its entry of the release notes
<a id="agentlocal056"></a>

`agent.local.056` · confirmed · up to date · release notes

When the agent builds a ticket, it SHALL write an entry in the Unreleased section of the release notes of the product, drawn from the requirements the run adds or changes and written for the people who use the product, and SHALL commit it with the change request, so that the product review reads it with the rest. When the change request is submitted again, the entry of its ticket SHALL be kept as it is written, reworded on review or not, and never added twice.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — a run adds a requirement**
- *GIVEN* a ticket asks for a new requirement
- *WHEN* the agent builds it and submits
- *THEN* the change request carries one new entry under Unreleased that names the change in plain words

**Scenario — an entry reworded on review**
- *GIVEN* the entry of a ticket was rewritten in French after the review asked for it
- *WHEN* the agent submits the ticket again
- *THEN* the entry stays as rewritten and is not added a second time

<details><summary>Code and tests (10)</summary>

- code [`write_release_notes`](../../diloom/agent.py#L1571-L1594)
- code [`requirements_of_run`](../../diloom/agent.py#L1467-L1480)
- code [`requirement_titles`](../../diloom/agent.py#L1483-L1496)
- code [`release_entry`](../../diloom/agent.py#L1499-L1503)
- code [`with_entry`](../../diloom/agent.py#L1510-L1533)
- code [`RELEASE_NOTES`](../../diloom/agent.py#L1463)
- code [`UNRELEASED`](../../diloom/agent.py#L1464)
- code [`_ticket_tag`](../../diloom/agent.py#L1506-L1507)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_run_adds_a_requirement`](../../tests/test_agent.py#L1074-L1121)

</details>

## A release gathers the entries of the release notes under its version
<a id="agentlocal057"></a>

`agent.local.057` · confirmed · up to date · release notes

When a version of the product is released, the system SHALL move the entries of the Unreleased section of the release notes under that version and its date, so that the release notes of a version list every change merged into it.

Proof: its tests passed on 2026-12-31.

**Scenario — release of a version**
- *GIVEN* three entries under Unreleased
- *WHEN* version 1.4.0 is released
- *THEN* the three entries are listed under 1.4.0 with its date and Unreleased is empty

<details><summary>Code and tests (4)</summary>

- code [`release`](../../diloom/agent.py#L1556-L1568)
- code [`released`](../../diloom/agent.py#L1536-L1553)
- code [`main`](../../diloom/agent.py#L2184-L2279)
- test [`TestAgent.test_release_of_a_version`](../../tests/test_agent.py#L1189-L1208)

</details>

## A change that touches a written guide is flagged with the guide
<a id="agentlocal058"></a>

`agent.local.058` · confirmed · up to date · release notes

When a run changes a capability that a guide written by hand describes (a document under docs/ that the system does not render), the agent SHALL name that guide in its report and propose its update in the change request, instead of leaving the guide out of date.

Proof: its tests passed on 2026-12-31.

**Scenario — a written guide describes the changed capability**
- *GIVEN* docs/installation.md describes the installer
- *WHEN* a run changes how the installer works
- *THEN* the report names docs/installation.md and the change request updates it

<details><summary>Code and tests (10)</summary>

- code [`written_guides`](../../diloom/agent.py#L1600-L1603)
- code [`describes`](../../diloom/agent.py#L1606-L1611)
- code [`guides_of_run`](../../diloom/agent.py#L1614-L1624)
- code [`guides_text`](../../diloom/agent.py#L1627-L1631)
- code [`guides_rule`](../../diloom/agent.py#L469-L473)
- code [`DOCS`](../../diloom/agent.py#L1597)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- code [`submit`](../../diloom/agent.py#L1634-L1715)
- test [`TestAgent.test_a_written_guide_describes_the_changed_capability`](../../tests/test_agent.py#L1133-L1166)
- test [`TestAgent.test_a_written_guide_left_out_of_date`](../../tests/test_agent.py#L1168-L1187)

</details>

## Each finding of a review is settled with the line read
<a id="agentlocal059"></a>

`agent.local.059` · proposed · up to date · review

When an agent reviews the specs of a product, the system SHALL have it settle each finding it is given as applied, rejected or unsettled, applied and rejected with the code or spec location it read to decide, and SHALL record every finding with its outcome in the review; a finding settled without a location SHALL count as unsettled.

Proof: no code yet.

**Scenario — a finding proved wrong**
- *GIVEN* a review whose findings say a requirement has no test, while a test of another name verifies it
- *WHEN* the agent reviews the specs of the product
- *THEN* the finding is recorded rejected, with the path and line of that test, and nothing about it reaches the product owner

## An absence is proposed only after the search is said
<a id="agentlocal060"></a>

`agent.local.060` · proposed · up to date · review

When an agent proposes from what the specs or the code lack (a rule no spec states, a requirement no test verifies, a capability nobody calls), the system SHALL require the proposal to say what was searched and where, and SHALL hold back from the product owner a proposal of an absence that does not.

Proof: no code yet.

**Scenario — an absence without its search**
- *GIVEN* a review whose agent proposes that a rule has no requirement, without saying where it looked
- *WHEN* diloom reads the proposals of the review
- *THEN* that proposal is held back and listed for the developer as missing its search, and the other proposals reach the product owner

## Entries of runs open together merge without conflict
<a id="agentlocal061"></a>

`agent.local.061` · proposed · up to date · release notes

When two runs are submitted while neither is merged, the system SHALL let their change requests merge one after the other with both entries kept under Unreleased in the release notes, without a conflict to resolve by hand.

Proof: no code yet.

**Scenario — two runs open together**
- *GIVEN* two change requests of the agent each adding its entry under Unreleased
- *WHEN* the first is merged, then the second
- *THEN* the second merges without conflict and the release notes hold both entries

## Show a review of the specs in the cockpit
<a id="agentlocal062"></a>

`agent.local.062` · proposed · up to date · 

The cockpit could list the review tickets of a product (marked as a review of that product) apart from the build requests, with their proposals to accept or refuse.

Proof: no code yet.

## The proposals of a review go on a ticket of their own
<a id="agentlocal063"></a>

`agent.local.063` · proposed · up to date · 

When an agent's review of the specs of a product proposes something, the system SHALL open a ticket for that review, assigned to the developer who asked for it, and SHALL post the proposals on it; a review that proposes nothing SHALL open no ticket.

Proof: no code yet.

## A run stopped before its end still counts what it spent
<a id="agentlocal064"></a>

`agent.local.064` · proposed · up to date · 

When a run is stopped by its time limit or by the developer, the system SHALL sign in its failed comment the cost and the tokens of the sessions it knows, and say that the last one is not counted.

Proof: no code yet.

## A ticket asking for a draft is answered with requirements
<a id="agentlocal065"></a>

`agent.local.065` · proposed · up to date · need

When a ticket asks for the draft of a need, the agent SHALL answer it with one to five proposed requirements, each with its statement, an example and the capability of the product it belongs to, posted on the ticket as proposals for the owner, without changing the code nor the specs.

Proof: no code yet.

**Scenario — a need drafted**
- *GIVEN* a ticket asking for the draft of "Validate at once every requirement already built in a domain"
- *WHEN* the developer runs the agent on it
- *THEN* the ticket holds the proposed requirements with their examples and capabilities, and no change request is opened

## A guide declares what it describes
<a id="agentlocal066"></a>

`agent.local.066` · proposed · up to date · 

A guide written by hand MAY name, in a line of its own, the capabilities it describes; the agent SHALL then flag it for any run changing one of them, even when the guide names none of the files changed.

Proof: no code yet.

## A ticket asking for tests changes no code
<a id="agentlocal067"></a>

`agent.local.067` · confirmed · up to date · request kinds

When a ticket asks for the tests of built requirements, the system SHALL tell the assistant to write tests checking the scenarios of each requirement against the code as it is, and to change no code; a scenario the code does not meet is reported as a defect, not fixed.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A scenario the code does not meet**
- *GIVEN* a ticket asking for the tests of a requirement whose second scenario the code does not meet
- *WHEN* the agent writes its tests
- *THEN* the test of that scenario is marked as expected to fail, and the report names the defect

<details><summary>Code and tests (4)</summary>

- code [`WORK`](../../diloom/agent.py#L47-L73)
- code [`kind_of`](../../diloom/agent.py#L439-L445)
- code [`prompt`](../../diloom/agent.py#L476-L541)
- test [`TestAgent.test_a_scenario_the_code_does_not_meet`](../../tests/test_agent.py#L431-L470)

</details>

## The agent drafts what a ticket asks to draft
<a id="agentlocal068"></a>

`agent.local.068` · confirmed · up to date · work kinds

When a ticket asks for a draft (kind draft): a need described in its owner's words, or the rewording of a requirement, the agent SHALL read the specs of the product, write the draft in the form the ticket gives, and post it on the ticket, signed, changing no code and no specs and opening no change request.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A rewording drafted by the agent**
- *GIVEN* a ticket of kind draft asking to reword "Ambiguous ISIN returns the first candidate" as "an ambiguous ISIN must not pick a contract, it must be reported"
- *WHEN* the agent runs on it
- *THEN* a comment on the ticket gives its new title, statement and examples in the form of the ticket, and no branch, commit or change request is made

<details><summary>Code and tests (5)</summary>

- code [`WORK`](../../diloom/agent.py#L47-L73)
- code [`draft`](../../diloom/agent.py#L1825-L1899)
- code [`draft_prompt`](../../diloom/agent.py#L1792-L1822)
- code [`EVENTS`](../../diloom/connectors.py#L870-L871)
- test [`TestAgent.test_a_rewording_drafted_by_the_agent`](../../tests/test_agent.py#L472-L515)

</details>


---

<!-- sources: cap.agent.local, agent.local.001, agent.local.002, agent.local.003, agent.local.004, agent.local.005, agent.local.006, agent.local.007, agent.local.008, agent.local.009, agent.local.010, agent.local.011, agent.local.012, agent.local.013, agent.local.014, agent.local.015, agent.local.016, agent.local.017, agent.local.018, agent.local.019, agent.local.020, agent.local.021, agent.local.022, agent.local.023, agent.local.024, agent.local.027, agent.local.025, agent.local.026, agent.local.028, agent.local.030, agent.local.031, agent.local.032, agent.local.033, agent.local.034, agent.local.035, agent.local.036, agent.local.037, agent.local.038, agent.local.039, agent.local.040, agent.local.041, agent.local.042, agent.local.043, agent.local.044, agent.local.045, agent.local.046, agent.local.047, agent.local.048, agent.local.049, agent.local.050, agent.local.051, agent.local.052, agent.local.053, agent.local.054, agent.local.055, agent.local.056, agent.local.057, agent.local.058, agent.local.059, agent.local.060, agent.local.061, agent.local.062, agent.local.063, agent.local.064, agent.local.065, agent.local.066, agent.local.067, agent.local.068 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
