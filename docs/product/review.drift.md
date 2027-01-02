# What the drift check reads

Which requirements a change makes the drift check read again: those written on the code that changed, those written on code that goes through it, and those of an application in a folder of its repository.

Module `review` · capability `cap.review.drift` · status draft

**In scope:** `diloom drift` on staged changes and on commits; the hooks written by `diloom hooks install`; the CI files written by `diloom init`.

**Out of scope:** the verdict itself, given by a model; specs kept in another repository than the code.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [The changes of the folder reach their requirements](#reviewdrift001) `review.drift.001` | confirmed | up to date | 3 | passed |
| [A change outside the folder is said](#reviewdrift002) `review.drift.002` | confirmed | up to date | 1 | passed |
| [The hooks check the folder they were installed for](#reviewdrift003) `review.drift.003` | confirmed | up to date | 3 | passed |
| [The CI files run in the folder](#reviewdrift004) `review.drift.004` | confirmed | up to date | 3 | passed |
| [A change reaches the rules of the code that goes through it](#reviewdrift005) `review.drift.005` | confirmed | up to date | 5 | passed |
| [What was read beyond the change is said in one line](#reviewdrift006) `review.drift.006` | confirmed | up to date | 3 | passed |
| [What a class holds outside of its functions is read](#reviewdrift007) `review.drift.007` | confirmed | up to date | 3 | passed |
| [A Laravel route moved into a group is the same route](#reviewdrift008) `review.drift.008` | confirmed | up to date | 2 | passed |
| [A change is judged with the rest of the same change](#reviewdrift009) `review.drift.009` | confirmed | up to date | 2 | passed |
| [The model names the rules no call leads to](#reviewdrift010) `review.drift.010` | confirmed | up to date | 6 | passed |

## The changes of the folder reach their requirements
<a id="reviewdrift001"></a>

`review.drift.001` · confirmed · up to date · drift

When the specs are in a folder of the repository, `diloom drift` SHALL find the changed symbols of that folder and the requirements written on them, in staged changes and in commits.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A rule removed in backend/**
- *GIVEN* an application and its specs in `backend/`, and a requirement on a function of it
- *WHEN* the developer stages a change of that function and runs diloom drift --staged
- *THEN* the requirement is among those touched

<details><summary>Code and tests (5)</summary>

- code [`analyse`](../../diloom/spec_drift.py#L288-L332)
- code [`file_hunks_with_text`](../../diloom/spec_drift.py#L214-L230)
- test [`TestDrift.test_a_staged_change_and_a_commit_reach_their_requirement`](../../tests/test_specs_in_a_subfolder.py#L118-L125)
- test [`TestDrift.test_what_the_judge_reads_shows_the_lines_taken_out`](../../tests/test_specs_in_a_subfolder.py#L127-L133)
- test [`TestDrift.test_a_file_removed`](../../tests/test_specs_in_a_subfolder.py#L135-L139)

</details>

## A change outside the folder is said
<a id="reviewdrift002"></a>

`review.drift.002` · confirmed · up to date · drift

When every changed file is outside the folder whose specs are read, `diloom drift` SHALL say so and name the folder.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Only the README of the repository**
- *GIVEN* an application and its specs in `backend/`
- *WHEN* the developer stages the README of the repository and runs diloom drift --staged
- *THEN* the answer says that the change is outside `backend`

<details><summary>Code and tests (3)</summary>

- code [`all_outside`](../../diloom/spec_drift.py#L205-L211)
- code [`main`](../../diloom/spec_drift.py#L808-L1201)
- test [`TestDrift.test_a_change_outside_the_folder_is_said`](../../tests/test_specs_in_a_subfolder.py#L141-L146)

</details>

## The hooks check the folder they were installed for
<a id="reviewdrift003"></a>

`review.drift.003` · confirmed · up to date · hooks

The hooks SHALL check the folder they were installed for, at a commit of all files and in a linked worktree too; when several applications of a repository install them, each SHALL keep its check.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Two applications**
- *GIVEN* `backend/` and `billing/`, each with its specs
- *WHEN* the developer installs the hooks in one, then in the other
- *THEN* a commit checks both

<details><summary>Code and tests (6)</summary>

- code [`install`](../../diloom/hooks.py#L328-L369)
- code [`staged_changes`](../../diloom/hooks.py#L38-L52)
- code [`main`](../../diloom/hooks.py#L372-L395)
- test [`TestHooks.test_a_commit_is_checked_in_the_folder`](../../tests/test_specs_in_a_subfolder.py#L162-L172)
- test [`TestHooks.test_each_application_keeps_its_check`](../../tests/test_specs_in_a_subfolder.py#L174-L180)
- test [`TestHooks.test_the_hook_of_an_earlier_diloom_is_replaced`](../../tests/test_specs_in_a_subfolder.py#L182-L185)

</details>

## The CI files run in the folder
<a id="reviewdrift004"></a>

`review.drift.004` · confirmed · up to date · init

For an application in a folder of its repository, `diloom init` SHALL write the workflow of GitHub or Gitea at the top of the repository, where it is read, under a name of its own, and the job of each forge SHALL run its commands in the folder and keep the files written there.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A repository on GitHub**
- *GIVEN* an application in `backend/` of a repository on GitHub
- *WHEN* the developer runs diloom init there
- *THEN* the workflow is `.github/workflows/spec-drift-backend.yml` at the top, and its commands run in `backend`

<details><summary>Code and tests (5)</summary>

- code [`ci_file`](../../diloom/init_project.py#L453-L472)
- code [`main`](../../diloom/init_project.py#L546-L769)
- test [`TestContinuousIntegration.test_a_github_workflow_is_written_where_github_reads_it`](../../tests/test_specs_in_a_subfolder.py#L195-L200)
- test [`TestContinuousIntegration.test_a_gitlab_job_runs_in_the_folder`](../../tests/test_specs_in_a_subfolder.py#L202-L207)
- test [`TestContinuousIntegration.test_at_the_top_the_files_are_the_ones_of_before`](../../tests/test_specs_in_a_subfolder.py#L209-L213)

</details>

## A change reaches the rules of the code that goes through it
<a id="reviewdrift005"></a>

`review.drift.005` · confirmed · up to date · drift



Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A helper of another file**
- *GIVEN* a requirement on `OrderView.get`, which calls `allowed` of another file
- *WHEN* the developer makes `allowed` answer yes to all and runs diloom drift --staged
- *THEN* the requirement is judged again, and its drift says that `allowed` changed

<details><summary>Code and tests (7)</summary>

- code [`reached`](../../diloom/drift_reach.py#L179-L265)
- code [`reached_prompt`](../../diloom/spec_drift.py#L414-L425)
- test [`TestCallers.test_a_helper_of_another_file_reaches_the_rule_of_its_caller`](../../tests/test_drift_reach.py#L174-L183)
- test [`TestCallers.test_the_single_instance_of_a_class_is_followed`](../../tests/test_drift_reach.py#L212-L215)
- test [`TestCallers.test_a_class_held_by_the_body_of_another_reaches_its_functions`](../../tests/test_drift_reach.py#L217-L220)
- test [`TestCallers.test_a_method_that_replaces_the_one_of_its_parent`](../../tests/test_drift_reach.py#L222-L225)
- test [`TestCallers.test_the_nearest_are_read_first_and_the_others_counted`](../../tests/test_drift_reach.py#L227-L232)

</details>

## What was read beyond the change is said in one line
<a id="reviewdrift006"></a>

`review.drift.006` · confirmed · up to date · drift



Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A rule that still holds**
- *GIVEN* a requirement on a function that calls a helper
- *WHEN* the helper is rewritten and answers the same
- *THEN* the report says that one requirement written on code that goes through the change still holds

<details><summary>Code and tests (4)</summary>

- code [`reached_text`](../../diloom/spec_drift.py#L754-L762)
- test [`TestCallers.test_a_rule_that_holds_is_counted_not_listed`](../../tests/test_drift_reach.py#L185-L190)
- test [`TestCallers.test_a_rule_that_is_not_settled_is_named`](../../tests/test_drift_reach.py#L192-L196)
- test [`TestCallers.test_a_function_nobody_calls_reaches_nothing_and_its_file_is_said`](../../tests/test_drift_reach.py#L204-L210)

</details>

## What a class holds outside of its functions is read
<a id="reviewdrift007"></a>

`review.drift.007` · confirmed · up to date · drift

A change of an attribute of a class SHALL reach the requirements of that class and of its functions, and a change of a function those written on its whole class. A comment, a docstring, an import or the layout SHALL reach none.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — The order of a list**
- *GIVEN* a Django view with `ordering = ["-date"]` and a requirement on its `get`
- *WHEN* the developer changes `ordering`
- *THEN* the requirement is judged again

<details><summary>Code and tests (5)</summary>

- code [`beside`](../../diloom/drift_reach.py#L55-L76)
- code [`cited_by`](../../diloom/drift_reach.py#L108-L112)
- test [`TestClasses.test_an_attribute_of_a_class_reaches_the_rules_of_its_functions`](../../tests/test_drift_reach.py#L327-L331)
- test [`TestClasses.test_a_rule_written_on_a_class_is_read_again_when_a_member_changes`](../../tests/test_drift_reach.py#L333-L337)
- test [`TestClasses.test_comments_docstrings_imports_and_layout_change_nothing`](../../tests/test_drift_reach.py#L339-L344)

</details>

## A Laravel route moved into a group is the same route
<a id="reviewdrift008"></a>

`review.drift.008` · confirmed · up to date · drift

When a Laravel route moves into or out of a group and still answers at the same path with the same action, `diloom drift` SHALL compare it with itself and give the judge the guards before and after; otherwise it SHALL say that the route is gone.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A prefix written once**
- *GIVEN* a requirement on the route `admin/orders`
- *WHEN* the developer writes it `orders` in `Route::prefix('admin')->group`
- *THEN* no anchor is said to be removed

<details><summary>Code and tests (3)</summary>

- code [`moved_routes`](../../diloom/drift_reach.py#L91-L101)
- test [`TestMovedRoutes.test_a_route_moved_into_a_group_of_its_prefix_is_the_same_route`](../../tests/test_drift_reach.py#L364-L370)
- test [`TestMovedRoutes.test_moved_under_another_prefix_it_is_gone`](../../tests/test_drift_reach.py#L372-L375)

</details>

## A change is judged with the rest of the same change
<a id="reviewdrift009"></a>

`review.drift.009` · confirmed · up to date · drift

With each change, `diloom drift` SHALL give the judge the other parts of the same change that it names or that name it, and the class of its file that it is written on.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A number moved into a constant**
- *GIVEN* a requirement on a function that compares with 1.5
- *WHEN* the developer moves 1.5 into a constant of the file
- *THEN* the judge reads the constant and its value

<details><summary>Code and tests (3)</summary>

- code [`read_with`](../../diloom/spec_drift.py#L490-L505)
- test [`TestWhatTheJudgeReads.test_the_other_parts_of_the_same_change`](../../tests/test_drift_reach.py#L311-L316)
- test [`TestWhatTheJudgeReads.test_the_class_a_class_is_written_on`](../../tests/test_drift_reach.py#L318-L322)

</details>

## The model names the rules no call leads to
<a id="reviewdrift010"></a>

`review.drift.010` · confirmed · up to date · drift

When a model is there, `diloom drift` SHALL give it the change and the other requirements, one line each, and ask which of them the change may reach by a way no call shows; it SHALL judge those, eight at most, with the code they cite, and report them like those reached through a call. It SHALL NOT ask again for the same change and the same requirements when its cache is kept, and SHALL say when the model did not answer.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A value kept in the session**
- *GIVEN* a requirement on a page that reads the name of the user in the session
- *WHEN* the developer makes the sign-in keep it under another key and runs diloom drift --staged
- *THEN* the requirement is judged with the code of the page, and the report says that no call leads to it

<details><summary>Code and tests (9)</summary>

- code [`pick`](../../diloom/spec_drift.py#L455-L472)
- code [`rule_lines`](../../diloom/spec_drift.py#L441-L452)
- code [`picked_prompt`](../../diloom/spec_drift.py#L475-L487)
- test [`TestRulesNoCallLeadsTo.test_a_rule_the_model_names_is_judged_with_the_code_it_cites`](../../tests/test_drift_reach.py#L244-L254)
- test [`TestRulesNoCallLeadsTo.test_a_link_that_does_not_hold_is_one_line`](../../tests/test_drift_reach.py#L256-L260)
- test [`TestRulesNoCallLeadsTo.test_unknown_rules_are_left_out_and_the_others_counted`](../../tests/test_drift_reach.py#L262-L267)
- test [`TestRulesNoCallLeadsTo.test_the_same_change_asks_nothing_again`](../../tests/test_drift_reach.py#L273-L278)
- test [`TestRulesNoCallLeadsTo.test_a_model_that_does_not_answer_is_said`](../../tests/test_drift_reach.py#L280-L283)
- test [`TestRulesNoCallLeadsTo.test_a_coding_assistant_names_and_judges_in_one_answer`](../../tests/test_drift_reach.py#L290-L306)

</details>


---

<!-- sources: cap.review.drift, review.drift.001, review.drift.002, review.drift.003, review.drift.004, review.drift.005, review.drift.006, review.drift.007, review.drift.008, review.drift.009, review.drift.010 -->
_Generated from the specification graph (version 29fd5dfc8ff3, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
