# diloom

<!-- sources: product.diloom, role.developer, role.product-owner -->
diloom keeps the functional specifications of an existing code base under version control, next to the code they describe. Developers maintain them where the code lives, and product owners read and validate them. Every requirement points at the code that implements it and at the tests that verify it.

<!-- sources: cap.connectors.init, cap.connectors.links, cap.vscode.panel, cap.vscode.changes, cap.review.behaviour, cap.review.work, cap.review.drift -->
diloom recognises the code of a project, at the top of its repository or in a folder of it, and proposes the parts to describe. Specifications already written with OpenSpec stay as they are, and diloom links each rule to its code beside them. In the editor, a developer sees which requirements the code under the cursor implements. For work in progress, diloom shows what a change does to the product and the tests that exercise the changed functions, before the change is committed. It reads again the requirements written on the changed code and on the code that goes through it.

<!-- sources: role.product-owner, journey.organise-products, cap.review.summary, journey.start-a-journey -->
A product owner groups units into products and writes user journeys, without reading the code. Each product is summarised by business domain on one page, and the steps of a journey cite the requirements they meet.

<!-- sources: cap.connectors.roles, cap.connectors.tickets, cap.agent.local, cap.vscode.builds -->
A team may connect a tracker, a code host or a documentation tool, or none at all. A build requested on the tracker can be carried out by the developer's own coding assistant, and the developer reviews the result before submitting it.

## What the product does

- **A change read in behaviours, not in lines** — One command, run in any repository of a supported framework, says what a change does to the product: the routes it opens, closes or guards differently and the declared rules it adds, drops or rewords. No specs, no configuration, no model. <!-- cap.review.behaviour -->
- **A product read at a glance, domain by domain** — Capabilities are grouped into a few business domains and the technical ones are set apart, so that a product owner or an executive reads what the product does in one page. <!-- cap.review.summary -->
- **A project ready, checked in one command** — One command says whether a project is ready for diloom: Python and its packages, the specs folder, the packages of the profile, the skills of the coding assistants, the MCP server, the model, the graph; and for each problem, what to do. <!-- cap.connectors.setup -->
- **An agent builds a ticket on the developer's machine** — The coding assistant of the developer, run by diloom in its own worktree with the developer's own session, builds a ticket of the tracker; the developer reviews what it did and submits it, or discards it. <!-- cap.agent.local -->
- **Builds view: let the agent build a ticket, review, submit** — The Builds view of the extension lists the tickets waiting for a build and the runs of the local agent; the developer starts a run, follows it, reviews what the agent did and submits or discards it. <!-- cap.vscode.builds -->
- **Changes view** — The first view of the side bar: what the work in progress does to routes, guards, declared rules and responses, from `diloom diff --json`, in any git repository. <!-- cap.vscode.changes -->
- **Code of a Django project read** — diloom reads a Django project, its REST API and the front end that calls it, as it reads the other frameworks: units, entry points, guards, declared rules and extraction requests by function. <!-- cap.profiles.django -->
- **Journeys tree view** — A VS Code tree view listing each spec project's products, their user journeys and the numbered steps of each journey, from `diloom journeys list --json`. <!-- cap.vscode.journeys -->
- **Proofs bound to the code they checked** — A played journey, a test run and the tests linked to a requirement hold for the code and the wording they checked. When either changes, the graph says the proof no longer holds, without a model. <!-- cap.review.proofs -->
- **Python** — Read the code of a Python project built on no framework the other profiles know (scripts, data pipelines, command-line tools), so that diloom init and the extraction work on it rather than stop. <!-- cap.profiles.python -->
- **Requests to the coding assistant** — Builds the text requests sent to the coding assistant about a requirement or a drift check, and sends them to Claude Code or the clipboard. <!-- cap.vscode.prompts -->
- **Requirement sheet panel** — A webview panel beside the editor that shows one requirement of the graph as a sheet, with navigation, links to code and tests, and assistant actions. <!-- cap.vscode.panel -->
- **Spec project discovery and linking** — Finds the spec projects (openspec folders) of the VS Code workspace, pairs each with its code root, and loads its graph. <!-- cap.vscode.projects -->
- **Spec tree views and status bar** — The VS Code tree views 'This file' and 'To review', the requirements listed under each unit of the 'Specs' view, and a status bar item: they show the requirements of the loaded spec projects and open them. <!-- cap.vscode.views -->
- **Specs of OpenSpec linked to the code** — A project on OpenSpec keeps its specs as OpenSpec writes them: the ids, the code and the tests of each requirement live in a file apart, and follow the requirement when a change is archived. <!-- cap.connectors.links -->
- **Specs published to the team's documentation** — The specs of each product are published as pages of the team's documentation space (Confluence), read-only, and replaced at each publication; git stays the only source of truth. <!-- cap.connectors.docs -->
- **Specs read by any agent** — Coding and planning agents, of any vendor, read the specs through the Model Context Protocol: a requirement, its code, tests and validation, what a file implements, the objectives of a product. <!-- cap.connectors.agents -->
- **Specs set up for an existing code base** — diloom init recognises the code of a folder, proposes its units and writes openspec/; it can say what it would propose without writing, finds the applications kept side by side in a repository, and writes nothing where there is nothing to describe. <!-- cap.connectors.init -->
- **Specs view: the units** — A VS Code tree view listing each spec project's units, grouped by product, with extraction state and size estimates from `diloom estimate --json`. <!-- cap.vscode.units -->
- **Specs written before diloom, taken in** — A project that already has OpenSpec specs takes them in as diloom capabilities of a unit: the text, the requirements and the scenarios kept, each requirement given an id and proposed until it is anchored in the code, without a model. <!-- cap.connectors.imports -->
- **Suspects triaged before publication** — Each suspect behaviour the extraction reports is triaged by a person: real or false, its severity, the ticket that already tracks it. What is published leaves out what must stay private. <!-- cap.review.suspects -->
- **Tickets of builds on the team's tracker** — A build request becomes a ticket on the tracker of the project (GitHub, GitLab, Gitea issues or Jira work items); diloom reads it back with the change requests of the code host that deliver it, and closes it when withdrawn. <!-- cap.connectors.tickets -->
- **Tools plugged in by role, none required** — A project plugs at most one tool per role (tracker, code host, documentation); diloom works with none of them, and a tool missing or out of reach only stops what needs it. <!-- cap.connectors.roles -->
- **Traceability graph reading and indexing** — Loads openspec/graph.json and indexes its nodes and edges so the extension can navigate between requirements, code, tests, scenarios, journeys and roles. <!-- cap.vscode.graph -->
- **VS Code extension commands** — The diloom VS Code extension discovers spec projects, starts one language server per project and exposes commands to set up, link, extract, check drift, manage products and journeys, and build the site. <!-- cap.vscode.extension -->
- **What the drift check reads** — Which requirements a change makes the drift check read again: those written on the code that changed, those written on code that goes through it, and those of an application in a folder of its repository. <!-- cap.review.drift -->
- **What the work in progress asks to look after** — `diloom diff --work` adds, for the developer who is changing code: the functions changed, the requirements written on them, the tests that exercise them, those no test was found for, and the command that runs the tests. <!-- cap.review.work -->

## How its requirements are proved

played 62 · passed 269 · none 8.

## Who it is for

- **Developer** — Writes and changes the code of a project and keeps its specs in step: extracts the specs of a unit, reads which requirements a file implements, fixes a spec the checks refuse, and checks the drift of a change before committing. Works in the editor (VS Code extension) and the command line. Journeys: Ask my coding assistant for a test of a requirement, Describe a code base that has no specs, Find a requirement and go to its code, Get past what blocks me, Let the agent build a ticket, Look after what I am changing, Open diloom for the first time, See what my change does before I commit it, See what the file I edit implements. <!-- role.developer -->
- **Product owner** — Owns what the product does: organises units into products, writes the user journeys, reads the spec site and validates requirements product by product. Does not need to read the code. Journeys: Organise units into products, Start a user journey. <!-- role.product-owner -->
- **System** — Command line, CI pipelines, git hooks and the language server running on their own (no journey). <!-- role.system -->

---

<!-- sources: product.diloom, cap.agent.local, cap.connectors.agents, cap.connectors.docs, cap.connectors.imports, cap.connectors.init, cap.connectors.links, cap.connectors.roles, cap.connectors.setup, cap.connectors.tickets, cap.profiles.django, cap.profiles.python, cap.review.behaviour, cap.review.drift, cap.review.proofs, cap.review.summary, cap.review.suspects, cap.review.work, cap.vscode.builds, cap.vscode.changes, cap.vscode.extension, cap.vscode.graph, cap.vscode.journeys, cap.vscode.panel, cap.vscode.projects, cap.vscode.prompts, cap.vscode.units, cap.vscode.views -->
_Generated from the specification graph (version 29fd5dfc8ff3, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
