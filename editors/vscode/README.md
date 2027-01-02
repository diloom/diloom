# diloom: see what your change does, and what no test checks

You, or your coding assistant, just changed forty files. What does the product do
differently, and which of it would no test catch? The **Changes** view says it before you commit:

![The Changes view: a route that refunds an order lost its guard, with the code before and after](https://raw.githubusercontent.com/diloom/diloom/main/editors/vscode/images/changes.png)

- the routes that **lost every guard**, are guarded differently, or are now guarded;
- the routes that are new, gone or moved;
- the rules your code declares (validation, constraints, access rights) that were
  added, dropped or reworded, the access rights that let more people in first;
- on FastAPI, the fields and statuses the routes answer differently;
- the functions changed that **no test was found for**, those a route needs first, with the route;
- the tests of the others, ready to run, and, in a project with specs, the requirements to keep true.

The beaker button above the list runs those tests in a terminal.
Tests are found by the names and routes they use, through the functions that call the one
you changed, the fixtures and the helpers of the tests. "No test found" is a question: a test may reach
the function in a way that is not read. In Python, when your tests ran under coverage.py, the view takes what they
really ran instead: `pytest --cov --cov-context=test` leaves a `.coverage` it reads.

It reads **FastAPI, Flask, Django, Laravel, Next.js and Odoo**. There is nothing to
configure, no account, and no model: the same change always gives the same answer.

## Start

1. Open a git repository and click the diloom icon.
2. Click **Install the diloom command**, the program that reads your code. It is installed with uv, pipx or your
   Python 3.10 or later, after showing you how. In a terminal instead: `uv tool install --python ">=3.10" "diloom[lsp]"`; the extension
   finds it by itself.

**diloom: First steps**, in the command palette, goes with you from there to a first
requirement read. The **…** menu of each view opens it too, with the documentation and
a report of a problem.

The same is written **above each route, in its code**, as soon as its file is open: which guard is gone, which one took
its place, a new route, a response that differs. Click it to see the file before and after. The setting
`diloom.changesInCode` turns it off.

Click a line of the view to open its code; the button at its right shows the file before and
after. The view compares your files, saved or written by an assistant, with the
start of your branch; **Compare with…** takes the last commit, another branch or a
tag. The number on the icon counts the routes and access rights now open to more
people.

On an alert, two more buttons: **Ask my assistant to look at it** hands it the route, its
code and the version before, and asks it to explain before it edits; **It is meant** asks you why, and keeps your answer in
`.diloom-accepted.yml`, to commit. The alert then moves to *Accepted, with a reason*, for you, your team and the change request.

**This comparison is experimental.** In the last two blind measures, on public projects it had never read, 34 of its
55 alerts of a route that lost every guard were right (62 %), 11 debatable and 10 wrong: take them as questions for the
reviewer, not as verdicts.
What a handler checks inside its own code is not read. When diloom cannot read a route, it says so.
[How it was measured](https://github.com/diloom/diloom/blob/main/docs/diff.md#does-it-cry-wolf).

In a terminal or in CI, `diloom diff` says the same thing.

## Specs, when you want them

diloom also writes down what the code does, as requirements linked to the
functions that implement them and the tests that verify them. In the **Specs**
view, **Set Up Specs** looks at the folder, asks which application to describe when it
holds several, then creates them with the code or in a separate folder (code you do
not own: nothing is written in the repository). It names a small unit to start with:
extract it, and read what was written.

![A requirement beside the code that applies it: its scenario, its code, its tests](https://raw.githubusercontent.com/diloom/diloom/main/editors/vscode/images/requirement.png)

From then on:

- **Specs** lists the units of the code, by product: **Extract** writes the
  requirements of one, and a unit opens on its requirements, their code and tests;
- **This file** lists the requirements of the file you are editing; hover a
  function to read them, or click the line above it;
- **To review** appears when a requirement and its code may no longer agree;
- **Journeys** lists what users do with each product, step by step, and which
  requirements they meet;
- **Builds** lists the tickets ready to be built, once a tracker (GitHub, GitLab,
  Gitea, Jira…) is connected: your own assistant builds one in a separate copy, you
  review the result as a diff, then submit or discard it;
- **Check staged changes against the specs**, in the Source Control view, asks your
  assistant whether what you are about to commit contradicts a requirement.

`Ctrl+Alt+R` (`Cmd+Alt+R` on a Mac) finds a requirement by its words.

## What leaves your machine

The extension calls no server and collects nothing. Installing the command, when you ask for it, downloads it from PyPI. Changes, the lists, the hovers
and the search are computed on your machine.

Code or specs go to a model only when you ask for it, through the assistant you
already use (Claude Code by default): extracting a unit, drafting journeys,
checking staged changes, the buttons of a requirement, building a ticket. If you
turn on the automatic mode of Builds, tickets are built without asking each time;
it is off by default. Builds also talks to the tracker and code host you connected.

## Settings

| Setting | Use |
|---|---|
| `diloom.path` | where the diloom command is, when it is not on the PATH nor in `~/.local/bin` |
| `diloom.changesInCode` | say above each route, in its code, what your changes do to it (on by default) |
| `diloom.testCommand` | how this project runs its tests, `{tests}` standing for them, when diloom does not find it. Odoo: `odoo-bin -d my_test_db -u {modules} --test-tags {tests} --stop-after-init` |
| `diloom.specRoot` | the folder holding `openspec/`, when it is not found by itself |
| `diloom.projects` | the specs kept apart from the code, filled by **Use an existing specs folder…** |
| `diloom.assistant` | where the requests go: Claude Code, or the clipboard |
| `diloom.agent.*` | the assistant that builds tickets, its time limit, its automatic mode |

The units are listed in `openspec/config.yaml`. Works in VS Code, Cursor, Windsurf
and VSCodium. MIT license.

[Documentation](https://diloom.dev/docs/editors/) · [Source](https://github.com/diloom/diloom) ·
[Report a problem](https://github.com/diloom/diloom/issues)
