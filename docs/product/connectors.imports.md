# Specs written before diloom, taken in

A project that already has OpenSpec specs takes them in as diloom capabilities of a unit: the text, the requirements and the scenarios kept, each requirement given an id and proposed until it is anchored in the code, without a model.

Module `connectors` · capability `cap.connectors.imports` · status draft

**In scope:** OpenSpec specs (openspec/specs/&lt;capability>/spec.md) of this project or of another folder; a plan shown before anything is written; the original files removed on request.

**Out of scope:** anchoring the imported requirements in the code (the coding assistant, diloom edit); the changes of OpenSpec still open (openspec archive first); other formats: Gherkin, Word, wiki pages (Confluence: diloom import-page).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [An OpenSpec spec becomes a capability of a unit](#connectorsimports001) `connectors.imports.001` | confirmed | up to date | 1 | anchored |
| [Nothing is written without asking, nothing overwritten](#connectorsimports002) `connectors.imports.002` | confirmed | up to date | 3 | anchored |
| [The original removed only on request, open changes named](#connectorsimports003) `connectors.imports.003` | confirmed | up to date | 3 | anchored |

## An OpenSpec spec becomes a capability of a unit
<a id="connectorsimports001"></a>

`connectors.imports.001` · confirmed · up to date · openspec

When a developer imports OpenSpec specs into a unit, the system SHALL write each spec.md found under the folder given (or the one file given) to openspec/specs/&lt;unit>/&lt;capability>/spec.md, the capability named after the spec's folder, with a front matter giving its id, title and description, its Purpose and its text kept, each requirement given the id line `<unit>.<capability>.NNN` · **proposed**, its statement and scenarios kept, the steps written GIVEN, WHEN, THEN or AND (BUT read as AND), and an id already written in the source for that capability kept, without calling a model.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — The specs of a project taken in**
- *GIVEN* a project whose OpenSpec folder holds the specs of login and of orders
- *WHEN* the developer imports them into the unit shop and writes them
- *THEN* openspec/specs/shop/login/spec.md and openspec/specs/shop/orders/spec.md hold the same requirements, each proposed with an id shop.login.001 or shop.orders.001 and the next
- *AND* the graph builds them without error

<details><summary>Code and tests (4)</summary>

- code [`convert`](../../diloom/import_specs.py#L95-L173)
- code [`run`](../../diloom/import_specs.py#L182-L223)
- code [`main`](../../diloom/import_specs.py#L250-L271)
- test [`ImportOpenSpecTest.test_the_specs_of_a_project_taken_in`](../../tests/test_import_specs.py#L122-L148)

</details>

## Nothing is written without asking, nothing overwritten
<a id="connectorsimports002"></a>

`connectors.imports.002` · confirmed · up to date · openspec

The system SHALL only show what it would write until the developer asks to write, SHALL keep a capability that already exists in the unit unless asked to overwrite it, and SHALL leave out, saying why, a spec already in diloom's layout and a file that holds no requirement.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A first look**
- *GIVEN* OpenSpec specs and a unit that already has the capability login
- *WHEN* the developer imports them without asking to write
- *THEN* each capability is listed with its requirements, scenarios and target, login said kept because it exists
- *AND* no file is written

**Scenario — A spec already in diloom's layout**
- *GIVEN* a folder holding a diloom spec next to an OpenSpec one
- *WHEN* the developer imports the folder
- *THEN* the diloom spec is left out and said already in diloom's layout

<details><summary>Code and tests (6)</summary>

- code [`run`](../../diloom/import_specs.py#L182-L223)
- code [`report`](../../diloom/import_specs.py#L226-L247)
- code [`spec_files`](../../diloom/import_specs.py#L51-L59)
- test [`ImportOpenSpecTest.test_a_first_look`](../../tests/test_import_specs.py#L150-L163)
- test [`ImportOpenSpecTest.test_a_spec_already_in_diloom_layout`](../../tests/test_import_specs.py#L165-L176)
- test [`ImportOpenSpecTest.test_a_wrong_unit_refused`](../../tests/test_import_specs.py#L218-L222)

</details>

## The original removed only on request, open changes named
<a id="connectorsimports003"></a>

`connectors.imports.003` · confirmed · up to date · openspec

When the developer asks to move the specs, the system SHALL remove each original it wrote again, and its folder when left empty, so the old file no longer breaks the graph, and SHALL never remove one it did not write; it SHALL name the OpenSpec changes still open next to the specs, which it does not import, so they are archived first.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — Specs moved in place**
- *GIVEN* OpenSpec specs in the project's own openspec/specs/login
- *WHEN* the developer imports them into the unit shop, writing and moving them
- *THEN* openspec/specs/shop/login/spec.md exists and openspec/specs/login no longer does

**Scenario — A change still open**
- *GIVEN* an OpenSpec change add-refunds still under openspec/changes
- *WHEN* the developer imports the specs
- *THEN* the change add-refunds is named as not imported, to archive first

<details><summary>Code and tests (6)</summary>

- code [`run`](../../diloom/import_specs.py#L182-L223)
- code [`locate`](../../diloom/import_specs.py#L37-L48)
- code [`open_changes`](../../diloom/import_specs.py#L62-L66)
- test [`ImportOpenSpecTest.test_specs_moved_in_place`](../../tests/test_import_specs.py#L178-L191)
- test [`ImportOpenSpecTest.test_an_original_kept_when_not_written`](../../tests/test_import_specs.py#L193-L201)
- test [`ImportOpenSpecTest.test_a_change_still_open`](../../tests/test_import_specs.py#L203-L216)

</details>


---

<!-- sources: cap.connectors.imports, connectors.imports.001, connectors.imports.002, connectors.imports.003 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
