# Guide — Developer

Writes and changes the code of a project and keeps its specs in step: extracts the specs of a unit, reads which requirements a file implements, fixes a spec the checks refuse, and checks the drift of a change before committing. Works in the editor (VS Code extension) and the command line.

Access needed: a clone of the repository, diloom installed.

## Ask my coding assistant for a test of a requirement
<!-- journey.ask-the-assistant -->

**Goal.** I get a ready-to-send request so that my assistant writes the test a requirement lacks.

1. I open the sheet of the requirement.
   - You can search every requirement by title or statement, each marked as contradictory, suspect or confirmed, and open the one you pick in the requirement panel. <!-- vscode.extension.012 -->
   - The requirement sheet shows where the requirement belongs, its title, its status badges, its statement, its version per product when there are several, its validations, its contradictions and suspicions, and its scenarios with their steps. <!-- vscode.panel.004 -->
2. I ask for a test: the request carries the requirement, its code and what to do.
   - The sheet offers the assistant actions that apply to the requirement, and clicking one sends a ready-made request about it to your coding assistant. <!-- vscode.panel.009 -->
   - Every request about a requirement starts with its id, title, status, where it is written, its statement, its contradictions and suspicions, its scenarios and its linked code and tests, saying so when no code or no test is linked yet. <!-- vscode.prompts.001 -->
   - The test request asks the assistant to write and run a test that follows the scenarios and the project's test habits, to stop and report rather than change the code when the requirement is not met, and then to update the spec and link the test. <!-- vscode.prompts.003 -->
3. The request is in my clipboard, ready to paste into my assistant.
   - The request is always copied to the clipboard and, by default, opened in Claude Code when it is installed; otherwise you are told to paste it into your coding assistant. <!-- vscode.prompts.008 -->

## Describe a code base that has no specs
<!-- journey.describe-my-code -->

**Goal.** From a repository without specs, I read the first requirements of my code a few minutes later.

1. I set up the specs from the Specs view and pick the application to describe.
   - Before anything is written, you see what the folder holds: you choose the application to describe when there are several, and are told when there is no code that can be described. <!-- vscode.extension.015 -->
   - You can ask what would be proposed for a folder, the kind of code recognised and the parts to describe, without anything being written. <!-- connectors.init.001 -->
   - When a folder holds several applications rather than one, each is listed with its kind, its parts and how to set it up, and nothing is written. <!-- connectors.init.002 -->
2. I choose where the specs are kept, and I am told the unit to start with.
   - Setting up specs asks where to keep them, with the code or in a separate folder, uses specs already there only once you agree, says why when it fails, and ends by naming a small unit to start with. <!-- vscode.extension.004 -->
   - As long as no requirement is written, a sentence above the list says that extracting a unit writes its requirements and that you then check them. <!-- vscode.units.011 -->
   - The status bar shows how many requirements the current file is linked to and how many are suspect, and clicking it opens the This file view; it stays empty when there are no specs, none is written yet or none is linked, and shows a warning when no project could be read. <!-- vscode.views.010 -->
3. I extract it, knowing what is sent to the model.
   - To extract a unit you pick one without requirements, see its size, its expected cost and the warning that its code is sent to the provider of the model, then run it on Claude Code or hand it to your assistant; a unit too big for one pass is to be split first. <!-- vscode.extension.008 -->
   - Longer work runs in a terminal that stays open with what it printed, and you are told when it stopped on an error; once the site is built you are offered to open it. <!-- vscode.extension.007 -->
4. I am told what was written and read it.
   - When an extraction ends, you are told how many requirements were written and how many have something to check, and can read them at once; you are also told when it stopped early, wrote nothing or needs corrections. <!-- vscode.extension.017 -->
   - The requirement sheet shows where the requirement belongs, its title, its status badges, its statement, its version per product when there are several, its validations, its contradictions and suspicions, and its scenarios with their steps. <!-- vscode.panel.004 -->

## Find a requirement and go to its code
<!-- journey.find-a-requirement -->

**Goal.** I find the rule I am about to change, read it, and land on the code and the spec that hold it.

1. I open the diloom side bar: my product, its units and its journeys are listed.
   - When products exist, units are grouped under their product, with a "No product" group for the rest; otherwise units are listed without grouping. <!-- vscode.units.006 -->
   - Each unit shows its number of requirements and how many are to review, or that it is still to extract, with the expected cost, or to split first when it is too big for one pass; its tooltip gives its size and warns that requirements will be assumed when it has no tests. <!-- vscode.units.008 -->
   - The view lists each product with its journeys, then an "In no product" group for journeys without a product, or says "No product yet: create one in the Specs view." when there is no product. <!-- vscode.journeys.005 -->
2. I search the requirement by its id or its words.
   - You can search every requirement by title or statement, each marked as contradictory, suspect or confirmed, and open the one you pick in the requirement panel. <!-- vscode.extension.012 -->
   - A requirement opens in a single panel beside the editor, titled with its id, which is reused for the next requirements and forgets its history when you close it. <!-- vscode.panel.001 -->
3. I read its sheet: statement, scenarios, code and tests.
   - The requirement sheet shows where the requirement belongs, its title, its status badges, its statement, its version per product when there are several, its validations, its contradictions and suspicions, and its scenarios with their steps. <!-- vscode.panel.004 -->
   - The sheet lists the linked code and tests, flags changed files, warns "No test verifies this requirement." when there are no tests, and lists the journeys and roles that concern the requirement. <!-- vscode.panel.005 -->
4. I click a linked function and land on its line.
   - From the sheet you can open the requirement's spec and any linked code, test, scenario, capability, journey or role at its line in the editor; elements without a location are shown as plain text. <!-- vscode.panel.007 -->
5. I open the requirement where it is written in its spec.
   - From the sheet you can open the requirement's spec and any linked code, test, scenario, capability, journey or role at its line in the editor; elements without a location are shown as plain text. <!-- vscode.panel.007 -->
   - When you open a file from the requirement sheet, the cursor lands on the opened line in that file so that you can type there at once. <!-- vscode.panel.012 -->
6. I copy its id to quote it in a commit.
   - Clicking Copy id copies the requirement id and shows "Copied" with the id in the status bar for 2 seconds. <!-- vscode.panel.008 -->

## Get past what blocks me
<!-- journey.get-past-what-blocks-me -->

**Goal.** When something stops diloom, I read what it is where I look, and the way out works.

1. My folder has no git: Changes says so, and starts a repository in one click.
   - When your changes cannot be compared, the view says why, and one click takes you to what to do about it. <!-- vscode.changes.005 -->
2. My setting names a file that is gone: I am told which one, and what to do.
   - A guide of five steps leads you from the installation to your first requirements, each step is ticked once done, even before you opened the guide, and a command installed meanwhile is found without a restart. <!-- vscode.extension.016 -->
   - Every message starts with the name of diloom, says what happened and then what to do, and gives the reason of a failure in one line. <!-- vscode.extension.018 -->
3. My graph cannot be read: the view says so, and the command that rebuilds it brings my file back.
   - When the specs of a project cannot be shown, you are told whether nothing is written yet or whether their index is missing or damaged, and what to run to build it again. <!-- vscode.projects.006 -->
   - When the view of the open file is empty, it says why: no code file is open, no specs cover this file, the specs could not be read, or no requirement is about it. <!-- vscode.views.007 -->
4. A spec names a function that is gone: the rebuild says it stopped, and works once the spec is right.
   - Every message starts with the name of diloom, says what happened and then what to do, and gives the reason of a failure in one line. <!-- vscode.extension.018 -->

## Let the agent build a ticket
<!-- journey.let-the-agent-build-a-ticket -->

**Goal.** My assistant builds what a product owner asked for while I keep working, and nothing leaves my machine before I have read it.

1. I see the tickets waiting for a build.
   - For each project, the view shows the tickets waiting for a build and the agent's runs with their state, updated whenever a run changes. <!-- vscode.builds.001 -->
   - You see the open tickets marked for diloom that nobody has taken yet, with their key, title, kind of work and requirements. <!-- agent.local.001 -->
2. I let the agent build one: it takes the ticket and works in its own worktree.
   - When you ask the agent to build a ticket, the run starts in the background, its progress shows in the status bar and its output in a separate output pane, and you are told when and how it ends. <!-- vscode.builds.002 -->
   - When you start a run on a ticket, the ticket is assigned to you and a comment on it says that your agent is building it. <!-- agent.local.002 -->
   - Each run works in its own separate copy of the project, on a branch named after the ticket and started from the project's base branch, so your own working copy stays as it was. <!-- agent.local.003 -->
   - The run uses your own coding assistant without asking you anything, and the assistant may read, edit, commit, run diloom and the project's test commands, but may never push. <!-- agent.local.004 -->
3. It is ready for review: I read its summary and its diff.
   - When you review a run, you see the assistant's summary and can open each changed file as a comparison with the starting point of the run. <!-- vscode.builds.003 -->
   - When the assistant finishes with commits, the run is marked ready for review with its commits, the files changed and the assistant's summary, and nothing is pushed. <!-- agent.local.005 -->
4. I submit it: a pull request closes the ticket.
   - From the view you can submit a run that is ready for review and then open its change request, or discard a run after confirming. <!-- vscode.builds.004 -->
   - When you submit a run that is ready for review, its branch is pushed and a change request is opened that closes the ticket, or that names the ticket's key when the tracker is another tool. <!-- agent.local.009 -->
5. Another run asks a question: it goes to the ticket, and I discard the run.
   - When the assistant ends with a question instead of commits, the question is posted on the ticket and the run waits for an answer. <!-- agent.local.006 -->
   - When you discard a run, its separate copy and branch are removed and the ticket is given back, unassigned, with a comment saying so. <!-- agent.local.010 -->

## Look after what I am changing
<!-- journey.look-after-what-i-change -->

**Goal.** While I change a function that no route shows, I see the requirements to keep true, what no test covers, and I run the right tests.

1. I change a function and add another: Changes lists the requirements written on the first, and the second as having no test found.
   - After the effects on routes and rules, the view lists the requirements to keep true, the functions with no test found, and the functions with tests; opening a requirement shows its sheet with the changed functions beneath it, opening a function shows its code with its tests beneath it, and if the project keeps its specs apart from its code, you can tell diloom which folder holds them. <!-- vscode.changes.007 -->
   - When a developer asks for the work in progress, the system lists the functions that were added, changed or removed since the starting point, including new files not yet tracked, and leaves out functions where only comments, formatting or position changed. <!-- review.work.001 -->
   - The system lists separately the new or changed functions that no test was found for, noting that a test may still reach them another way, and sets aside, with the reason, those nobody writes a test for, such as test data or code that is only declared. <!-- review.work.003 -->
   - When the project has written requirements, the system lists those attached to changed or removed functions, each with its identifier, the line where it is written, and the functions concerned, and says nothing about them otherwise. <!-- review.work.004 -->
2. I click a requirement and read its sheet.
   - After the effects on routes and rules, the view lists the requirements to keep true, the functions with no test found, and the functions with tests; opening a requirement shows its sheet with the changed functions beneath it, opening a function shows its code with its tests beneath it, and if the project keeps its specs apart from its code, you can tell diloom which folder holds them. <!-- vscode.changes.007 -->
3. I unfold a function and see the tests that exercise it.
   - After the effects on routes and rules, the view lists the requirements to keep true, the functions with no test found, and the functions with tests; opening a requirement shows its sheet with the changed functions beneath it, opening a function shows its code with its tests beneath it, and if the project keeps its specs apart from its code, you can tell diloom which folder holds them. <!-- vscode.changes.007 -->
   - The system lists the tests that exercise each changed function, including those that call it, reach it through its web address, or are linked to its requirements, along with the tests that were themselves changed; when none is found, it lists the tests of the functions that call it and says through which ones, and when there are many, it shows the most direct ones first, with tests from the same add-on first in Odoo. <!-- review.work.002 -->
4. I click the beaker: these tests, and only these, run in a terminal.
   - Clicking the view's test button, which appears when there are tests to run, runs them in a terminal at the top of the repository using your test command setting if you have set one, filling in the tests and the Odoo add-ons that hold them, or otherwise the command diloom finds; if there is no command at all, the tests are copied to your clipboard and you are offered the chance to set one, and the tests never run on their own. <!-- vscode.changes.008 -->
   - The system gives the command that runs the listed tests with the project's testing tool, splitting it by file when there are more than sixty tests, and when it cannot determine the command, as in Odoo, it lists the tests by the names the tool uses instead. <!-- review.work.005 -->

## Open diloom for the first time
<!-- journey.open-diloom-for-the-first-time -->

**Goal.** With the extension alone, I install the command it needs and see what my change does, without a terminal.

1. I open the diloom side bar: Changes offers to install the command it misses.
   - When your changes cannot be compared, the view says why, and one click takes you to what to do about it. <!-- vscode.changes.005 -->
   - The diloom command is found by itself in the usual places, or where your settings say it is. <!-- vscode.extension.001 -->
2. I open the first steps, which start with this installation.
   - A guide of five steps leads you from the installation to your first requirements, each step is ticked once done, even before you opened the guide, and a command installed meanwhile is found without a restart. <!-- vscode.extension.016 -->
3. I read what will run, and agree.
   - The editor installs the command diloom needs once you have seen what will run and agreed, then reads your code without a restart, and tells you why if the installation fails. <!-- vscode.extension.020 -->
4. The command is installed, its step is ticked, and the route that lost its guard is shown.
   - The editor installs the command diloom needs once you have seen what will run and agreed, then reads your code without a restart, and tells you why if the installation fails. <!-- vscode.extension.020 -->
   - Every message starts with the name of diloom, says what happened and then what to do, and gives the reason of a failure in one line. <!-- vscode.extension.018 -->
   - The changes are listed in a fixed order, with the sections that matter opened and highlighted and the others folded away, the routes that one change touches grouped on a single line that expands, a headline above them with one entry per folder when the workspace has several, and the diloom icon counts the routes that lost all their guards and the access rights that were widened. <!-- vscode.changes.002 -->

## See what my change does before I commit it
<!-- journey.see-what-my-change-does -->

**Goal.** In a repository without specs nor configuration, I see which routes my change opened, and I read their code.

1. I open the diloom side bar: Changes says that nothing changes yet.
   - The view works in every folder of the workspace without any setup, compares against the start of the branch or the version you chose, and its title says which one. <!-- vscode.changes.001 -->
2. My assistant edits the routes: the one that lost its guard comes first, in red.
   - The changes are listed in a fixed order, with the sections that matter opened and highlighted and the others folded away, the routes that one change touches grouped on a single line that expands, a headline above them with one entry per folder when the workspace has several, and the diloom icon counts the routes that lost all their guards and the access rights that were widened. <!-- vscode.changes.002 -->
   - The view refreshes one second after any file it reads changes, whoever changed it, or after the branch or commit changes or a repository is started, with only one refresh running at a time per folder, and if a refresh takes longer than eight seconds the view says it is out of date instead of starting another refresh on its own. <!-- vscode.changes.004 -->
3. I click it and land on its code.
   - Clicking a line opens its file at that line, or shows the file as it was when the route or rule no longer exists, and you can open the file as it was before and after the change. <!-- vscode.changes.003 -->
4. The same is written above the route, in its code.
   - Above each entry point your change touches, a line in the code says what the change does to it, and a click shows the file before and after; a setting turns these lines off. <!-- vscode.changes.009 -->
5. I open its file before and after the change.
   - Clicking a line opens its file at that line, or shows the file as it was when the route or rule no longer exists, and you can open the file as it was before and after the change. <!-- vscode.changes.003 -->
6. I hand the alert to my assistant, to know what still checks the callers.
   - You can hand an alert to your coding assistant, which receives what changed and where, and is asked to explain before it edits anything and to leave the decision to you. <!-- vscode.changes.012 -->
7. The other one is meant: I say why, and it leaves the alerts.
   - From the line of an alert, or of a group of them, you can say that it is intended by giving a reason, and you can make it an alert again later; nothing is kept without a reason, and you are told when your answer is refused. <!-- vscode.changes.011 -->
   - When you say that an alert is intended and why, it is listed apart with your reason, your name and the date, and no longer counts as an alert, until you take it back or the protection changes in another way. <!-- review.behaviour.020 -->

## See what the file I edit implements
<!-- journey.read-what-a-file-implements -->

**Goal.** Before changing a file, I see which requirements each of its functions implements.

1. I open a code file: the status bar counts its requirements.
   - The status bar shows how many requirements the current file is linked to and how many are suspect, and clicking it opens the This file view; it stays empty when there are no specs, none is written yet or none is linked, and shows a warning when no project could be read. <!-- vscode.views.010 -->
2. The This file view lists, function by function, the requirements it implements.
   - The This file view lists the parts of the file you are editing that are linked to requirements, with their line, and under each the requirements it implements or tests. <!-- vscode.views.006 -->
3. I click one of them and read its sheet.
   - Clicking an item opens its place in the spec or the code, or opens the requirement in the panel. <!-- vscode.views.009 -->
   - The requirement sheet shows where the requirement belongs, its title, its status badges, its statement, its version per product when there are several, its validations, its contradictions and suspicions, and its scenarios with their steps. <!-- vscode.panel.004 -->


---

<!-- sources: role.developer, journey.ask-the-assistant, journey.describe-my-code, journey.find-a-requirement, journey.get-past-what-blocks-me, journey.let-the-agent-build-a-ticket, journey.look-after-what-i-change, journey.open-diloom-for-the-first-time, journey.see-what-my-change-does, journey.read-what-a-file-implements -->
_Generated from the specification graph (version 3f8cf3d651ee, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
