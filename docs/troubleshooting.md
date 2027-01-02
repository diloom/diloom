# Troubleshooting and questions

Start with `diloom doctor`: it changes nothing and says, for each problem, the command that fixes it.

## Something does not work

### `diloom: command not found`

The folder of the tools is not on your PATH: run `uv tool update-shell` (or `pipx ensurepath`), then open a new
terminal. In VS Code, **diloom: Install the diloom command**, in the command palette, installs it; the
setting `diloom.path` takes the full path of one installed elsewhere.

### `diloom init` says there is nothing to describe

It looks for one application in the folder you are in. In a repository holding several, it lists each one with the
command that sets it up. See [what is recognised](frameworks.md).

### `diloom next` says nothing is waiting

Either every unit is up to date, or the name of the unit is not one of `openspec/config.yaml`: compare with
`diloom estimate`. To ask again for a unit already extracted: `diloom bundle <unit> --delegate --force`.

### `diloom graph` reports errors

An error is a link that does not resolve: an anchor to code that moved, a journey citing an id that is gone. Each line
names the file. `diloom check <unit>` gives the same for one unit. Warnings do not stop anything.

### The graph or the pages are said to be stale

`diloom graph && diloom render`, then commit what they wrote.

### uv finds no solution when it installs diloom

`No solution found when resolving dependencies`: uv took the first Python it found, older than 3.10. On a Mac it is often
the one of Apple. Ask for a later one, which uv downloads if there is none: `uv tool install --python ">=3.10" "diloom[lsp]"`.

The extension of VS Code asks for a later one by itself. pipx downloads none by default: give it one of your computer,
`pipx install --python python3.12 "diloom[lsp]"`.

### `diloom diff` says `Needed a single revision`

The repository has no commit yet, so there is nothing to compare with. Make a first one: `git add -A && git commit`.

### `diloom diff` has no `--accept`

The command is older than this page: `uv tool upgrade diloom`, or `uvx diloom@latest diff`.

### "No test found" on a function that has one

The tests are found by reading the code, and one may reach the function in a way that is not read. In Python, run them
once with `pytest --cov --cov-context=test`: diloom then takes what really ran. Elsewhere,
[tell us](https://github.com/diloom/diloom/issues) how the test reaches it.

### The language server does not start

`diloom lsp --check` says why. Most often the extra is missing: `uv tool install --force "diloom[lsp]"`.

## Questions

### Is my code sent anywhere?

Not by the commands that use no model, which is most of them. Extracting a unit, judging a drift and writing the
plain-language pages send the code or the specs concerned to the model **you** chose. It may be one you host.
[The details](assistants.md).

### Do I have to describe the whole application?

No. Start with one unit people often break or ask about. The checks only look at what has requirements.

### How far can I trust what is extracted?

As a good draft. Read each requirement once; link a test to the ones that matter.
[Set up a project with your team](team-setup.md) has a review sheet and a score for it.

### Must the specs live in the same repository?

No: `--spec-root` puts them elsewhere, for code you may not touch. The local agent does not support that yet.

### Is `diloom diff` a security audit?

No. It reads what the framework declares, not what a handler checks itself, and a quiet answer proves nothing.
[What it reads](diff.md).

### How is it different from OpenSpec?

OpenSpec agrees on the change you are about to make; diloom checks that the product still does what is written.
[Both together](openspec.md).

## Where to go next

- [Command line](cli.md)
- [All the pages](README.md)
