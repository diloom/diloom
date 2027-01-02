# A change read in behaviours, not in lines

One command, run in any repository of a supported framework, says what a change does to the product: the routes it opens, closes or guards differently and the declared rules it adds, drops or rewords. No specs, no configuration, no model.

Module `review` · capability `cap.review.behaviour` · status draft

**In scope:** comparing two revisions, or a revision and the working copy; routes and what guards them, declared rules; text for a terminal, Markdown for a change request, JSON for a script; a check that fails when a route loses its guards.

**Out of scope:** saying that a change is right or wrong, or that a route is vulnerable; checks written inside the code of a handler; a guarantee that every way of declaring a route or a guard is read; running the code read.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A change is said in routes and guards](#reviewbehaviour001) `review.behaviour.001` | confirmed | up to date | 8 | passed |
| [What is not known is not claimed](#reviewbehaviour002) `review.behaviour.002` | confirmed | up to date | 7 | passed |
| [Guards are followed to where they are written](#reviewbehaviour003) `review.behaviour.003` | confirmed | up to date | 39 | passed |
| [The declared rules that change](#reviewbehaviour004) `review.behaviour.004` | confirmed | up to date | 3 | passed |
| [What the agent just changed](#reviewbehaviour005) `review.behaviour.005` | confirmed | up to date | 2 | passed |
| [The change request says it](#reviewbehaviour006) `review.behaviour.006` | confirmed | up to date | 3 | passed |
| [A product told release by release](#reviewbehaviour007) `review.behaviour.007` | confirmed | up to date | 5 | passed |
| [A route opened by an extension](#reviewbehaviour008) `review.behaviour.008` | confirmed | up to date | 3 | passed |
| [Access that lets more people in](#reviewbehaviour009) `review.behaviour.009` | confirmed | up to date | 3 | passed |
| [A model renamed is one line](#reviewbehaviour010) `review.behaviour.010` | confirmed | up to date | 1 | passed |
| [The fields a route answers](#reviewbehaviour011) `review.behaviour.011` | confirmed | up to date | 3 | passed |
| [The statuses a route answers](#reviewbehaviour012) `review.behaviour.012` | confirmed | up to date | 2 | passed |
| [The same words for a view](#reviewbehaviour013) `review.behaviour.013` | confirmed | up to date | 2 | played |
| [What could not be read is said](#reviewbehaviour014) `review.behaviour.014` | confirmed | up to date | 5 | passed |
| [A guard gone is a question when another reading holds](#reviewbehaviour015) `review.behaviour.015` | confirmed | up to date | 22 | passed |
| [The routes of a Spring application](#reviewbehaviour016) `review.behaviour.016` | confirmed | up to date | 3 | passed |
| [The security rules of a Spring application](#reviewbehaviour017) `review.behaviour.017` | confirmed | up to date | 6 | passed |
| [Spring is read on trial](#reviewbehaviour018) `review.behaviour.018` | confirmed | up to date | 4 | passed |
| [Nothing changed is said in three words](#reviewbehaviour019) `review.behaviour.019` | confirmed | up to date | 1 | passed |
| [An alert that is meant](#reviewbehaviour020) `review.behaviour.020` | confirmed | up to date | 7 | played |
| [A guard is read where it is called](#reviewbehaviour021) `review.behaviour.021` | confirmed | up to date | 5 | passed |
| [A guard that lets a visitor in](#reviewbehaviour022) `review.behaviour.022` | confirmed | up to date | 1 | passed |
| [A name that says nothing of who calls](#reviewbehaviour023) `review.behaviour.023` | confirmed | up to date | 3 | passed |
| [What runs before every route](#reviewbehaviour024) `review.behaviour.024` | confirmed | up to date | 1 | passed |

## A change is said in routes and guards
<a id="reviewbehaviour001"></a>

`review.behaviour.001` · confirmed · up to date · diff

When a developer compares two revisions of a repository, the system SHALL list the routes that lost every guard, whose guards changed, that gained a first guard, that are new, that are gone and that answer another path or verb, each with its verb, full path and file, the routes one same change touches told together, without a configuration, a spec or a model.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A guard replaced**
- *GIVEN* a route that asked for an administrator
- *WHEN* a commit makes it ask for any signed-in user and the two revisions are compared
- *THEN* the route is listed with the guard it had and the guard it has

**Scenario — Lines change, behaviours do not**
- *WHEN* a commit renames variables and moves functions inside a file
- *THEN* no behaviour is said to change

<details><summary>Code and tests (13)</summary>

- code [`compare_routes`](../../diloom/behaviour.py#L1485-L1589)
- code [`routes`](../../diloom/behaviour.py#L1319-L1335)
- code [`_shown`](../../diloom/behaviour.py#L1420-L1423)
- code [`grouped`](../../diloom/behaviour.py#L1713-L1724)
- code [`aligned`](../../diloom/behaviour.py#L1338-L1347)
- test [`BehaviourDiffTest.test_a_guard_replaced`](../../tests/test_behaviour.py#L116-L124)
- test [`BehaviourDiffTest.test_opened_closed_added_gone_moved`](../../tests/test_behaviour.py#L126-L139)
- test [`BehaviourDiffTest.test_lines_change_behaviours_do_not`](../../tests/test_behaviour.py#L141-L149)
- test [`BehaviourDiffTest.test_a_file_moved_and_an_application_mounted`](../../tests/test_behaviour.py#L188-L196)
- test [`BehaviourDjangoTest.test_a_django_view_opened_and_a_rule_dropped`](../../tests/test_behaviour.py#L968-L975)
- test [`BehaviourDiffTest.test_a_guard_renamed_everywhere_is_one_line`](../../tests/test_behaviour.py#L206-L214)
- test [`BehaviourDiffTest.test_two_services_with_the_same_path`](../../tests/test_behaviour.py#L314-L319)
- test [`BehaviourOdooTest.test_verbs_that_change`](../../tests/test_behaviour.py#L1222-L1230)

</details>

## What is not known is not claimed
<a id="reviewbehaviour002"></a>

`review.behaviour.002` · confirmed · up to date · diff

The system SHALL leave out of the guards what only opens a database session, limits a rate or prepares a request, SHALL say of a new route without guard that none was found, only when other routes of its file show theirs, SHALL ask whether what replaces a known guard is one when it does not know it, SHALL say when no route could be read or when most went at once, and SHALL say that checks written inside handlers are not read.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A database session replaced**
- *WHEN* a route takes its database session from another dependency
- *THEN* its guards are said unchanged

**Scenario — A guard replaced by something unknown**
- *GIVEN* a route behind a known guard
- *WHEN* a commit puts it behind a decorator of the project instead
- *THEN* the route is listed as guarded differently, with the question whether that decorator is a guard, and not as open

**Scenario — A server written again elsewhere**
- *WHEN* a change leaves no route that can be read
- *THEN* the comparison says that they are gone or served by something it does not read

**Scenario — Guards kept elsewhere**
- *GIVEN* a file none of whose routes shows a guard
- *WHEN* a route is added to it
- *THEN* the route is listed as new, without a remark on its guards

<details><summary>Code and tests (13)</summary>

- code [`guards_of`](../../diloom/behaviour.py#L209-L220)
- code [`wraps_of`](../../diloom/behaviour.py#L223-L232)
- code [`checks_inside`](../../diloom/behaviour.py#L303-L313)
- code [`compare_routes`](../../diloom/behaviour.py#L1485-L1589)
- code [`mostly_gone`](../../diloom/behaviour.py#L1708-L1710)
- code [`headline`](../../diloom/behaviour.py#L1765-L1775)
- test [`BehaviourDiffTest.test_a_database_session_replaced`](../../tests/test_behaviour.py#L151-L154)
- test [`BehaviourDiffTest.test_no_guard_found_is_said_only_beside_guards`](../../tests/test_behaviour.py#L156-L167)
- test [`BehaviourDiffTest.test_a_guard_replaced_by_something_unknown`](../../tests/test_behaviour.py#L303-L312)
- test [`BehaviourDiffTest.test_routes_that_cannot_be_read_are_said`](../../tests/test_behaviour.py#L333-L337)
- test [`BehaviourDiffTest.test_a_server_written_again_elsewhere`](../../tests/test_behaviour.py#L328-L331)
- test [`BehaviourDjangoTest.test_permissions_added_to_the_defaults`](../../tests/test_behaviour.py#L1090-L1105)
- test [`BehaviourDjangoTest.test_rights_moved_to_a_middleware_of_the_project`](../../tests/test_behaviour.py#L1119-L1126)

</details>

## Guards are followed to where they are written
<a id="reviewbehaviour003"></a>

`review.behaviour.003` · confirmed · up to date · readers

The system SHALL read for a FastAPI or Flask route the guards of its parameters, of its decorators, of its class, of its router and of the call that includes the router, an annotated alias imported from another file, by its name or through its module, a list of dependencies kept in a constant, routers included one after the other in a loop over a list written in the file, and a guard asked for by another dependency or by the function a dependency returns included, what Flask runs before every route of a blueprint or of the application, written inside the function that makes the application too, and its path with the prefixes of both; SHALL read the class views of Flask extensions and the rules added by `add_url_rule`, the handlers a Next.js file exports from a call or from elsewhere, and the prefixes and guards of Laravel groups and Django patterns wherever the framework lets them be written, a module of patterns included by name among them; a permission written with a type annotation, or left to the defaults of a settings module of any name, SHALL be read as the same guard, and so SHALL a decorator written on the `dispatch` of a Django view or of its parent. A Laravel resource written in several parts SHALL be compared action by action, a comment SHALL NOT be read as a guard, and a Next.js handler exported from a relative path SHALL be read in the file that path names, one given by a constant (`export const GET = handler`) in the function of that name, and a guard in a function of the same file that the handler calls SHALL be read as its own.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A guard on the router**
- *GIVEN* a router included with a prefix and a dependency asking for an administrator
- *WHEN* its routes are read
- *THEN* each has the full path and that guard

<details><summary>Code and tests (48)</summary>

- code [`PythonWeb`](../../diloom/behaviour.py#L441-L889)
- code [`PythonWeb.rules`](../../diloom/behaviour.py#L696-L730)
- code [`next_routes`](../../diloom/behaviour.py#L1236-L1293)
- code [`own_functions`](../../diloom/behaviour.py#L1162-L1169)
- code [`reached`](../../diloom/behaviour.py#L1224-L1233)
- code [`laravel_routes`](../../diloom/behaviour.py#L1100-L1143)
- code [`route_files`](../../diloom/behaviour.py#L1027-L1048)
- code [`middleware_groups`](../../diloom/behaviour.py#L1051-L1065)
- code [`django_routes`](../../diloom/behaviour.py#L896-L998)
- test [`BehaviourDiffTest.test_a_guard_on_the_router`](../../tests/test_behaviour.py#L169-L186)
- test [`BehaviourDiffTest.test_a_guard_behind_a_dependency`](../../tests/test_behaviour.py#L198-L204)
- test [`BehaviourDiffTest.test_flask_resources`](../../tests/test_behaviour.py#L216-L235)
- test [`BehaviourDiffTest.test_flask_appbuilder`](../../tests/test_behaviour.py#L286-L301)
- test [`BehaviourDiffTest.test_a_router_written_other_ways`](../../tests/test_behaviour.py#L321-L326)
- test [`BehaviourLaravelNextTest.test_next_handlers_made_by_a_call`](../../tests/test_behaviour.py#L1379-L1390)
- test [`BehaviourLaravelNextTest.test_the_prefix_the_application_gives_its_api`](../../tests/test_behaviour.py#L1392-L1397)
- test [`BehaviourLaravelNextTest.test_a_group_written_as_an_array`](../../tests/test_behaviour.py#L1432-L1447)
- test [`BehaviourDjangoTest.test_patterns_of_other_modules_and_a_guard_named_for_a_verb`](../../tests/test_behaviour.py#L1128-L1141)
- test [`BehaviourLaravelNextTest.test_a_guard_given_where_the_file_is_loaded`](../../tests/test_behaviour.py#L1399-L1412)
- test [`BehaviourLaravelNextTest.test_the_groups_of_laravel_11`](../../tests/test_behaviour.py#L1414-L1424)
- test [`BehaviourLaravelNextTest.test_routes_kept_by_a_package`](../../tests/test_behaviour.py#L1426-L1430)
- test [`BehaviourDjangoTest.test_a_dispatch_guarded_by_the_parent`](../../tests/test_behaviour.py#L1143-L1149)
- test [`BehaviourDjangoTest.test_a_login_moved_from_a_middleware_to_a_mixin`](../../tests/test_behaviour.py#L1107-L1117)
- test [`BehaviourDjangoTest.test_a_path_built_by_format_and_a_decorator_of_the_project`](../../tests/test_behaviour.py#L1151-L1160)
- test [`BehaviourDiffTest.test_flask_decorators`](../../tests/test_behaviour.py#L339-L345)
- test [`BehaviourDiffTest.test_a_file_moved_and_an_application_mounted`](../../tests/test_behaviour.py#L188-L196)
- test [`BehaviourDiffTest.test_flask_url_rules`](../../tests/test_behaviour.py#L258-L284)
- test [`BehaviourUnsureTest.test_a_shared_dependency_is_followed`](../../tests/test_behaviour.py#L448-L453)
- test [`BehaviourUnsureTest.test_what_flask_asks_for_before_every_route`](../../tests/test_behaviour.py#L461-L467)
- test [`BehaviourUnsureTest.test_dependencies_of_the_project_own_class`](../../tests/test_behaviour.py#L673-L680)
- test [`BehaviourLaravelNextTest.test_routes_of_the_router_given_to_a_group`](../../tests/test_behaviour.py#L1330-L1334)
- test [`BehaviourDiffTest.test_a_service_is_not_a_guard`](../../tests/test_behaviour.py#L245-L249)
- test [`BehaviourDjangoTest.test_modules_of_patterns_included_by_name`](../../tests/test_behaviour.py#L977-L987)
- test [`BehaviourDiffTest.test_an_application_beside_its_requirements`](../../tests/test_behaviour.py#L237-L243)
- test [`BehaviourDjangoTest.test_a_permission_annotated_or_left_to_the_defaults`](../../tests/test_behaviour.py#L1043-L1052)
- test [`BehaviourDjangoTest.test_the_permissions_of_the_other_actions`](../../tests/test_behaviour.py#L1054-L1066)
- test [`BehaviourUnsureTest.test_a_shared_dependency_named_through_its_module`](../../tests/test_behaviour.py#L455-L459)
- test [`BehaviourUnsureTest.test_a_comment_is_no_guard`](../../tests/test_behaviour.py#L768-L773)
- test [`BehaviourDjangoTest.test_a_dispatch_guarded_in_the_class`](../../tests/test_behaviour.py#L992-L998)
- test [`BehaviourLaravelNextTest.test_a_resource_written_in_several_parts`](../../tests/test_behaviour.py#L1368-L1377)
- test [`BehaviourLaravelNextTest.test_a_handler_exported_from_the_folder_beside`](../../tests/test_behaviour.py#L1336-L1342)
- test [`BehaviourUnsureTest.test_a_guard_given_by_a_function_or_a_constant`](../../tests/test_behaviour.py#L698-L709)
- test [`BehaviourUnsureTest.test_a_next_handler_named_by_a_constant`](../../tests/test_behaviour.py#L724-L736)
- test [`BehaviourUnsureTest.test_what_flask_asks_for_inside_the_factory`](../../tests/test_behaviour.py#L472-L483)
- test [`BehaviourUnsureTest.test_what_a_blueprint_asks_for_before_the_whole_application`](../../tests/test_behaviour.py#L485-L495)
- test [`BehaviourUnsureTest.test_a_next_guard_in_a_function_of_the_same_file`](../../tests/test_behaviour.py#L508-L519)
- test [`BehaviourUnsureTest.test_routers_included_in_a_loop`](../../tests/test_behaviour.py#L497-L506)
- test [`BehaviourUnsureTest.test_laravel_routes_in_the_list_of_a_group`](../../tests/test_behaviour.py#L545-L551)

</details>

## The declared rules that change
<a id="reviewbehaviour004"></a>

`review.behaviour.004` · confirmed · up to date · diff

The system SHALL list the rules declared by the framework that a change adds, drops or rewords: validation rules and schedules in Laravel, constraints in Django, access rights, constraints and schedules in Odoo.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A validation loosened**
- *WHEN* a commit removes the maximum length of a field of a form request
- *THEN* the rule is listed as it was and as it is

<details><summary>Code and tests (6)</summary>

- code [`rules`](../../diloom/behaviour.py#L1363-L1413)
- code [`rule_text`](../../diloom/behaviour.py#L1354-L1360)
- code [`compare_rules`](../../diloom/behaviour.py#L1592-L1629)
- test [`BehaviourLaravelNextTest.test_a_validation_loosened_and_two_applications`](../../tests/test_behaviour.py#L1316-L1328)
- test [`BehaviourDjangoTest.test_a_django_view_opened_and_a_rule_dropped`](../../tests/test_behaviour.py#L968-L975)
- test [`BehaviourOdooTest.test_odoo_rights_and_controllers`](../../tests/test_behaviour.py#L1171-L1184)

</details>

## What the agent just changed
<a id="reviewbehaviour005"></a>

`review.behaviour.005` · confirmed · up to date · diff

When no revision is given, the system SHALL compare the working copy, new files included, with the point where the branch left the default branch, and SHALL change nothing in the repository nor run any of its code.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Before a commit**
- *GIVEN* a new file with a route, not added to git
- *WHEN* the developer runs the command without argument
- *THEN* the route is listed as new

<details><summary>Code and tests (6)</summary>

- code [`compare`](../../diloom/behaviour.py#L1643-L1690)
- code [`default_base`](../../diloom/behaviour.py#L143-L152)
- code [`copy_tree`](../../diloom/behaviour.py#L125-L140)
- code [`write_tree`](../../diloom/behaviour.py#L110-L122)
- test [`BehaviourDiffTest.test_before_a_commit`](../../tests/test_behaviour.py#L347-L358)
- test [`BehaviourDiffTest.test_what_cannot_be_compared_is_said`](../../tests/test_behaviour.py#L426-L433)

</details>

## The change request says it
<a id="reviewbehaviour006"></a>

`review.behaviour.006` · confirmed · up to date · change request

The system SHALL write the comparison as Markdown for a change request, text from the code never interpreted as markup, SHALL write JSON for a script, and SHALL fail only when asked to and a route lost its guards.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A check that fails**
- *GIVEN* a change that removes the only guard of a route
- *WHEN* the comparison runs with the option to fail on an opened route
- *THEN* the command ends with an error, and without the option it does not

<details><summary>Code and tests (6)</summary>

- code [`markdown`](../../diloom/behaviour.py#L1973-L2007)
- code [`code`](../../diloom/behaviour.py#L1949-L1954)
- code [`main`](../../diloom/behaviour.py#L2088-L2167)
- test [`BehaviourDiffTest.test_a_check_that_fails`](../../tests/test_behaviour.py#L360-L366)
- test [`BehaviourDiffTest.test_text_of_the_code_is_never_markup`](../../tests/test_behaviour.py#L420-L424)
- test [`BehaviourDiffTest.test_the_comment_on_the_change_request`](../../tests/test_behaviour.py#L404-L418)

</details>

## A product told release by release
<a id="reviewbehaviour007"></a>

`review.behaviour.007` · confirmed · up to date · story

The system SHALL compare each release tag with the one before, one per minor version when they are many, and SHALL write one HTML page that loads nothing from elsewhere: the routes served at each release, what they newly serve or no longer serve, the guards and the declared rules that changed. It SHALL leave out, and name, the first and last releases whose routes cannot be read.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A guard and a feature**
- *GIVEN* three releases, the second changing the guard of a route and the third adding gift cards
- *WHEN* the story is written
- *THEN* the page shows the guard under the second release and gift cards, as new, under the third

<details><summary>Code and tests (8)</summary>

- code [`releases`](../../diloom/story.py#L28-L51)
- code [`build`](../../diloom/story.py#L67-L106)
- code [`page`](../../diloom/story.py#L154-L201)
- test [`StoryTest.test_each_release_against_the_one_before`](../../tests/test_story.py#L29-L39)
- test [`StoryTest.test_the_page_stands_alone`](../../tests/test_story.py#L41-L53)
- test [`StoryTest.test_one_release_per_minor_version`](../../tests/test_story.py#L64-L69)
- test [`StoryTest.test_a_repository_without_releases`](../../tests/test_story.py#L71-L76)
- test [`StoryTest.test_releases_that_cannot_be_read_are_left_out`](../../tests/test_story.py#L55-L62)

</details>

## A route opened by an extension
<a id="reviewbehaviour008"></a>

`review.behaviour.008` · confirmed · up to date · readers

The system SHALL read an Odoo route as the addons that extend its controller serve it, every addon of the repository taken as installed: what an extension does not state is kept, the extension that lets anybody in counts and is the file shown, and a route written outside the repository is named by its handler when an extension opens it.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Opened without a path**
- *GIVEN* a route for signed-in users
- *WHEN* another addon extends its controller and says, without repeating the path, that anybody may call it
- *THEN* the route is listed as having lost every guard, with the file of the extension

<details><summary>Code and tests (5)</summary>

- code [`routes`](../../diloom/behaviour_odoo.py#L139-L184)
- code [`controllers`](../../diloom/behaviour_odoo.py#L94-L126)
- test [`BehaviourOdooTest.test_a_route_opened_by_an_extension`](../../tests/test_behaviour.py#L1186-L1200)
- test [`BehaviourOdooTest.test_an_extension_that_repeats_the_path`](../../tests/test_behaviour.py#L1202-L1212)
- test [`BehaviourOdooTest.test_a_route_of_odoo_itself_opened`](../../tests/test_behaviour.py#L1214-L1220)

</details>

## Access that lets more people in
<a id="reviewbehaviour009"></a>

`review.behaviour.009` · confirmed · up to date · diff

The system SHALL tell apart, before the other rules, the Odoo access rights a change gives to everyone, employees, portal users or visitors who had none, the operations a group gains and the record rules that no longer limit a group, compared over all the addons; it SHALL leave out the models the change creates and SHALL show a condition replaced by another without saying it is wider.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Every employee instead of a group**
- *GIVEN* records a group alone may read, each member their own
- *WHEN* a change gives the right to every employee and drops the record rule
- *THEN* both are listed as access widened, with what they replace

**Scenario — A condition replaced**
- *WHEN* a record rule changes its condition for another one
- *THEN* the rule is listed as reworded, not as access widened

<details><summary>Code and tests (7)</summary>

- code [`widened`](../../diloom/behaviour_odoo.py#L257-L305)
- code [`rights`](../../diloom/behaviour_odoo.py#L201-L225)
- code [`compare_rules`](../../diloom/behaviour.py#L1592-L1629)
- code [`odoo_access`](../../diloom/behaviour.py#L1632-L1640)
- test [`BehaviourOdooTest.test_more_people_let_in`](../../tests/test_behaviour.py#L1244-L1258)
- test [`BehaviourOdooTest.test_a_condition_replaced_is_not_said_wider`](../../tests/test_behaviour.py#L1273-L1285)
- test [`BehaviourOdooTest.test_odoo_rights_and_controllers`](../../tests/test_behaviour.py#L1171-L1184)

</details>

## A model renamed is one line
<a id="reviewbehaviour010"></a>

`review.behaviour.010` · confirmed · up to date · diff

When a change renames an Odoo model, the system SHALL say it in one line, SHALL leave out the rules that say the same thing under the new name, and SHALL still list the rules that changed otherwise.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Only the name changes**
- *WHEN* a commit renames a model with its access rights and constraints
- *THEN* the comparison shows the old and the new name and no other rule

<details><summary>Code and tests (4)</summary>

- code [`renames`](../../diloom/behaviour_odoo.py#L308-L321)
- code [`rename`](../../diloom/behaviour_odoo.py#L324-L325)
- code [`compare_rules`](../../diloom/behaviour.py#L1592-L1629)
- test [`BehaviourOdooTest.test_a_model_renamed`](../../tests/test_behaviour.py#L1287-L1299)

</details>

## The fields a route answers
<a id="reviewbehaviour011"></a>

`review.behaviour.011` · confirmed · up to date · responses

The system SHALL list, for the routes of a FastAPI application that declare a response model, the fields that go, change type, may now be null or are added, each once with the routes that answer it, through lists, generic models, parent classes and imports; a model renamed or moved with the same fields SHALL change nothing.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A field removed from a shared model**
- *GIVEN* a model three routes answer
- *WHEN* a commit removes one of its fields
- *THEN* the field is listed as gone, once, with the three routes

<details><summary>Code and tests (7)</summary>

- code [`Answers.read`](../../diloom/behaviour_answers.py#L191-L251)
- code [`Answers.members`](../../diloom/behaviour_answers.py#L145-L181)
- code [`compare`](../../diloom/behaviour_answers.py#L425-L444)
- code [`together`](../../diloom/behaviour_answers.py#L406-L422)
- test [`BehaviourAnswersTest.test_a_field_gone_wherever_the_model_is_answered`](../../tests/test_behaviour.py#L901-L912)
- test [`BehaviourAnswersTest.test_models_written_another_way`](../../tests/test_behaviour.py#L914-L924)
- test [`BehaviourAnswersTest.test_many_fields_are_one_line`](../../tests/test_behaviour.py#L945-L953)

</details>

## The statuses a route answers
<a id="reviewbehaviour012"></a>

`review.behaviour.012` · confirmed · up to date · responses

The system SHALL say when the status of a success of a FastAPI route changes and which errors its handler, or a function it calls directly, newly writes; it SHALL say that an error went only when all the calls of the handler can be followed as before, and SHALL say nothing of the fields of a response that declares none.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A failure that says so**
- *GIVEN* a route that answered 200 whatever happened
- *WHEN* a commit makes it answer 500 when its work fails
- *THEN* the route is listed as one that may now answer 500

<details><summary>Code and tests (5)</summary>

- code [`Answers.of`](../../diloom/behaviour_answers.py#L270-L288)
- code [`Answers.errors`](../../diloom/behaviour_answers.py#L330-L344)
- code [`differences`](../../diloom/behaviour_answers.py#L351-L364)
- test [`BehaviourAnswersTest.test_statuses`](../../tests/test_behaviour.py#L926-L934)
- test [`BehaviourAnswersTest.test_what_is_not_declared_is_not_said`](../../tests/test_behaviour.py#L936-L943)

</details>

## The same words for a view
<a id="reviewbehaviour013"></a>

`review.behaviour.013` · confirmed · up to date · diff

The system SHALL give, in the JSON of the comparison, the headline, the note on what is not read, the folder the files are relative to and the sections of the text in its order, each line with its label, its detail, its file and line and the routes it groups, so that an editor shows them without wording anything itself.

Proof: played in a journey on the current code.

Journeys: See what my change does before I commit it.

Roles: Developer.

**Scenario — A guard renamed over many routes**
- *GIVEN* a change that touches the guard of six routes the same way
- *WHEN* the comparison is asked in JSON
- *THEN* one line says six routes and holds each of them

<details><summary>Code and tests (4)</summary>

- code [`sections`](../../diloom/behaviour.py#L2013-L2064)
- code [`main`](../../diloom/behaviour.py#L2088-L2167)
- test [`BehaviourDiffTest.test_the_same_words_for_a_view`](../../tests/test_behaviour.py#L378-L393)
- test [`BehaviourDiffTest.test_routes_grouped_for_a_view`](../../tests/test_behaviour.py#L395-L402)

</details>

## What could not be read is said
<a id="reviewbehaviour014"></a>

`review.behaviour.014` · confirmed · up to date · readers

When files of a project declare routes the system cannot read (Django patterns nothing it reads includes, a list of patterns made by code, a FastAPI or Flask router filled by a function of the project, a Laravel file of routes that gives none), tests left out, the system SHALL say in the headline how many and name the first three, and give them all in the JSON (`unread`), so that its silence on their routes does not pass for an answer; it SHALL NOT show the warnings Python raises on the code it reads. When a file is missing from a partial clone, it SHALL stop and name it.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Patterns added by a plugin**
- *GIVEN* a Django project whose plugin registers its own file of patterns at run time
- *WHEN* a change is compared
- *THEN* the headline says that the routes of this file are not compared, and names it

<details><summary>Code and tests (11)</summary>

- code [`headline`](../../diloom/behaviour.py#L1765-L1775)
- code [`routes`](../../diloom/behaviour.py#L1319-L1335)
- code [`files_at`](../../diloom/behaviour.py#L93-L107)
- code [`_Code.unreached`](../../diloom/django_profile.py#L618-L628)
- code [`PythonWeb.declares`](../../diloom/behaviour.py#L685-L694)
- code [`laravel_routes`](../../diloom/behaviour.py#L1100-L1143)
- test [`BehaviourDjangoTest.test_patterns_nothing_includes`](../../tests/test_behaviour.py#L1068-L1075)
- test [`BehaviourDjangoTest.test_the_warnings_of_the_code_read_are_not_shown`](../../tests/test_behaviour.py#L1082-L1088)
- test [`BehaviourPartialCloneTest.test_a_file_missing_from_a_partial_clone`](../../tests/test_behaviour.py#L837-L842)
- test [`BehaviourDjangoTest.test_patterns_made_by_a_function`](../../tests/test_behaviour.py#L1077-L1080)
- test [`BehaviourDiffTest.test_routes_registered_by_a_function_of_the_project`](../../tests/test_behaviour.py#L251-L256)

</details>

## A guard gone is a question when another reading holds
<a id="reviewbehaviour015"></a>

`review.behaviour.015` · confirmed · up to date · diff

When a route shows no guard any more, the system SHALL say that it lost every guard only when nothing suggests another reading; otherwise it SHALL list it apart, to check, with the reason: a dependency it cannot follow, a check in the code of the handler or in a function of the project the handler calls, a guard that did not say who may call (a trap for robots, an address to confirm, a table that must exist), a Next.js handler that now calls another function, a Laravel route moved to another file, a guard that came with the whole file of routes, a route one calls before signing in (not a webhook, which a machine calls), a route that now only refuses or sends elsewhere (by itself, by a function of the project, by a Django redirect view or by its Laravel controller), a Laravel controller that checks who calls or asks for a guard in its constructor, a view that only hands its request to something diloom cannot follow, another function that answers at the address while the guarded one is still guarded at another, a permission of the project that only looked at an object where there is none, or the same guard gone from five routes of an application or more. Such a route SHALL NOT fail the check asked to fail on opened routes.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — The handler takes over**
- *GIVEN* a route behind a decorator that asks for an employee
- *WHEN* a commit removes the decorator and the view checks the permission itself
- *THEN* the route is listed under what to check, with "its own code checks", and not among the routes that lost every guard

<details><summary>Code and tests (30)</summary>

- code [`why_unsure`](../../diloom/behaviour.py#L1438-L1477)
- code [`compare_routes`](../../diloom/behaviour.py#L1485-L1589)
- code [`hands_over`](../../diloom/behaviour.py#L429-L438)
- code [`refuses`](../../diloom/behaviour.py#L368-L375)
- code [`turns_away`](../../diloom/behaviour.py#L324-L349)
- code [`passes_on`](../../diloom/behaviour.py#L352-L360)
- code [`laravel_actions`](../../diloom/behaviour.py#L1068-L1097)
- code [`PythonWeb.unread`](../../diloom/behaviour.py#L516-L528)
- test [`BehaviourUnsureTest.test_a_dependency_that_cannot_be_followed`](../../tests/test_behaviour.py#L688-L690)
- test [`BehaviourUnsureTest.test_a_next_function_named_after_who_calls`](../../tests/test_behaviour.py#L521-L526)
- test [`BehaviourUnsureTest.test_a_next_handler_that_calls_something_new`](../../tests/test_behaviour.py#L528-L535)
- test [`BehaviourUnsureTest.test_a_laravel_route_moved_to_another_file`](../../tests/test_behaviour.py#L537-L543)
- test [`BehaviourUnsureTest.test_a_handler_that_checks_or_hands_over`](../../tests/test_behaviour.py#L692-L696)
- test [`BehaviourUnsureTest.test_a_guard_called_by_hand`](../../tests/test_behaviour.py#L775-L777)
- test [`BehaviourUnsureTest.test_a_guard_that_does_not_say_who_calls`](../../tests/test_behaviour.py#L779-L783)
- test [`BehaviourUnsureTest.test_a_route_one_calls_before_signing_in`](../../tests/test_behaviour.py#L785-L790)
- test [`BehaviourUnsureTest.test_a_webhook_that_checks_nothing_any_more`](../../tests/test_behaviour.py#L792-L799)
- test [`BehaviourUnsureTest.test_the_same_guard_gone_from_many_routes`](../../tests/test_behaviour.py#L801-L813)
- test [`BehaviourUnsureTest.test_one_guard_shared_by_routes_guarded_differently`](../../tests/test_behaviour.py#L815-L822)
- test [`BehaviourUnsureTest.test_a_next_route_made_by_the_project`](../../tests/test_behaviour.py#L682-L686)
- test [`BehaviourUnsureTest.test_a_handler_that_authenticates_itself`](../../tests/test_behaviour.py#L748-L750)
- test [`BehaviourUnsureTest.test_a_route_that_only_sends_elsewhere`](../../tests/test_behaviour.py#L752-L759)
- test [`BehaviourUnsureTest.test_a_next_route_that_is_gone`](../../tests/test_behaviour.py#L761-L766)
- test [`BehaviourDjangoTest.test_a_permission_that_only_looks_at_the_object`](../../tests/test_behaviour.py#L1000-L1007)
- test [`BehaviourDjangoTest.test_another_view_at_the_same_address`](../../tests/test_behaviour.py#L1034-L1041)
- test [`BehaviourUnsureTest.test_a_handler_that_asks_to_sign_in`](../../tests/test_behaviour.py#L711-L715)
- test [`BehaviourUnsureTest.test_a_route_that_says_it_is_gone`](../../tests/test_behaviour.py#L717-L722)
- test [`BehaviourUnsureTest.test_a_next_route_that_only_redirects`](../../tests/test_behaviour.py#L738-L746)
- test [`BehaviourDjangoTest.test_a_view_that_redirects_or_hands_over`](../../tests/test_behaviour.py#L1020-L1032)
- test [`BehaviourLaravelNextTest.test_what_the_controller_does_when_the_route_asks_nothing`](../../tests/test_behaviour.py#L1344-L1359)

</details>

## The routes of a Spring application
<a id="reviewbehaviour016"></a>

`review.behaviour.016` · confirmed · up to date · readers

In an application whose Maven or Gradle build speaks of Spring, the system SHALL read the routes of the controllers written in Java, the path of the class before that of the method, constants, several paths and several verbs followed, a mapping written on an interface or a parent class of the repository included, clients of other services left out; and as their guards the annotations that ask for a right, on the method before those of its class, a project's own annotation that carries one included. The names of these annotations SHALL be data, in `packs/spring.routes.yml`. Routes made by code (`RouterFunction`) SHALL be said not to be read.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A mapping on the interface**
- *GIVEN* a controller that implements an interface of the repository, where the paths are written
- *WHEN* its routes are read
- *THEN* each has the path of the interface and the file of the controller

<details><summary>Code and tests (8)</summary>

- code [`Spring.routes`](../../diloom/behaviour_spring.py#L214-L261)
- code [`Spring.strings`](../../diloom/behaviour_spring.py#L138-L162)
- code [`routes`](../../diloom/behaviour_spring.py#L469-L475)
- code [`detect`](../../diloom/behaviour_spring.py#L30-L37)
- code [`spring_routes`](../../diloom/behaviour.py#L1301-L1306)
- test [`SpringTest.test_paths_and_verbs`](../../tests/test_behaviour_spring.py#L53-L56)
- test [`SpringTest.test_annotations`](../../tests/test_behaviour_spring.py#L58-L76)
- test [`SpringTest.test_written_on_an_interface_or_a_parent`](../../tests/test_behaviour_spring.py#L78-L85)

</details>

## The security rules of a Spring application
<a id="reviewbehaviour017"></a>

`review.behaviour.017` · confirmed · up to date · readers

The system SHALL give a Spring route the rule of the `SecurityFilterChain` that answers for it: the first whose verb and paths take it, in the chains of its module or, when it has none, of the modules it uses, the scope and the order of each chain respected. A rule written under a condition, or for paths it cannot work out, SHALL be taken neither for a guard nor for an opening; nor SHALL rules given to a function the repository does not hold, named as not read. Filters and interceptors of the project SHALL not be read as guards; an interceptor whose name speaks of who calls, or a filter of Sa-Token that checks, SHALL be kept as what stands before the routes its paths take, paths it cannot work out taken for all.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Open before closed**
- *GIVEN* rules that open `/api/public/**`, then ask to be signed in for everything else
- *WHEN* the routes are read
- *THEN* `/api/public/news` is public and `/api/orders` asks to be signed in

<details><summary>Code and tests (11)</summary>

- code [`Spring.rule`](../../diloom/behaviour_spring.py#L439-L455)
- code [`takes`](../../diloom/behaviour_spring.py#L464-L466)
- code [`Spring._handed`](../../diloom/behaviour_spring.py#L331-L348)
- code [`Spring._stand`](../../diloom/behaviour_spring.py#L280-L310)
- code [`Spring._before`](../../diloom/behaviour_spring.py#L312-L317)
- test [`SpringTest.test_the_rules_of_the_application`](../../tests/test_behaviour_spring.py#L87-L95)
- test [`SpringTest.test_a_rule_under_a_condition`](../../tests/test_behaviour_spring.py#L97-L105)
- test [`SpringTest.test_the_chain_of_its_module`](../../tests/test_behaviour_spring.py#L107-L121)
- test [`SpringTest.test_patterns`](../../tests/test_behaviour_spring.py#L149-L153)
- test [`SpringTest.test_rules_written_by_another_function`](../../tests/test_behaviour_spring.py#L123-L134)
- test [`SpringTest.test_what_stands_before_a_route`](../../tests/test_behaviour_spring.py#L136-L147)

</details>

## Spring is read on trial
<a id="reviewbehaviour018"></a>

`review.behaviour.018` · confirmed · up to date · diff

Until enough real changes have been judged, the system SHALL list a Spring route that shows no guard any more under what to check, never among the routes that lost every guard; one whose address is in an interface the repository does not hold SHALL be compared under the name of that interface and method, while the methods of a parent class it does not hold SHALL not be taken for routes. The question SHALL name the interceptor that still stands before the route, or the manager of the project that decided who could call it. Without the parser of Java, it SHALL name the files whose routes it did not read and give the command that downloads it.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — An annotation removed**
- *GIVEN* a route behind `@PreAuthorize`
- *WHEN* the annotation is removed
- *THEN* the route is under what to check, with its guard before and the reason

<details><summary>Code and tests (6)</summary>

- code [`why_unsure`](../../diloom/behaviour.py#L1438-L1477)
- code [`headline`](../../diloom/behaviour.py#L1765-L1775)
- test [`SpringDiffTest.test_a_guard_gone_is_to_check`](../../tests/test_behaviour_spring.py#L174-L185)
- test [`SpringDiffTest.test_an_interface_made_by_a_tool`](../../tests/test_behaviour_spring.py#L200-L209)
- test [`SpringDiffTest.test_without_the_parser`](../../tests/test_behaviour_spring.py#L211-L216)
- test [`SpringDiffTest.test_what_may_still_guard_it`](../../tests/test_behaviour_spring.py#L187-L198)

</details>

## Nothing changed is said in three words
<a id="reviewbehaviour019"></a>

`review.behaviour.019` · confirmed · up to date · diff

When no file differs from the version compared with, the system SHALL say only that nothing has changed yet, and nothing of what it could not read.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A branch just started**
- *GIVEN* a Next.js application none of whose routes can be read, and no file changed
- *WHEN* the developer compares
- *THEN* the answer is "Nothing has changed yet."

<details><summary>Code and tests (2)</summary>

- code [`headline`](../../diloom/behaviour.py#L1765-L1775)
- test [`NothingChanged.test_nothing_else_is_said`](../../tests/test_behaviour.py#L827-L832)

</details>

## An alert that is meant
<a id="reviewbehaviour020"></a>

`review.behaviour.020` · confirmed · up to date · diff

When a person accepts an alert of the working copy (a route that lost every guard, one to check, one guarded differently, an access right widened) and says why, the system SHALL keep it in `.diloom-accepted.yml` with the reason, their name and the date; from then on it SHALL list that alert apart, with its reason, and count it no more, in the terminal, the JSON, the change request and the check that fails on opened routes. An entry SHALL hold for that route and that change of guards only, until it is withdrawn. A file that cannot be read, that gives no reason or that is a link SHALL stop the comparison.

Proof: played in a journey on the current code.

Journeys: See what my change does before I commit it.

Roles: Developer.

**Scenario — A route opened on purpose**
- *GIVEN* a route that lost its guard, accepted as a public page
- *WHEN* the change is compared in the pipeline, asked to fail on opened routes
- *THEN* the check passes and the route is listed as accepted, with the reason and who gave it

**Scenario — Another guard goes**
- *GIVEN* a route accepted when its guard was replaced by another
- *WHEN* that other guard goes too
- *THEN* the route is an alert again

<details><summary>Code and tests (17)</summary>

- code [`apply`](../../diloom/accepted.py#L104-L115)
- code [`accept`](../../diloom/accepted.py#L147-L160)
- code [`withdraw`](../../diloom/accepted.py#L163-L172)
- code [`parse`](../../diloom/accepted.py#L53-L70)
- code [`path_of`](../../diloom/accepted.py#L73-L78)
- code [`accepted_at`](../../diloom/behaviour.py#L2067-L2074)
- code [`answer`](../../diloom/behaviour.py#L2077-L2085)
- code [`_accepted_text`](../../diloom/behaviour.py#L1893-L1901)
- code [`_accepted_markdown`](../../diloom/behaviour.py#L1904-L1912)
- code [`sections`](../../diloom/behaviour.py#L2013-L2064)
- test [`AcceptedTest.test_a_route_opened_on_purpose`](../../tests/test_accepted.py#L29-L48)
- test [`AcceptedTest.test_another_change_is_an_alert_again`](../../tests/test_accepted.py#L50-L56)
- test [`AcceptedTest.test_what_is_refused`](../../tests/test_accepted.py#L58-L66)
- test [`AcceptedTest.test_a_file_written_by_hand`](../../tests/test_accepted.py#L68-L77)
- test [`AcceptedTest.test_a_file_that_leads_out_of_the_repository`](../../tests/test_accepted.py#L79-L85)
- test [`AcceptedTest.test_a_reason_is_text_in_the_change_request`](../../tests/test_accepted.py#L87-L90)
- test [`BehaviourOdooTest.test_a_right_widened_on_purpose`](../../tests/test_behaviour.py#L1260-L1271)

</details>

## A guard is read where it is called
<a id="reviewbehaviour021"></a>

`review.behaviour.021` · confirmed · up to date · readers

The system SHALL read as the guard of a route the function of the project that its code always calls first, named for asking (`require_operation(caller, ...)`) and plainly turning someone away, and for a Next.js route the guard asked for by a function imported from another file of the project that turns someone away; one that only reads who calls, one of a package, one that gets the token it sends to another service and a check that does not speak of who calls (`ensureTable()`) SHALL NOT be read as one. When a guard read there goes, the route SHALL be listed to check. Of two Django functions of one name, the one of the module the address names SHALL be read.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — The check of every route is moved to one function**
- *GIVEN* Next.js routes that each asked for the session
- *WHEN* they all call `authorize(request)` of another file, which answers 401 without a session
- *THEN* none of them is listed as open, nor to check

<details><summary>Code and tests (10)</summary>

- code [`asks_first`](../../diloom/behaviour.py#L406-L426)
- code [`asked_elsewhere`](../../diloom/behaviour.py#L1192-L1212)
- code [`imported`](../../diloom/behaviour.py#L1178-L1189)
- code [`asks`](../../diloom/behaviour.py#L1215-L1221)
- code [`_Code.resolve`](../../diloom/django_profile.py#L662-L685)
- test [`BehaviourUnsureTest.test_a_guard_called_first_in_the_code`](../../tests/test_behaviour.py#L553-L570)
- test [`BehaviourUnsureTest.test_a_session_that_is_authenticated_is_a_guard`](../../tests/test_behaviour.py#L572-L578)
- test [`BehaviourUnsureTest.test_a_next_guard_in_a_function_of_another_file`](../../tests/test_behaviour.py#L580-L604)
- test [`BehaviourUnsureTest.test_a_next_check_that_is_not_about_who_calls`](../../tests/test_behaviour.py#L664-L671)
- test [`BehaviourDjangoTest.test_two_functions_of_one_name`](../../tests/test_behaviour.py#L1009-L1018)

</details>

## A guard that lets a visitor in
<a id="reviewbehaviour022"></a>

`review.behaviour.022` · confirmed · up to date · readers

When the guards left on a FastAPI or Flask route all let in the one they do not know, the system SHALL treat the route as one that lost every guard, name what is left and say that it lets a visitor in; the other readings of `review.behaviour.015` SHALL still make it a question. A guard lets a visitor in when it is named so (`get_optional_user`), when it is a function of the project that may return nothing and turns nobody away, or a security scheme made with `auto_error=False`. A route whose guards let a visitor in before as well SHALL NOT be said open.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Signing in becomes optional**
- *GIVEN* a route that asks for `get_current_user`, which answers 401 to a visitor
- *WHEN* it asks for `get_optional_user` instead
- *THEN* it is listed among the routes that lost every guard, with "get_optional_user, which lets in a visitor it does not know"

<details><summary>Code and tests (5)</summary>

- code [`lets_in`](../../diloom/behaviour.py#L381-L391)
- code [`PythonWeb.guards`](../../diloom/behaviour.py#L555-L570)
- code [`PythonWeb.defined`](../../diloom/behaviour.py#L758-L770)
- code [`compare_routes`](../../diloom/behaviour.py#L1485-L1589)
- test [`BehaviourUnsureTest.test_a_guard_that_lets_a_visitor_in`](../../tests/test_behaviour.py#L606-L621)

</details>

## A name that says nothing of who calls
<a id="reviewbehaviour023"></a>

`review.behaviour.023` · confirmed · up to date · readers

The system SHALL NOT take for a guard what only limits how often one calls, the description of the arguments of a route, a Next.js check of a value of the request or a setting of the session (`requireStringField`, `getSessionModelId`), a Laravel middleware that is commented out, nor a function of the project whose name does not speak of who calls and that only turns away with another status than 401, 403 or 404 (`require_registry`, 503). A 404 may hide what belongs to someone else: such a function SHALL stay a guard.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A registry a route needs**
- *GIVEN* a route that asks for `verify_admin_token`
- *WHEN* it also asks for `require_registry`, which answers 503 when there is none
- *THEN* the route is not said to be guarded differently

<details><summary>Code and tests (7)</summary>

- code [`answers_otherwise`](../../diloom/behaviour.py#L394-L400)
- code [`guards_of`](../../diloom/behaviour.py#L209-L220)
- code [`asks`](../../diloom/behaviour.py#L1215-L1221)
- code [`laravel_routes`](../../diloom/behaviour.py#L1100-L1143)
- test [`BehaviourUnsureTest.test_a_name_that_says_nothing_of_who_calls`](../../tests/test_behaviour.py#L623-L634)
- test [`BehaviourUnsureTest.test_a_next_value_is_no_guard`](../../tests/test_behaviour.py#L655-L662)
- test [`BehaviourUnsureTest.test_a_laravel_middleware_in_a_comment`](../../tests/test_behaviour.py#L648-L653)

</details>

## What runs before every route
<a id="reviewbehaviour024"></a>

`review.behaviour.024` · confirmed · up to date · readers

When a FastAPI or Flask application puts before all its routes a function or a middleware of the project that answers 401 or 403, the system SHALL NOT say of a new route that no guard was found: it SHALL name what runs before it. A route that loses its own guard there SHALL be listed to check.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A new route behind a middleware**
- *GIVEN* an application with `add_middleware(TokenGate)`, which answers 401 without a token
- *WHEN* a route is added with no guard of its own
- *THEN* the line says "no guard of its own (TokenGate runs before every route)"

<details><summary>Code and tests (4)</summary>

- code [`PythonWeb.everywhere`](../../diloom/behaviour.py#L500-L514)
- code [`compare_routes`](../../diloom/behaviour.py#L1485-L1589)
- code [`why_unsure`](../../diloom/behaviour.py#L1438-L1477)
- test [`BehaviourUnsureTest.test_what_runs_before_every_route`](../../tests/test_behaviour.py#L636-L646)

</details>


---

<!-- sources: cap.review.behaviour, review.behaviour.001, review.behaviour.002, review.behaviour.003, review.behaviour.004, review.behaviour.005, review.behaviour.006, review.behaviour.007, review.behaviour.008, review.behaviour.009, review.behaviour.010, review.behaviour.011, review.behaviour.012, review.behaviour.013, review.behaviour.014, review.behaviour.015, review.behaviour.016, review.behaviour.017, review.behaviour.018, review.behaviour.019, review.behaviour.020, review.behaviour.021, review.behaviour.022, review.behaviour.023, review.behaviour.024 -->
_Generated from the specification graph (version 29fd5dfc8ff3, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
