---
id: cap.review.drift
type: capability
module: review
title: "What the drift check reads"
description: "Which requirements a change makes the drift check read again: those written on the code that changed, those written on code that goes through it, and those of an application in a folder of its repository."
status: draft
scope:
  in: ["`diloom drift` on staged changes and on commits", "the hooks written by `diloom hooks install`", "the CI files written by `diloom init`"]
  out: ["the verdict itself, given by a model", "specs kept in another repository than the code"]
---
# What the drift check reads

## Purpose

A rule can be broken without an edit of the function it is written on: a helper
that function calls answers otherwise, an attribute of its class changes. The
drift check goes up from the change to the code that goes through it, and says
what it could not follow.

Git names files from the top of the repository, the specs from the folder they
describe. When the two differ, a check that compares one with the other finds
nothing and looks green. A check that looked at nothing must never read as a
check that passed.

## Requirements

### Requirement: The changes of the folder reach their requirements
`review.drift.001` · **confirmed** · drift

When the specs are in a folder of the repository, `diloom drift` SHALL find the changed symbols of that folder and the requirements written on them, in staged changes and in commits.

- Code: `diloom/spec_drift.py::analyse`, `diloom/spec_drift.py::file_hunks_with_text`
- Tests: `tests/test_specs_in_a_subfolder.py::TestDrift.test_a_staged_change_and_a_commit_reach_their_requirement`, `tests/test_specs_in_a_subfolder.py::TestDrift.test_what_the_judge_reads_shows_the_lines_taken_out`, `tests/test_specs_in_a_subfolder.py::TestDrift.test_a_file_removed`
- Roles: `role.developer`

#### Scenario: A rule removed in backend/
- **GIVEN** an application and its specs in `backend/`, and a requirement on a function of it
- **WHEN** the developer stages a change of that function and runs diloom drift --staged
- **THEN** the requirement is among those touched

### Requirement: A change outside the folder is said
`review.drift.002` · **confirmed** · drift

When every changed file is outside the folder whose specs are read, `diloom drift` SHALL say so and name the folder.

- Code: `diloom/spec_drift.py::all_outside`, `diloom/spec_drift.py::main`
- Tests: `tests/test_specs_in_a_subfolder.py::TestDrift.test_a_change_outside_the_folder_is_said`
- Roles: `role.developer`

#### Scenario: Only the README of the repository
- **GIVEN** an application and its specs in `backend/`
- **WHEN** the developer stages the README of the repository and runs diloom drift --staged
- **THEN** the answer says that the change is outside `backend`

### Requirement: The hooks check the folder they were installed for
`review.drift.003` · **confirmed** · hooks

The hooks SHALL check the folder they were installed for, at a commit of all files and in a linked worktree too; when several applications of a repository install them, each SHALL keep its check.

- Code: `diloom/hooks.py::install`, `diloom/hooks.py::staged_changes`, `diloom/hooks.py::main`
- Tests: `tests/test_specs_in_a_subfolder.py::TestHooks.test_a_commit_is_checked_in_the_folder`, `tests/test_specs_in_a_subfolder.py::TestHooks.test_each_application_keeps_its_check`, `tests/test_specs_in_a_subfolder.py::TestHooks.test_the_hook_of_an_earlier_diloom_is_replaced`
- Roles: `role.developer`

#### Scenario: Two applications
- **GIVEN** `backend/` and `billing/`, each with its specs
- **WHEN** the developer installs the hooks in one, then in the other
- **THEN** a commit checks both

### Requirement: The CI files run in the folder
`review.drift.004` · **confirmed** · init

For an application in a folder of its repository, `diloom init` SHALL write the workflow of GitHub or Gitea at the top of the repository, where it is read, under a name of its own, and the job of each forge SHALL run its commands in the folder and keep the files written there.

- Code: `diloom/init_project.py::ci_file`, `diloom/init_project.py::main`
- Tests: `tests/test_specs_in_a_subfolder.py::TestContinuousIntegration.test_a_github_workflow_is_written_where_github_reads_it`, `tests/test_specs_in_a_subfolder.py::TestContinuousIntegration.test_a_gitlab_job_runs_in_the_folder`, `tests/test_specs_in_a_subfolder.py::TestContinuousIntegration.test_at_the_top_the_files_are_the_ones_of_before`
- Roles: `role.developer`

#### Scenario: A repository on GitHub
- **GIVEN** an application in `backend/` of a repository on GitHub
- **WHEN** the developer runs diloom init there
- **THEN** the workflow is `.github/workflows/spec-drift-backend.yml` at the top, and its commands run in `backend`

### Requirement: A change reaches the rules of the code that goes through it
`review.drift.005` · **confirmed** · drift

`diloom drift` SHALL judge the requirements written on functions that go through the code that changed, up to three calls away, in files of no unit too, and give the way from one to the other. It SHALL follow a class held by the body of another class, the single instance a module makes of a class, and a method that replaces the one of its parent. Beyond 60 requirements it SHALL read the nearest and say how many it left out.

- Code: `diloom/drift_reach.py::reached`, `diloom/spec_drift.py::reached_prompt`
- Tests: `tests/test_drift_reach.py::TestCallers.test_a_helper_of_another_file_reaches_the_rule_of_its_caller`, `tests/test_drift_reach.py::TestCallers.test_the_single_instance_of_a_class_is_followed`, `tests/test_drift_reach.py::TestCallers.test_a_class_held_by_the_body_of_another_reaches_its_functions`, `tests/test_drift_reach.py::TestCallers.test_a_method_that_replaces_the_one_of_its_parent`, `tests/test_drift_reach.py::TestCallers.test_the_nearest_are_read_first_and_the_others_counted`
- Roles: `role.developer`

#### Scenario: A helper of another file
- **GIVEN** a requirement on `OrderView.get`, which calls `allowed` of another file
- **WHEN** the developer makes `allowed` answer yes to all and runs diloom drift --staged
- **THEN** the requirement is judged again, and its drift says that `allowed` changed

### Requirement: What was read beyond the change is said in one line
`review.drift.006` · **confirmed** · drift

`diloom drift` SHALL list, among the requirements reached through a call, those that drift; it SHALL count those that still hold, name those not settled, and name the changed files from which it reaches no requirement.

- Code: `diloom/spec_drift.py::reached_text`
- Tests: `tests/test_drift_reach.py::TestCallers.test_a_rule_that_holds_is_counted_not_listed`, `tests/test_drift_reach.py::TestCallers.test_a_rule_that_is_not_settled_is_named`, `tests/test_drift_reach.py::TestCallers.test_a_function_nobody_calls_reaches_nothing_and_its_file_is_said`
- Roles: `role.developer`

#### Scenario: A rule that still holds
- **GIVEN** a requirement on a function that calls a helper
- **WHEN** the helper is rewritten and answers the same
- **THEN** the report says that one requirement written on code that goes through the change still holds

### Requirement: What a class holds outside of its functions is read
`review.drift.007` · **confirmed** · drift

A change of an attribute of a class SHALL reach the requirements of that class and of its functions, and a change of a function those written on its whole class. A comment, a docstring, an import or the layout SHALL reach none.

- Code: `diloom/drift_reach.py::beside`, `diloom/drift_reach.py::cited_by`
- Tests: `tests/test_drift_reach.py::TestClasses.test_an_attribute_of_a_class_reaches_the_rules_of_its_functions`, `tests/test_drift_reach.py::TestClasses.test_a_rule_written_on_a_class_is_read_again_when_a_member_changes`, `tests/test_drift_reach.py::TestClasses.test_comments_docstrings_imports_and_layout_change_nothing`
- Roles: `role.developer`

#### Scenario: The order of a list
- **GIVEN** a Django view with `ordering = ["-date"]` and a requirement on its `get`
- **WHEN** the developer changes `ordering`
- **THEN** the requirement is judged again

### Requirement: A Laravel route moved into a group is the same route
`review.drift.008` · **confirmed** · drift

When a Laravel route moves into or out of a group and still answers at the same path with the same action, `diloom drift` SHALL compare it with itself and give the judge the guards before and after; otherwise it SHALL say that the route is gone.

- Code: `diloom/drift_reach.py::moved_routes`
- Tests: `tests/test_drift_reach.py::TestMovedRoutes.test_a_route_moved_into_a_group_of_its_prefix_is_the_same_route`, `tests/test_drift_reach.py::TestMovedRoutes.test_moved_under_another_prefix_it_is_gone`
- Roles: `role.developer`

#### Scenario: A prefix written once
- **GIVEN** a requirement on the route `admin/orders`
- **WHEN** the developer writes it `orders` in `Route::prefix('admin')->group`
- **THEN** no anchor is said to be removed

### Requirement: A change is judged with the rest of the same change
`review.drift.009` · **confirmed** · drift

With each change, `diloom drift` SHALL give the judge the other parts of the same change that it names or that name it, and the class of its file that it is written on.

- Code: `diloom/spec_drift.py::read_with`
- Tests: `tests/test_drift_reach.py::TestWhatTheJudgeReads.test_the_other_parts_of_the_same_change`, `tests/test_drift_reach.py::TestWhatTheJudgeReads.test_the_class_a_class_is_written_on`
- Roles: `role.developer`

#### Scenario: A number moved into a constant
- **GIVEN** a requirement on a function that compares with 1.5
- **WHEN** the developer moves 1.5 into a constant of the file
- **THEN** the judge reads the constant and its value

### Requirement: The model names the rules no call leads to
`review.drift.010` · **confirmed** · drift

When a model is there, `diloom drift` SHALL give it the change and the other requirements, one line each, and ask which of them the change may reach by a way no call shows; it SHALL judge those, eight at most, with the code they cite, and report them like those reached through a call. It SHALL NOT ask again for the same change and the same requirements when its cache is kept, and SHALL say when the model did not answer.

- Code: `diloom/spec_drift.py::pick`, `diloom/spec_drift.py::rule_lines`, `diloom/spec_drift.py::picked_prompt`
- Tests: `tests/test_drift_reach.py::TestRulesNoCallLeadsTo.test_a_rule_the_model_names_is_judged_with_the_code_it_cites`, `tests/test_drift_reach.py::TestRulesNoCallLeadsTo.test_a_link_that_does_not_hold_is_one_line`, `tests/test_drift_reach.py::TestRulesNoCallLeadsTo.test_unknown_rules_are_left_out_and_the_others_counted`, `tests/test_drift_reach.py::TestRulesNoCallLeadsTo.test_the_same_change_asks_nothing_again`, `tests/test_drift_reach.py::TestRulesNoCallLeadsTo.test_a_model_that_does_not_answer_is_said`, `tests/test_drift_reach.py::TestRulesNoCallLeadsTo.test_a_coding_assistant_names_and_judges_in_one_answer`
- Roles: `role.developer`

#### Scenario: A value kept in the session
- **GIVEN** a requirement on a page that reads the name of the user in the session
- **WHEN** the developer makes the sign-in keep it under another key and runs diloom drift --staged
- **THEN** the requirement is judged with the code of the page, and the report says that no call leads to it
