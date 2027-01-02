# In your editor

The VS Code extension is the easiest way in: it guides the setup, shows the requirements of the code under your
cursor, and what your change does before you commit. Its own page is [editors/vscode](../editors/vscode/README.md).

## VS Code, Cursor, Windsurf, VSCodium

1. Install the extension **diloom**, open a git repository, click the diloom icon. It is on the Visual Studio
   Marketplace; an editor that reads Open VSX instead (Cursor, Windsurf, VSCodium) does not find it yet: install the
   `.vsix` built as below.
2. In its first view, click **Install the diloom command**: with uv, pipx or your Python 3.10 or later, after showing
   you how. Or in a terminal: `uv tool install --python ">=3.10" "diloom[lsp]"`.
3. **diloom: First steps**, in the command palette, goes with you to a first requirement read.

The guide ticks what you have already done. In a folder without git, or without a first commit, the Changes view says so
and what to do: it needs a commit to compare with.

### See what your change does

The **Changes** view compares your files, saved or written by an assistant, with the start of your branch. It needs no
specs, no configuration and no model:

- the routes that lost a guard, are guarded differently, are new or gone, and the declared rules that moved;
- **No test found**: the functions you changed that no test seems to reach, those a route needs first, with the route;
- the tests of the others, which the beaker button runs in a terminal.

![The Changes view: a route that refunds an order lost its guard; its line has the buttons that answer it](https://raw.githubusercontent.com/diloom/diloom/main/editors/vscode/images/changes.png)

The same is written above each route, in its code. The setting `diloom.changesInCode` turns that off.

### Answer an alert

An alert of a route asks for an answer. Its line has two buttons:

- **Ask my assistant to look at it** gives your coding assistant the route, its code and the version before. It is asked
  to explain before it edits anything, and leaves the accepting to you.
- **It is meant** asks you why, and keeps the answer in `.diloom-accepted.yml`, to commit. The alert moves to
  *Accepted, with a reason*, where one click makes it an alert again.

If the two buttons are not there, the diloom command is older than the extension: `uv tool upgrade diloom`, or
`pipx upgrade diloom`. The comparison is experimental: [how often it is right, and what an accepted alert
covers](diff.md).

### Build the extension yourself

From this repository: `cd editors/vscode && npm install && npx tsc -p ./ && npx vsce package`, then
`code --install-extension` with the `.vsix` it names.

## Other editors

`diloom lsp` (extra `lsp`: `pip install "diloom[lsp]"`) is a language
server read from `openspec/graph.json`, for any LSP editor:

- code: hover shows the requirements of the symbol (plain language, status,
  suspects); a code lens above each specified symbol; Find References lists the
  requirements; Suspect lines appear as information diagnostics;
- `openspec/specs/**/spec.md`: `check` errors and warnings on save; Go to
  Definition on an anchor opens the code.


JetBrains IDEs: through their LSP support or the LSP4IJ plugin. Neovim, Helix, Zed: point their LSP configuration at
`diloom lsp`.

## Where to go next

- [Getting started](getting-started.md): the same road in a terminal.
- [Troubleshooting](troubleshooting.md): the command not found, the language server that does not start.
