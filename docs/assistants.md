# Working with your assistant

Most of diloom uses no model. This page is about the few steps that do, who answers them, and what they send.

## Who answers

diloom itself is deterministic. The few tasks that need a model (extraction,
drift verdicts, plain-language texts, gate verification) run in one of two ways:

**On a laptop: delegation (no connector, any assistant).** A step run with
`--delegate` writes self-contained requests under `.diloom/requests/<step>/`
(git-ignored); `diloom next` lists them with the file each answer goes to and
the command to run afterwards; the coding assistant of the session answers them
(with the developer's own subscription, whatever the tool); `--collect`
validates the answers and continues.

| Step | Delegate | Collect |
|---|---|---|
| extraction of a unit | `diloom bundle <unit> --delegate` | `diloom bundle <unit> --collect` (twice when the gate asks for a verification) |
| drift of the branch / of staged changes | `diloom drift [--staged] --delegate` | `diloom drift [--staged] --collect` |
| plain-language texts | `diloom render --delegate` | `diloom render --collect` |

The assistant knows the protocol from the diloom skills (Agent Skills format)
that `diloom init --tools <ids>` installs once in `.agents/skills/`
(`diloom`, `diloom-extract`, `diloom-write`, `diloom-drift`, `diloom-render`,
`diloom-build`); tools
that do not read that folder get links from their own (`.claude/skills/`).
`diloom tools` lists the supported assistants (registry
`diloom/assistants.yml`, layout aligned on OpenSpec 2.x); `diloom update`
refreshes the installed skills after an upgrade.

**In CI, or for scripted runs: a provider.** `SPEC_LLM_PROVIDER` (default `auto`):

| Provider | When | Configuration |
|---|---|---|
| `api` | CI | `SPEC_LLM_API_KEY`, `SPEC_LLM_BASE_URL`, `SPEC_LLM_MODEL` (OpenAI-compatible endpoint, including self-hosted) |
| `cmd` | any CLI | `SPEC_LLM_CMD`, a command reading the prompt on stdin |
| `claude-code` | optional, laptop | the local `claude` CLI and its login; refused when `CI` is set unless chosen explicitly |

`auto` picks `cmd`, then `api` when a key is set, then `claude-code` outside CI.
The model is chosen per task: `SPEC_LLM_MODEL_<TASK>` (`NARRATIVE`, `JUDGE`,
`EXTRACT`, `VERIFY`, `LINK`), else `SPEC_LLM_MODEL` (on `claude-code`: haiku for the
narrative, sonnet otherwise). `diloom bundle <unit> --run` chains the
extraction with a provider. Every provider call appends its token usage to
`~/.cache/diloom/usage.jsonl`; delegated requests and answers are logged there
too (provider `delegate`, size estimated at 4 characters a token).

## Extraction is incremental

Each answer (`<cap>/spec.yml`) records the hash
of the request it answered; `bundle --run` and `--delegate` ask again only for
capability groups whose request changed (code of the group, entry points,
roles, rules), and `diloom bundle <unit>` alone shows which ones are
`up to date`. A `spec.md` edited by hand is never overwritten: a new
extraction goes to `spec.extracted.md` to merge (`--overwrite` to replace).
`--force` asks for every group; `--adopt` marks the answers of specs extracted
before this cache as current, without a model call.

## Let your agent read the specs

`diloom mcp` serves the specs, read-only, to any agent (`claude mcp add diloom -- diloom mcp --repo .`). Its `weakest` tool lists the requirements under a level, weakest first, with how
each is proved and its code, so the agent knows what to test first.

## Where to go next

- [Checking changes](checking-changes.md)
- [The local agent](local-agent.md): your assistant builds a ticket, start to finish.
