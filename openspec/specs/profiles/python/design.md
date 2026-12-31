# Python: design notes

How the rules of `spec.md` are built. Not rules themselves.

- The code is `diloom/python_profile.py` and the pack `diloom/packs/python.yml`;
  the shared tools call it when the profile is `python` (`init_project`
  detection and units, `spec_lib` parsing, test modules and cache context, the
  graph's `exercises` index).
- Detection (`profiles.python.001`) runs last, after `django`, `fastapi` and
  `nextjs`: a project naming FastAPI, Flask or Django, or a Next.js front end,
  keeps its profile. It takes any `.py` file up to four folders deep, outside
  virtual environments, builds and caches, and outside the folders no unit is
  made of (below), so a repository of documentation whose only Python is a
  Sphinx `docs/conf.py` is still refused.
- Units (`profiles.python.002`): the source folder is `src/` when it holds
  Python, else the root. Each package (a folder holding Python; at the root, a
  folder with `__init__.py`) and each module of that folder is one unit, named
  after it in snake case. Left out: `tests/`, `test/`, `docs/`, `doc/`, `data/`,
  `datasets/`, `deploy/`, `deployment(s)/`, `infra/`, `k8s/`, `helm/`,
  `terraform/`, `ansible/`, `docker/`, and at the root the modules that set the
  project up (`setup.py`, `conftest.py`, `noxfile.py`, `fabfile.py`,
  `tasks.py`). The tests folders make no unit: a test module named after a
  unit (`test_<unit>.py`, `test_<unit>_*.py`, `<unit>_test.py`) joins it, and
  the folder itself is added to the first unit, so every test sits in a unit
  and can be cited (the longest prefix wins, as with the fastapi profile).
  `tests: [tests/]` is written in the config.
- Anchors and entry points (`profiles.python.003`): functions, classes and
  methods are those of `spec_lib.parse_python`. The main block of a module
  (`if __name__ == "__main__":`, either side of `==`) is the symbol
  `<path>::__main__`, kind `main`. A console script declared in
  `pyproject.toml` (`[project.scripts]`, `[tool.poetry.scripts]`), `setup.cfg`
  (`console_scripts =` and its indented lines) or `setup.py`
  (`'name = module:function'`) marks the function it names `console_script`,
  its `info.script` the script's name; the module is matched by its dotted
  name, `src.` dropped. The pack's entry kinds are these two: what they call is
  their closure, as for any entry point. The scripts are part of the symbol
  cache key (`context`), so declaring one re-reads the modules.
- Tests (`profiles.python.004`): a test module is under `tests/` or `test/`,
  or named `test_*.py`, `*_test.py` or `conftest.py`. Its `test*` functions
  (pytest) and `test*` methods (unittest) are `test` symbols, each with the
  dotted names it calls (`refs`) and the imports of its module they use. A name
  is resolved through those imports (`import scoring` then `scoring.rank()`,
  `from scoring import rank`, relative imports included) to a module of the
  project, matched by its dotted name or a suffix of it (a test putting `src/`
  on its path imports `scoring`), then to a function, class or method of that
  module; failing that, a name only one symbol of the project has. The graph
  keeps them in `index.exercises`, as for the django profile.
