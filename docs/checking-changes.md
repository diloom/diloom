# Checking changes

A requirement is worth keeping only while it is true. diloom looks at what a change touches, finds the requirements
written on that code, and asks one question: does the code still do what they say?

```text
your change  →  the functions it touches  →  the requirements written on them  →  a verdict for each
```

Three places to ask it, from the closest to the widest:

| Where | Command | Model |
|---|---|---|
| before a commit | `diloom drift --staged --delegate` | your coding assistant |
| at each commit and push | `diloom hooks install` | none by default |
| on each merge request | the job `diloom init` writes | an API key, optional |

A **violation** means the code broke the rule: fix the code. An **evolution** means the rule changed on purpose:
diloom proposes the new wording, and you accept it into the spec.

Three kinds of requirements are judged:

- those written on the code that changed;
- those written on code that goes through it, up to three calls away: changing a helper of another file can break a rule
  written on the function that calls it, and the drift then names the helper;
- those no call leads to, when the model sees a link: a value kept in the session and read elsewhere, a setting, a hook
  of the framework. It names eight at most, and each is then judged with the code it cites. This takes one more call of
  the model for each change.

The requirements of the last two kinds that still hold are counted in one line, and the changed files from which no
requirement is reached through a call are named.

How far to trust it, measured on applications diloom had never read: a rule broken in the function it is written on was
seen 12 times out of 12. A rule broken from elsewhere was seen 16 times out of 32, and in 5 more cases the same change
was reported on another rule. One harmless change out of 34 raised a false alarm, whose cause is corrected. So a rule
broken from a distance can still go unseen: keep the tests.

A terminal shows the verdicts as text. The full report is Markdown, in `spec-drift-report.md`; it is also what the
command prints when its output goes to a file or another command.

No requirements yet? [`diloom diff`](diff.md) needs none: it says what a change does to the routes and the declared rules,
and, with `--work`, which functions no test seems to reach (experimental).

## While coding: git hooks

`diloom hooks install [--strict] [--judge] [--no-push]` writes a pre-commit and a
pre-push hook (an existing hook is kept and called first).

| Hook | Runs | Model | Typical time |
|---|---|---|---|
| pre-commit | `diloom precommit`: staged files only; broken anchors (with a rename hint when the body is unchanged), `check` of staged specs, access changes between HEAD and the index (guard lost, made public, new unguarded entry point with effects, new client-writable property, new signal) | none (`--judge` adds the model drift check of the staged changes) | 2 s with a warm symbol cache; nothing staged in specified code: immediate |
| pre-push | `diloom prepush`: the same deterministic checks over the whole branch (merge base to HEAD); the model drift check only when a provider is configured explicitly (`SPEC_LLM_PROVIDER`, `SPEC_LLM_API_KEY` or `SPEC_LLM_CMD`), else a reminder to ask the coding assistant (`diloom drift --delegate`) | none by default | about 2 s |

When spec sources are staged (`openspec/specs`, `journeys`, `products`, `roles.yml`),
pre-commit also checks that `openspec/graph.json` and `docs/` were rebuilt and
staged (`diloom graph && diloom render`). The render only calls the model
for capabilities whose text changed (narrative cached by input hash).

When the application is in a folder of its repository (`backend/`), run the command there: the hooks check that
folder, and the other applications of the repository keep their check.

Advisory by default; `--strict` blocks on broken anchors, failing checks and drift.
Skip once with `DILOOM_SKIP=1` or `git commit --no-verify`. `diloom drift
--staged` is the model check of the index on its own. Parsed symbols are cached
by file content under `~/.cache/diloom/symbols` (`DILOOM_CACHE`).

## Tests settle verdicts first

`diloom drift --tests <results>` (or
`SPEC_DRIFT_TESTS`, globs, several joined by `:`) reads the results of a test
run on the code being checked: JUnit XML (pytest, PHPUnit, Vitest, Jest...) or
a log the framework pack knows how to read (`test_log:` in `odoo.yml`, for the
Odoo server log). A requirement whose linked test fails has drifted
(violation); a `confirmed` requirement whose linked tests all ran and passed,
none of them changed by the diff, is compliant. Neither asks the model; what
is left (no test, a test not run, skipped or changed) is judged as before.
In CI, make the drift job depend on the test jobs and read their artifacts.

## A proof holds for the code it checked

Each requirement has a fingerprint of
the code of its anchors (spaces ignored) and one of its wording. `diloom proofs
stamp --results <results>` records a test run in `openspec/proofs.yml`: each
requirement whose tests all ran, passed or failed, with both fingerprints;
`diloom prove` records the tests it links the same way, as `linked`. The journey
runner records the fingerprints of the requirements each journey meets
(`diloom proofs print <journey> --json`). `diloom graph` compares them with the
current ones: a journey played on other code is said and no longer counts as
passed, a proof whose code or wording changed is stale (`diloom proofs list`, the
`stale` indicator). unittest writes no JUnit: diloom's own tests do with
`DILOOM_JUNIT=out.xml tools/test.sh` (`tools/junit.py`, usable for any unittest
suite), and `tools/ci.sh`, which runs what the pipeline of this repository runs. Proofs recorded before the fingerprints existed are read as
they are.

Each requirement then has the level of its strongest proof that still holds
(`proof_level` in the graph and in the MCP answer), from the weakest: `none` (no
anchor that resolves), `anchored`, `stated`, `tested` (linked tests, their proof
neither stale nor failed), `passed` (a run recorded on the current code and
wording) and `played` (a journey meeting it passed on the current code).
`diloom query levels [--below tested]` counts them and lists the weakest; each
product counts its requirements by level, and the `proved` indicator is the share
at `tested` or above.
A scenario that only walks the happy path proves less than it seems.
`diloom query cases [--capability cap.x.y]` lists the requirements none of whose
scenarios describes a refusal, an error or what does not happen, read from the
words of their WHEN and THEN steps. It is a hint for whoever writes the
scenarios, never a warning of the graph.

## Where to go next

- [Working with your assistant](assistants.md): how a request goes to a model, and what leaves your machine.
- [Set up a project with your team](team-setup.md): the check in CI, advisory first, then blocking.
