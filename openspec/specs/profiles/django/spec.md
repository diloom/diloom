---
id: cap.profiles.django
type: capability
module: profiles
title: "Code of a Django project read"
description: "diloom reads a Django project, its REST API and the front end that calls it, as it reads the other frameworks: units, entry points, guards, declared rules and extraction requests by function."
status: draft
scope:
  in: ["recognising a Django project", "units proposed for its apps and its front ends", "routes of urls.py and of REST routers as entry points", "permissions as guards", "rules the models declare", "front-end calls linked to the routes", "tests of the project", "extraction requests grouped by function"]
  out: ["running the project or its tests", "other Python frameworks (the fastapi profile)", "templates rendered on the server beyond their views"]
---
# Code of a Django project read

## Purpose

Many public and business applications are a Django back end, often with Django
REST framework, and a JavaScript front end in the same repository. To write their
specs, diloom must see what it sees in the other frameworks: which units the
project is made of, which routes a user reaches, who may reach them, which rules
the models enforce, and which screen calls which route. Without it, a Django
project yields units that miss its code and requests cut by file rather than by
function.

## Requirements

### Requirement: A Django project is recognised
`profiles.django.001` · **confirmed** · init

When a developer initialises a project whose code holds a Django settings module or names Django among its dependencies, the system SHALL choose the django profile.

- Code: `diloom/django_profile.py::detect`
- Tests: `tests/test_django.py::TestDjango.test_a_django_back_end_beside_a_next_js_front_end`
- Roles: `role.developer`

#### Scenario: A Django back end beside a Next.js front end
- **GIVEN** a repository holding a Django back end and a Next.js application
- **WHEN** the developer initialises its specs
- **THEN** the profile is django

### Requirement: Each Django app is a unit
`profiles.django.002` · **confirmed** · init

When it initialises a Django project, the system SHALL propose one unit per Django app and one per front-end application, each holding its own tests, and SHALL NOT include migrations, settings, static builds and third-party code.

- Code: `diloom/django_profile.py::propose_units`, `diloom/django_profile.py::skipped`, `diloom/django_profile.py::is_test`, `diloom/django_profile.py::_front_roots`
- Tests: `tests/test_django.py::TestDjango.test_a_back_end_and_a_front_end`, `tests/test_django.py::TestDjangoLaSuiteDocs.test_units_of_a_project_with_services_and_load_tests`
- Roles: `role.developer`

#### Scenario: A back end and a front end
- **GIVEN** a project of one Django app, core, and one Next.js application
- **WHEN** the developer initialises its specs
- **THEN** two units are proposed, the app and the application, and neither holds migrations

### Requirement: Every route of the API is an entry point
`profiles.django.003` · **confirmed** · entries

The system SHALL read as entry points the routes of the URL configuration and of the REST routers, including each standard and extra action of a view set, with its method and full path.

- Code: `diloom/django_profile.py::_Routes.flatten`, `diloom/django_profile.py::_Routes.viewset`, `diloom/django_profile.py::_Routes.view`, `diloom/django_profile.py::_UrlConf.pattern`, `diloom/django_profile.py::_UrlConf.statement`, `diloom/django_profile.py::_Code._settings`, `diloom/django_profile.py::_settings_statements`, `diloom/django_profile.py::parse_python`
- Tests: `tests/test_django.py::TestDjango.test_an_extra_action_of_a_view_set`, `tests/test_django.py::TestDjangoLaSuiteDocs.test_settings_declared_in_configuration_classes`, `tests/test_django.py::TestDjangoLaSuiteDocs.test_a_root_url_configuration_extended_under_conditions`
- Roles: `role.developer`

#### Scenario: An extra action of a view set
- **GIVEN** a view set of documents registered on a router, with an extra action that duplicates a document
- **WHEN** its entry points are read
- **THEN** the list, the retrieval, the creation, the update, the deletion and the duplication are routes, each with its method and path

### Requirement: Permissions guard the routes
`profiles.django.004` · **confirmed** · guards

The system SHALL read as the guards of a route the permission classes of its view, those its action overrides, and the decorators requiring a signed-in user or a permission.

- Code: `diloom/django_profile.py::_guards`, `diloom/django_profile.py::_overrides`, `diloom/django_profile.py::_func_perms`
- Tests: `tests/test_django.py::TestDjango.test_an_action_open_to_anyone`, `tests/test_django.py::TestDjango.test_a_view_set_with_no_permission_of_its_own`, `tests/test_django.py::TestDjangoLaSuiteDocs.test_the_routes_of_the_api_are_guarded`, `tests/test_django.py::TestDjangoLaSuiteDocs.test_commands_and_tasks_take_no_guard_from_their_text`
- Roles: `role.developer`

#### Scenario: An action open to anyone
- **GIVEN** a view set requiring a signed-in user, whose one action allows anyone
- **WHEN** its rules are read
- **THEN** every route is guarded except that action, reported as public

#### Scenario: A view set with no permission of its own
- **GIVEN** a project whose defaults require a signed-in user and a view set naming no permission
- **WHEN** its rules are read
- **THEN** its routes are reported as guarded

### Requirement: Rules the models declare are read without a model
`profiles.django.005` · **confirmed** · declared

The system SHALL list, without a model, the rules a Django project declares: route access, unique and check constraints of its models, the choices a field accepts and the validators of its fields and serializers.

- Code: `diloom/django_profile.py::declared_facts`, `diloom/django_profile.py::declared_rules`
- Tests: `tests/test_django.py::TestDjango.test_a_constraint_on_a_document`
- Roles: `role.developer`

#### Scenario: A constraint on a document
- **GIVEN** a model forbidding two accesses of the same user on one document
- **WHEN** the developer lists the declared rules
- **THEN** that uniqueness is listed with the model and its fields

### Requirement: A screen is linked to the routes it calls
`profiles.django.006` · **confirmed** · links

The system SHALL link a front-end function to the Django route its request names, the API prefix and the path parameters taken into account, making the screen action, the client call and the view one call chain.

- Code: `diloom/django_profile.py::request_paths`, `diloom/django_profile.py::route_path`
- Tests: `tests/test_django.py::TestDjango.test_sharing_a_document`
- Roles: `role.developer`

#### Scenario: Sharing a document
- **GIVEN** a hook posting to the accesses of a document, under the versioned API prefix
- **WHEN** the entries are read
- **THEN** the hook is linked to the creation route of the accesses view set

### Requirement: Tests of a Django project are recognised
`profiles.django.007` · **confirmed** · tests

The system SHALL count as tests the test modules of each Django app and the end-to-end tests of the front end, each linked to the routes and functions it exercises.

- Code: `diloom/django_profile.py::exercises`, `diloom/django_profile.py::_test_urls`, `diloom/django_profile.py::graph_exercises`
- Tests: `tests/test_django.py::TestDjango.test_a_back_end_test_and_a_browser_test`
- Roles: `role.developer`

#### Scenario: A back-end test and a browser test
- **GIVEN** a pytest module testing the accesses of a document and a Playwright test of the share dialog
- **WHEN** the graph is built
- **THEN** both are tests, each linked to what it exercises

### Requirement: Extraction requests are grouped by function
`profiles.django.008` · **confirmed** · bundle

When it prepares the extraction of a Django unit, the system SHALL cut it by API resource, each request holding the routes of a resource with the models and the front-end code that serve them, not one request per file.

- Code: `diloom/django_profile.py::resource_groups`
- Tests: `tests/test_django.py::TestDjango.test_the_sharing_of_a_document`
- Roles: `role.developer`

#### Scenario: The sharing of a document
- **GIVEN** a unit whose accesses, invitations and access requests are three resources, served by twenty front-end files
- **WHEN** the developer prepares its extraction
- **THEN** three requests are written, one per resource, each with its front-end files

### Requirement: A route no permission guards is public
`profiles.django.009` · **confirmed** · guards

When neither its view, nor its action, nor the project defaults require a signed-in user, a permission or an authentication of its own, the system SHALL report the route as public.

- Code: `diloom/django_profile.py::_guards`
- Tests: `tests/test_django.py::TestDjango.test_a_preview_open_to_anyone`, `tests/test_django.py::TestDjangoLaSuiteDocs.test_the_routes_of_the_api_are_guarded`
- Roles: `role.developer`

#### Scenario: A preview open to anyone
- **GIVEN** a view set requiring a signed-in user, whose one action allows anyone
- **WHEN** its rules are read
- **THEN** that action is reported as public, the others as guarded

### Requirement: Routes open for reading only
`profiles.django.010` · **confirmed** · guards

When a route's permission lets anyone read and only signed-in users write, the system SHALL report its reading routes as public and its writing routes as guarded.

- Code: `diloom/django_profile.py::_guards`
- Tests: `tests/test_django.py::TestDjango.test_reading_open_writing_guarded`

#### Scenario: Reading open, writing guarded
- **GIVEN** a view set whose permission lets anyone read and signed-in users write
- **WHEN** its rules are read
- **THEN** its list and retrieval are public, its creation, update and deletion guarded

### Requirement: A project's permission granting everyone is public
`profiles.django.011` · **confirmed** · guards

When a permission class written in the project grants every request, the system SHALL report the routes it alone guards as public.

- Code: `diloom/django_profile.py::_guards`, `diloom/django_profile.py::_grants_everyone`, `diloom/django_profile.py::_says_yes`
- Tests: `tests/test_django.py::TestDjango.test_a_permission_that_always_says_yes`

#### Scenario: A permission that always says yes
- **GIVEN** a view set guarded only by a permission of the project that grants every request
- **WHEN** its rules are read
- **THEN** its routes are reported as public

### Requirement: A route authenticated by its own scheme is not public
`profiles.django.012` · **confirmed** · guards

When a route requires its own authentication, such as a server-to-server token, without any permission, the system SHALL report it as guarded by that authentication, not as public.

- Code: `diloom/django_profile.py::_guards`, `diloom/django_profile.py::_demanding_authentications`, `diloom/django_profile.py::_Routes.viewset`, `diloom/django_profile.py::_func_perms`
- Tests: `tests/test_django.py::TestDjango.test_a_route_for_another_server`

#### Scenario: A route for another server
- **GIVEN** an action with no permission, whose authentication requires the token of a partner server
- **WHEN** its rules are read
- **THEN** the action is guarded by that server authentication, not public

### Requirement: A front end is extracted by feature
`profiles.django.013` · **confirmed** · bundle

When it prepares the extraction of a front-end unit, the system SHALL group its code by feature folder, each request holding the screens, hooks and client calls of one feature, not one request per file.

- Code: `diloom/django_profile.py::feature_groups`, `diloom/django_profile.py::feature_of`
- Tests: `tests/test_django.py::TestDjango.test_the_sharing_of_a_front_end_document`

#### Scenario: The sharing of a document
- **GIVEN** a front end whose sharing feature holds twenty files across components, hooks and client calls
- **WHEN** the developer prepares its extraction
- **THEN** one request holds the sharing feature, with its twenty files

### Requirement: What counts as a feature folder
`profiles.django.014` · **confirmed** · bundle

When it groups a front end by feature, the system SHALL take as a feature each folder under the features folder that sorts its files by kind, and SHALL NOT merge the sub-features of a feature holding others.

- Code: `diloom/django_profile.py::feature_of`, `diloom/django_profile.py::feature_groups`, `diloom/django_profile.py::ROLE_DIRS`
- Tests: `tests/test_django.py::TestDjango.test_a_feature_holding_others`

#### Scenario: A feature holding others
- **GIVEN** a docs feature holding the sharing, export and tree features
- **WHEN** its extraction is prepared
- **THEN** one request per sub-feature is written

### Requirement: Every extracted capability gets a valid key
`profiles.django.015` · **confirmed** · bundle

When an extraction request is named after a component written with capitals, the system SHALL write its capability and requirement keys in lower case.

- Code: `diloom/django_profile.py::cap_key`, `diloom/django_profile.py::cap_dir`, `diloom/django_profile.py::former_answer`
- Tests: `tests/test_django.py::TestDjango.test_a_component_named_with_capitals`, `tests/test_django.py::TestDjango.test_an_answer_written_under_the_former_id`, `tests/test_django.py::TestDjango.test_a_capability_written_under_the_former_id`

#### Scenario: A component named with capitals
- **GIVEN** a front end whose drop button component is extracted alone
- **WHEN** the developer collects its answers
- **THEN** the capability and its requirements have lower-case keys and the graph has no error

### Requirement: A capability keeps its key when extracted again
`profiles.django.016` · **confirmed** · bundle

When the extraction of a unit already extracted is prepared again, the system SHALL keep the key of each capability already written and SHALL NOT rename a request whose answer or spec exists.

- Code: `diloom/django_profile.py::written_caps`, `diloom/django_profile.py::feature_groups`
- Tests: `tests/test_django.py::TestDjango.test_extracting_the_front_end_again`

#### Scenario: Extracting the front end again
- **GIVEN** a front end whose alert modal capability is written
- **WHEN** its extraction is prepared again
- **THEN** the request keeps the key alertmodal and its answer is collected

### Requirement: A helper folder stays in its feature
`profiles.django.017` · **confirmed** · bundle

When a folder inside a feature holds its files directly without sorting them by kind, the system SHALL keep its files in the request of the feature around it.

- Code: `diloom/django_profile.py::feature_groups`, `diloom/django_profile.py::_parents`, `diloom/django_profile.py::_feature_names`
- Tests: `tests/test_django.py::TestDjango.test_block_mappings_of_the_export`

#### Scenario: Block mappings of the export
- **GIVEN** an export feature holding a folder of block mappings
- **WHEN** its extraction is prepared
- **THEN** the block mappings are in the request of the export feature

### Requirement: A capability written per file is folded into its feature
`profiles.django.018` · **confirmed** · bundle

When the developer folds a capability written for one file into its feature, the system SHALL move its requirements there, renumbered, keep the former ids as replaced, and SHALL NOT lose a validation.

- Code: `diloom/django_profile.py::fold`, `diloom/django_profile.py::feature_cap`, `diloom/django_profile.py::main_fold`, `diloom/django_profile.py::_moved_block`, `diloom/django_profile.py::_append_requirements`, `diloom/django_profile.py::_renamed`, `diloom/django_profile.py::_write`
- Tests: `tests/test_django.py::TestDjango.test_an_icon_folded_into_the_interface_feature`

#### Scenario: An icon folded into the interface feature
- **GIVEN** a front end with a capability icon written for one file of the ui feature
- **WHEN** the developer folds icon into its feature
- **THEN** the requirements of icon are in the ui capability, the former ids are marked replaced and the graph has no error

### Requirement: A former id leads to the rule that replaced it
`profiles.django.019` · **confirmed** · bundle

When someone looks up the id of a requirement folded into another capability, the system SHALL show the requirement that replaces it.

- Code: `diloom/mcp_server.py::SpecReader.requirement`
- Tests: `tests/test_django.py::TestDjango.test_looking_up_a_folded_id`

#### Scenario: Looking up a folded id
- **GIVEN** the requirement impress.icon.001 folded into impress.ui as impress.ui.014
- **WHEN** someone looks up impress.icon.001
- **THEN** they are shown impress.ui.014

### Requirement: Propose the folds after an extraction by feature
`profiles.django.020` · **confirmed** · bundle

After preparing the extraction of a front end grouped by feature, the system SHOULD list the capabilities still written per file inside a feature folder, each with the feature it would be folded into.

- Code: `diloom/django_profile.py::fold_proposals`, `diloom/django_profile.py::feature_cap`
- Tests: `tests/test_django.py::TestDjango.test_folds_proposed_after_an_extraction`

#### Scenario: Folds proposed after an extraction
- **GIVEN** a front end whose feature ui holds the capabilities icon and button written per file
- **WHEN** its extraction by feature is prepared
- **THEN** icon and button are listed, each with the feature ui

### Requirement: A proposed fold folds
`profiles.django.021` · **confirmed** · bundle

When the system proposes to fold a capability into a feature, folding that capability without naming where SHALL fold it into the feature proposed.

- Code: `diloom/django_profile.py::fold`, `diloom/django_profile.py::fold_proposals`
- Tests: `tests/test_django.py::TestDjango.test_an_analytics_capability_proposed_for_a_fold`

#### Scenario: An analytics capability proposed for a fold
- **GIVEN** a front end where analytics is proposed to be folded into doc_management
- **WHEN** the developer folds analytics without naming where
- **THEN** its requirements move into doc_management
