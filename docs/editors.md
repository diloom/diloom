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

To build it from this repository: `cd editors/vscode && npm install && npx tsc -p ./ && npx vsce package`, then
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
