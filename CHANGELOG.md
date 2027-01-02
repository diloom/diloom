# Release notes

## 0.1.5 - 2027-01-02

- `diloom diff` says that a route lost its guard when signing in becomes optional there (`get_current_user` replaced by `get_optional_user`): it was only said to be guarded differently
- `diloom diff` no longer takes for a guard a throttle, the description of arguments, a check that answers 503, a field of the request or a setting of the session in Next.js, or a Laravel middleware that is commented out. "Guarded differently" said so in about one line out of five
- `diloom diff` names the middleware, or the function of Flask, that runs before every route, instead of saying of a new route that no guard was found
- `diloom drift` checks an application that is in a folder of its repository (`backend/`, with its `openspec/`). It found no change there and looked green, whatever the change. When every changed file is outside the folder, it says so
- `diloom drift` reads again the requirements written on code that goes through the change, up to three calls away, and not only those written on the function that changed: a helper that answers otherwise, in another file or out of the units, is followed to the rules that rest on it. What drifts is listed with the change it comes from; the rest is one line
- `diloom drift` also asks the model which other requirements a change may reach by a way no call shows (a value kept in the session, a setting, a hook of the framework), eight at most, and judges them with the code they cite. One more call of the model for each new change
- `diloom drift` no longer says that a rule is gone when it is written like a secret (`'token' => 'required|string'`): the value is still masked before it is sent, and the model is told so
- `diloom drift` reads what a class holds outside of its functions (`ordering`, `permission_classes`, `Meta`), and the requirements written on a whole class. Neither was read
- `diloom drift` no longer says that a Laravel route is gone when it moves into a `Route::prefix()` group and keeps its path
- `diloom drift` names the changed files from which it reaches no requirement, and no longer stops on an answer of the model that it cannot read: it asks once more
- `diloom drift` shows the model the other parts of the same change that a changed function uses, and the class it is written on: a value moved into a constant was left "uncertain"
- The git hooks check the folder they were installed for, and several applications of a repository each keep their check. Run `diloom hooks install` again in an application that is not at the top of its repository
- `diloom init` in a folder of a repository writes the GitHub or Gitea workflow at the top, where it is read, and the CI job runs in the folder
- A Laravel application with a role named `admin`, or a route name written on its own line (`->name(` then the name), can be extracted: the graph was refused, for a role written twice or a requirement without its code

## 0.1.4 - 2027-01-02

- `diloom diff`: a webhook that lost its guard, with nothing that checks in its place, is said to have lost it. It was only listed to check
- `diloom diff` reads the guard that Flask runs before every route when it is written inside `create_app()`, or by a blueprint for the whole application, and the guard of a Next.js route when it is in a function of the same file
- `diloom diff` follows the routers that FastAPI or Flask includes in a loop (`for module in (orders, cards): app.register_blueprint(module.bp)`): their routes have their full path and the guards given there
- `diloom diff --accept "GET /health" --reason "..."`: an alert that is meant is kept with its reason in `.diloom-accepted.yml`, and listed apart from then on, in the terminal, the editor and the change request. It no longer fails `fail-on-opened`. If the route loses another guard, it is an alert again
- On macOS, `diloom diff --work` and the Changes view find the tests of a function by its name when the repository defines that name once. They did not, and functions were said without a test when they had one
- `diloom diff --work` finds the tests of JavaScript and TypeScript that go through a function, a component or a set-up of their file, `it.each`, the test files in `.mts`, `.cts` and `.cjs`, and those that only hold asserts; those that use a fixture of `conftest.py` or a function of another file of helpers; the tests that ask for a Laravel controller or a Django view by the path of its route or its name
- `diloom diff --work` no longer takes for a test of a function one that only holds the same word: in another language, in the name of a file or of a route, for a type, or for the method of another class
- After an update, files are read again by the new version: what the version before had kept of them was still shown
- `diloom diff` reads the Laravel routes written in the list of a group (`->group(fn () => [Route::get(...), ...])`)
- `diloom diff` follows a guard moved into a function of another file in Next.js (`await authorize(req)`), and reads the one a FastAPI, Flask or Django route calls first in its own code (`require_operation(caller, ...)`). These routes were listed to check, or said open
- `diloom diff` no longer asks about a Next.js check that does not speak of who calls (`ensureTable()`), no longer takes an authenticated session for the one of a database, and reads the right one of two Django functions of the same name
- A twelfth blind measure of `diloom diff`: 8 alerts out of 14 were right, too few to conclude. The causes of the 4 wrong ones are corrected. The comparison stays experimental
- "No test found" begins with the functions that answer a route, then those a route goes through, and names the route. Migrations, test data, methods only declared and constructors that only keep their arguments are no longer in it
- `diloom diff --work` reads each file once and leaves out the scripts a bundler wrote: a project with a large file of tests or a built script in git took minutes, and the Changes view gave up

## VS Code extension 0.1.5 - 2027-01-02

- VS Code extension: on a computer where uv finds only a Python older than 3.10, as on many Macs, "Install the diloom command" no longer ends with "No solution found": uv is asked for a later Python, and downloads it if there is none; a pipx that runs on such a Python is given a later one of the computer
- VS Code extension: the First steps guide ticks what was done before it was opened, the installation of the command first
- VS Code extension: after a repository was started from the Changes view, the view reads it at once, and says when there is no commit yet, instead of going on saying that the folder is not in a git repository
- The Changes view of the VS Code extension answers an alert from its line: accept it with the reason, or ask your coding assistant to look at it. Needs the diloom command 0.1.4

## VS Code extension 0.1.4 - 2027-01-01

The command does not change: it stays at 0.1.3.

- VS Code extension: a file opened from the sheet of a requirement stays the active one when the window comes back to the front just after the click. The sheet became the active tab again, and the status bar lost the line
- VS Code extension: in the Builds view, an action clicked while the view refreshes is no longer lost, and a run that has just ended no longer stays shown as running
- The VS Code extension installs the diloom command itself, in one click and without a terminal: with uv, pipx or a Python 3.10 or later, after showing what will run
- The VS Code extension writes above each route, in its code, what your changes do to it: the guard it lost, the one that took its place, a new route, a response that differs. It no longer needs the Changes view to be open; the setting `diloom.changesInCode` turns it off

## 0.1.3 - 2027-01-01

- Security: in the HTML site, an identifier of a spec holding an apostrophe could run a script when its box of the map, or its row of the list, was clicked. The address of a ticket in `openspec/suspects.yml` becomes a link only when it is a web one. Build your site again with `diloom render --site`
- A file written for it can no longer block the reading of the schedules of a Laravel project
- On Windows, diloom finds the code behind the specs again: paths were written with `\`, so the code of a TypeScript, Vue or Python project was not linked to its requirements, and `diloom check` refused them

## 0.1.2 - 2027-01-01

- Security: a token is no longer sent to an address that only `openspec/config.yaml` gives. It goes to the tool itself, to the server of the `origin` remote, or to an address given in the environment. **If your Jira, Confluence or code host is on another server of your own, set `DILOOM_TRACKER_URL`, `DILOOM_DOCS_URL` or `DILOOM_CODE_HOST_URL`, in CI too.** `gh` is asked for the token of the server called, not the one of github.com
- The pages written by `diloom render` keep the `<` and `>` of a rule, which a Markdown reader took for a tag
- How to report a security problem is in `SECURITY.md`, how to contribute in `CONTRIBUTING.md`. The tests run on Python 3.10 to 3.13 and on macOS

## 0.1.1 - 2026-12-31

- `diloom drift` prints its verdicts as text in a terminal, the drifts first with their reason, instead of a Markdown table. The report file, and the output sent to a file or another command, stay in Markdown
- The "…" menu of each view of the VS Code extension opens the first steps, the documentation and a report of a problem, which carries the versions and nothing of the code. The message of a command not found leads to the troubleshooting page

## 0.1.0 - 2026-12-31

- `diloom link` shows the code and the tests each requirement of OpenSpec could be linked to: what the archived change wrote, then what is closest to its words. The coding assistant chooses among them (`diloom link --delegate`, then `--collect`), or a model does (`--run`); nothing counts as confirmed before `diloom link --accept`. `diloom init` tells the assistant to do it after each `openspec archive`, through the guidance OpenSpec reads in its configuration
- `diloom link`: a project on OpenSpec keeps its specs as OpenSpec writes them, and diloom keeps the ids, the code and the tests of each requirement beside them, in `openspec/diloom-links.yml`. Archiving a change replaces the whole text of a requirement and lost what was written in it; a requirement reworded now stays linked to its code, without any command, and is said to check again until `diloom link --accept`. Renames are followed, ids of removed requirements never given again. Every command that reads or edits a requirement works on such a spec, and the amendments of `diloom drift` can be merged by `openspec archive`
- `diloom graph` no longer refuses a spec of OpenSpec that is not linked yet: it says so, with the command
- `diloom init` in a project already on OpenSpec adds its keys to `openspec/config.yaml` and keeps yours, instead of leaving the project read as an Odoo one, and names the specs already there
- The changes written with OpenSpec are no longer hidden from git: `openspec/.gitignore` left out `openspec/changes/`. Only the amendments of `diloom drift` are left out, each by a file in its own folder. In a project already set up, `diloom doctor` says it and `diloom init` takes the line out
- A change archived with OpenSpec is no longer shown as an amendment waiting
- The documentation is in pages, in `docs/`: getting started with real outputs, concepts, one page per task, the commands with the ones that call a model, troubleshooting; the README says what diloom is for and shows it on an example, and `diloom diff` is presented as experimental
- The tests run on GitHub, and a release published there goes to PyPI (`.github/workflows/`)
- Setting up the specs from the VS Code extension first looks at the folder: it says what it found, asks which application to describe when a repository holds several (a back end and a front end), and writes nothing where there is nothing to describe. Once done, it names the unit to start with, one click away; a failure says why in one line and leaves no folder behind
- "First steps" of the VS Code extension: a guide in five steps, from the command to a first requirement read, each ticked by itself. A diloom command installed while the editor is open is found without a restart, or chosen by its file
- The commands the VS Code extension runs in a terminal keep it open once they are over: it closed with the command, and the pending requests, a refused check or the reason of a failure were lost
- An extraction started from VS Code says what it wrote and opens it, or says that it stopped, that nothing was written, or what the graph refuses, with a request to correct it for the assistant. Claude Code is offered only where it is installed
- Every message of the VS Code extension says what happened, then what to do, with a button that does it; a project just set up is no longer shown with a warning in the status bar, and an installation without the editor packages gives one sentence instead of three errors
- `diloom init --dry-run [--json]` says what it would propose and writes nothing; `diloom init` lists the applications found below a folder that has none of its own, and no longer writes specs without any unit there; a small FastAPI or Flask application without packages (`main.py`, `routers/`) has its units
- `diloom diff` says "Nothing has changed yet." when no file differs, instead of what it could not read
- `diloom lsp --check` says whether the language server can start
- The tokens announced before an extraction are those it takes: 2,500 and 375 per symbol, from 23 units really extracted, where the editor said 100,000 for the smallest unit. `diloom estimate` gives them in a `bundle` column, beside the two other modes, and names the unit to start with
- Staged changes handed to the assistant from VS Code are counted as checked once it has judged them, no longer as soon as they are handed over; its verdict is then told, with the report one click away
- `diloom init` ends on the three commands that follow, ready to paste; `diloom --version` exists, and a mistyped command is answered in one line with the closest one instead of the whole help
- `diloom diff` reads the routes of Spring applications written in Java, on trial: the mappings of the controllers, of their interfaces and parent classes, the annotations that ask for a right and the rules of the `SecurityFilterChain`; a guard gone is always listed as to check. It needs the Java parser (`pip install "diloom[languages]"`, `diloom languages --get java`), and says so when it is missing. A login interceptor that still stands before the route is named in the question. What filters and interceptors check, `RouterFunction` and Kotlin are not read
- `diloom diff --work` also reads the functions of Go, Java, Ruby, C#, Rust, Kotlin, Scala, Swift, Elixir, Lua, R and Solidity and finds their tests, with the optional parsers of tree-sitter-language-pack: `pip install "diloom[languages]"`, then `diloom languages --get go java` downloads them once; a file changed whose parser is missing is named with that command. The routes and guards of these languages are not read
- `diloom diff` follows a FastAPI guard asked for by the function a dependency returns (`Depends(rate_limit("x"))`) or kept in a constant (`dependencies=PROTECTED`), and a Next.js handler given by a constant (`export const GET = handler`); it reads the Laravel controller of a route that asks for nothing, and asks instead of affirming for more ways to refuse, redirect, ask to sign in or hand the request over
- `diloom diff` no longer stops on a PHP or TypeScript file whose code nests very deep, such as a text joined from a thousand parts
- `diloom graph --check` no longer says the graph is stale when only its date differs: committing the graph the day after the last change of the specs was enough
- The Changes view of the VS Code extension also shows what the work in progress asks to look after, even when no route moves: the requirements written on the functions changed, the functions no test was found for, the tests of the others, and a button that runs those tests (`diloom.testCommand` for a project whose command diloom cannot tell, such as Odoo, where `{modules}` gives the addons to update)
- What the requirement sheet opens keeps the focus every time: a click could give it back to the sheet twice, and only the first was undone
- `diloom diff --work` says the same in a terminal, with the command that runs the tests; without specs nor configuration
- The tests of a changed function are found from file to file, through the functions that call it, and a function of the same name elsewhere is no longer taken for it; when coverage.py left a `.coverage`, the tests that really ran the function are given instead (`--coverage FILE` for another recording)
- In Odoo, `diloom diff --work` follows what a test inherits from the common classes of other files, puts the tests of the same addon first, finds the tests of a route extended without its path, and gives what Odoo runs by itself (computed fields, deletions) the tests that make records of its model, said to be likely
- diloom and its VS Code extension are published under the MIT license
- The VS Code extension opens on a Changes view: what the work in progress does to routes, guards, rules and responses, in any git repository, without specs nor configuration, compared again when a file changes; a line opens its code, or the file before and after
- The side bar of the VS Code extension is simpler: Units and Specs are one Specs view where a unit opens on its requirements, Suspects is named To review and shows only when there are some, the views of the specs wait for specs, three buttons a view at most, requirements told by their title, nothing in the status bar of a project without specs
- `diloom diff --json` gives the sentences of the text (`headline`, `sections`, `note`) and the folder its files are relative to (`top`)
- `diloom diff` reads the Django modules of patterns included by name (`from shop import urls as shop_urls`, `include(shop_urls)`) and the rules Flask adds with `add_url_rule`; it names the Django files of patterns it could not reach instead of saying nothing, and no longer shows the warnings Python raises on the code it reads
- `diloom diff` no longer says a Django route lost its guard when its `permission_classes` gains a type annotation or gives way to the defaults of `conf/base.py`, or moves to the `else` of `get_permissions`; what gives a manager, a store or a client is no longer taken for a guard; an application described by `requirements/requirements.txt` is read from the folder above
- `diloom diff` says that a route lost every guard only when nothing suggests another reading; the others are listed under "Guard gone, to check" with the reason (the handler checks itself, a dependency it cannot follow, the same guard gone from many routes at once...), and do not fail `--fail-on-opened`
- `diloom diff` follows a FastAPI dependency named through its module (`deps.AdminDep`) and a decorator written on the `dispatch` of a Django view, compares a Laravel resource written in several parts action by action, no longer takes a word of a Next.js comment for a guard, and reads a Next.js handler exported from a relative path in the file it names; a route that now only refuses or redirects, or where another function answers while the guarded one moved with its guard, is a question and no longer a lost guard
- `diloom diff` reads the Laravel routes written `$router->get(...)` and the FastAPI dependencies shared under a name (`AdminDep = Depends(get_admin_user)`), counts what a Flask `before_request` asks for on every route of its blueprint, and names the FastAPI, Flask and Laravel files whose routes it could not read, as it does for Django
- A project whose requirements.txt starts with `fastapi` or `flask` is recognised: only a later line was
- A capability named `changes` is no longer ignored by git: the openspec/.gitignore written by `diloom init` leaves out the top folder only
- `diloom diff [BASE[..HEAD]]` says what a change does in behaviours: the routes that lost every guard, are guarded differently, now guarded, new, gone or moved, and the declared rules added, dropped or reworded; FastAPI, Flask, Django, Laravel, Next.js and Odoo, several in one repository, with no specs, configuration nor model; Markdown, JSON, a comment kept up to date on the change request (`--comment`), `--fail-on-opened`, and a GitHub Action (`action.yml`)
- `diloom diff` reads an Odoo route as the addons that extend its controller serve it (`@http.route(auth='public')` without a path opens it), tells first the access rights that let more people in, says a renamed model in one line, and knows a route whose verbs change for the same route
- `diloom diff` says what FastAPI routes answer differently: the fields of the response models that go, change type, may be null or are added, and the statuses
- `diloom story` tells a product release by release on one HTML page, from its git tags
- The validation rules of a Laravel form request or Livewire component (`rules()`) are read by `diloom declared`, which left them out; a Django URL configuration that spreads the `urlpatterns` of other modules is followed
- The PHP and TypeScript parsers are installed with diloom, no extra to choose
- `diloom import openspec <source> --unit U` takes in the specs of a project started with OpenSpec: each spec becomes a capability of the unit, its text and scenarios kept, each requirement proposed with an id (an id already written kept), steps written GIVEN/WHEN/THEN/AND; it shows before it writes (`--write`), keeps a capability that exists (`--force`), removes the originals on request (`--move`), leaves out specs already in diloom's layout and names the OpenSpec changes still open, without a model
- `diloom doctor` says which proofs no longer hold: stale since their code or wording changed, tests failed on the current code, journeys played on other code, and what to run again
- The VS Code extension no longer takes a folder named `diloom` for the command (the folder it was started from, a checkout, a folder in PATH): only a file is a command
- `diloom query cases` lists the requirements none of whose scenarios describes a refusal, an error or what does not happen (read from the words of their WHEN and THEN steps), for the whole project or one capability: a hint for whoever writes the scenarios, never a warning of the graph
- The extraction of a unit from the VS Code extension and the automatic mode of its Builds view are tested under the fake of VS Code: the unit picked or clicked, the split proposed, the two ways to extract; the next ticket taken, one run at a time, the interval, the settings of the agent passed to each run; three requirements confirmed
- The activation of the VS Code extension is tested under the fake of VS Code, which gains commands, terminals, dialogs answered in order, file watchers and a fake language client: the diloom command found, one language server per project, the projects found again and watched, the setup and linking of specs, the project of a command, the terminals and quiet runs, the product map and the badge of staged changes; nine requirements confirmed
- The requirement sheet of the VS Code extension is tested under the fake of VS Code, which gains a webview panel: its history and Back, its renders (only the latest kept, the errors), the tabs of an artifact's requirements, the notice of uncommitted changes and the drift check, its escaped HTML and its CSP; five requirements confirmed
- The Journeys view of the VS Code extension is tested under the fake of VS Code: the inventory loaded once, a failure said in the view, a refresh, the root and its levels, the requirements a step cites; five requirements confirmed
- The VS Code extension's code is tested outside VS Code: a fake of the `vscode` module and node hooks compiling its TypeScript (`tests/vscode_ts.py`, `tests/vscode_fake/`); the requests to the assistant, the discovery of projects, the views and the Units view are tested, 23 requirements of the extension confirmed
- The model of graph.json the VS Code extension reads is tested (indexing, ordering, modules, locations, suspects): six requirements of the extension confirmed by tests
- An agent asks the MCP server what to test first (`weakest`): the requirements under a level, weakest first, with how each is proved and its code; `file` gives the level of each requirement
- How a requirement is proved is said where it is read: the published capability page, the generated views (a Proof column), the hover of the editor, the sheet of the VS Code extension (a proof badge, orange when stale or failed) and its tooltip; the published page and the overview of a product count its requirements by level
- diloom's own tests write JUnit (`DILOOM_JUNIT=out.xml tools/test.sh`, `tools/junit.py`), and a first run is recorded: 155 requirements of diloom proved by their tests on the current code
- `diloom doctor` says whether a project is ready, changing nothing: Python and PyYAML, openspec/ and its config.yaml, the packages of the profile, the skills of the coding assistants (left behind by an upgrade, not linked), the MCP server declared for Claude Code or Codex, the model, the graph; what to run for each problem, and `--json`
- Not measured is not zero: a count over a product with no requirement has no value, a product page says "not measured" and shows a zero as 0 (it showed both as an empty place), and an extraction report of a unit with no behaviour symbol says its coverage is not measured
- Each requirement has the level of its strongest proof that holds, from none to played: in the graph, in the MCP answer and in `diloom query levels`; a product counts its requirements by level and the `proved` indicator is the share tested or above
- A proof holds for the code and the wording it checked: played journeys and test runs keep their fingerprints, the graph says when a journey was played on other code or a proof went stale, and `diloom proofs stamp` records a test run (`diloom proofs print|list`)
- A switch in the toolbar of the Builds view turns the automatic mode on and off
- A requirement read from the code says where the code writes its rule (a `- Stated:` fragment the graph checks) or that it is inferred; `diloom stated` names them in existing specs
- Requirements linked to the tests already written that check their rule (`diloom prove`); the tests of a Python project give the names they call, so extractions see them
- A feature groups several requirements: the extraction is told so, the graph warns when a capability names one feature per requirement, and `diloom features --regroup` regroups them from titles and statements
- A release gathers the entries of the release notes under its version (#47)
- A change that touches a written guide is flagged with the guide (#48)
- The view lists the tickets waiting and the runs (#50)
- A plain Python project is recognised. The units of a Python project are its packages. The code anchors of a Python project. Tests of a Python project are recognised (#51)
- A change request opened and read on demand (#52)
- A ticket asking for tests changes no code (#54)
- The agent drafts what a ticket asks to draft (#57)
