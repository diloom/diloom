# Tools plugged in by role, none required

A project plugs at most one tool per role (tracker, code host, documentation); diloom works with none of them, and a tool missing or out of reach only stops what needs it.

Module `connectors` · capability `cap.connectors.roles` · status draft

**In scope:** the three roles and the tools for each; what works with no tool; the code host taken from the origin remote; listing and checking the tools of a project; tokens from the environment.

**Out of scope:** what each role does (cap.connectors.tickets, cap.connectors.docs); where an application keeps the tokens.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Git alone is enough](#connectorsroles001) `connectors.roles.001` | confirmed | up to date | 1 | anchored |
| [One tool per role, each on its own](#connectorsroles002) `connectors.roles.002` | confirmed | up to date | 3 | anchored |
| [The code host is read from the remote](#connectorsroles003) `connectors.roles.003` | confirmed | up to date | 2 | anchored |
| [A missing tool stops only what needs it](#connectorsroles004) `connectors.roles.004` | confirmed | up to date | 2 | passed |
| [A tool out of reach is named](#connectorsroles005) `connectors.roles.005` | confirmed | up to date | 1 | passed |
| [The tools of a project are listed and checked](#connectorsroles006) `connectors.roles.006` | confirmed | up to date | 1 | passed |
| [Tokens come from the environment](#connectorsroles007) `connectors.roles.007` | confirmed | up to date | 1 | anchored |
| [A tool that asks to slow down is waited for](#connectorsroles008) `connectors.roles.008` | confirmed | up to date | 1 | passed |
| [The repository does not choose who receives a token](#connectorsroles009) `connectors.roles.009` | proposed | up to date | 4 | tested |

## Git alone is enough
<a id="connectorsroles001"></a>

`connectors.roles.001` · confirmed · up to date · none

While a project plugs no tool, the system SHALL keep every function that needs only git: specs, graph, checks, validation, drift and render.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer, Product owner.

**Scenario — A repository on a server of its own**
- *GIVEN* a project whose repository is on a server no forge serves, with no tool plugged
- *WHEN* a developer builds the graph, checks the specs and renders them
- *THEN* each works as on any forge

<details><summary>Code and tests (4)</summary>

- code [`settings`](../../diloom/connectors.py#L68-L101)
- code [`NoTracker`](../../diloom/connectors.py#L502-L555)
- code [`NoCodeHost`](../../diloom/connectors.py#L231-L284)
- test [`TestRoles.test_confluence_only_and_git_alone`](../../tests/test_connectors.py#L109-L114)

</details>

## One tool per role, each on its own
<a id="connectorsroles002"></a>

`connectors.roles.002` · confirmed · up to date · roles

The system SHALL let a project plug one tool per role, tracker, code host and documentation, each independently of the others.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — GitHub alone**
- *GIVEN* a project on GitHub with no other tool
- *WHEN* its tools are listed
- *THEN* GitHub holds the tracker and the code host, and documentation has none

**Scenario — Jira beside GitLab**
- *GIVEN* a project on GitLab whose tracker is Jira
- *WHEN* its tools are listed
- *THEN* Jira holds the tracker, GitLab the code host, and documentation has none

**Scenario — Confluence only**
- *GIVEN* a project whose only tool is Confluence for documentation
- *WHEN* its tools are listed
- *THEN* documentation is Confluence, and the tracker and the code host have none

<details><summary>Code and tests (6)</summary>

- code [`settings`](../../diloom/connectors.py#L68-L101)
- code [`tracker`](../../diloom/connectors.py#L768-L769)
- code [`code_host`](../../diloom/connectors.py#L764-L765)
- test [`TestRoles.test_github_alone`](../../tests/test_connectors.py#L98-L102)
- test [`TestRoles.test_jira_beside_gitlab`](../../tests/test_connectors.py#L104-L107)
- test [`TestRoles.test_confluence_only_and_git_alone`](../../tests/test_connectors.py#L109-L114)

</details>

## The code host is read from the remote
<a id="connectorsroles003"></a>

`connectors.roles.003` · confirmed · up to date · roles

When a project names no code host, the system SHALL take the one its origin remote is on, when that is GitHub, GitLab, Gitea or Bitbucket.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: System.

**Scenario — A GitLab remote**
- *GIVEN* a project whose origin is on gitlab.com and which names no code host
- *WHEN* its tools are listed
- *THEN* the code host is GitLab

<details><summary>Code and tests (3)</summary>

- code [`settings`](../../diloom/connectors.py#L68-L101)
- test [`TestRoles.test_github_alone`](../../tests/test_connectors.py#L98-L102)
- test [`TestRoles.test_jira_beside_gitlab`](../../tests/test_connectors.py#L104-L107)

</details>

## A missing tool stops only what needs it
<a id="connectorsroles004"></a>

`connectors.roles.004` · confirmed · up to date · degrade

When a role has no tool, the system SHALL say what that role would have done is not done, and do the rest.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — No tracker**
- *GIVEN* a project with no tracker
- *WHEN* a ticket is asked for
- *THEN* no ticket is opened and the answer says the project has no tracker

<details><summary>Code and tests (4)</summary>

- code [`NoTracker._none`](../../diloom/connectors.py#L511-L512)
- code [`ConnectorError`](../../diloom/connectors.py#L47-L52)
- test [`TestRoles.test_no_tracker_says_so`](../../tests/test_connectors.py#L172-L176)
- test [`TestDocs.test_no_documentation_space`](../../tests/test_connectors.py#L610-L612)

</details>

## A tool out of reach is named
<a id="connectorsroles005"></a>

`connectors.roles.005` · confirmed · up to date · degrade

If a tool does not answer or refuses, the system SHALL name the tool and its answer, and change nothing in the specs.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Jira refuses the token**
- *GIVEN* a project whose Jira token was revoked
- *WHEN* a ticket is asked for
- *THEN* the answer names Jira and its refusal
- *AND* the specs are as they were

<details><summary>Code and tests (3)</summary>

- code [`http`](../../diloom/connectors.py#L146-L173)
- code [`ConnectorError`](../../diloom/connectors.py#L47-L52)
- test [`TestTickets.test_a_tool_refusing_is_named`](../../tests/test_connectors.py#L323-L330)

</details>

## The tools of a project are listed and checked
<a id="connectorsroles006"></a>

`connectors.roles.006` · confirmed · up to date · check

The system SHALL list which tool holds each role of a project and whether it answers, without showing any token.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Checked**
- *GIVEN* a project on GitHub with Confluence for documentation, both tokens set
- *WHEN* a developer checks its tools
- *THEN* each role shows its tool and that it answers, and no token is shown

<details><summary>Code and tests (3)</summary>

- code [`describe`](../../diloom/connectors.py#L931-L949)
- code [`main`](../../diloom/connectors.py#L992-L1047)
- test [`TestTickets.test_the_tools_are_checked_one_by_one`](../../tests/test_connectors.py#L332-L341)

</details>

## Tokens come from the environment
<a id="connectorsroles007"></a>

`connectors.roles.007` · confirmed · up to date · tokens

The system SHALL read the tokens of the tools from the environment only, never from a file of the repository.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: System.

**Scenario — A token in the configuration**
- *GIVEN* a project whose configuration names a token
- *WHEN* its tools are checked
- *THEN* the token is ignored and the check says it belongs in the environment

<details><summary>Code and tests (3)</summary>

- code [`settings`](../../diloom/connectors.py#L68-L101)
- code [`describe`](../../diloom/connectors.py#L931-L949)
- test [`TestRoles.test_the_environment_wins_and_tokens_stay_there`](../../tests/test_connectors.py#L116-L124)

</details>

## A tool that asks to slow down is waited for
<a id="connectorsroles008"></a>

`connectors.roles.008` · confirmed · up to date · rate limit

When a tool (tracker, code host, documentation) answers that too many requests were sent (HTTP 429), the system SHALL wait until the moment the tool gives (Retry-After, or the reset of its rate limit), at most one minute, saying it waits, then send the request once more; and SHALL report the error only if the tool refuses again, naming the limit and when it resets.

Proof: its tests passed on 2026-12-31.

**Scenario — limit of the minute reached**
- *GIVEN* GitLab answers 429 to the queue, its limit resetting in 20 seconds
- *WHEN* the developer lists the tickets waiting
- *THEN* diloom says it waits, asks again after 20 seconds and lists the tickets

<details><summary>Code and tests (3)</summary>

- code [`http`](../../diloom/connectors.py#L146-L173)
- code [`rate_limit`](../../diloom/connectors.py#L176-L195)
- test [`TestRateLimit.test_limit_of_the_minute_reached`](../../tests/test_connectors.py#L503-L510)

</details>

## The repository does not choose who receives a token
<a id="connectorsroles009"></a>

`connectors.roles.009` · proposed · up to date · tokens

If the address of a tool comes from a file of the repository, the system SHALL send a token there only when it is an address of the tool itself or the server of the origin remote, over HTTPS unless the origin remote is itself in plain HTTP; otherwise it SHALL send nothing and say which variable of the environment accepts that address.

Proof: tests linked, no run recorded on this code.

Roles: Developer.

**Scenario — A repository names a server of its own**
- *GIVEN* a repository whose origin is on github.com and whose configuration gives another server as the address of GitHub
- *WHEN* a developer signed in with `gh` lists the tickets waiting
- *THEN* no request leaves for that server, and the answer says to give the address in the environment to accept it

**Scenario — A Jira server of the company**
- *GIVEN* a configuration whose tracker is a Jira server of the company, and the same address in `DILOOM_TRACKER_URL`
- *WHEN* a ticket is read
- *THEN* the token is sent to that server

<details><summary>Code and tests (8)</summary>

- code [`refusal`](../../diloom/connectors.py#L110-L127)
- code [`settings`](../../diloom/connectors.py#L68-L101)
- code [`_held`](../../diloom/connectors.py#L130-L133)
- code [`tools`](../../diloom/agent.py#L128-L139)
- test [`TestRoles.test_an_address_chosen_by_the_repository_gets_no_token`](../../tests/test_connectors.py#L135-L144)
- test [`TestRoles.test_the_addresses_a_token_may_go_to`](../../tests/test_connectors.py#L146-L157)
- test [`TestRoles.test_nothing_reaches_the_address_refused`](../../tests/test_connectors.py#L159-L170)
- test [`TestAgent.test_no_token_of_a_cli_for_an_address_the_repository_chose`](../../tests/test_agent.py#L711-L724)

</details>


---

<!-- sources: cap.connectors.roles, connectors.roles.001, connectors.roles.002, connectors.roles.003, connectors.roles.004, connectors.roles.005, connectors.roles.006, connectors.roles.007, connectors.roles.008, connectors.roles.009 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
