# What a change does: `diloom diff`

> **Experimental.** In the last blind measure, 26 alerts out of 41 were right (63 %). Read it as questions for the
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

It reads what the framework declares. A FastAPI route that answers a plain `dict` says nothing of its fields, and nothing is
said of them. What a handler checks in its own code is not compared, so a guard that
changed is a question for the reviewer, not a verdict. A quiet answer is no security audit.

## Does it cry wolf?

Still too often: in the last round, 26 alerts out of 41 were right (63 %), and 6 were wrong. Measured on 26 and 27 December 2026 on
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

From the fifth round on, it affirms only when nothing suggests another reading. The other cases are listed apart, under "Guard gone,
to check", with the reason: the handler checks itself, a dependency it cannot follow, the same guard gone from many routes at once.
The causes of the wrong lines were fixed after each round, the last one included; each row was measured before the fixes it led to.
In the tenth, six more alerts are left out: our script had compared a release with an older one, so the guard had been added, not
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

- [Getting started](getting-started.md): from what changed to what should be true.
- [Frameworks and languages](frameworks.md): what is read, and what is not.
