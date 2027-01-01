# Specs set up for an existing code base

diloom init recognises the code of a folder, proposes its units and writes openspec/; it can say what it would propose without writing, finds the applications kept side by side in a repository, and writes nothing where there is nothing to describe.

Module `connectors` · capability `cap.connectors.init` · status draft

**In scope:** recognising the code of a folder and its units; a dry run, in text or JSON; applications side by side in one repository; the size of the units and the one to start with; what the command answers to a mistake.

**Out of scope:** reading the code of each framework (cap.profiles.*); checking a project already set up (cap.connectors.setup); writing requirements (diloom bundle).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A dry run says what would be proposed](#connectorsinit001) `connectors.init.001` | confirmed | up to date | 1 | anchored |
| [Applications side by side are named](#connectorsinit002) `connectors.init.002` | confirmed | up to date | 1 | anchored |
| [Nothing to describe, nothing written](#connectorsinit003) `connectors.init.003` | confirmed | up to date | 1 | anchored |
| [A small web application has its units](#connectorsinit004) `connectors.init.004` | confirmed | up to date | 1 | passed |
| [The size of each unit, before extracting it](#connectorsinit005) `connectors.init.005` | confirmed | up to date | 2 | passed |
| [What to do after init](#connectorsinit006) `connectors.init.006` | confirmed | up to date | 1 | anchored |
| [A word that is no command](#connectorsinit007) `connectors.init.007` | confirmed | up to date | 2 | passed |
| [A project already on OpenSpec keeps its configuration](#connectorsinit008) `connectors.init.008` | confirmed | up to date | 2 | anchored |
| [The changes of OpenSpec stay in git](#connectorsinit009) `connectors.init.009` | confirmed | up to date | 1 | anchored |

## A dry run says what would be proposed
<a id="connectorsinit001"></a>

`connectors.init.001` · confirmed · up to date · init

With `--dry-run`, the system SHALL say, without writing anything, the kind of code recognised and the units it would propose, in text or, with `--json`, in JSON (profile, label, units and applications below), and exit with 0 when there are units, else 2.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Journeys: Describe a code base that has no specs.

Roles: Developer.

**Scenario — A web application**
- *GIVEN* a FastAPI application with a package app
- *WHEN* the developer asks for a dry run
- *THEN* the answer is "Python web application: 1 unit (app)" and the folder is unchanged

<details><summary>Code and tests (4)</summary>

- code [`look`](../../diloom/init_project.py#L131-L139)
- code [`said`](../../diloom/init_project.py#L142-L156)
- code [`main`](../../diloom/init_project.py#L513-L732)
- test [`TestLookBeforeInit.test_a_dry_run_writes_nothing`](../../tests/test_init_estimate.py#L176-L186)

</details>

## Applications side by side are named
<a id="connectorsinit002"></a>

`connectors.init.002` · confirmed · up to date · init

When a folder has no unit of its own, the system SHALL look for applications up to three levels below it, leaving out dependencies, builds, tests, documentation and examples, and SHALL list each with its kind, its units and the command that sets it up, writing nothing.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Journeys: Describe a code base that has no specs.

Roles: Developer.

**Scenario — A back end and a front end**
- *GIVEN* a repository with a FastAPI application in back/ and a Next.js one in web/front/
- *WHEN* the developer runs diloom init at its top
- *THEN* both are listed with the command to run on each, and no openspec/ is written

<details><summary>Code and tests (5)</summary>

- code [`applications_below`](../../diloom/init_project.py#L113-L128)
- code [`unit_names`](../../diloom/init_project.py#L106-L110)
- code [`said`](../../diloom/init_project.py#L142-L156)
- code [`main`](../../diloom/init_project.py#L513-L732)
- test [`TestLookBeforeInit.test_applications_side_by_side`](../../tests/test_init_estimate.py#L188-L203)

</details>

## Nothing to describe, nothing written
<a id="connectorsinit003"></a>

`connectors.init.003` · confirmed · up to date · init

When the system recognises no code in the folder nor below it, or when the folder does not exist, it SHALL say so, with the code it describes, write nothing and exit with 2.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A Go program**
- *GIVEN* a folder that holds only main.go
- *WHEN* the developer runs diloom init with a separate specs folder
- *THEN* the answer names the code diloom describes and the specs folder is not created

<details><summary>Code and tests (3)</summary>

- code [`said`](../../diloom/init_project.py#L142-L156)
- code [`main`](../../diloom/init_project.py#L513-L732)
- test [`TestLookBeforeInit.test_nothing_to_describe`](../../tests/test_init_estimate.py#L205-L214)

</details>

## A small web application has its units
<a id="connectorsinit004"></a>

`connectors.init.004` · confirmed · up to date · init

For a Python web application without any package, the system SHALL propose one unit per module and per folder of Python code at its top, leaving out tests, documentation, data and the files that set up the project.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — main.py and routers/**
- *GIVEN* a Flask application made of main.py, routers/ and tests/
- *WHEN* the developer runs diloom init
- *THEN* the units are main and routers

<details><summary>Code and tests (2)</summary>

- code [`propose_python_web_units`](../../diloom/init_project.py#L217-L258)
- test [`TestLookBeforeInit.test_a_small_web_application_without_packages`](../../tests/test_init_estimate.py#L216-L225)

</details>

## The size of each unit, before extracting it
<a id="connectorsinit005"></a>

`connectors.init.005` · confirmed · up to date · init



Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Three units**
- *GIVEN* units of 90, 12 and 3 symbols, none extracted
- *WHEN* the developer runs diloom estimate
- *THEN* the unit of 12 symbols is the one to start with, at about 7k tokens

<details><summary>Code and tests (5)</summary>

- code [`measure`](../../diloom/estimate.py#L62-L80)
- code [`first_unit`](../../diloom/estimate.py#L94-L97)
- code [`main`](../../diloom/estimate.py#L104-L163)
- test [`TestInitOdoo.test_the_tokens_of_an_extraction_and_the_unit_to_start_with`](../../tests/test_init_estimate.py#L71-L79)
- test [`TestInitOdoo.test_the_smallest_unit_worth_reading_comes_first`](../../tests/test_init_estimate.py#L81-L88)

</details>

## What to do after init
<a id="connectorsinit006"></a>

`connectors.init.006` · confirmed · up to date · init

Once `openspec/` is written, `diloom init` SHALL list the files written or kept, then the three commands that follow, ready to paste with the folders it was given: the size of the units, the extraction of one, the check of what was written.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — Specs in a folder whose name has a space**
- *GIVEN* a separate specs folder named "my specs"
- *WHEN* the developer runs diloom init
- *THEN* the commands that follow name both folders, the second one quoted

<details><summary>Code and tests (2)</summary>

- code [`main`](../../diloom/init_project.py#L513-L732)
- test [`TestInitOdoo.test_what_to_do_after_init_can_be_pasted`](../../tests/test_init_estimate.py#L90-L95)

</details>

## A word that is no command
<a id="connectorsinit007"></a>

`connectors.init.007` · confirmed · up to date · init

The system SHALL answer a word that is no command in one line on the error output, with the closest command when there is one and how to list them, and exit with 2; `diloom --version` SHALL say the version installed.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A typing mistake**
- *GIVEN* diloom installed
- *WHEN* the developer runs diloom estmate
- *THEN* the answer asks whether diloom estimate was meant

<details><summary>Code and tests (5)</summary>

- code [`main`](../../diloom/cli.py#L94-L157)
- code [`nearest`](../../diloom/cli.py#L86-L91)
- code [`version`](../../diloom/cli.py#L77-L83)
- test [`TestTheCommand.test_a_word_that_is_no_command`](../../tests/test_init_estimate.py#L147-L154)
- test [`TestTheCommand.test_its_version`](../../tests/test_init_estimate.py#L141-L145)

</details>

## A project already on OpenSpec keeps its configuration
<a id="connectorsinit008"></a>

`connectors.init.008` · confirmed · up to date · init

When `openspec/config.yaml` exists without the keys of diloom, `diloom init` SHALL add them at its end, keep everything the file holds, and name the OpenSpec specs already there with the command that takes them in.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — OpenSpec was there first**
- *GIVEN* a FastAPI application whose openspec/config.yaml holds only the schema and the context of OpenSpec
- *WHEN* the developer runs diloom init
- *THEN* the file still holds them, followed by the profile and the units of the application
- *AND* the answer names the specs of OpenSpec

**Scenario — A project already on diloom**
- *GIVEN* a configuration that names a profile
- *WHEN* the developer runs diloom init again
- *THEN* the file is unchanged

<details><summary>Code and tests (5)</summary>

- code [`complete_config`](../../diloom/init_project.py#L467-L494)
- code [`openspec_specs`](../../diloom/init_project.py#L497-L505)
- code [`main`](../../diloom/init_project.py#L513-L732)
- test [`TestInitOnOpenSpec.test_its_configuration_completed`](../../tests/test_init_estimate.py#L263-L275)
- test [`TestInitOnOpenSpec.test_a_configuration_of_diloom_untouched`](../../tests/test_init_estimate.py#L283-L288)

</details>

## The changes of OpenSpec stay in git
<a id="connectorsinit009"></a>

`connectors.init.009` · confirmed · up to date · init

The system SHALL never hide from git the changes people write with OpenSpec, and SHALL say when an earlier version did, taking that line out on the next `diloom init`.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A change proposed after diloom init**
- *GIVEN* a project set up with diloom init
- *WHEN* the developer writes openspec/changes/add-refunds/proposal.md
- *THEN* git shows the file

**Scenario — Set up with an earlier version**
- *GIVEN* an openspec/.gitignore that hides the changes, as an earlier version wrote it
- *WHEN* the developer runs diloom init again
- *THEN* only that line is gone

<details><summary>Code and tests (3)</summary>

- code [`show_changes`](../../diloom/init_project.py#L446-L458)
- code [`check_specs`](../../diloom/doctor.py#L57-L85)
- test [`TestInitOnOpenSpec.test_its_changes_stay_in_git`](../../tests/test_init_estimate.py#L290-L312)

</details>


---

<!-- sources: cap.connectors.init, connectors.init.001, connectors.init.002, connectors.init.003, connectors.init.004, connectors.init.005, connectors.init.006, connectors.init.007, connectors.init.008, connectors.init.009 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
