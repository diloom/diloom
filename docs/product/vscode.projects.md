# Spec project discovery and linking

Finds the spec projects (openspec folders) of the VS Code workspace, pairs each with its code root, and loads its graph.

Module `vscode` · capability `cap.vscode.projects` · status draft

**In scope:** The diloom.specRoot and diloom.projects settings; Linking a code folder to a spec folder; Discovery of openspec folders and code_root resolution; Loading graph.json per project and file ownership.

**Out of scope:** Building graph.json (diloom graph); The tree views that display projects.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Explicit spec root setting wins](#vscodeprojects001) `vscode.projects.001` | confirmed | up to date | 1 | passed |
| [Linked spec folders from the diloom.projects setting](#vscodeprojects002) `vscode.projects.002` | confirmed | up to date | 1 | passed |
| [Workspace folders with an openspec folder, else a workspace search](#vscodeprojects003) `vscode.projects.003` | confirmed | up to date | 1 | passed |
| [Code root read from code_root in the config](#vscodeprojects004) `vscode.projects.004` | confirmed | up to date | 1 | passed |
| [Project name and graph file](#vscodeprojects005) `vscode.projects.005` | confirmed | up to date | 1 | passed |
| [Graph loading with a readable error](#vscodeprojects006) `vscode.projects.006` | confirmed | up to date | 1 | played |
| [A project owns files under its code or spec root](#vscodeprojects007) `vscode.projects.007` | assumed | up to date | 0 | played |
| [Several applications of one folder](#vscodeprojects008) `vscode.projects.008` | confirmed | up to date | 1 | passed |

## Explicit spec root setting wins
<a id="vscodeprojects001"></a>

`vscode.projects.001` · confirmed · up to date · Project discovery

The system SHALL when the diloom.specRoot setting is set and a workspace folder is open, use exactly one project whose spec root is that setting resolved against the first workspace folder, with its code_root from config or else the first folder.

Proof: its tests passed on 2027-01-01.

Roles: Developer, System.

**Scenario — setting**
- *GIVEN* diloom.specRoot set to ../specs
- *WHEN* the extension discovers projects
- *THEN* one project rooted at ../specs from the first folder is used

<details><summary>Code and tests (2)</summary>

- code [`discoverProjects`](../../editors/vscode/src/projects.ts#L77-L97)
- test [`TheProjectsOfTheWorkspace.test_the_spec_root_setting_wins`](../../tests/test_vscode_projects.py#L38-L46)

</details>

## Linked spec folders from the diloom.projects setting
<a id="vscodeprojects002"></a>

`vscode.projects.002` · confirmed · up to date · Project discovery

The system SHALL read diloom.projects as a map from code folder to spec folder (with ~ expanded and paths made absolute) and, for each workspace folder linked to a spec folder containing openspec/config.yaml, config.yml or graph.json, create a project for it, listed first; linking a folder writes the pair into the user-level (global) diloom.projects setting.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — linked**
- *GIVEN* a workspace folder linked to ~/specs/app holding openspec/config.yaml
- *WHEN* projects are discovered
- *THEN* a project with spec root ~/specs/app is listed first

**Scenario — broken link**
- *GIVEN* a link to a folder without openspec files
- *WHEN* projects are discovered
- *THEN* the folder is treated as unlinked

**Scenario — link**
- *GIVEN* the user links /code/app to /specs/app
- *WHEN* the link is saved
- *THEN* the global diloom.projects setting holds the pair

<details><summary>Code and tests (6)</summary>

- code [`linkedSpecRoots`](../../editors/vscode/src/projects.ts#L50-L57)
- code [`linkSpecRoot`](../../editors/vscode/src/projects.ts#L59-L64)
- code [`hasSpecs`](../../editors/vscode/src/projects.ts#L73-L75)
- code [`discoverProjects`](../../editors/vscode/src/projects.ts#L77-L97)
- code [`expandHome`](../../editors/vscode/src/projects.ts#L99-L101)
- test [`TheProjectsOfTheWorkspace.test_linked_spec_folders`](../../tests/test_vscode_projects.py#L48-L65)

</details>

## Workspace folders with an openspec folder, else a workspace search
<a id="vscodeprojects003"></a>

`vscode.projects.003` · confirmed · up to date · Project discovery

The system SHALL treat each unlinked workspace folder that contains an openspec folder as a spec root; when neither those nor a link of a workspace folder give any project, search the workspace for openspec/config.yaml, config.yml or graph.json (at most 100, skipping node_modules, vendor, .git and .venv) and use their grandparent folders; return linked projects first, then the other spec roots de-duplicated and sorted.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — nested spec**
- *GIVEN* a single workspace folder with specs in sub/openspec/config.yaml
- *WHEN* projects are discovered
- *THEN* the search finds sub as spec root

**Scenario — ordering**
- *GIVEN* a linked project and two unlinked spec folders
- *WHEN* projects are discovered
- *THEN* the linked one comes first then the others alphabetically

<details><summary>Code and tests (3)</summary>

- code [`hasSpecs`](../../editors/vscode/src/projects.ts#L73-L75)
- code [`discoverProjects`](../../editors/vscode/src/projects.ts#L77-L97)
- test [`TheProjectsOfTheWorkspace.test_workspace_folders_else_a_search`](../../tests/test_vscode_projects.py#L67-L78)

</details>

## Code root read from code_root in the config
<a id="vscodeprojects004"></a>

`vscode.projects.004` · confirmed · up to date · Project identity

The system SHALL read the `code_root:` line of openspec/config.yaml (or config.yml when only that exists), strip quotes and trailing comments, expand a leading ~, and resolve it against the spec root; fall back to the linked or workspace folder, or the spec root itself, when absent or unreadable.

Proof: its tests passed on 2027-01-01.

Roles: System.

**Scenario — relative code root**
- *GIVEN* a config with code_root ../app
- *WHEN* the project is built
- *THEN* its code root is the sibling app folder

**Scenario — no code root**
- *GIVEN* a config without code_root
- *WHEN* the project is built
- *THEN* its code root is the spec root

<details><summary>Code and tests (3)</summary>

- code [`configPath`](../../editors/vscode/src/projects.ts#L67-L71)
- code [`codeRootOf`](../../editors/vscode/src/projects.ts#L103-L113)
- test [`TheProjectsOfTheWorkspace.test_the_code_root_from_the_config`](../../tests/test_vscode_projects.py#L80-L93)

</details>

## Project name and graph file
<a id="vscodeprojects005"></a>

`vscode.projects.005` · confirmed · up to date · Project identity

The system SHALL name a project after the base name of its code root and locate its graph at &lt;spec root>/openspec/graph.json.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — name**
- *GIVEN* a project with code root /work/shop
- *WHEN* it is displayed
- *THEN* its name is "shop"

<details><summary>Code and tests (4)</summary>

- code [`Project.constructor`](../../editors/vscode/src/projects.ts#L18)
- code [`Project.name`](../../editors/vscode/src/projects.ts#L20)
- code [`Project.graphFile`](../../editors/vscode/src/projects.ts#L21)
- test [`TheProjectsOfTheWorkspace.test_the_name_and_graph_of_a_project`](../../tests/test_vscode_projects.py#L95-L99)

</details>

## Graph loading with a readable error
<a id="vscodeprojects006"></a>

`vscode.projects.006` · confirmed · up to date · Graph and ownership

The system SHALL load the project's graph from graph.json against its code root, clearing any previous error; when it cannot be read, drop the graph and say that no requirement is written yet when the specs folder holds none, else that the graph is missing or not readable, with the command of the editor that rebuilds it.

Proof: played in a journey on the current code.

Journeys: Get past what blocks me.

Roles: Developer.

**Scenario — missing graph**
- *GIVEN* a project with specs written and no graph.json
- *WHEN* its graph is loaded
- *THEN* the error tells to run "diloom: Rebuild the graph"

**Scenario — just set up**
- *GIVEN* a project without any spec written
- *WHEN* its graph is loaded
- *THEN* it says to extract a unit in the Specs view, and is no alarm

<details><summary>Code and tests (2)</summary>

- code [`Project.load`](../../editors/vscode/src/projects.ts#L23-L36)
- test [`TheProjectsOfTheWorkspace.test_a_graph_that_cannot_be_read`](../../tests/test_vscode_projects.py#L101-L125)

</details>

## A project owns files under its code or spec root
<a id="vscodeprojects007"></a>

`vscode.projects.007` · assumed · up to date · Graph and ownership

The system SHALL consider a file to belong to a project when it lies strictly inside its code root or its spec root (the roots themselves and paths outside are excluded).

Proof: played in a journey on the current code.

Journeys: See what the file I edit implements.

Roles: System.

**Scenario — inside**
- *GIVEN* a file /work/shop/src/a.ts and code root /work/shop
- *WHEN* ownership is checked
- *THEN* the project owns it

**Scenario — outside**
- *GIVEN* a file /work/other/a.ts
- *WHEN* ownership is checked
- *THEN* the project does not own it

<details><summary>Code and tests (2)</summary>

- code [`Project.owns`](../../editors/vscode/src/projects.ts#L38)
- code [`inside`](../../editors/vscode/src/projects.ts#L115-L118)

</details>

## Several applications of one folder
<a id="vscodeprojects008"></a>

`vscode.projects.008` · confirmed · up to date · Project discovery

The system SHALL make a project of every link whose code folder is a workspace folder or below one, so that the applications of a repository keep their specs apart, each its own.

Proof: its tests passed on 2027-01-01.

Roles: Developer.

**Scenario — back and front linked**
- *GIVEN* back/ and front/ of the folder opened, each linked to its own specs folder
- *WHEN* projects are discovered
- *THEN* both are listed, and a link of another repository is not

<details><summary>Code and tests (2)</summary>

- code [`discoverProjects`](../../editors/vscode/src/projects.ts#L77-L97)
- test [`TheProjectsOfTheWorkspace.test_the_applications_of_a_folder`](../../tests/test_vscode_projects.py#L127-L139)

</details>


---

<!-- sources: cap.vscode.projects, vscode.projects.001, vscode.projects.002, vscode.projects.003, vscode.projects.004, vscode.projects.005, vscode.projects.006, vscode.projects.007, vscode.projects.008 -->
_Generated from the specification graph (version b1154e485d28, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
