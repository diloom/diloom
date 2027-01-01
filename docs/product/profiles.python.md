# Python

Read the code of a Python project built on no framework the other profiles know (scripts, data pipelines, command-line tools), so that diloom init and the extraction work on it rather than stop.

Module `profiles` · capability `cap.profiles.python` · status draft

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A plain Python project is recognised](#profilespython001) `profiles.python.001` | confirmed | up to date | 1 | anchored |
| [The units of a Python project are its packages](#profilespython002) `profiles.python.002` | confirmed | up to date | 1 | anchored |
| [The code anchors of a Python project](#profilespython003) `profiles.python.003` | confirmed | up to date | 1 | passed |
| [Tests of a Python project are recognised](#profilespython004) `profiles.python.004` | confirmed | up to date | 1 | passed |

## A plain Python project is recognised
<a id="profilespython001"></a>

`profiles.python.001` · confirmed · up to date · 

When a code base holds Python modules and no framework another profile recognises, the system SHALL choose the python profile at init, rather than stop for want of a profile.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A data pipeline initialised**
- *GIVEN* a repository of Python modules under src/, its dependencies pandas and boto3, no web framework
- *WHEN* the developer runs diloom init
- *THEN* the python profile is chosen and openspec/ is written

<details><summary>Code and tests (2)</summary>

- code [`detect`](../../diloom/python_profile.py#L73-L82)
- test [`TestPython.test_a_data_pipeline_initialised`](../../tests/test_python.py#L118-L137)

</details>

## The units of a Python project are its packages
<a id="profilespython002"></a>

`profiles.python.002` · confirmed · up to date · python profile

When it initialises a Python project, the system SHALL propose as units its packages and the modules of its source folder, and SHALL leave out its tests, documentation, data and deployment folders.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — Units of a pipeline**
- *GIVEN* a src/ folder of seven modules beside data/, deploy/ and docs/
- *WHEN* the developer runs diloom init
- *THEN* the modules of src/ are proposed as units, and data/, deploy/ and docs/ are not

<details><summary>Code and tests (3)</summary>

- code [`propose_units`](../../diloom/python_profile.py#L99-L136)
- code [`source_root`](../../diloom/python_profile.py#L85-L90)
- test [`TestPython.test_units_of_a_pipeline`](../../tests/test_python.py#L140-L161)

</details>

## The code anchors of a Python project
<a id="profilespython003"></a>

`profiles.python.003` · confirmed · up to date · python profile

The system SHALL take as code anchors of a Python project its functions, classes and methods, and SHALL mark as entry points its main blocks and declared console scripts, where an operator starts it.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — An entry point found**
- *GIVEN* a module with a function collect and a main block calling it
- *WHEN* the graph is built
- *THEN* collect is an anchor and the module is an entry point

<details><summary>Code and tests (6)</summary>

- code [`parse_python`](../../diloom/python_profile.py#L251-L292)
- code [`_main_block`](../../diloom/python_profile.py#L197-L203)
- code [`console_scripts`](../../diloom/python_profile.py#L146-L179)
- code [`context`](../../diloom/python_profile.py#L182-L184)
- code [`module_name`](../../diloom/python_profile.py#L187-L194)
- test [`TestPython.test_an_entry_point_found`](../../tests/test_python.py#L164-L186)

</details>

## Tests of a Python project are recognised
<a id="profilespython004"></a>

`profiles.python.004` · confirmed · up to date · python profile

The system SHALL count as tests of a Python project its pytest and unittest test modules, each linked to the functions it exercises.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A pytest test linked**
- *GIVEN* tests/test_scoring.py calling scoring.rank
- *WHEN* the graph is built
- *THEN* the test is linked to scoring.rank

<details><summary>Code and tests (7)</summary>

- code [`is_test`](../../diloom/python_profile.py#L61-L66)
- code [`exercises`](../../diloom/python_profile.py#L299-L339)
- code [`graph_exercises`](../../diloom/python_profile.py#L342-L348)
- code [`_refs`](../../diloom/python_profile.py#L216-L224)
- code [`_dotted`](../../diloom/python_profile.py#L206-L213)
- code [`_imports`](../../diloom/python_profile.py#L227-L248)
- test [`TestPython.test_a_pytest_test_linked`](../../tests/test_python.py#L189-L202)

</details>


---

<!-- sources: cap.profiles.python, profiles.python.001, profiles.python.002, profiles.python.003, profiles.python.004 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
