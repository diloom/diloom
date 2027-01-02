# VS Code extension commands

The diloom VS Code extension discovers spec projects, starts one language server per project and exposes commands to set up, link, extract, check drift, manage products and journeys, and build the site.

Module `vscode` · capability `cap.vscode.extension` · status draft

**In scope:** resolution of the diloom command and its arguments; language server lifecycle per spec project; installation of the diloom command; first steps and messages; set up and link of a specs folder to a code folder; unit extraction and split proposals; products (create, assign units, open map); journeys (draft, new); drift check of staged changes and its badge; requirement search and opening; graph rebuild, site build and opening.

**Out of scope:** the diloom CLI itself (extraction, graph, drift computation); tree views, requirement panel and status bar rendering; project discovery and config parsing; prompt construction for the assistant.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [Resolve the diloom command](#vscodeextension001) `vscode.extension.001` | confirmed | up to date | 1 | played |
| [Start one language server per spec project](#vscodeextension002) `vscode.extension.002` | confirmed | up to date | 2 | passed |
| [Refresh projects and react to file changes](#vscodeextension003) `vscode.extension.003` | confirmed | up to date | 1 | passed |
| [Set up specs for the open code folder](#vscodeextension004) `vscode.extension.004` | confirmed | up to date | 2 | played |
| [Link an existing specs folder](#vscodeextension005) `vscode.extension.005` | confirmed | up to date | 1 | passed |
| [Pick the project of a command](#vscodeextension006) `vscode.extension.006` | confirmed | up to date | 1 | passed |
| [Run CLI commands in a terminal or quietly](#vscodeextension007) `vscode.extension.007` | confirmed | up to date | 1 | played |
| [Extract a unit or propose to split it](#vscodeextension008) `vscode.extension.008` | confirmed | up to date | 1 | played |
| [Create a product and move units to it](#vscodeextension009) `vscode.extension.009` | assumed | up to date | 0 | played |
| [Open a product map in the site](#vscodeextension010) `vscode.extension.010` | confirmed | up to date | 1 | passed |
| [Draft and create journeys](#vscodeextension011) `vscode.extension.011` | assumed | up to date | 0 | played |
| [Find and open requirements](#vscodeextension012) `vscode.extension.012` | assumed | up to date | 0 | played |
| [Check drift of staged changes](#vscodeextension013) `vscode.extension.013` | confirmed | up to date | 1 | passed |
| [Badge staged changes touching requirements](#vscodeextension014) `vscode.extension.014` | confirmed | up to date | 1 | passed |
| [Say what a folder holds before writing anything](#vscodeextension015) `vscode.extension.015` | confirmed | up to date | 1 | played |
| [First steps, from the command to a requirement read](#vscodeextension016) `vscode.extension.016` | confirmed | up to date | 3 | played |
| [The end of an extraction is told, with what to do next](#vscodeextension017) `vscode.extension.017` | confirmed | up to date | 1 | played |
| [Messages in one voice](#vscodeextension018) `vscode.extension.018` | confirmed | up to date | 2 | played |
| [Help a click away](#vscodeextension019) `vscode.extension.019` | confirmed | up to date | 1 | passed |
| [The command installed from the editor](#vscodeextension020) `vscode.extension.020` | confirmed | up to date | 2 | played |

## Resolve the diloom command
<a id="vscodeextension001"></a>

`vscode.extension.001` · confirmed · up to date · CLI resolution

The system SHALL resolve the command from the diloom.path setting (default `diloom`), taking it whole when it is the path of an existing file (spaces included), else taking its first word as the executable and the following words as a prefix of arguments, look it up as a path when it contains a separator or else in PATH, ~/.local/bin, /opt/homebrew/bin, /usr/local/bin and the folder where the extension installs it (with .exe/.cmd on Windows), and always pass --repo &lt;code root> and --spec-root &lt;spec root> to every call.

Proof: played in a journey on the current code.

Journeys: Open diloom for the first time.

Roles: Developer, System.

**Scenario — bare name in PATH**
- *GIVEN* diloom.path is empty and diloom is in ~/.local/bin
- *WHEN* a command runs
- *THEN* ~/.local/bin/diloom is used with --repo and --spec-root appended

**Scenario — command with prefix**
- *GIVEN* diloom.path is `uvx diloom`
- *WHEN* a command runs
- *THEN* uvx is executed with diloom as first argument

**Scenario — explicit path missing**
- *GIVEN* diloom.path is /opt/x/diloom and the file does not exist
- *WHEN* the command is resolved
- *THEN* it is reported as not found

<details><summary>Code and tests (6)</summary>

- code [`findCommand`](../../editors/vscode/src/extension.ts#L44-L49)
- code [`everywhere`](../../editors/vscode/src/extension.ts#L52-L62)
- code [`cli`](../../editors/vscode/src/extension.ts#L71-L78)
- code [`cliArgs`](../../editors/vscode/src/extension.ts#L80-L82)
- code [`commandLine`](../../editors/vscode/src/extension.ts#L92-L94)
- test [`TheActivationOfTheExtension.test_the_command_is_resolved`](../../tests/test_vscode_extension.py#L141-L163)

</details>

## Start one language server per spec project
<a id="vscodeextension002"></a>

`vscode.extension.002` · confirmed · up to date · Language server

The system SHALL ask `diloom lsp --check` whether the language server can start, then start, for each discovered project, a language client running `diloom lsp` in the code root on the code files of supported languages, the spec.md files and the journey files, without holding back the rest of the extension; when the command is missing, or when diloom was installed without its editor packages, say it once per session and start no client; warn, with the reason, when the server fails to start; and stop all clients on deactivation or re-setup.

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — command missing**
- *GIVEN* the diloom command is not found
- *WHEN* projects are set up
- *THEN* a single warning gives the install command and offers to choose the file of the command, and no client starts

**Scenario — editor packages missing**
- *GIVEN* diloom was installed without its editor packages
- *WHEN* projects are set up
- *THEN* one message says that hovers and links are off, how to add them and that everything else works

**Scenario — server fails**
- *GIVEN* the lsp process exits at start
- *WHEN* the client starts
- *THEN* a warning names the project and the reason, and gives access to the details

**Scenario — deactivate**
- *GIVEN* clients are running
- *WHEN* the extension is deactivated
- *THEN* all clients are stopped and errors are ignored

<details><summary>Code and tests (9)</summary>

- code [`glob`](../../editors/vscode/src/extension.ts#L96-L98)
- code [`startClient`](../../editors/vscode/src/extension.ts#L139-L166)
- code [`serverReady`](../../editors/vscode/src/extension.ts#L125-L137)
- code [`main`](../../diloom/lsp.py#L402-L423)
- code [`stopClient`](../../editors/vscode/src/extension.ts#L168-L172)
- code [`stopAll`](../../editors/vscode/src/extension.ts#L174-L179)
- code [`deactivate`](../../editors/vscode/src/extension.ts#L1055-L1057)
- test [`TheActivationOfTheExtension.test_one_language_server_per_project`](../../tests/test_vscode_extension.py#L165-L202)
- test [`TestLsp.test_whether_it_can_start`](../../tests/test_lsp.py#L49-L60)

</details>

## Refresh projects and react to file changes
<a id="vscodeextension003"></a>

`vscode.extension.003` · confirmed · up to date · Project setup

The system SHALL on activation, workspace folder change, change of diloom.specRoot/diloom.path/diloom.projects, or the refresh/restart commands, rediscover the projects, set the contexts that tell whether there are projects (diloom.hasProject) and whether the command is found (diloom.hasCommand), watch each graph file (reload the model after 500 ms and restart the server on change or creation) and the config, product and journey files (refresh the Specs and Journeys views).

Proof: its tests passed on 2027-01-02.

Roles: System.

**Scenario — graph rebuilt**
- *GIVEN* graph.json of a project changes
- *WHEN* the watcher fires
- *THEN* after 500 ms the model reloads and that project's server restarts

**Scenario — setting changed**
- *GIVEN* the user changes diloom.path
- *WHEN* the configuration changes
- *THEN* projects are rediscovered and servers restarted

<details><summary>Code and tests (2)</summary>

- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_projects_are_found_again_and_watched`](../../tests/test_vscode_extension.py#L204-L259)

</details>

## Set up specs for the open code folder
<a id="vscodeextension004"></a>

`vscode.extension.004` · confirmed · up to date · Project setup

The system SHALL on `diloom.setup`, ask for the code folder (offering to open one if none is), look at it (vscode.extension.015), then ask where the specs are kept, with the code or in a separate folder (default ../_specs/&lt;name>, ~ expanded, refused when it is a file or inside the code); when that folder already holds specs, ask before using them as they are, and once more when they describe another folder; otherwise run `diloom init --ci none` with a 5-minute timeout, logged in the diloom output, and when it fails say why in one line, with the details a click away and no folder left behind; then link a separate folder to the code, show the Specs view and name the unit to start with, the smallest that has at least ten symbols, offering to extract it or to change the units.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs.

Roles: Developer, Product owner.

**Scenario — separate folder**
- *GIVEN* code folder `shop` is open and has no specs
- *WHEN* the user picks the separate folder and accepts ../_specs/shop
- *THEN* the folder is created, diloom init runs, the folder is linked and the message names the unit to start with, with a button that extracts it

**Scenario — init fails**
- *GIVEN* diloom init exits with an error
- *WHEN* set up runs
- *THEN* an error says why the specs were not set up and offers the details

**Scenario — existing specs**
- *GIVEN* the chosen folder already holds specs
- *WHEN* the user does not click Use Them
- *THEN* nothing is done

<details><summary>Code and tests (8)</summary>

- code [`setUpSpecs`](../../editors/vscode/src/setup.ts#L100-L134)
- code [`place`](../../editors/vscode/src/setup.ts#L69-L90)
- code [`firstUnit`](../../editors/vscode/src/setup.ts#L31-L34)
- code [`sameCode`](../../editors/vscode/src/setup.ts#L60-L66)
- code [`pickCodeFolder`](../../editors/vscode/src/extension.ts#L240-L251)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_setting_up_specs`](../../tests/test_vscode_extension.py#L280-L322)
- test [`TheActivationOfTheExtension.test_a_setup_that_fails_says_why`](../../tests/test_vscode_extension.py#L348-L358)

</details>

## Link an existing specs folder
<a id="vscodeextension005"></a>

`vscode.extension.005` · confirmed · up to date · Project setup

The system SHALL on `diloom.linkSpecs`, let the user choose a folder (accepting the openspec/ folder itself as its parent), refuse it when it holds no specs, saying what to look for and offering to choose another, ask a modal confirmation when its declared code_root differs from the code folder, then link it, re-run setup and confirm.

Proof: its tests passed on 2027-01-02.

Roles: Developer, Product owner.

**Scenario — no specs**
- *GIVEN* the chosen folder has no config or graph
- *WHEN* link runs
- *THEN* an error says there are no specs in it and offers to choose another folder

**Scenario — other code root**
- *GIVEN* config.yaml declares another code_root
- *WHEN* the user picks the folder
- *THEN* a modal warning names the other folder and asks before linking

<details><summary>Code and tests (4)</summary>

- code [`pickCodeFolder`](../../editors/vscode/src/extension.ts#L240-L251)
- code [`sameCode`](../../editors/vscode/src/setup.ts#L60-L66)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_linking_a_specs_folder`](../../tests/test_vscode_extension.py#L551-L572)

</details>

## Pick the project of a command
<a id="vscodeextension006"></a>

`vscode.extension.006` · confirmed · up to date · Command execution

The system SHALL use the project given by the caller, else the project owning the active file, else the only project, else ask the user to pick a spec project.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — active file**
- *GIVEN* two projects and the active file belongs to the second
- *WHEN* diloom.next is run
- *THEN* the second project is used without asking

**Scenario — ambiguous**
- *GIVEN* two projects and no active file of either
- *WHEN* a project command runs
- *THEN* a quick pick of spec projects is shown

<details><summary>Code and tests (3)</summary>

- code [`activeFile`](../../editors/vscode/src/extension.ts#L345-L348)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_the_project_of_a_command`](../../tests/test_vscode_extension.py#L574-L591)

</details>

## Run CLI commands in a terminal or quietly
<a id="vscodeextension007"></a>

`vscode.extension.007` · confirmed · up to date · Command execution

The system SHALL run visible commands as a task named after the title and project, in the code root, through /bin/sh -c (cmd.exe /d /s /c on Windows), whose terminal stays open with what was printed once the command is over, each argument quoted so that the shell reads nothing in it (paths, unit, product or journey ids), chaining a follow-up command with &&, and say when it stopped on an error; run quiet commands with a 2-minute timeout and report the last line of the error output, else the first line printed, as the reason; next, precommit, rebuild (graph) and build site (graph then render --site public --no-llm) run in a terminal, and a site just built is offered to be opened.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs.

Roles: Developer, System.

**Scenario — folder name the shell would read**
- *GIVEN* a code root named `shop $(id)`
- *WHEN* a command runs in a terminal
- *THEN* the path reaches diloom as written, single-quoted, and nothing in it is run by the shell

**Scenario — build site**
- *GIVEN* a project is selected
- *WHEN* diloom.buildSite runs
- *THEN* a terminal runs `diloom graph ... && diloom render --site public --no-llm ...`

**Scenario — quiet failure**
- *GIVEN* the CLI exits with an error
- *WHEN* a quiet command runs
- *THEN* the message ends on the last line of stderr

**Scenario — a command that prints and ends**
- *GIVEN* no request waits for the assistant
- *WHEN* diloom.next runs in a terminal and ends
- *THEN* its answer is still there to be read

<details><summary>Code and tests (8)</summary>

- code [`quoteArg`](../../editors/vscode/src/extension.ts#L86-L90)
- code [`commandLine`](../../editors/vscode/src/extension.ts#L92-L94)
- code [`runInTerminal`](../../editors/vscode/src/extension.ts#L184-L203)
- code [`stopped`](../../editors/vscode/src/extension.ts#L206-L209)
- code [`runQuiet`](../../editors/vscode/src/extension.ts#L212-L221)
- code [`reason`](../../editors/vscode/src/say.ts#L36-L42)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_commands_run_in_a_terminal_or_quietly`](../../tests/test_vscode_extension.py#L593-L633)

</details>

## Extract a unit or propose to split it
<a id="vscodeextension008"></a>

`vscode.extension.008` · confirmed · up to date · Unit extraction

The system SHALL on `diloom.extractUnit`, take the clicked unit or let the user pick among units without requirements and not too big (showing lines and estimated tokens), say so when none is left; for a unit too big for one pass, open openspec/config.yaml and ask to split it there (laravel/nextjs profiles) or offer `diloom split <unit> --write`, then to check the parts; otherwise show a modal with files, lines, token estimate and the warning that code is sent to the provider of the model, then either run `bundle --run` with SPEC_LLM_PROVIDER=claude-code, offered only when Claude Code is installed, or run `bundle --delegate` and, once the requests are written, hand the assistant the request to answer them.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs.

Roles: Developer, Product owner.

**Scenario — extract now**
- *GIVEN* a unit of 12 files is picked
- *WHEN* the user chooses Extract with Claude Code
- *THEN* a terminal runs bundle &lt;unit> --run with SPEC_LLM_PROVIDER=claude-code

**Scenario — delegate**
- *GIVEN* a unit is picked
- *WHEN* the user chooses Ask My Assistant
- *THEN* bundle --delegate runs, then the request to answer `diloom next` and collect is sent to the assistant

**Scenario — too big Odoo unit**
- *GIVEN* the unit is flagged split and the profile is not laravel or nextjs
- *WHEN* the user clicks Split It
- *THEN* `diloom split <unit> --write` runs in a terminal

**Scenario — nothing left**
- *GIVEN* every unit has requirements
- *WHEN* the command is run without item
- *THEN* an information message says no unit is left to extract

<details><summary>Code and tests (3)</summary>

- code [`kilo`](../../editors/vscode/src/extension.ts#L235-L237)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_extracting_a_unit`](../../tests/test_vscode_extension.py#L643-L686)

</details>

## Create a product and move units to it
<a id="vscodeextension009"></a>

`vscode.extension.009` · assumed · up to date · Products and journeys

The system SHALL on `diloom.newProduct`, ask a non-empty title, run `product new`, open the written file and refresh the units (and report an error, assigning nothing, when no product file was written); on `diloom.moveToProduct`, take the selected units of one project (or ask for units), offer existing products, a new product or no product, run `product assign` (with --none for no product), refresh, and say where the units are now and offer to rebuild the site, since maps change only after a rebuild.

Proof: played in a journey on the current code.

Journeys: Organise units into products.

Roles: Product owner.

**Scenario — move to existing**
- *GIVEN* two units are selected
- *WHEN* the user picks product Reservation files
- *THEN* `product assign product.reservation-files a b` runs and a message offers Build the Site

**Scenario — no product**
- *GIVEN* a unit is selected
- *WHEN* the user picks No product
- *THEN* `product assign --none <unit>` runs

<details><summary>Code and tests (1)</summary>

- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)

</details>

## Open a product map in the site
<a id="vscodeextension010"></a>

`vscode.extension.010` · confirmed · up to date · Products and journeys

The system SHALL open public/index.html of the spec root at fragment /graph?product=&lt;id> through a temporary redirect page, and fall back to the open-site command when the site is missing; on `diloom.openSite`, open the site or offer to build it (no model call, also rewrites docs/).

Proof: its tests passed on 2027-01-02.

Roles: Product owner.

**Scenario — site present**
- *GIVEN* public/index.html exists
- *WHEN* the user opens a product map
- *THEN* the browser opens the site on the product graph

**Scenario — no site**
- *GIVEN* public/index.html is missing
- *WHEN* diloom.openSite runs
- *THEN* a message proposes Build the Site, which runs diloom.buildSite

<details><summary>Code and tests (3)</summary>

- code [`openSiteAt`](../../editors/vscode/src/extension.ts#L225-L233)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_a_product_map_opens_in_the_site`](../../tests/test_vscode_extension.py#L709-L732)

</details>

## Draft and create journeys
<a id="vscodeextension011"></a>

`vscode.extension.011` · assumed · up to date · Products and journeys

The system SHALL on `diloom.draftJourneys`, pick a product, refuse with a warning when it has no requirement, then on modal choice run `journeys draft <id> --run` then graph, `--delegate` then the request sent to the assistant, or `--collect` then graph, saying when the journeys are there; on `diloom.newJourney`, pick a product, a role and a non-empty task title, run `journeys new`, open the written file and refresh the Journeys view.

Proof: played in a journey on the current code.

Journeys: Start a user journey.

Roles: Product owner.

**Scenario — no requirement**
- *GIVEN* the chosen product has 0 requirements
- *WHEN* draft journeys runs
- *THEN* a warning says to extract its units first

**Scenario — new journey**
- *GIVEN* product reservations and role role.agent are picked with title Review a reservation file
- *WHEN* the user confirms
- *THEN* `journeys new` runs and the written journey opens at line 1

<details><summary>Code and tests (1)</summary>

- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)

</details>

## Find and open requirements
<a id="vscodeextension012"></a>

`vscode.extension.012` · assumed · up to date · Requirement navigation

The system SHALL on `diloom.findRequirement`, say why when no graph is loaded, else list every requirement with an icon (error if contradictory, warning if suspect, pass if confirmed), searchable on title and statement, and open the chosen one in the panel; on `diloom.openRequirement`, show the requirement at the given spec line in the panel with the active code artifact as context, or just open the location when none is found; openSpec and openLocation open the file at the line (1-based, clamped).

Proof: played in a journey on the current code.

Journeys: Ask my coding assistant for a test of a requirement, Find a requirement and go to its code.

Roles: Developer, Product owner.

**Scenario — no graph**
- *GIVEN* no project has a graph
- *WHEN* find requirement runs
- *THEN* a message shows why no specs can be read

**Scenario — found**
- *GIVEN* graphs are loaded
- *WHEN* the user picks a requirement
- *THEN* the requirement panel shows it

<details><summary>Code and tests (3)</summary>

- code [`openLocation`](../../editors/vscode/src/extension.ts#L341-L343)
- code [`activeFile`](../../editors/vscode/src/extension.ts#L345-L348)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)

</details>

## Check drift of staged changes
<a id="vscodeextension013"></a>

`vscode.extension.013` · confirmed · up to date · Drift checking

The system SHALL on `diloom.driftStaged`, warn when nothing is staged, else run `drift --staged --delegate` with a report in .diloom/drift-staged-report.md, show the report, say no requirement is touched and record the staged diff fingerprint as checked when nothing is pending, otherwise send a drift prompt to the assistant with the collect command, record the fingerprint as checked only once the verdicts are collected, which writes the report again, and then say so with a button that opens it; an error says that the staged changes were not checked, and why.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — nothing staged**
- *GIVEN* no file is staged
- *WHEN* drift check runs
- *THEN* a message asks to stage the changes (git add) first

**Scenario — no impact**
- *GIVEN* staged changes touch no requirement behaviour
- *WHEN* drift check runs
- *THEN* the report opens in markdown preview with an information message

**Scenario — pending**
- *GIVEN* the CLI writes requests
- *WHEN* drift check runs
- *THEN* the drift prompt is sent to the assistant and the badge stays, saying that the changes are being judged, until the verdicts are collected

<details><summary>Code and tests (6)</summary>

- code [`gitChanged`](../../editors/vscode/src/extension.ts#L254-L266)
- code [`gitStaged`](../../editors/vscode/src/extension.ts#L269-L274)
- code [`stagedFingerprint`](../../editors/vscode/src/extension.ts#L277-L282)
- code [`checkDrift`](../../editors/vscode/src/extension.ts#L304-L338)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_the_badge_counts_staged_requirements`](../../tests/test_vscode_extension.py#L734-L783)

</details>

## Badge staged changes touching requirements
<a id="vscodeextension014"></a>

`vscode.extension.014` · confirmed · up to date · Drift checking

The system SHALL 700 ms after a model change, window focus, save or git repository change, count the requirements linked to the staged files of every project whose staged diff fingerprint differs from the last checked one, and show that count as a badge on the Current file view with a tooltip inviting a drift check, or saying that the assistant is judging them (no badge when zero).

Proof: its tests passed on 2027-01-02.

Roles: Developer, System.

**Scenario — unchecked change**
- *GIVEN* a staged file is linked to 3 requirements and was never checked
- *WHEN* the badge refreshes
- *THEN* the badge shows 3

**Scenario — already checked**
- *GIVEN* the staged diff fingerprint equals the checked one
- *WHEN* the badge refreshes
- *THEN* no badge is shown

<details><summary>Code and tests (6)</summary>

- code [`gitChanged`](../../editors/vscode/src/extension.ts#L254-L266)
- code [`gitStaged`](../../editors/vscode/src/extension.ts#L269-L274)
- code [`stagedFingerprint`](../../editors/vscode/src/extension.ts#L277-L282)
- code [`stagedRequirements`](../../editors/vscode/src/extension.ts#L286-L296)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_the_badge_counts_staged_requirements`](../../tests/test_vscode_extension.py#L734-L783)

</details>

## Say what a folder holds before writing anything
<a id="vscodeextension015"></a>

`vscode.extension.015` · confirmed · up to date · Project setup

The system SHALL, before asking where the specs are kept, look at the code folder with `diloom init --dry-run --json` and show what was found; when the folder holds several applications and none of its own, ask which one to describe, leaving out those that already have specs; when it holds no code diloom can describe, say so, with what it describes, and write nothing; with a diloom too old to answer, go on without it.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs.

Roles: Developer, Product owner.

**Scenario — a back end and a front end**
- *GIVEN* a repository with a FastAPI application in back/ and a Next.js one in web/front/
- *WHEN* the user sets up the specs and picks web/front
- *THEN* the specs are set up for web/front, and the next setup offers back only

**Scenario — nothing to describe**
- *GIVEN* a folder that holds no code diloom can describe
- *WHEN* the user sets up the specs
- *THEN* a message says so, nothing is asked and no file is written

<details><summary>Code and tests (4)</summary>

- code [`look`](../../editors/vscode/src/setup.ts#L18-L28)
- code [`application`](../../editors/vscode/src/setup.ts#L37-L57)
- code [`setUpSpecs`](../../editors/vscode/src/setup.ts#L100-L134)
- test [`TheActivationOfTheExtension.test_what_is_found_before_anything_is_written`](../../tests/test_vscode_extension.py#L324-L346)

</details>

## First steps, from the command to a requirement read
<a id="vscodeextension016"></a>

`vscode.extension.016` · confirmed · up to date · Project setup

The system SHALL offer a guide in five steps (the command, the changes, the specs set up, a first unit extracted, its requirements read), each ticked by itself once done, even before the guide was opened; when the diloom command is missing, offer to install it (vscode.extension.020), or open the guide when the setting names a file that is gone, and let the user choose the file of the command, and find by itself a command installed while the editor is open.

Proof: played in a journey on the current code.

Journeys: Get past what blocks me, Open diloom for the first time.

Roles: Developer.

**Scenario — installed meanwhile**
- *GIVEN* an editor opened before diloom was installed
- *WHEN* the user installs it in a terminal
- *THEN* the views read the code within seconds, without a restart

**Scenario — chosen by hand**
- *GIVEN* the command is in a folder diloom does not look in
- *WHEN* the user sets up the specs and chooses its file
- *THEN* diloom.path holds it and the setup goes on

<details><summary>Code and tests (5)</summary>

- code [`commandMissing`](../../editors/vscode/src/extension.ts#L101-L118)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_the_command_is_missing`](../../tests/test_vscode_extension.py#L360-L377)
- test [`TheActivationOfTheExtension.test_the_first_steps_are_complete`](../../tests/test_vscode_extension.py#L470-L487)
- test [`TheActivationOfTheExtension.test_what_was_done_before_the_guide_is_ticked`](../../tests/test_vscode_extension.py#L489-L501)

</details>

## The end of an extraction is told, with what to do next
<a id="vscodeextension017"></a>

`vscode.extension.017` · confirmed · up to date · Unit extraction

The system SHALL, when an extraction run from the editor is over, rebuild the graph and say how many requirements were written and how many have something to check, offering to read them, the first to check first; say that it stopped before its end and offer to run it again; say that nothing was written; or, when the graph refuses what was written, say the first reason and offer to see the errors or to hand them to the assistant.

Proof: played in a journey on the current code.

Journeys: Describe a code base that has no specs.

Roles: Developer, Product owner.

**Scenario — requirements written**
- *GIVEN* an extraction that writes two requirements
- *WHEN* it ends
- *THEN* a message says two requirements were written and opens the first on demand

**Scenario — refused by the graph**
- *GIVEN* an extraction that cites a role no one declared
- *WHEN* it ends
- *THEN* the message names the role and offers to ask the assistant to correct the specs

<details><summary>Code and tests (2)</summary>

- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- test [`TheActivationOfTheExtension.test_the_end_of_an_extraction`](../../tests/test_vscode_extension.py#L688-L707)

</details>

## Messages in one voice
<a id="vscodeextension018"></a>

`vscode.extension.018` · confirmed · up to date · Messages

The system SHALL show every notification through one module, each starting with "diloom: ", saying what happened then what to do, and give as the reason of a failure the last line of the errors of the command, without the name of a Python exception nor of the command, else the first line it printed.

Proof: played in a journey on the current code.

Journeys: Get past what blocks me, Open diloom for the first time.

Roles: Developer.

**Scenario — a Python traceback**
- *GIVEN* a command that fails on a traceback ending with "PermissionError: no right to write here."
- *WHEN* the failure is told
- *THEN* the message ends with "no right to write here."

<details><summary>Code and tests (8)</summary>

- code [`info`](../../editors/vscode/src/say.ts#L15-L17)
- code [`warn`](../../editors/vscode/src/say.ts#L18-L20)
- code [`fail`](../../editors/vscode/src/say.ts#L21-L23)
- code [`reason`](../../editors/vscode/src/say.ts#L36-L42)
- code [`why`](../../editors/vscode/src/say.ts#L45-L47)
- code [`sentence`](../../editors/vscode/src/say.ts#L50)
- test [`TheVoiceOfTheExtension.test_every_message_goes_through_one_module`](../../tests/test_vscode_say.py#L11-L18)
- test [`TheVoiceOfTheExtension.test_the_reason_of_a_failure`](../../tests/test_vscode_say.py#L20-L39)

</details>

## Help a click away
<a id="vscodeextension019"></a>

`vscode.extension.019` · confirmed · up to date · Messages

The system SHALL offer, in the menu of every view, the first steps, the documentation and the report of a problem, which opens in the browser an issue holding the versions of the extension, the command, the editor and the system and nothing of the project; and lead from the message of a missing command to its troubleshooting.

Proof: its tests passed on 2027-01-02.

Roles: Developer, Product owner.

**Scenario — a problem to report**
- *GIVEN* a project open in the editor
- *WHEN* the user picks "Report a problem…" in the menu of a view
- *THEN* a new issue opens with the versions filled in, and is sent only when the user submits it

<details><summary>Code and tests (4)</summary>

- code [`openDocs`](../../editors/vscode/src/help.ts#L9-L11)
- code [`reportProblem`](../../editors/vscode/src/help.ts#L21-L27)
- code [`commandMissing`](../../editors/vscode/src/extension.ts#L101-L118)
- test [`TheActivationOfTheExtension.test_the_help`](../../tests/test_vscode_extension.py#L523-L549)

</details>

## The command installed from the editor
<a id="vscodeextension020"></a>

`vscode.extension.020` · confirmed · up to date · Project setup

The system SHALL on `diloom.install`, offered by each view and message that misses the command, show what will run and run it only once the user agreed: `uv tool install` when uv is there, asking it for a Python 3.10 or later, else `pipx install`, with a recent Python of the computer when its own is too old, else a Python 3.10 or later into a folder of the extension, where the command is then also looked for; never from the open folder; the output in the diloom channel, with a way to cancel. It SHALL then read the code without a restart, keep in `diloom.path` the file of a command put where it does not look, and say why when it fails, leaving no half installation and keeping the one that worked; when none of the three is there, say so and open the page of uv.

Proof: played in a journey on the current code.

Journeys: Open diloom for the first time.

Roles: Developer.

**Scenario — uv is there**
- *GIVEN* an editor without the diloom command, on a computer that has uv
- *WHEN* the user clicks Install the diloom command and agrees
- *THEN* the views read the code, without a terminal nor a restart

**Scenario — no network**
- *GIVEN* a computer without network
- *WHEN* the installation fails
- *THEN* a message gives the reason, the details and the command to copy

**Scenario — nothing to install with**
- *GIVEN* neither uv, pipx nor a recent Python
- *WHEN* the user clicks Install the diloom command
- *THEN* nothing is installed and the page that gives uv is offered

<details><summary>Code and tests (7)</summary>

- code [`findWay`](../../editors/vscode/src/install.ts#L64-L81)
- code [`install`](../../editors/vscode/src/install.ts#L85-L125)
- code [`ownBin`](../../editors/vscode/src/install.ts#L28)
- code [`activate`](../../editors/vscode/src/extension.ts#L350-L1053)
- code [`commandMissing`](../../editors/vscode/src/extension.ts#L101-L118)
- test [`TheActivationOfTheExtension.test_installed_from_the_editor`](../../tests/test_vscode_extension.py#L386-L422)
- test [`TheActivationOfTheExtension.test_the_way_to_install`](../../tests/test_vscode_extension.py#L424-L468)

</details>


---

<!-- sources: cap.vscode.extension, vscode.extension.001, vscode.extension.002, vscode.extension.003, vscode.extension.004, vscode.extension.005, vscode.extension.006, vscode.extension.007, vscode.extension.008, vscode.extension.009, vscode.extension.010, vscode.extension.011, vscode.extension.012, vscode.extension.013, vscode.extension.014, vscode.extension.015, vscode.extension.016, vscode.extension.017, vscode.extension.018, vscode.extension.019, vscode.extension.020 -->
_Generated from the specification graph (version 3f8cf3d651ee, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
