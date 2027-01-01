# Security policy

## Reporting a vulnerability

Report it privately: [Security > Report a vulnerability](https://github.com/diloom/diloom/security/advisories/new).
Please do not open a public issue for it.

Say what you can: the version (`diloom --version`), how to reproduce it, and what it lets someone do. We aim to answer
within 5 working days, and to ship a fix or explain our decision within 30 days. You are credited in the advisory,
unless you prefer not to be.

## Supported versions

Fixes go in the latest version, on PyPI for the command and on the Visual Studio Marketplace for the extension.
Older versions are not patched.

## What counts

diloom runs on your machine or in your CI, with your own permissions, over repositories you may not have written. The
code it reads, and the `openspec/` folder beside it, are what an attacker could control.

| A vulnerability | Not a vulnerability |
| --- | --- |
| Code run only because diloom read or compared a repository | A command you configured yourself (`SPEC_LLM_CMD`, `DILOOM_AGENT_COMMAND`) doing what it says |
| A token or a file sent to a place you did not choose | Code excerpts sent to the model you configured: see below |
| A file written outside the repository, its worktrees and the cache of diloom | A file written where you asked |
| A script run in the pages diloom builds, or in the extension, from the text of a spec | A wrong or missed result: open an issue |

`diloom agent` is different: it starts a coding assistant, and the `agent:` settings of `openspec/config.yaml` may name
the command it runs. Use it only on repositories you trust.

Not sure? Report it, and we will look at it together.

## What diloom does on your machine

| | |
| --- | --- |
| Telemetry | None, in the command or in the extension. |
| Model | The commands that need a model send it excerpts of your code: the one of `SPEC_LLM_*`, or Claude Code when it is installed. Quoted values given to names such as `password` or `token` are masked first; this is a help, not a guarantee. `diloom diff` uses no model. |
| Other connections | The tracker, code host and documentation you plug in ([connectors](docs/connectors.md)), the grammars that `diloom languages --get` downloads, and PyPI when you ask the extension to install the command. |
| Tokens | Read from the environment. `diloom agent` also takes the one of `gh` or `glab` when you are logged in there. |
| Programs | git, and when a command needs them: Claude Code or the assistant you chose, `gh`, `glab`, Semgrep, your tests. |
| Editor | The extension does not run in a folder opened in Restricted Mode. |
