---
id: cap.vscode.extension
type: capability
module: vscode
title: "VS Code extension commands"
description: "The diloom VS Code extension discovers spec projects, starts one language server per project and exposes commands to set up, link, extract, check drift, manage products and journeys, and build the site."
status: draft
scope:
  in: ["resolution of the diloom command and its arguments", "language server lifecycle per spec project", "installation of the diloom command", "first steps and messages", "set up and link of a specs folder to a code folder", "unit extraction and split proposals", "products (create, assign units, open map)", "journeys (draft, new)", "drift check of staged changes and its badge", "requirement search and opening", "graph rebuild, site build and opening"]
  out: ["the diloom CLI itself (extraction, graph, drift computation)", "tree views, requirement panel and status bar rendering", "project discovery and config parsing", "prompt construction for the assistant"]
---
# VS Code extension commands

## Purpose

Brings the diloom CLI into the editor so a developer or product owner can create and maintain the specs of a code base without leaving VS Code. It resolves the diloom command, runs it quietly or in a visible terminal against the right code and spec roots, and reacts to graph and config changes. It also tracks staged git changes that touch requirements and invites a drift check before committing.

## Requirements

### Requirement: Resolve the diloom command
`vscode.extension.001` · **confirmed** · CLI resolution

The system SHALL resolve the command from the diloom.path setting (default `diloom`), taking it whole when it is the path of an existing file (spaces included), else taking its first word as the executable and the following words as a prefix of arguments, look it up as a path when it contains a separator or else in PATH, ~/.local/bin, /opt/homebrew/bin, /usr/local/bin and the folder where the extension installs it (with .exe/.cmd on Windows), and always pass --repo <code root> and --spec-root <spec root> to every call.

- Code: `editors/vscode/src/extension.ts::findCommand`, `editors/vscode/src/extension.ts::everywhere`, `editors/vscode/src/extension.ts::cli`, `editors/vscode/src/extension.ts::cliArgs`, `editors/vscode/src/extension.ts::commandLine`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_command_is_resolved`
- Roles: `role.developer`, `role.system`

#### Scenario: bare name in PATH
- **GIVEN** diloom.path is empty and diloom is in ~/.local/bin
- **WHEN** a command runs
- **THEN** ~/.local/bin/diloom is used with --repo and --spec-root appended

#### Scenario: command with prefix
- **GIVEN** diloom.path is `uvx diloom`
- **WHEN** a command runs
- **THEN** uvx is executed with diloom as first argument

#### Scenario: explicit path missing
- **GIVEN** diloom.path is /opt/x/diloom and the file does not exist
- **WHEN** the command is resolved
- **THEN** it is reported as not found

### Requirement: Start one language server per spec project
`vscode.extension.002` · **confirmed** · Language server

The system SHALL ask `diloom lsp --check` whether the language server can start, then start, for each discovered project, a language client running `diloom lsp` in the code root on the code files of supported languages, the spec.md files and the journey files, without holding back the rest of the extension; when the command is missing, or when diloom was installed without its editor packages, say it once per session and start no client; warn, with the reason, when the server fails to start; and stop all clients on deactivation or re-setup.

- Code: `editors/vscode/src/extension.ts::glob`, `editors/vscode/src/extension.ts::startClient`, `editors/vscode/src/extension.ts::serverReady`, `diloom/lsp.py::main`, `editors/vscode/src/extension.ts::stopClient`, `editors/vscode/src/extension.ts::stopAll`, `editors/vscode/src/extension.ts::deactivate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_one_language_server_per_project`, `tests/test_lsp.py::TestLsp.test_whether_it_can_start`
- Roles: `role.system`

#### Scenario: command missing
- **GIVEN** the diloom command is not found
- **WHEN** projects are set up
- **THEN** a single warning gives the install command and offers to choose the file of the command, and no client starts

#### Scenario: editor packages missing
- **GIVEN** diloom was installed without its editor packages
- **WHEN** projects are set up
- **THEN** one message says that hovers and links are off, how to add them and that everything else works

#### Scenario: server fails
- **GIVEN** the lsp process exits at start
- **WHEN** the client starts
- **THEN** a warning names the project and the reason, and gives access to the details

#### Scenario: deactivate
- **GIVEN** clients are running
- **WHEN** the extension is deactivated
- **THEN** all clients are stopped and errors are ignored

### Requirement: Refresh projects and react to file changes
`vscode.extension.003` · **confirmed** · Project setup

The system SHALL on activation, workspace folder change, change of diloom.specRoot/diloom.path/diloom.projects, or the refresh/restart commands, rediscover the projects, set the contexts that tell whether there are projects (diloom.hasProject) and whether the command is found (diloom.hasCommand), watch each graph file (reload the model after 500 ms and restart the server on change or creation) and the config, product and journey files (refresh the Specs and Journeys views).

- Code: `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_projects_are_found_again_and_watched`
- Roles: `role.system`

#### Scenario: graph rebuilt
- **GIVEN** graph.json of a project changes
- **WHEN** the watcher fires
- **THEN** after 500 ms the model reloads and that project's server restarts

#### Scenario: setting changed
- **GIVEN** the user changes diloom.path
- **WHEN** the configuration changes
- **THEN** projects are rediscovered and servers restarted

### Requirement: Set up specs for the open code folder
`vscode.extension.004` · **confirmed** · Project setup

The system SHALL on `diloom.setup`, ask for the code folder (offering to open one if none is), look at it (vscode.extension.015), then ask where the specs are kept, with the code or in a separate folder (default ../_specs/<name>, ~ expanded, refused when it is a file or inside the code); when that folder already holds specs, ask before using them as they are, and once more when they describe another folder; otherwise run `diloom init --ci none` with a 5-minute timeout, logged in the diloom output, and when it fails say why in one line, with the details a click away and no folder left behind; then link a separate folder to the code, show the Specs view and name the unit to start with, the smallest that has at least ten symbols, offering to extract it or to change the units.

- Code: `editors/vscode/src/setup.ts::setUpSpecs`, `editors/vscode/src/setup.ts::place`, `editors/vscode/src/setup.ts::firstUnit`, `editors/vscode/src/setup.ts::sameCode`, `editors/vscode/src/extension.ts::pickCodeFolder`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_setting_up_specs`, `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_a_setup_that_fails_says_why`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: separate folder
- **GIVEN** code folder `shop` is open and has no specs
- **WHEN** the user picks the separate folder and accepts ../_specs/shop
- **THEN** the folder is created, diloom init runs, the folder is linked and the message names the unit to start with, with a button that extracts it

#### Scenario: init fails
- **GIVEN** diloom init exits with an error
- **WHEN** set up runs
- **THEN** an error says why the specs were not set up and offers the details

#### Scenario: existing specs
- **GIVEN** the chosen folder already holds specs
- **WHEN** the user does not click Use Them
- **THEN** nothing is done

### Requirement: Link an existing specs folder
`vscode.extension.005` · **confirmed** · Project setup

The system SHALL on `diloom.linkSpecs`, let the user choose a folder (accepting the openspec/ folder itself as its parent), refuse it when it holds no specs, saying what to look for and offering to choose another, ask a modal confirmation when its declared code_root differs from the code folder, then link it, re-run setup and confirm.

- Code: `editors/vscode/src/extension.ts::pickCodeFolder`, `editors/vscode/src/setup.ts::sameCode`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_linking_a_specs_folder`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: no specs
- **GIVEN** the chosen folder has no config or graph
- **WHEN** link runs
- **THEN** an error says there are no specs in it and offers to choose another folder

#### Scenario: other code root
- **GIVEN** config.yaml declares another code_root
- **WHEN** the user picks the folder
- **THEN** a modal warning names the other folder and asks before linking

### Requirement: Pick the project of a command
`vscode.extension.006` · **confirmed** · Command execution

The system SHALL use the project given by the caller, else the project owning the active file, else the only project, else ask the user to pick a spec project.

- Code: `editors/vscode/src/extension.ts::activeFile`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_project_of_a_command`
- Roles: `role.developer`

#### Scenario: active file
- **GIVEN** two projects and the active file belongs to the second
- **WHEN** diloom.next is run
- **THEN** the second project is used without asking

#### Scenario: ambiguous
- **GIVEN** two projects and no active file of either
- **WHEN** a project command runs
- **THEN** a quick pick of spec projects is shown

### Requirement: Run CLI commands in a terminal or quietly
`vscode.extension.007` · **confirmed** · Command execution

The system SHALL run visible commands as a task named after the title and project, in the code root, through /bin/sh -c (cmd.exe /d /s /c on Windows), whose terminal stays open with what was printed once the command is over, each argument quoted so that the shell reads nothing in it (paths, unit, product or journey ids), chaining a follow-up command with &&, and say when it stopped on an error; run quiet commands with a 2-minute timeout and report the last line of the error output, else the first line printed, as the reason; next, precommit, rebuild (graph) and build site (graph then render --site public --no-llm) run in a terminal, and a site just built is offered to be opened.

- Code: `editors/vscode/src/extension.ts::quoteArg`, `editors/vscode/src/extension.ts::commandLine`, `editors/vscode/src/extension.ts::runInTerminal`, `editors/vscode/src/extension.ts::stopped`, `editors/vscode/src/extension.ts::runQuiet`, `editors/vscode/src/say.ts::reason`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_commands_run_in_a_terminal_or_quietly`
- Roles: `role.developer`, `role.system`

#### Scenario: folder name the shell would read
- **GIVEN** a code root named `shop $(id)`
- **WHEN** a command runs in a terminal
- **THEN** the path reaches diloom as written, single-quoted, and nothing in it is run by the shell

#### Scenario: build site
- **GIVEN** a project is selected
- **WHEN** diloom.buildSite runs
- **THEN** a terminal runs `diloom graph ... && diloom render --site public --no-llm ...`

#### Scenario: quiet failure
- **GIVEN** the CLI exits with an error
- **WHEN** a quiet command runs
- **THEN** the message ends on the last line of stderr

#### Scenario: a command that prints and ends
- **GIVEN** no request waits for the assistant
- **WHEN** diloom.next runs in a terminal and ends
- **THEN** its answer is still there to be read

### Requirement: Extract a unit or propose to split it
`vscode.extension.008` · **confirmed** · Unit extraction

The system SHALL on `diloom.extractUnit`, take the clicked unit or let the user pick among units without requirements and not too big (showing lines and estimated tokens), say so when none is left; for a unit too big for one pass, open openspec/config.yaml and ask to split it there (laravel/nextjs profiles) or offer `diloom split <unit> --write`, then to check the parts; otherwise show a modal with files, lines, token estimate and the warning that code is sent to the provider of the model, then either run `bundle --run` with SPEC_LLM_PROVIDER=claude-code, offered only when Claude Code is installed, or run `bundle --delegate` and, once the requests are written, hand the assistant the request to answer them.

- Code: `editors/vscode/src/extension.ts::kilo`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_extracting_a_unit`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: extract now
- **GIVEN** a unit of 12 files is picked
- **WHEN** the user chooses Extract with Claude Code
- **THEN** a terminal runs bundle <unit> --run with SPEC_LLM_PROVIDER=claude-code

#### Scenario: delegate
- **GIVEN** a unit is picked
- **WHEN** the user chooses Ask My Assistant
- **THEN** bundle --delegate runs, then the request to answer `diloom next` and collect is sent to the assistant

#### Scenario: too big Odoo unit
- **GIVEN** the unit is flagged split and the profile is not laravel or nextjs
- **WHEN** the user clicks Split It
- **THEN** `diloom split <unit> --write` runs in a terminal

#### Scenario: nothing left
- **GIVEN** every unit has requirements
- **WHEN** the command is run without item
- **THEN** an information message says no unit is left to extract

### Requirement: Create a product and move units to it
`vscode.extension.009` · **assumed** · Products and journeys

The system SHALL on `diloom.newProduct`, ask a non-empty title, run `product new`, open the written file and refresh the units (and report an error, assigning nothing, when no product file was written); on `diloom.moveToProduct`, take the selected units of one project (or ask for units), offer existing products, a new product or no product, run `product assign` (with --none for no product), refresh, and say where the units are now and offer to rebuild the site, since maps change only after a rebuild.

- Code: `editors/vscode/src/extension.ts::activate`
- Roles: `role.product-owner`

#### Scenario: move to existing
- **GIVEN** two units are selected
- **WHEN** the user picks product Reservation files
- **THEN** `product assign product.reservation-files a b` runs and a message offers Build the Site

#### Scenario: no product
- **GIVEN** a unit is selected
- **WHEN** the user picks No product
- **THEN** `product assign --none <unit>` runs

### Requirement: Open a product map in the site
`vscode.extension.010` · **confirmed** · Products and journeys

The system SHALL open public/index.html of the spec root at fragment /graph?product=<id> through a temporary redirect page, and fall back to the open-site command when the site is missing; on `diloom.openSite`, open the site or offer to build it (no model call, also rewrites docs/).

- Code: `editors/vscode/src/extension.ts::openSiteAt`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_a_product_map_opens_in_the_site`
- Roles: `role.product-owner`

#### Scenario: site present
- **GIVEN** public/index.html exists
- **WHEN** the user opens a product map
- **THEN** the browser opens the site on the product graph

#### Scenario: no site
- **GIVEN** public/index.html is missing
- **WHEN** diloom.openSite runs
- **THEN** a message proposes Build the Site, which runs diloom.buildSite

### Requirement: Draft and create journeys
`vscode.extension.011` · **assumed** · Products and journeys

The system SHALL on `diloom.draftJourneys`, pick a product, refuse with a warning when it has no requirement, then on modal choice run `journeys draft <id> --run` then graph, `--delegate` then the request sent to the assistant, or `--collect` then graph, saying when the journeys are there; on `diloom.newJourney`, pick a product, a role and a non-empty task title, run `journeys new`, open the written file and refresh the Journeys view.

- Code: `editors/vscode/src/extension.ts::activate`
- Roles: `role.product-owner`

#### Scenario: no requirement
- **GIVEN** the chosen product has 0 requirements
- **WHEN** draft journeys runs
- **THEN** a warning says to extract its units first

#### Scenario: new journey
- **GIVEN** product reservations and role role.agent are picked with title Review a reservation file
- **WHEN** the user confirms
- **THEN** `journeys new` runs and the written journey opens at line 1

### Requirement: Find and open requirements
`vscode.extension.012` · **assumed** · Requirement navigation

The system SHALL on `diloom.findRequirement`, say why when no graph is loaded, else list every requirement with an icon (error if contradictory, warning if suspect, pass if confirmed), searchable on title and statement, and open the chosen one in the panel; on `diloom.openRequirement`, show the requirement at the given spec line in the panel with the active code artifact as context, or just open the location when none is found; openSpec and openLocation open the file at the line (1-based, clamped).

- Code: `editors/vscode/src/extension.ts::openLocation`, `editors/vscode/src/extension.ts::activeFile`, `editors/vscode/src/extension.ts::activate`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: no graph
- **GIVEN** no project has a graph
- **WHEN** find requirement runs
- **THEN** a message shows why no specs can be read

#### Scenario: found
- **GIVEN** graphs are loaded
- **WHEN** the user picks a requirement
- **THEN** the requirement panel shows it

### Requirement: Check drift of staged changes
`vscode.extension.013` · **confirmed** · Drift checking

The system SHALL on `diloom.driftStaged`, warn when nothing is staged, else run `drift --staged --delegate` with a report in .diloom/drift-staged-report.md, show the report, say no requirement is touched and record the staged diff fingerprint as checked when nothing is pending, otherwise send a drift prompt to the assistant with the collect command, record the fingerprint as checked only once the verdicts are collected, which writes the report again, and then say so with a button that opens it; an error says that the staged changes were not checked, and why.

- Code: `editors/vscode/src/extension.ts::gitChanged`, `editors/vscode/src/extension.ts::gitStaged`, `editors/vscode/src/extension.ts::stagedFingerprint`, `editors/vscode/src/extension.ts::checkDrift`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_badge_counts_staged_requirements`
- Roles: `role.developer`

#### Scenario: nothing staged
- **GIVEN** no file is staged
- **WHEN** drift check runs
- **THEN** a message asks to stage the changes (git add) first

#### Scenario: no impact
- **GIVEN** staged changes touch no requirement behaviour
- **WHEN** drift check runs
- **THEN** the report opens in markdown preview with an information message

#### Scenario: pending
- **GIVEN** the CLI writes requests
- **WHEN** drift check runs
- **THEN** the drift prompt is sent to the assistant and the badge stays, saying that the changes are being judged, until the verdicts are collected

### Requirement: Badge staged changes touching requirements
`vscode.extension.014` · **confirmed** · Drift checking

The system SHALL 700 ms after a model change, window focus, save or git repository change, count the requirements linked to the staged files of every project whose staged diff fingerprint differs from the last checked one, and show that count as a badge on the Current file view with a tooltip inviting a drift check, or saying that the assistant is judging them (no badge when zero).

- Code: `editors/vscode/src/extension.ts::gitChanged`, `editors/vscode/src/extension.ts::gitStaged`, `editors/vscode/src/extension.ts::stagedFingerprint`, `editors/vscode/src/extension.ts::stagedRequirements`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_badge_counts_staged_requirements`
- Roles: `role.developer`, `role.system`

#### Scenario: unchecked change
- **GIVEN** a staged file is linked to 3 requirements and was never checked
- **WHEN** the badge refreshes
- **THEN** the badge shows 3

#### Scenario: already checked
- **GIVEN** the staged diff fingerprint equals the checked one
- **WHEN** the badge refreshes
- **THEN** no badge is shown

### Requirement: Say what a folder holds before writing anything
`vscode.extension.015` · **confirmed** · Project setup

The system SHALL, before asking where the specs are kept, look at the code folder with `diloom init --dry-run --json` and show what was found; when the folder holds several applications and none of its own, ask which one to describe, leaving out those that already have specs; when it holds no code diloom can describe, say so, with what it describes, and write nothing; with a diloom too old to answer, go on without it.

- Code: `editors/vscode/src/setup.ts::look`, `editors/vscode/src/setup.ts::application`, `editors/vscode/src/setup.ts::setUpSpecs`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_what_is_found_before_anything_is_written`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: a back end and a front end
- **GIVEN** a repository with a FastAPI application in back/ and a Next.js one in web/front/
- **WHEN** the user sets up the specs and picks web/front
- **THEN** the specs are set up for web/front, and the next setup offers back only

#### Scenario: nothing to describe
- **GIVEN** a folder that holds no code diloom can describe
- **WHEN** the user sets up the specs
- **THEN** a message says so, nothing is asked and no file is written

### Requirement: First steps, from the command to a requirement read
`vscode.extension.016` · **confirmed** · Project setup

The system SHALL offer a guide in five steps (the command, the changes, the specs set up, a first unit extracted, its requirements read), each ticked by itself once done, even before the guide was opened; when the diloom command is missing, offer to install it (vscode.extension.020), or open the guide when the setting names a file that is gone, and let the user choose the file of the command, and find by itself a command installed while the editor is open.

- Code: `editors/vscode/src/extension.ts::commandMissing`, `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_command_is_missing`, `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_first_steps_are_complete`, `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_what_was_done_before_the_guide_is_ticked`
- Roles: `role.developer`

#### Scenario: installed meanwhile
- **GIVEN** an editor opened before diloom was installed
- **WHEN** the user installs it in a terminal
- **THEN** the views read the code within seconds, without a restart

#### Scenario: chosen by hand
- **GIVEN** the command is in a folder diloom does not look in
- **WHEN** the user sets up the specs and chooses its file
- **THEN** diloom.path holds it and the setup goes on

### Requirement: The end of an extraction is told, with what to do next
`vscode.extension.017` · **confirmed** · Unit extraction

The system SHALL, when an extraction run from the editor is over, rebuild the graph and say how many requirements were written and how many have something to check, offering to read them, the first to check first; say that it stopped before its end and offer to run it again; say that nothing was written; or, when the graph refuses what was written, say the first reason and offer to see the errors or to hand them to the assistant.

- Code: `editors/vscode/src/extension.ts::activate`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_end_of_an_extraction`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: requirements written
- **GIVEN** an extraction that writes two requirements
- **WHEN** it ends
- **THEN** a message says two requirements were written and opens the first on demand

#### Scenario: refused by the graph
- **GIVEN** an extraction that cites a role no one declared
- **WHEN** it ends
- **THEN** the message names the role and offers to ask the assistant to correct the specs

### Requirement: Messages in one voice
`vscode.extension.018` · **confirmed** · Messages

The system SHALL show every notification through one module, each starting with "diloom: ", saying what happened then what to do, and give as the reason of a failure the last line of the errors of the command, without the name of a Python exception nor of the command, else the first line it printed.

- Code: `editors/vscode/src/say.ts::info`, `editors/vscode/src/say.ts::warn`, `editors/vscode/src/say.ts::fail`, `editors/vscode/src/say.ts::reason`, `editors/vscode/src/say.ts::why`, `editors/vscode/src/say.ts::sentence`
- Tests: `tests/test_vscode_say.py::TheVoiceOfTheExtension.test_every_message_goes_through_one_module`, `tests/test_vscode_say.py::TheVoiceOfTheExtension.test_the_reason_of_a_failure`
- Roles: `role.developer`

#### Scenario: a Python traceback
- **GIVEN** a command that fails on a traceback ending with "PermissionError: no right to write here."
- **WHEN** the failure is told
- **THEN** the message ends with "no right to write here."

### Requirement: Help a click away
`vscode.extension.019` · **confirmed** · Messages

The system SHALL offer, in the menu of every view, the first steps, the documentation and the report of a problem, which opens in the browser an issue holding the versions of the extension, the command, the editor and the system and nothing of the project; and lead from the message of a missing command to its troubleshooting.

- Code: `editors/vscode/src/help.ts::openDocs`, `editors/vscode/src/help.ts::reportProblem`, `editors/vscode/src/extension.ts::commandMissing`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_help`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: a problem to report
- **GIVEN** a project open in the editor
- **WHEN** the user picks "Report a problem…" in the menu of a view
- **THEN** a new issue opens with the versions filled in, and is sent only when the user submits it

### Requirement: The command installed from the editor
`vscode.extension.020` · **confirmed** · Project setup

The system SHALL on `diloom.install`, offered by each view and message that misses the command, show what will run and run it only once the user agreed: `uv tool install` when uv is there, asking it for a Python 3.10 or later, else `pipx install`, with a recent Python of the computer when its own is too old, else a Python 3.10 or later into a folder of the extension, where the command is then also looked for; never from the open folder; the output in the diloom channel, with a way to cancel. It SHALL then read the code without a restart, keep in `diloom.path` the file of a command put where it does not look, and say why when it fails, leaving no half installation and keeping the one that worked; when none of the three is there, say so and open the page of uv.

- Code: `editors/vscode/src/install.ts::findWay`, `editors/vscode/src/install.ts::install`, `editors/vscode/src/install.ts::ownBin`, `editors/vscode/src/extension.ts::activate`, `editors/vscode/src/extension.ts::commandMissing`
- Tests: `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_installed_from_the_editor`, `tests/test_vscode_extension.py::TheActivationOfTheExtension.test_the_way_to_install`
- Roles: `role.developer`

#### Scenario: uv is there
- **GIVEN** an editor without the diloom command, on a computer that has uv
- **WHEN** the user clicks Install the diloom command and agrees
- **THEN** the views read the code, without a terminal nor a restart

#### Scenario: no network
- **GIVEN** a computer without network
- **WHEN** the installation fails
- **THEN** a message gives the reason, the details and the command to copy

#### Scenario: nothing to install with
- **GIVEN** neither uv, pipx nor a recent Python
- **WHEN** the user clicks Install the diloom command
- **THEN** nothing is installed and the page that gives uv is offered
