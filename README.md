<p align="center"><img src="https://raw.githubusercontent.com/diloom/diloom/main/assets/brand/icon-256.png" alt="diloom" width="96"></p>

# diloom

**What your product does, written down from its code, and checked at every change.**

Your code base has hundreds of rules nobody wrote down. diloom writes them as short requirements anyone can read, each
one linked to the code that applies it and the tests that prove it. When you or your coding assistant change that code,
diloom tells you which rules the change touches, and whether they still hold.

- **Starts from the code you have.** No specs to write first: they are extracted, then corrected by people.
- **Every rule points at its code.** A link that breaks is an error, not a surprise.
- **Your assistant, your account.** The steps that need a model go through the assistant you already use, or an API
  you choose. Everything else runs offline, without a model.
- **Plain files in your repository.** Markdown in [OpenSpec](https://github.com/Fission-AI/OpenSpec) format, reviewed
  like code.

For FastAPI, Flask, Django, Laravel, Next.js, Odoo and plain Python.

## See it in action

A small shop, in FastAPI. diloom reads the code and writes what it does:

```markdown
### Requirement: A shipped order cannot be cancelled
`main.main.002` · **assumed** · Cancellation

The system SHALL refuse to cancel an order that has shipped.

- Code: `main.py::cancel_order`

#### Scenario: Shipped order
- **GIVEN** a shipped order
- **WHEN** its customer cancels it
- **THEN** the cancellation is refused
```

Weeks later, someone simplifies `cancel_order` and the check goes with it. Before the commit:

```text
1 drift(s) — the code no longer meets the spec. Fix the code.

❌ main.main.002  A shipped order cannot be cancelled   drift (violation)
   The check on the shipped status is gone: a shipped order is now cancelled. (main.py:L18-L24)
```

If the rule was meant to change, diloom proposes the new wording instead, and you accept it.

## Quick start

You need Python 3.10 or later and git.

```sh
uv tool install "diloom[lsp]"      # or: pipx install "diloom[lsp]"
cd your-project
diloom init                        # looks at the code, proposes how to cut it into units
diloom estimate                    # what each unit takes, and a small one to start with
diloom bundle <unit> --delegate    # writes the request for your coding assistant
diloom next                        # what to give it, and the command that follows
```

Prefer an editor? The [VS Code extension](https://github.com/diloom/diloom/blob/main/docs/editors.md) goes with you through the same steps.

→ **[Getting started](https://github.com/diloom/diloom/blob/main/docs/getting-started.md)**: the whole road on a small application, with what you will see.

## Documentation

| I want to | Read |
|---|---|
| go from my code to a first requirement | [Getting started](https://github.com/diloom/diloom/blob/main/docs/getting-started.md) |
| understand the words: unit, anchor, proof, drift | [Concepts](https://github.com/diloom/diloom/blob/main/docs/concepts.md) |
| know whether a change breaks a rule | [Checking changes](https://github.com/diloom/diloom/blob/main/docs/checking-changes.md) |
| set it up for a team | [Set up a project with your team](https://github.com/diloom/diloom/blob/main/docs/team-setup.md) |
| know what goes to a model | [Working with your assistant](https://github.com/diloom/diloom/blob/main/docs/assistants.md) |
| find a command | [Command line](https://github.com/diloom/diloom/blob/main/docs/cli.md) |

[All the pages](https://github.com/diloom/diloom/blob/main/docs/README.md).

diloom is described with diloom: its own [requirements](https://github.com/diloom/diloom/tree/main/openspec/specs), and the [pages it writes from
them](https://github.com/diloom/diloom/blob/main/docs/overview.md).

## Without specs: `diloom diff` (experimental)

```sh
uvx diloom diff main
```

Says what a change does to the routes of an application, who may call them and the rules it declares, with nothing to
set up and no model. It still cries wolf too often: in the last blind measure, 26 alerts out of 41 were right (63 %).
Take it as questions for the reviewer. [How it works, and how it was measured](https://github.com/diloom/diloom/blob/main/docs/diff.md).

## What state is it in?

Young: commands may still change between versions. The specs a model
extracts are a draft: a person has to read them. We would rather know where it fails on your code than hear that it is
nice: open an issue with the command, what you expected and what you got.

## Contributing

`tools/ci.sh` runs every check, the same as the pipeline. It needs Node, `pip install ".[lsp,languages]"`,
`python diloom/cli.py languages --get all` and `npm ci` in `editors/vscode` and in `tests/openspec`.
`tools/test.sh tests.test_forge` runs one module.

Development happens in another repository, and this one receives each version. Pull requests are read here, then taken
over there with your name on the commit, so yours may be closed rather than merged once its change is in.

Found a security problem? Please report it privately, from the **Security** tab of the repository.

## License

[MIT](https://github.com/diloom/diloom/blob/main/LICENSE), for the command and the VS Code extension. The name diloom and its icon ([assets/brand](https://github.com/diloom/diloom/tree/main/assets/brand))
are not covered by it.
