# What a change does: `diloom diff`

> **Experimental.** In the last two blind measures, 34 alerts out of 55 were right (62 %). Read it as questions for the
> reviewer. The [full measure](#does-it-cry-wolf) is below, wrong alerts included.

It needs no specs and no setup: it compares two versions of an application and says what moved in its behaviour.

```sh
uvx diloom diff            # what you, or your agent, just changed
uvx diloom diff main       # against a branch, a tag, a commit
uvx diloom diff --work     # also the functions changed, and the tests to run
```

```text
206 files changed: 1 route lost every guard, 6 rules changed.

Lost every guard
  GET     /api/public/workspaces/{slug}/projects/{project_id}/anchor/   IsAuthenticated → no guard
          apps/api/plane/space/views/project.py:57
```

That is two weeks of [Plane](https://github.com/makeplane/plane) (`4255b8a2b..6f1405541`), read in 4 seconds. The
line is right: a commit of the project reopened that route on purpose, and says so. Yours may not.

A diff shows lines. `diloom diff` shows behaviours: which routes appeared or went, **who may call each one**,
which validation rules, constraints and access rights changed, and for FastAPI **what they answer**: a field of the
response that goes, changes type or may be null, a new error.

- **Nothing to set up.** No configuration, no annotations, no specs, no account.
- **No model.** The same code gives the same answer, offline. Your code is read, never run nor sent.
- **FastAPI, Flask, Django (REST framework), Laravel, Next.js, Odoo**, several in one repository.
- **Spring (Java), on trial**: a guard gone is always a question. Needs the [Java parser](frameworks.md#other-languages), downloaded once.

It follows a guard to where it is written: on the route, its router or its group, in a dependency, in what Flask runs
before every route, in a function of the same file that a Next.js handler calls. Routers included in a loop and Laravel
routes written in a list are read too.

It reads what the framework declares. A FastAPI route that answers a plain `dict` says nothing of its fields, and nothing is
said of them. Apart from that, what a handler checks in its own code is not compared, so a guard that
changed is a question for the reviewer, not a verdict. A quiet answer is no security audit.

## What no test checks

Most changes touch no route and no rule: a computation corrected, a case added. `diloom diff --work` looks for the tests of
each function you changed. Here, a tax rate was corrected, two calls below a route:

```text
$ uvx diloom diff --work
3 functions changed, 2 with no test found, 1 of them behind a route.

No test found (2)
  _rate  (used by POST /orders)  app/prices.py:4
  label  app/prices.py:12

Functions with tests (1)
  orders  (1 test)  app/main.py:8

Run them:
  python -m pytest tests/test_orders.py::test_orders
```

- **What a route needs comes first**, with the route. Scripts come last; migrations, test data and methods only declared
  are not counted.
- **A test counts when it reaches the function**: by its name, by its route, through other functions, a fixture or a helper.
- **It is a question, not a verdict.** The tests are found by reading, not by running them: one may reach the function in
  a way that is not read. In Python, `pytest --cov --cov-context=test` leaves a `.coverage` that says what really ran, and
  it is used when it is there.

## Does it cry wolf?

Still too often: in the last two rounds, 34 alerts out of 55 were right (62 %), and 10 were wrong. Measured from 26 December 2026 to 2 January 2027 on
projects it had never read, each release against the one before, the code frozen before each round, every route said to have lost
every guard checked by hand:

| Round | Projects | Comparisons | Right | Debatable | Wrong | Comparisons with a wrong one |
|---|---|---|---|---|---|---|
| First four, chosen by hand | 77 | 596 | 8 | 4 | 59 | 9 |
| Fifth, chosen by hand | 79 | 592 | 4 | 1 | 2 | 2 |
| Sixth, drawn at random on GitHub | 240 | 1 657 | 3 | 1 | 17 | 8 |
| Seventh, drawn at random | 391 | 2 727 | 4 | 2 | 85, one rewrite made 84 | 2 |
| Eighth, drawn at random | 695 | 4 465 | 10 | 1 | 2 | 2 |
| Ninth, drawn at random | 1 714 | 9 198 | 19 | 5 | 5 | 4 |
| Tenth, what was left of the same draw | 741 | 3 821 | 4 | 0 | 1 | 1 |
| **Eleventh, a new draw, smaller or older projects** | 3 106 | 15 762 | **26** | 9 | **6** | 4 |
| **Twelfth, found by their dependencies** | 2 525 | 9 901 | **8** | 2 | **4** | 3 |

From the fifth round on, it affirms only when nothing suggests another reading. The other cases are listed apart, under "Guard gone,
to check", with the reason: the handler checks itself, a dependency it cannot follow, the same guard gone from many routes at once.
The causes of the wrong lines were fixed after each round, the last one included; each row was measured before the fixes it led to.
The twelfth gave 14 alerts, fewer than the 20 we had asked for beforehand to conclude: alone, it proves nothing. Three more are left out of
it, a release compared with one of an older line. In the tenth, six more alerts are left out: our script had compared a release with an older one, so the guard had been added, not
removed.

Debatable: the guard did go, and the route no longer does anything worth guarding, or the check was made elsewhere.

Silence is not a guarantee either: in the last round, it could read no route in three projects out of ten (libraries and front ends among
them), and some declare their routes in ways it still cannot read. It names the files of routes it could not read when it recognises them.

And with [tools/bench_diff.py](../tools/bench_diff.py), on 13 Python projects:

| | |
|---|---|
| Files written again from their syntax tree, behaviour unchanged | 8 229 files, 2 million lines: **0** false alarms |
| Guards removed at random from places it reads | 224: **224** found |

The second table says it misses nothing among the guards it reads. It does not say it reads every guard of every project. When
something it does not know takes the place of a guard, it asks ("is it a guard?"); when it reads no route, or when most went at
once, it says so. A way of declaring routes it does not know can still go unseen: that is the report we want most.

## On every pull request

`action.yml` posts it as one comment, kept up to date; `fail-on-opened: true` fails the check when a route loses
its last guard. On GitLab and Gitea: `diloom diff --comment` in a job.

## When it is meant

A route can be opened on purpose. Say so once, with the reason:

```sh
uvx diloom diff --accept "GET /health" --reason "probes of the load balancer"
```

In VS Code, **It is meant**, on the line of the alert, [does the same](editors.md#answer-an-alert).

It is written in `.diloom-accepted.yml`, to commit with the change. Nothing is hidden: the alert moves to a list of its
own, with the reason and who gave it, in the terminal, the editor and the comment of the change request, and
`fail-on-opened` lets it pass. It holds for that route and that change of guards: if the route loses another guard, it is
an alert again. `--withdraw "GET /health"` takes it back.

```text
$ uvx diloom diff
2 files changed: 1 accepted with a reason (2 routes read).

Accepted, with a reason
  GET /health   current_user → no guard: a route one calls before signing in?
          probes of the load balancer (Ada, 2027-01-02)
```

Whoever opens a change request can write in that file. If the check protects you from your own contributors, have it
reviewed: one line in `CODEOWNERS`, `/.diloom-accepted.yml @security`, with the review of code owners required.

## For your coding agent

One line in `AGENTS.md` or `CLAUDE.md`:

> Before you say you are done, run `uvx diloom diff` and explain every guard that changed.

## A product, told by its code

```sh
uvx diloom story           # one HTML page: each release, what it brought, who may call what
```

[Open WebUI](https://github.com/open-webui/open-webui) went from 192 to 843 routes between v0.2.0 and v0.14.3: the
page shows channels arrive in v0.5.0 and calendars in v0.9.0, in 13 seconds (`--releases 14`).

## Where to go next

- [In your editor](editors.md): the same comparison while you write, and an alert answered from its line.
- [Getting started](getting-started.md): from what changed to what should be true.
- [Frameworks and languages](frameworks.md): what is read, and what is not.
