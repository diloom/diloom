# diloom

> diloom writes what a code base does as short requirements, each one linked to the code that applies it and the tests that prove it. When someone, or a coding assistant, changes that code, it tells which rules the change touches and whether they still hold.

- A command line (Python 3.10 or later), a VS Code extension and an MCP server. Open source, MIT licence. Young: commands may still change between versions.
- It starts from existing code: the requirements are extracted with the coding assistant or the API the user chooses, then corrected by people. What is extracted is a draft until someone has read it.
- The steps that need a model go through that assistant or API. Everything else runs offline, without a model.
- Requirements are Markdown files in the repository, in OpenSpec format.
- Frameworks: FastAPI, Flask, Django, Laravel, Next.js, Odoo, and plain Python. Spring (Java) is on trial.
- `uvx diloom diff main` needs no requirement and no setup: it says which routes a change adds, removes or opens, and who may call them; with `--work`, also which changed functions no test seems to reach. It is experimental and its alerts are questions for the reviewer: the page says how often they were right.
- Install: `uv tool install --python ">=3.10" "diloom[lsp]"` or `pipx install "diloom[lsp]"`, then `diloom init` in the project.
- Source: [github.com/diloom/diloom](https://github.com/diloom/diloom). Package: [pypi.org/project/diloom](https://pypi.org/project/diloom/).
