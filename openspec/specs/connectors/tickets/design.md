# Tickets of builds: design notes

How the rules of `spec.md` are built. Not rules themselves.

- `diloom ticket open --title T [--body-file F] [--label L]`, `diloom ticket
  read REF`, `diloom ticket close REF --note N`: one JSON object on stdout,
  `ok` true or false (`connectors.tickets.008`). REF is the number of an issue
  (`12`) or the key of a Jira work item (`SHOP-12`).
- Trackers: `GitHubIssues`, `GiteaIssues`, `GitLabIssues`, `JiraTracker`,
  `NoTracker`. Jira Cloud REST v3 with basic auth (user e-mail and API token):
  `POST /rest/api/3/issue` (project key, issue type Task, labels, description
  in Atlassian Document Format); read `status.statusCategory.key` (`done` is
  closed), `assignee.displayName`, the last comment not written by an app
  account; close: comment, then the first transition whose target is in the
  done category.
- The block (`connectors.tickets.002`): the body of a ticket is Markdown ending
  with `<!-- diloom ... -->`. GitHub, GitLab and Gitea hide the HTML comment;
  for Jira the Markdown is turned into ADF (headings, paragraphs, bold) and the
  block becomes a `codeBlock` of language `diloom`. The `diloom-build` skill
  reads either form.
- Change requests (`004` to `006`): when the tracker and the code host are the
  same forge, those closing the issue (GitHub GraphQL
  `closedByPullRequestsReferences`, GitLab `issues/:iid/closed_by`, Gitea: the
  pull requests whose body says `#n`); otherwise those naming the key: GitHub
  search `repo:R is:pr KEY` then each pull request for `merged`, GitLab
  `merge_requests?search=KEY`, Bitbucket `pullrequests?q=title~"KEY" OR
  source.branch.name~"KEY"` over all states, Gitea the pull requests of all
  states filtered by title, body and branch.
- States: `open`, `merged`, `closed` whatever the forge says.

## Events (`009`, `010`)

- A comment signed by diloom ends with a block like that of the ticket body,
  `<!-- diloom\nevent: question\n-->` (a `diloom` code block on Jira):
  `signed(event, text)` writes it, `events(comments)` reads them back.
- Kinds: `taken` (a run starts or resumes), `question`, `answer` (from Diloom Cockpit),
  `failed`, `built` (the summary, with the change request), `given-back`.
  A comment of a person, not signed, is the event `comment`; app and bot
  accounts are left out.
- `diloom ticket read` adds `events: [{event, text, at}]`, oldest first;
  `comment` stays the last comment of a person, never a signed one.
- `diloom ticket comment REF --body-file - [--event E] [--field K=V ...]`:
  the fields go in the block (`verdict: changes`) and come back with the event.
  Kinds also include `product-review`, `proposal`, and `not-submitted`
  (agent.local.031), and `draft` (the draft a ticket of kind draft asks,
  posted by the agent with its cost, agent.local.068).
- Jira comments are read through `adf_markdown`, so that the block survives.

## Change requests on demand (`012`)

- `diloom change open --branch B --base M [--title T] [--body-file F|-]` and
  `diloom change read URL`: one JSON object on stdout, `ok` true or false, as
  `diloom ticket` (`008`). They need the code host only, not the tracker.
- `open` goes through the `open_change` the agent uses (GitHub, Gitea, GitLab,
  Bitbucket) and answers `{url, state: open, code_host}`; the title defaults
  to the branch.
- `read` answers `{url, state, code_host}` through `change(url)`, the address
  being of this repository or of another of the same server (`other`, as for
  the announced change requests of `011`). An address that is no change
  request, or a project with no code host, is refused.
