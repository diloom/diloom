# Contributing

## Say what does not work

The most useful thing you can send is where diloom fails on your code:
[open an issue](https://github.com/diloom/diloom/issues/new/choose) with the command, what you expected and what you
got. In the VS Code extension, **Report a problem** in the "…" menu of a view opens one with the versions filled in.

A question, or an idea to talk over first: [an issue too](https://github.com/diloom/diloom/issues/new/choose), with the
form "A question" or "Something is missing".
A security problem: privately, as [SECURITY.md](https://github.com/diloom/diloom/blob/main/SECURITY.md) says.

## Change the code

For more than a small fix, open an issue first, so that we agree on it before you spend time.

Development happens in another repository, and this one receives each version. Pull requests are read here, then taken
over there with your name on the commit, so yours may be closed rather than merged once its change is in.

You need Python 3.10 or later, Node and git:

```sh
pip install ".[lsp,languages]"
python diloom/cli.py languages --get all
(cd editors/vscode && npm ci)
(cd tests/openspec && npm ci)
tools/ci.sh                       # every check, the same as the pipeline
tools/test.sh tests.test_forge    # one module
```

A change of behaviour comes with its test, and with the requirement it changes in `openspec/specs/`: diloom is
described with diloom. Add a line to `CHANGELOG.md` when a user would notice it.

If a coding assistant wrote the change, say so, and check the result yourself before you send it.
