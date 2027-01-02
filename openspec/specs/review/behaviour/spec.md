---
id: cap.review.behaviour
type: capability
module: review
title: "A change read in behaviours, not in lines"
description: "One command, run in any repository of a supported framework, says what a change does to the product: the routes it opens, closes or guards differently and the declared rules it adds, drops or rewords. No specs, no configuration, no model."
status: draft
scope:
  in: ["comparing two revisions, or a revision and the working copy", "routes and what guards them, declared rules", "text for a terminal, Markdown for a change request, JSON for a script", "a check that fails when a route loses its guards"]
  out: ["saying that a change is right or wrong, or that a route is vulnerable", "checks written inside the code of a handler", "a guarantee that every way of declaring a route or a guard is read", "running the code read"]
---
# A change read in behaviours, not in lines

## Purpose

Agents write more code than anyone reads. A reviewer faces a thousand changed
lines, and the one that matters, a route an administrator alone could call and
any user now can, looks like the others. The frameworks declare who may call
what: reading it before and after a change says what the change does, in a few
lines, without asking a model and without having written a single spec.

## Requirements

### Requirement: A change is said in routes and guards
`review.behaviour.001` · **confirmed** · diff

When a developer compares two revisions of a repository, the system SHALL list the routes that lost every guard, whose guards changed, that gained a first guard, that are new, that are gone and that answer another path or verb, each with its verb, full path and file, the routes one same change touches told together, without a configuration, a spec or a model.

- Code: `diloom/behaviour.py::compare_routes`, `diloom/behaviour.py::routes`, `diloom/behaviour.py::_shown`, `diloom/behaviour.py::grouped`, `diloom/behaviour.py::aligned`
- Tests: `tests/test_behaviour.py::BehaviourDiffTest.test_a_guard_replaced`, `tests/test_behaviour.py::BehaviourDiffTest.test_opened_closed_added_gone_moved`, `tests/test_behaviour.py::BehaviourDiffTest.test_lines_change_behaviours_do_not`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_file_moved_and_an_application_mounted`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_django_view_opened_and_a_rule_dropped`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_guard_renamed_everywhere_is_one_line`, `tests/test_behaviour.py::BehaviourDiffTest.test_two_services_with_the_same_path`, `tests/test_behaviour.py::BehaviourOdooTest.test_verbs_that_change`
- Roles: `role.developer`

#### Scenario: A guard replaced
- **GIVEN** a route that asked for an administrator
- **WHEN** a commit makes it ask for any signed-in user and the two revisions are compared
- **THEN** the route is listed with the guard it had and the guard it has

#### Scenario: Lines change, behaviours do not
- **WHEN** a commit renames variables and moves functions inside a file
- **THEN** no behaviour is said to change

### Requirement: What is not known is not claimed
`review.behaviour.002` · **confirmed** · diff

The system SHALL leave out of the guards what only opens a database session, limits a rate or prepares a request, SHALL say of a new route without guard that none was found, only when other routes of its file show theirs, SHALL ask whether what replaces a known guard is one when it does not know it, SHALL say when no route could be read or when most went at once, and SHALL say that checks written inside handlers are not read.

- Code: `diloom/behaviour.py::guards_of`, `diloom/behaviour.py::wraps_of`, `diloom/behaviour.py::checks_inside`, `diloom/behaviour.py::compare_routes`, `diloom/behaviour.py::mostly_gone`, `diloom/behaviour.py::headline`
- Tests: `tests/test_behaviour.py::BehaviourDiffTest.test_a_database_session_replaced`, `tests/test_behaviour.py::BehaviourDiffTest.test_no_guard_found_is_said_only_beside_guards`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_guard_replaced_by_something_unknown`, `tests/test_behaviour.py::BehaviourDiffTest.test_routes_that_cannot_be_read_are_said`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_server_written_again_elsewhere`, `tests/test_behaviour.py::BehaviourDjangoTest.test_permissions_added_to_the_defaults`, `tests/test_behaviour.py::BehaviourDjangoTest.test_rights_moved_to_a_middleware_of_the_project`
- Roles: `role.developer`

#### Scenario: A database session replaced
- **WHEN** a route takes its database session from another dependency
- **THEN** its guards are said unchanged

#### Scenario: A guard replaced by something unknown
- **GIVEN** a route behind a known guard
- **WHEN** a commit puts it behind a decorator of the project instead
- **THEN** the route is listed as guarded differently, with the question whether that decorator is a guard, and not as open

#### Scenario: A server written again elsewhere
- **WHEN** a change leaves no route that can be read
- **THEN** the comparison says that they are gone or served by something it does not read

#### Scenario: Guards kept elsewhere
- **GIVEN** a file none of whose routes shows a guard
- **WHEN** a route is added to it
- **THEN** the route is listed as new, without a remark on its guards

### Requirement: Guards are followed to where they are written
`review.behaviour.003` · **confirmed** · readers

The system SHALL read for a FastAPI or Flask route the guards of its parameters, of its decorators, of its class, of its router and of the call that includes the router, an annotated alias imported from another file, by its name or through its module, a list of dependencies kept in a constant, routers included one after the other in a loop over a list written in the file, and a guard asked for by another dependency or by the function a dependency returns included, what Flask runs before every route of a blueprint or of the application, written inside the function that makes the application too, and its path with the prefixes of both; SHALL read the class views of Flask extensions and the rules added by `add_url_rule`, the handlers a Next.js file exports from a call or from elsewhere, and the prefixes and guards of Laravel groups and Django patterns wherever the framework lets them be written, a module of patterns included by name among them; a permission written with a type annotation, or left to the defaults of a settings module of any name, SHALL be read as the same guard, and so SHALL a decorator written on the `dispatch` of a Django view or of its parent. A Laravel resource written in several parts SHALL be compared action by action, a comment SHALL NOT be read as a guard, and a Next.js handler exported from a relative path SHALL be read in the file that path names, one given by a constant (`export const GET = handler`) in the function of that name, and a guard in a function of the same file that the handler calls SHALL be read as its own.

- Code: `diloom/behaviour.py::PythonWeb`, `diloom/behaviour.py::PythonWeb.rules`, `diloom/behaviour.py::next_routes`, `diloom/behaviour.py::own_functions`, `diloom/behaviour.py::reached`, `diloom/behaviour.py::laravel_routes`, `diloom/behaviour.py::route_files`, `diloom/behaviour.py::middleware_groups`, `diloom/behaviour.py::django_routes`
- Tests: `tests/test_behaviour.py::BehaviourDiffTest.test_a_guard_on_the_router`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_guard_behind_a_dependency`, `tests/test_behaviour.py::BehaviourDiffTest.test_flask_resources`, `tests/test_behaviour.py::BehaviourDiffTest.test_flask_appbuilder`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_router_written_other_ways`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_next_handlers_made_by_a_call`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_the_prefix_the_application_gives_its_api`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_a_group_written_as_an_array`, `tests/test_behaviour.py::BehaviourDjangoTest.test_patterns_of_other_modules_and_a_guard_named_for_a_verb`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_a_guard_given_where_the_file_is_loaded`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_the_groups_of_laravel_11`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_routes_kept_by_a_package`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_dispatch_guarded_by_the_parent`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_login_moved_from_a_middleware_to_a_mixin`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_path_built_by_format_and_a_decorator_of_the_project`, `tests/test_behaviour.py::BehaviourDiffTest.test_flask_decorators`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_file_moved_and_an_application_mounted`, `tests/test_behaviour.py::BehaviourDiffTest.test_flask_url_rules`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_shared_dependency_is_followed`, `tests/test_behaviour.py::BehaviourUnsureTest.test_what_flask_asks_for_before_every_route`, `tests/test_behaviour.py::BehaviourUnsureTest.test_dependencies_of_the_project_own_class`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_routes_of_the_router_given_to_a_group`, `tests/test_behaviour.py::BehaviourDiffTest.test_a_service_is_not_a_guard`, `tests/test_behaviour.py::BehaviourDjangoTest.test_modules_of_patterns_included_by_name`, `tests/test_behaviour.py::BehaviourDiffTest.test_an_application_beside_its_requirements`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_permission_annotated_or_left_to_the_defaults`, `tests/test_behaviour.py::BehaviourDjangoTest.test_the_permissions_of_the_other_actions`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_shared_dependency_named_through_its_module`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_comment_is_no_guard`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_dispatch_guarded_in_the_class`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_a_resource_written_in_several_parts`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_a_handler_exported_from_the_folder_beside`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_guard_given_by_a_function_or_a_constant`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_handler_named_by_a_constant`, `tests/test_behaviour.py::BehaviourUnsureTest.test_what_flask_asks_for_inside_the_factory`, `tests/test_behaviour.py::BehaviourUnsureTest.test_what_a_blueprint_asks_for_before_the_whole_application`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_guard_in_a_function_of_the_same_file`, `tests/test_behaviour.py::BehaviourUnsureTest.test_routers_included_in_a_loop`, `tests/test_behaviour.py::BehaviourUnsureTest.test_laravel_routes_in_the_list_of_a_group`
- Roles: `role.developer`

#### Scenario: A guard on the router
- **GIVEN** a router included with a prefix and a dependency asking for an administrator
- **WHEN** its routes are read
- **THEN** each has the full path and that guard

### Requirement: The declared rules that change
`review.behaviour.004` · **confirmed** · diff

The system SHALL list the rules declared by the framework that a change adds, drops or rewords: validation rules and schedules in Laravel, constraints in Django, access rights, constraints and schedules in Odoo.

- Code: `diloom/behaviour.py::rules`, `diloom/behaviour.py::rule_text`, `diloom/behaviour.py::compare_rules`
- Tests: `tests/test_behaviour.py::BehaviourLaravelNextTest.test_a_validation_loosened_and_two_applications`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_django_view_opened_and_a_rule_dropped`, `tests/test_behaviour.py::BehaviourOdooTest.test_odoo_rights_and_controllers`
- Roles: `role.developer`

#### Scenario: A validation loosened
- **WHEN** a commit removes the maximum length of a field of a form request
- **THEN** the rule is listed as it was and as it is

### Requirement: What the agent just changed
`review.behaviour.005` · **confirmed** · diff

When no revision is given, the system SHALL compare the working copy, new files included, with the point where the branch left the default branch, and SHALL change nothing in the repository nor run any of its code.

- Code: `diloom/behaviour.py::compare`, `diloom/behaviour.py::default_base`, `diloom/behaviour.py::copy_tree`, `diloom/behaviour.py::write_tree`
- Tests: `tests/test_behaviour.py::BehaviourDiffTest.test_before_a_commit`, `tests/test_behaviour.py::BehaviourDiffTest.test_what_cannot_be_compared_is_said`
- Roles: `role.developer`

#### Scenario: Before a commit
- **GIVEN** a new file with a route, not added to git
- **WHEN** the developer runs the command without argument
- **THEN** the route is listed as new

### Requirement: The change request says it
`review.behaviour.006` · **confirmed** · change request

The system SHALL write the comparison as Markdown for a change request, text from the code never interpreted as markup, SHALL write JSON for a script, and SHALL fail only when asked to and a route lost its guards.

- Code: `diloom/behaviour.py::markdown`, `diloom/behaviour.py::code`, `diloom/behaviour.py::main`
- Tests: `tests/test_behaviour.py::BehaviourDiffTest.test_a_check_that_fails`, `tests/test_behaviour.py::BehaviourDiffTest.test_text_of_the_code_is_never_markup`, `tests/test_behaviour.py::BehaviourDiffTest.test_the_comment_on_the_change_request`
- Roles: `role.developer`

#### Scenario: A check that fails
- **GIVEN** a change that removes the only guard of a route
- **WHEN** the comparison runs with the option to fail on an opened route
- **THEN** the command ends with an error, and without the option it does not

### Requirement: A product told release by release
`review.behaviour.007` · **confirmed** · story

The system SHALL compare each release tag with the one before, one per minor version when they are many, and SHALL write one HTML page that loads nothing from elsewhere: the routes served at each release, what they newly serve or no longer serve, the guards and the declared rules that changed. It SHALL leave out, and name, the first and last releases whose routes cannot be read.

- Code: `diloom/story.py::releases`, `diloom/story.py::build`, `diloom/story.py::page`
- Tests: `tests/test_story.py::StoryTest.test_each_release_against_the_one_before`, `tests/test_story.py::StoryTest.test_the_page_stands_alone`, `tests/test_story.py::StoryTest.test_one_release_per_minor_version`, `tests/test_story.py::StoryTest.test_a_repository_without_releases`, `tests/test_story.py::StoryTest.test_releases_that_cannot_be_read_are_left_out`
- Roles: `role.developer`

#### Scenario: A guard and a feature
- **GIVEN** three releases, the second changing the guard of a route and the third adding gift cards
- **WHEN** the story is written
- **THEN** the page shows the guard under the second release and gift cards, as new, under the third

### Requirement: A route opened by an extension
`review.behaviour.008` · **confirmed** · readers

The system SHALL read an Odoo route as the addons that extend its controller serve it, every addon of the repository taken as installed: what an extension does not state is kept, the extension that lets anybody in counts and is the file shown, and a route written outside the repository is named by its handler when an extension opens it.

- Code: `diloom/behaviour_odoo.py::routes`, `diloom/behaviour_odoo.py::controllers`
- Tests: `tests/test_behaviour.py::BehaviourOdooTest.test_a_route_opened_by_an_extension`, `tests/test_behaviour.py::BehaviourOdooTest.test_an_extension_that_repeats_the_path`, `tests/test_behaviour.py::BehaviourOdooTest.test_a_route_of_odoo_itself_opened`
- Roles: `role.developer`

#### Scenario: Opened without a path
- **GIVEN** a route for signed-in users
- **WHEN** another addon extends its controller and says, without repeating the path, that anybody may call it
- **THEN** the route is listed as having lost every guard, with the file of the extension

### Requirement: Access that lets more people in
`review.behaviour.009` · **confirmed** · diff

The system SHALL tell apart, before the other rules, the Odoo access rights a change gives to everyone, employees, portal users or visitors who had none, the operations a group gains and the record rules that no longer limit a group, compared over all the addons; it SHALL leave out the models the change creates and SHALL show a condition replaced by another without saying it is wider.

- Code: `diloom/behaviour_odoo.py::widened`, `diloom/behaviour_odoo.py::rights`, `diloom/behaviour.py::compare_rules`, `diloom/behaviour.py::odoo_access`
- Tests: `tests/test_behaviour.py::BehaviourOdooTest.test_more_people_let_in`, `tests/test_behaviour.py::BehaviourOdooTest.test_a_condition_replaced_is_not_said_wider`, `tests/test_behaviour.py::BehaviourOdooTest.test_odoo_rights_and_controllers`
- Roles: `role.developer`

#### Scenario: Every employee instead of a group
- **GIVEN** records a group alone may read, each member their own
- **WHEN** a change gives the right to every employee and drops the record rule
- **THEN** both are listed as access widened, with what they replace

#### Scenario: A condition replaced
- **WHEN** a record rule changes its condition for another one
- **THEN** the rule is listed as reworded, not as access widened

### Requirement: A model renamed is one line
`review.behaviour.010` · **confirmed** · diff

When a change renames an Odoo model, the system SHALL say it in one line, SHALL leave out the rules that say the same thing under the new name, and SHALL still list the rules that changed otherwise.

- Code: `diloom/behaviour_odoo.py::renames`, `diloom/behaviour_odoo.py::rename`, `diloom/behaviour.py::compare_rules`
- Tests: `tests/test_behaviour.py::BehaviourOdooTest.test_a_model_renamed`
- Roles: `role.developer`

#### Scenario: Only the name changes
- **WHEN** a commit renames a model with its access rights and constraints
- **THEN** the comparison shows the old and the new name and no other rule

### Requirement: The fields a route answers
`review.behaviour.011` · **confirmed** · responses

The system SHALL list, for the routes of a FastAPI application that declare a response model, the fields that go, change type, may now be null or are added, each once with the routes that answer it, through lists, generic models, parent classes and imports; a model renamed or moved with the same fields SHALL change nothing.

- Code: `diloom/behaviour_answers.py::Answers.read`, `diloom/behaviour_answers.py::Answers.members`, `diloom/behaviour_answers.py::compare`, `diloom/behaviour_answers.py::together`
- Tests: `tests/test_behaviour.py::BehaviourAnswersTest.test_a_field_gone_wherever_the_model_is_answered`, `tests/test_behaviour.py::BehaviourAnswersTest.test_models_written_another_way`, `tests/test_behaviour.py::BehaviourAnswersTest.test_many_fields_are_one_line`
- Roles: `role.developer`

#### Scenario: A field removed from a shared model
- **GIVEN** a model three routes answer
- **WHEN** a commit removes one of its fields
- **THEN** the field is listed as gone, once, with the three routes

### Requirement: The statuses a route answers
`review.behaviour.012` · **confirmed** · responses

The system SHALL say when the status of a success of a FastAPI route changes and which errors its handler, or a function it calls directly, newly writes; it SHALL say that an error went only when all the calls of the handler can be followed as before, and SHALL say nothing of the fields of a response that declares none.

- Code: `diloom/behaviour_answers.py::Answers.of`, `diloom/behaviour_answers.py::Answers.errors`, `diloom/behaviour_answers.py::differences`
- Tests: `tests/test_behaviour.py::BehaviourAnswersTest.test_statuses`, `tests/test_behaviour.py::BehaviourAnswersTest.test_what_is_not_declared_is_not_said`
- Roles: `role.developer`

#### Scenario: A failure that says so
- **GIVEN** a route that answered 200 whatever happened
- **WHEN** a commit makes it answer 500 when its work fails
- **THEN** the route is listed as one that may now answer 500

### Requirement: The same words for a view
`review.behaviour.013` · **confirmed** · diff

The system SHALL give, in the JSON of the comparison, the headline, the note on what is not read, the folder the files are relative to and the sections of the text in its order, each line with its label, its detail, its file and line and the routes it groups, so that an editor shows them without wording anything itself.

- Code: `diloom/behaviour.py::sections`, `diloom/behaviour.py::main`
- Tests: `tests/test_behaviour.py::BehaviourDiffTest.test_the_same_words_for_a_view`, `tests/test_behaviour.py::BehaviourDiffTest.test_routes_grouped_for_a_view`
- Roles: `role.developer`

#### Scenario: A guard renamed over many routes
- **GIVEN** a change that touches the guard of six routes the same way
- **WHEN** the comparison is asked in JSON
- **THEN** one line says six routes and holds each of them

### Requirement: What could not be read is said
`review.behaviour.014` · **confirmed** · readers

When files of a project declare routes the system cannot read (Django patterns nothing it reads includes, a list of patterns made by code, a FastAPI or Flask router filled by a function of the project, a Laravel file of routes that gives none), tests left out, the system SHALL say in the headline how many and name the first three, and give them all in the JSON (`unread`), so that its silence on their routes does not pass for an answer; it SHALL NOT show the warnings Python raises on the code it reads. When a file is missing from a partial clone, it SHALL stop and name it.

- Code: `diloom/behaviour.py::headline`, `diloom/behaviour.py::routes`, `diloom/behaviour.py::files_at`, `diloom/django_profile.py::_Code.unreached`, `diloom/behaviour.py::PythonWeb.declares`, `diloom/behaviour.py::laravel_routes`
- Tests: `tests/test_behaviour.py::BehaviourDjangoTest.test_patterns_nothing_includes`, `tests/test_behaviour.py::BehaviourDjangoTest.test_the_warnings_of_the_code_read_are_not_shown`, `tests/test_behaviour.py::BehaviourPartialCloneTest.test_a_file_missing_from_a_partial_clone`, `tests/test_behaviour.py::BehaviourDjangoTest.test_patterns_made_by_a_function`, `tests/test_behaviour.py::BehaviourDiffTest.test_routes_registered_by_a_function_of_the_project`
- Roles: `role.developer`

#### Scenario: Patterns added by a plugin
- **GIVEN** a Django project whose plugin registers its own file of patterns at run time
- **WHEN** a change is compared
- **THEN** the headline says that the routes of this file are not compared, and names it

### Requirement: A guard gone is a question when another reading holds
`review.behaviour.015` · **confirmed** · diff

When a route shows no guard any more, the system SHALL say that it lost every guard only when nothing suggests another reading; otherwise it SHALL list it apart, to check, with the reason: a dependency it cannot follow, a check in the code of the handler or in a function of the project the handler calls, a guard that did not say who may call (a trap for robots, an address to confirm, a table that must exist), a Next.js handler that now calls another function, a Laravel route moved to another file, a guard that came with the whole file of routes, a route one calls before signing in (not a webhook, which a machine calls), a route that now only refuses or sends elsewhere (by itself, by a function of the project, by a Django redirect view or by its Laravel controller), a Laravel controller that checks who calls or asks for a guard in its constructor, a view that only hands its request to something diloom cannot follow, another function that answers at the address while the guarded one is still guarded at another, a permission of the project that only looked at an object where there is none, or the same guard gone from five routes of an application or more. Such a route SHALL NOT fail the check asked to fail on opened routes.

- Code: `diloom/behaviour.py::why_unsure`, `diloom/behaviour.py::compare_routes`, `diloom/behaviour.py::hands_over`, `diloom/behaviour.py::refuses`, `diloom/behaviour.py::turns_away`, `diloom/behaviour.py::passes_on`, `diloom/behaviour.py::laravel_actions`, `diloom/behaviour.py::PythonWeb.unread`
- Tests: `tests/test_behaviour.py::BehaviourUnsureTest.test_a_dependency_that_cannot_be_followed`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_function_named_after_who_calls`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_handler_that_calls_something_new`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_laravel_route_moved_to_another_file`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_handler_that_checks_or_hands_over`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_guard_called_by_hand`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_guard_that_does_not_say_who_calls`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_route_one_calls_before_signing_in`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_webhook_that_checks_nothing_any_more`, `tests/test_behaviour.py::BehaviourUnsureTest.test_the_same_guard_gone_from_many_routes`, `tests/test_behaviour.py::BehaviourUnsureTest.test_one_guard_shared_by_routes_guarded_differently`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_route_made_by_the_project`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_handler_that_authenticates_itself`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_route_that_only_sends_elsewhere`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_route_that_is_gone`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_permission_that_only_looks_at_the_object`, `tests/test_behaviour.py::BehaviourDjangoTest.test_another_view_at_the_same_address`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_handler_that_asks_to_sign_in`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_route_that_says_it_is_gone`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_route_that_only_redirects`, `tests/test_behaviour.py::BehaviourDjangoTest.test_a_view_that_redirects_or_hands_over`, `tests/test_behaviour.py::BehaviourLaravelNextTest.test_what_the_controller_does_when_the_route_asks_nothing`
- Roles: `role.developer`

#### Scenario: The handler takes over
- **GIVEN** a route behind a decorator that asks for an employee
- **WHEN** a commit removes the decorator and the view checks the permission itself
- **THEN** the route is listed under what to check, with "its own code checks", and not among the routes that lost every guard

### Requirement: The routes of a Spring application
`review.behaviour.016` · **confirmed** · readers

In an application whose Maven or Gradle build speaks of Spring, the system SHALL read the routes of the controllers written in Java, the path of the class before that of the method, constants, several paths and several verbs followed, a mapping written on an interface or a parent class of the repository included, clients of other services left out; and as their guards the annotations that ask for a right, on the method before those of its class, a project's own annotation that carries one included. The names of these annotations SHALL be data, in `packs/spring.routes.yml`. Routes made by code (`RouterFunction`) SHALL be said not to be read.

- Code: `diloom/behaviour_spring.py::Spring.routes`, `diloom/behaviour_spring.py::Spring.strings`, `diloom/behaviour_spring.py::routes`, `diloom/behaviour_spring.py::detect`, `diloom/behaviour.py::spring_routes`
- Tests: `tests/test_behaviour_spring.py::SpringTest.test_paths_and_verbs`, `tests/test_behaviour_spring.py::SpringTest.test_annotations`, `tests/test_behaviour_spring.py::SpringTest.test_written_on_an_interface_or_a_parent`
- Roles: `role.developer`

#### Scenario: A mapping on the interface
- **GIVEN** a controller that implements an interface of the repository, where the paths are written
- **WHEN** its routes are read
- **THEN** each has the path of the interface and the file of the controller

### Requirement: The security rules of a Spring application
`review.behaviour.017` · **confirmed** · readers

The system SHALL give a Spring route the rule of the `SecurityFilterChain` that answers for it: the first whose verb and paths take it, in the chains of its module or, when it has none, of the modules it uses, the scope and the order of each chain respected. A rule written under a condition, or for paths it cannot work out, SHALL be taken neither for a guard nor for an opening; nor SHALL rules given to a function the repository does not hold, named as not read. Filters and interceptors of the project SHALL not be read as guards; an interceptor whose name speaks of who calls, or a filter of Sa-Token that checks, SHALL be kept as what stands before the routes its paths take, paths it cannot work out taken for all.

- Code: `diloom/behaviour_spring.py::Spring.rule`, `diloom/behaviour_spring.py::takes`, `diloom/behaviour_spring.py::Spring._handed`, `diloom/behaviour_spring.py::Spring._stand`, `diloom/behaviour_spring.py::Spring._before`
- Tests: `tests/test_behaviour_spring.py::SpringTest.test_the_rules_of_the_application`, `tests/test_behaviour_spring.py::SpringTest.test_a_rule_under_a_condition`, `tests/test_behaviour_spring.py::SpringTest.test_the_chain_of_its_module`, `tests/test_behaviour_spring.py::SpringTest.test_patterns`, `tests/test_behaviour_spring.py::SpringTest.test_rules_written_by_another_function`, `tests/test_behaviour_spring.py::SpringTest.test_what_stands_before_a_route`
- Roles: `role.developer`

#### Scenario: Open before closed
- **GIVEN** rules that open `/api/public/**`, then ask to be signed in for everything else
- **WHEN** the routes are read
- **THEN** `/api/public/news` is public and `/api/orders` asks to be signed in

### Requirement: Spring is read on trial
`review.behaviour.018` · **confirmed** · diff

Until enough real changes have been judged, the system SHALL list a Spring route that shows no guard any more under what to check, never among the routes that lost every guard; one whose address is in an interface the repository does not hold SHALL be compared under the name of that interface and method, while the methods of a parent class it does not hold SHALL not be taken for routes. The question SHALL name the interceptor that still stands before the route, or the manager of the project that decided who could call it. Without the parser of Java, it SHALL name the files whose routes it did not read and give the command that downloads it.

- Code: `diloom/behaviour.py::why_unsure`, `diloom/behaviour.py::headline`
- Tests: `tests/test_behaviour_spring.py::SpringDiffTest.test_a_guard_gone_is_to_check`, `tests/test_behaviour_spring.py::SpringDiffTest.test_an_interface_made_by_a_tool`, `tests/test_behaviour_spring.py::SpringDiffTest.test_without_the_parser`, `tests/test_behaviour_spring.py::SpringDiffTest.test_what_may_still_guard_it`
- Roles: `role.developer`

#### Scenario: An annotation removed
- **GIVEN** a route behind `@PreAuthorize`
- **WHEN** the annotation is removed
- **THEN** the route is under what to check, with its guard before and the reason

### Requirement: Nothing changed is said in three words
`review.behaviour.019` · **confirmed** · diff

When no file differs from the version compared with, the system SHALL say only that nothing has changed yet, and nothing of what it could not read.

- Code: `diloom/behaviour.py::headline`
- Tests: `tests/test_behaviour.py::NothingChanged.test_nothing_else_is_said`
- Roles: `role.developer`

#### Scenario: A branch just started
- **GIVEN** a Next.js application none of whose routes can be read, and no file changed
- **WHEN** the developer compares
- **THEN** the answer is "Nothing has changed yet."

### Requirement: An alert that is meant
`review.behaviour.020` · **confirmed** · diff

When a person accepts an alert of the working copy (a route that lost every guard, one to check, one guarded differently, an access right widened) and says why, the system SHALL keep it in `.diloom-accepted.yml` with the reason, their name and the date; from then on it SHALL list that alert apart, with its reason, and count it no more, in the terminal, the JSON, the change request and the check that fails on opened routes. An entry SHALL hold for that route and that change of guards only, until it is withdrawn. A file that cannot be read, that gives no reason or that is a link SHALL stop the comparison.

- Code: `diloom/accepted.py::apply`, `diloom/accepted.py::accept`, `diloom/accepted.py::withdraw`, `diloom/accepted.py::parse`, `diloom/accepted.py::path_of`, `diloom/behaviour.py::accepted_at`, `diloom/behaviour.py::answer`, `diloom/behaviour.py::_accepted_text`, `diloom/behaviour.py::_accepted_markdown`, `diloom/behaviour.py::sections`
- Tests: `tests/test_accepted.py::AcceptedTest.test_a_route_opened_on_purpose`, `tests/test_accepted.py::AcceptedTest.test_another_change_is_an_alert_again`, `tests/test_accepted.py::AcceptedTest.test_what_is_refused`, `tests/test_accepted.py::AcceptedTest.test_a_file_written_by_hand`, `tests/test_accepted.py::AcceptedTest.test_a_file_that_leads_out_of_the_repository`, `tests/test_accepted.py::AcceptedTest.test_a_reason_is_text_in_the_change_request`, `tests/test_behaviour.py::BehaviourOdooTest.test_a_right_widened_on_purpose`
- Roles: `role.developer`

#### Scenario: A route opened on purpose
- **GIVEN** a route that lost its guard, accepted as a public page
- **WHEN** the change is compared in the pipeline, asked to fail on opened routes
- **THEN** the check passes and the route is listed as accepted, with the reason and who gave it

#### Scenario: Another guard goes
- **GIVEN** a route accepted when its guard was replaced by another
- **WHEN** that other guard goes too
- **THEN** the route is an alert again

### Requirement: A guard is read where it is called
`review.behaviour.021` · **confirmed** · readers

The system SHALL read as the guard of a route the function of the project that its code always calls first, named for asking (`require_operation(caller, ...)`) and plainly turning someone away, and for a Next.js route the guard asked for by a function imported from another file of the project that turns someone away; one that only reads who calls, one of a package, one that gets the token it sends to another service and a check that does not speak of who calls (`ensureTable()`) SHALL NOT be read as one. When a guard read there goes, the route SHALL be listed to check. Of two Django functions of one name, the one of the module the address names SHALL be read.

- Code: `diloom/behaviour.py::asks_first`, `diloom/behaviour.py::asked_elsewhere`, `diloom/behaviour.py::imported`, `diloom/behaviour.py::asks`, `diloom/django_profile.py::_Code.resolve`
- Tests: `tests/test_behaviour.py::BehaviourUnsureTest.test_a_guard_called_first_in_the_code`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_session_that_is_authenticated_is_a_guard`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_guard_in_a_function_of_another_file`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_check_that_is_not_about_who_calls`, `tests/test_behaviour.py::BehaviourDjangoTest.test_two_functions_of_one_name`
- Roles: `role.developer`

#### Scenario: The check of every route is moved to one function
- **GIVEN** Next.js routes that each asked for the session
- **WHEN** they all call `authorize(request)` of another file, which answers 401 without a session
- **THEN** none of them is listed as open, nor to check

### Requirement: A guard that lets a visitor in
`review.behaviour.022` · **confirmed** · readers

When the guards left on a FastAPI or Flask route all let in the one they do not know, the system SHALL treat the route as one that lost every guard, name what is left and say that it lets a visitor in; the other readings of `review.behaviour.015` SHALL still make it a question. A guard lets a visitor in when it is named so (`get_optional_user`), when it is a function of the project that may return nothing and turns nobody away, or a security scheme made with `auto_error=False`. A route whose guards let a visitor in before as well SHALL NOT be said open.

- Code: `diloom/behaviour.py::lets_in`, `diloom/behaviour.py::PythonWeb.guards`, `diloom/behaviour.py::PythonWeb.defined`, `diloom/behaviour.py::compare_routes`
- Tests: `tests/test_behaviour.py::BehaviourUnsureTest.test_a_guard_that_lets_a_visitor_in`
- Roles: `role.developer`

#### Scenario: Signing in becomes optional
- **GIVEN** a route that asks for `get_current_user`, which answers 401 to a visitor
- **WHEN** it asks for `get_optional_user` instead
- **THEN** it is listed among the routes that lost every guard, with "get_optional_user, which lets in a visitor it does not know"

### Requirement: A name that says nothing of who calls
`review.behaviour.023` · **confirmed** · readers

The system SHALL NOT take for a guard what only limits how often one calls, the description of the arguments of a route, a Next.js check of a value of the request or a setting of the session (`requireStringField`, `getSessionModelId`), a Laravel middleware that is commented out, nor a function of the project whose name does not speak of who calls and that only turns away with another status than 401, 403 or 404 (`require_registry`, 503). A 404 may hide what belongs to someone else: such a function SHALL stay a guard.

- Code: `diloom/behaviour.py::answers_otherwise`, `diloom/behaviour.py::guards_of`, `diloom/behaviour.py::asks`, `diloom/behaviour.py::laravel_routes`
- Tests: `tests/test_behaviour.py::BehaviourUnsureTest.test_a_name_that_says_nothing_of_who_calls`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_next_value_is_no_guard`, `tests/test_behaviour.py::BehaviourUnsureTest.test_a_laravel_middleware_in_a_comment`
- Roles: `role.developer`

#### Scenario: A registry a route needs
- **GIVEN** a route that asks for `verify_admin_token`
- **WHEN** it also asks for `require_registry`, which answers 503 when there is none
- **THEN** the route is not said to be guarded differently

### Requirement: What runs before every route
`review.behaviour.024` · **confirmed** · readers

When a FastAPI or Flask application puts before all its routes a function or a middleware of the project that answers 401 or 403, the system SHALL NOT say of a new route that no guard was found: it SHALL name what runs before it. A route that loses its own guard there SHALL be listed to check.

- Code: `diloom/behaviour.py::PythonWeb.everywhere`, `diloom/behaviour.py::compare_routes`, `diloom/behaviour.py::why_unsure`
- Tests: `tests/test_behaviour.py::BehaviourUnsureTest.test_what_runs_before_every_route`
- Roles: `role.developer`

#### Scenario: A new route behind a middleware
- **GIVEN** an application with `add_middleware(TokenGate)`, which answers 401 without a token
- **WHEN** a route is added with no guard of its own
- **THEN** the line says "no guard of its own (TokenGate runs before every route)"
