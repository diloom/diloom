# Connect your tools

Your tracker, your code host, your documentation: all optional.

diloom needs no tool but git. A project plugs at most one tool per role, each
on its own:

| Role | Tools | Used for |
|---|---|---|
| tracker | GitHub, GitLab, Gitea, Jira | the tickets of build requests |
| code host | GitHub, GitLab, Gitea, Bitbucket | the change requests that deliver a ticket |
| documentation | Confluence | the specs published read-only, pages imported as proposals |

The code host is read from the `origin` remote, and the tracker is the code
host unless said otherwise. Other tools go in `openspec/config.yaml`, tokens
in the environment only (a token in the file is ignored):

```yaml
connectors:
  tracker: jira
  tracker_url: https://acme.atlassian.net
  tracker_project: SHOP
  docs: confluence
  docs_url: https://acme.atlassian.net
  docs_space: SPECS
  docs_parent: Specs
```

```
export DILOOM_TRACKER_USER=ann@acme.com DILOOM_TRACKER_TOKEN=...   # Jira
export DILOOM_CODE_HOST_TOKEN=...                                   # GitHub/GitLab
export DILOOM_DOCS_USER=ann@acme.com DILOOM_DOCS_TOKEN=...         # Confluence
diloom connectors --check        # each tool, and whether it answers
diloom publish                   # a page per product and per capability
```

A token goes only to the tool itself (github.com, gitlab.com, bitbucket.org, `*.atlassian.net`) or to the server of
your `origin` remote. For any other address, such as a Jira server of your company, each person gives it in their own
environment (`export DILOOM_TRACKER_URL=https://jira.acme.com`): a repository cannot choose alone who receives your
tokens.

Every setting has its `DILOOM_<ROLE>_<KEY>` variable (`DILOOM_TRACKER`,
`DILOOM_CODE_HOST_URL`, `DILOOM_DOCS_SPACE`...). A tool missing or out of reach
stops only what needs it, and the answer names it. Commands answer JSON for
applications (`--json`). Specs: `cap.connectors.*`.

## Where to go next

- [The local agent](local-agent.md): what the tickets are for.
