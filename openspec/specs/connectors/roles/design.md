# Tools plugged in by role: design notes

How the rules of `spec.md` are built. Not rules themselves.

- `diloom/connectors.py` holds the roles; `diloom/forge.py` keeps what CI needs
  (report on the review, open a review) and gives the code host its defaults.
- Settings, read by `connectors.settings(repo, spec_root)`: the `connectors:`
  key of `openspec/config.yaml`, then the environment, which wins:

  | role | config.yaml | environment |
  |---|---|---|
  | tracker | `tracker`, `tracker_url`, `tracker_project` | `DILOOM_TRACKER`, `DILOOM_TRACKER_URL`, `DILOOM_TRACKER_PROJECT`, `DILOOM_TRACKER_USER`, `DILOOM_TRACKER_TOKEN` |
  | code host | `code_host`, `code_host_url`, `code_host_repo` | `DILOOM_CODE_HOST`, `DILOOM_CODE_HOST_URL`, `DILOOM_CODE_HOST_REPO`, `DILOOM_CODE_HOST_TOKEN` (then `SPEC_FORGE_TOKEN` and the forge's own names) |
  | documentation | `docs`, `docs_url`, `docs_space`, `docs_parent` | `DILOOM_DOCS`, `DILOOM_DOCS_URL`, `DILOOM_DOCS_SPACE`, `DILOOM_DOCS_PARENT`, `DILOOM_DOCS_USER`, `DILOOM_DOCS_TOKEN` |

  Tools: tracker `github | gitlab | gitea | jira | none`, by default the code
  host when it has issues (GitHub, GitLab, Gitea); code host `github | gitlab |
  gitea | bitbucket | none`, by default `forge.detect()` on the origin remote
  (`connectors.roles.003`); docs `confluence | none`, by default none.
- A key ending in `token` in `config.yaml` is ignored, with a warning
  (`connectors.roles.007`).
- An address read from `config.yaml` receives a token only when `refusal` accepts it
  (`connectors.roles.009`): the hosts of `OFFICIAL`, the host of the origin remote, or a
  host given in a `DILOOM_<ROLE>_URL` variable. Otherwise the role keeps its address (for
  the links), loses its token, and `_held` raises before any request. `gh` is asked for
  the token of the host called, never for the one of github.com for another server.
- `diloom connectors [--check] [--json]` (`connectors.roles.006`): one line per
  role, the tool, where, `token set` or not, and with `--check` one light call
  per tool (the repository, the Jira project, the Confluence space).
- Errors: `ConnectorError(tool, message)`; every command catches it and answers
  `{"ok": false, "tool": ..., "error": ...}` (`connectors.roles.005`). Nothing
  of the specs is written by these commands, except `diloom import-page`.
- HTTP with `urllib` only: no dependency added to diloom.
- A tool answering 429 (`connectors.roles.008`), in `http`, so the tracker, the
  code host and Confluence all get it: `rate_limit` reads the moment from
  `Retry-After` (seconds or an HTTP date), else `RateLimit-Reset` /
  `X-RateLimit-Reset` (epoch seconds as GitLab and GitHub give it, seconds left,
  or an ISO date as Jira gives it), and the limit from `RateLimit-Limit` /
  `X-RateLimit-Limit`. The wait is capped at one minute (`MAX_WAIT`); a 429
  giving no moment is waited for the whole minute. The wait is said on stderr,
  so the JSON on stdout stays alone. A second 429 raises the `ConnectorError`
  naming the limit and the time of its reset. `forge.py` (CI reports) is not
  covered.
