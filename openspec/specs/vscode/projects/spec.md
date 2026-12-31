---
id: cap.vscode.projects
type: capability
module: vscode
title: "Spec project discovery and linking"
description: "Finds the spec projects (openspec folders) of the VS Code workspace, pairs each with its code root, and loads its graph."
status: draft
scope:
  in: ["The diloom.specRoot and diloom.projects settings", "Linking a code folder to a spec folder", "Discovery of openspec folders and code_root resolution", "Loading graph.json per project and file ownership"]
  out: ["Building graph.json (diloom graph)", "The tree views that display projects"]
---
# Spec project discovery and linking

## Purpose

A diloom spec project lives in an `openspec` folder that may sit inside the code repository or in a separate repository linked to it. This module decides which spec projects the workspace shows, from an explicit setting, from per-user links between code and spec folders, from workspace folders, or by searching the workspace; it resolves each project's code root from `code_root:` in its config and loads its graph.json with a readable error.

## Requirements

### Requirement: Explicit spec root setting wins
`vscode.projects.001` · **confirmed** · Project discovery

The system SHALL when the diloom.specRoot setting is set and a workspace folder is open, use exactly one project whose spec root is that setting resolved against the first workspace folder, with its code_root from config or else the first folder.

- Code: `editors/vscode/src/projects.ts::discoverProjects`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_the_spec_root_setting_wins`
- Roles: `role.developer`, `role.system`

#### Scenario: setting
- **GIVEN** diloom.specRoot set to ../specs
- **WHEN** the extension discovers projects
- **THEN** one project rooted at ../specs from the first folder is used

### Requirement: Linked spec folders from the diloom.projects setting
`vscode.projects.002` · **confirmed** · Project discovery

The system SHALL read diloom.projects as a map from code folder to spec folder (with ~ expanded and paths made absolute) and, for each workspace folder linked to a spec folder containing openspec/config.yaml, config.yml or graph.json, create a project for it, listed first; linking a folder writes the pair into the user-level (global) diloom.projects setting.

- Code: `editors/vscode/src/projects.ts::linkedSpecRoots`, `editors/vscode/src/projects.ts::linkSpecRoot`, `editors/vscode/src/projects.ts::hasSpecs`, `editors/vscode/src/projects.ts::discoverProjects`, `editors/vscode/src/projects.ts::expandHome`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_linked_spec_folders`
- Roles: `role.developer`

#### Scenario: linked
- **GIVEN** a workspace folder linked to ~/specs/app holding openspec/config.yaml
- **WHEN** projects are discovered
- **THEN** a project with spec root ~/specs/app is listed first

#### Scenario: broken link
- **GIVEN** a link to a folder without openspec files
- **WHEN** projects are discovered
- **THEN** the folder is treated as unlinked

#### Scenario: link
- **GIVEN** the user links /code/app to /specs/app
- **WHEN** the link is saved
- **THEN** the global diloom.projects setting holds the pair

### Requirement: Workspace folders with an openspec folder, else a workspace search
`vscode.projects.003` · **confirmed** · Project discovery

The system SHALL treat each unlinked workspace folder that contains an openspec folder as a spec root; when neither those nor a link of a workspace folder give any project, search the workspace for openspec/config.yaml, config.yml or graph.json (at most 100, skipping node_modules, vendor, .git and .venv) and use their grandparent folders; return linked projects first, then the other spec roots de-duplicated and sorted.

- Code: `editors/vscode/src/projects.ts::hasSpecs`, `editors/vscode/src/projects.ts::discoverProjects`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_workspace_folders_else_a_search`
- Roles: `role.system`

#### Scenario: nested spec
- **GIVEN** a single workspace folder with specs in sub/openspec/config.yaml
- **WHEN** projects are discovered
- **THEN** the search finds sub as spec root

#### Scenario: ordering
- **GIVEN** a linked project and two unlinked spec folders
- **WHEN** projects are discovered
- **THEN** the linked one comes first then the others alphabetically

### Requirement: Code root read from code_root in the config
`vscode.projects.004` · **confirmed** · Project identity

The system SHALL read the `code_root:` line of openspec/config.yaml (or config.yml when only that exists), strip quotes and trailing comments, expand a leading ~, and resolve it against the spec root; fall back to the linked or workspace folder, or the spec root itself, when absent or unreadable.

- Code: `editors/vscode/src/projects.ts::configPath`, `editors/vscode/src/projects.ts::codeRootOf`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_the_code_root_from_the_config`
- Roles: `role.system`

#### Scenario: relative code root
- **GIVEN** a config with code_root ../app
- **WHEN** the project is built
- **THEN** its code root is the sibling app folder

#### Scenario: no code root
- **GIVEN** a config without code_root
- **WHEN** the project is built
- **THEN** its code root is the spec root

### Requirement: Project name and graph file
`vscode.projects.005` · **confirmed** · Project identity

The system SHALL name a project after the base name of its code root and locate its graph at <spec root>/openspec/graph.json.

- Code: `editors/vscode/src/projects.ts::Project.constructor`, `editors/vscode/src/projects.ts::Project.name`, `editors/vscode/src/projects.ts::Project.graphFile`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_the_name_and_graph_of_a_project`
- Roles: `role.developer`

#### Scenario: name
- **GIVEN** a project with code root /work/shop
- **WHEN** it is displayed
- **THEN** its name is "shop"

### Requirement: Graph loading with a readable error
`vscode.projects.006` · **confirmed** · Graph and ownership

The system SHALL load the project's graph from graph.json against its code root, clearing any previous error; when it cannot be read, drop the graph and say that no requirement is written yet when the specs folder holds none, else that the graph is missing or not readable, with the command of the editor that rebuilds it.

- Code: `editors/vscode/src/projects.ts::Project.load`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_a_graph_that_cannot_be_read`
- Roles: `role.developer`

#### Scenario: missing graph
- **GIVEN** a project with specs written and no graph.json
- **WHEN** its graph is loaded
- **THEN** the error tells to run "diloom: Rebuild the graph"

#### Scenario: just set up
- **GIVEN** a project without any spec written
- **WHEN** its graph is loaded
- **THEN** it says to extract a unit in the Specs view, and is no alarm

### Requirement: A project owns files under its code or spec root
`vscode.projects.007` · **assumed** · Graph and ownership

The system SHALL consider a file to belong to a project when it lies strictly inside its code root or its spec root (the roots themselves and paths outside are excluded).

- Code: `editors/vscode/src/projects.ts::Project.owns`, `editors/vscode/src/projects.ts::inside`
- Roles: `role.system`

#### Scenario: inside
- **GIVEN** a file /work/shop/src/a.ts and code root /work/shop
- **WHEN** ownership is checked
- **THEN** the project owns it

#### Scenario: outside
- **GIVEN** a file /work/other/a.ts
- **WHEN** ownership is checked
- **THEN** the project does not own it

### Requirement: Several applications of one folder
`vscode.projects.008` · **confirmed** · Project discovery

The system SHALL make a project of every link whose code folder is a workspace folder or below one, so that the applications of a repository keep their specs apart, each its own.

- Code: `editors/vscode/src/projects.ts::discoverProjects`
- Tests: `tests/test_vscode_projects.py::TheProjectsOfTheWorkspace.test_the_applications_of_a_folder`
- Roles: `role.developer`

#### Scenario: back and front linked
- **GIVEN** back/ and front/ of the folder opened, each linked to its own specs folder
- **WHEN** projects are discovered
- **THEN** both are listed, and a link of another repository is not
