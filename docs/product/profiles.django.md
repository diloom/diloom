# Code of a Django project read

diloom reads a Django project, its REST API and the front end that calls it, as it reads the other frameworks: units, entry points, guards, declared rules and extraction requests by function.

Module `profiles` · capability `cap.profiles.django` · status draft

**In scope:** recognising a Django project; units proposed for its apps and its front ends; routes of urls.py and of REST routers as entry points; permissions as guards; rules the models declare; front-end calls linked to the routes; tests of the project; extraction requests grouped by function.

**Out of scope:** running the project or its tests; other Python frameworks (the fastapi profile); templates rendered on the server beyond their views.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A Django project is recognised](#profilesdjango001) `profiles.django.001` | confirmed | up to date | 1 | passed |
| [Each Django app is a unit](#profilesdjango002) `profiles.django.002` | confirmed | up to date | 2 | anchored |
| [Every route of the API is an entry point](#profilesdjango003) `profiles.django.003` | confirmed | up to date | 3 | passed |
| [Permissions guard the routes](#profilesdjango004) `profiles.django.004` | confirmed | up to date | 4 | passed |
| [Rules the models declare are read without a model](#profilesdjango005) `profiles.django.005` | confirmed | up to date | 1 | passed |
| [A screen is linked to the routes it calls](#profilesdjango006) `profiles.django.006` | confirmed | up to date | 1 | passed |
| [Tests of a Django project are recognised](#profilesdjango007) `profiles.django.007` | confirmed | up to date | 1 | passed |
| [Extraction requests are grouped by function](#profilesdjango008) `profiles.django.008` | confirmed | up to date | 1 | passed |
| [A route no permission guards is public](#profilesdjango009) `profiles.django.009` | confirmed | up to date | 2 | passed |
| [Routes open for reading only](#profilesdjango010) `profiles.django.010` | confirmed | up to date | 1 | passed |
| [A project's permission granting everyone is public](#profilesdjango011) `profiles.django.011` | confirmed | up to date | 1 | passed |
| [A route authenticated by its own scheme is not public](#profilesdjango012) `profiles.django.012` | confirmed | up to date | 1 | passed |
| [A front end is extracted by feature](#profilesdjango013) `profiles.django.013` | confirmed | up to date | 1 | passed |
| [What counts as a feature folder](#profilesdjango014) `profiles.django.014` | confirmed | up to date | 1 | passed |
| [Every extracted capability gets a valid key](#profilesdjango015) `profiles.django.015` | confirmed | up to date | 3 | anchored |
| [A capability keeps its key when extracted again](#profilesdjango016) `profiles.django.016` | confirmed | up to date | 1 | passed |
| [A helper folder stays in its feature](#profilesdjango017) `profiles.django.017` | confirmed | up to date | 1 | passed |
| [A capability written per file is folded into its feature](#profilesdjango018) `profiles.django.018` | confirmed | up to date | 1 | anchored |
| [A former id leads to the rule that replaced it](#profilesdjango019) `profiles.django.019` | confirmed | up to date | 1 | passed |
| [Propose the folds after an extraction by feature](#profilesdjango020) `profiles.django.020` | confirmed | up to date | 1 | passed |
| [A proposed fold folds](#profilesdjango021) `profiles.django.021` | confirmed | up to date | 1 | passed |

## A Django project is recognised
<a id="profilesdjango001"></a>

`profiles.django.001` · confirmed · up to date · init

When a developer initialises a project whose code holds a Django settings module or names Django among its dependencies, the system SHALL choose the django profile.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A Django back end beside a Next.js front end**
- *GIVEN* a repository holding a Django back end and a Next.js application
- *WHEN* the developer initialises its specs
- *THEN* the profile is django

<details><summary>Code and tests (2)</summary>

- code [`detect`](../../diloom/django_profile.py#L199-L215)
- test [`TestDjango.test_a_django_back_end_beside_a_next_js_front_end`](../../tests/test_django.py#L385-L394)

</details>

## Each Django app is a unit
<a id="profilesdjango002"></a>

`profiles.django.002` · confirmed · up to date · init

When it initialises a Django project, the system SHALL propose one unit per Django app and one per front-end application, each holding its own tests, and SHALL NOT include migrations, settings, static builds and third-party code.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A back end and a front end**
- *GIVEN* a project of one Django app, core, and one Next.js application
- *WHEN* the developer initialises its specs
- *THEN* two units are proposed, the app and the application, and neither holds migrations

<details><summary>Code and tests (6)</summary>

- code [`propose_units`](../../diloom/django_profile.py#L277-L311)
- code [`skipped`](../../diloom/django_profile.py#L177-L182)
- code [`is_test`](../../diloom/django_profile.py#L185-L192)
- code [`_front_roots`](../../diloom/django_profile.py#L242-L274)
- test [`TestDjango.test_a_back_end_and_a_front_end`](../../tests/test_django.py#L397-L409)
- test [`TestDjangoLaSuiteDocs.test_units_of_a_project_with_services_and_load_tests`](../../tests/test_django.py#L1561-L1568)

</details>

## Every route of the API is an entry point
<a id="profilesdjango003"></a>

`profiles.django.003` · confirmed · up to date · entries

The system SHALL read as entry points the routes of the URL configuration and of the REST routers, including each standard and extra action of a view set, with its method and full path.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — An extra action of a view set**
- *GIVEN* a view set of documents registered on a router, with an extra action that duplicates a document
- *WHEN* its entry points are read
- *THEN* the list, the retrieval, the creation, the update, the deletion and the duplication are routes, each with its method and path

<details><summary>Code and tests (11)</summary>

- code [`_Routes.flatten`](../../diloom/django_profile.py#L982-L993)
- code [`_Routes.viewset`](../../diloom/django_profile.py#L1011-L1077)
- code [`_Routes.view`](../../diloom/django_profile.py#L1079-L1108)
- code [`_UrlConf.pattern`](../../diloom/django_profile.py#L520-L530)
- code [`_UrlConf.statement`](../../diloom/django_profile.py#L395-L419)
- code [`_Code._settings`](../../diloom/django_profile.py#L685-L716)
- code [`_settings_statements`](../../diloom/django_profile.py#L734-L754)
- code [`parse_python`](../../diloom/django_profile.py#L1192-L1228)
- test [`TestDjango.test_an_extra_action_of_a_view_set`](../../tests/test_django.py#L412-L439)
- test [`TestDjangoLaSuiteDocs.test_settings_declared_in_configuration_classes`](../../tests/test_django.py#L1498-L1509)
- test [`TestDjangoLaSuiteDocs.test_a_root_url_configuration_extended_under_conditions`](../../tests/test_django.py#L1512-L1532)

</details>

## Permissions guard the routes
<a id="profilesdjango004"></a>

`profiles.django.004` · confirmed · up to date · guards

The system SHALL read as the guards of a route the permission classes of its view, those its action overrides, and the decorators requiring a signed-in user or a permission.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — An action open to anyone**
- *GIVEN* a view set requiring a signed-in user, whose one action allows anyone
- *WHEN* its rules are read
- *THEN* every route is guarded except that action, reported as public

**Scenario — A view set with no permission of its own**
- *GIVEN* a project whose defaults require a signed-in user and a view set naming no permission
- *WHEN* its rules are read
- *THEN* its routes are reported as guarded

<details><summary>Code and tests (7)</summary>

- code [`_guards`](../../diloom/django_profile.py#L877-L916)
- code [`_overrides`](../../diloom/django_profile.py#L803-L826)
- code [`_func_perms`](../../diloom/django_profile.py#L919-L936)
- test [`TestDjango.test_an_action_open_to_anyone`](../../tests/test_django.py#L442-L457)
- test [`TestDjango.test_a_view_set_with_no_permission_of_its_own`](../../tests/test_django.py#L983-L990)
- test [`TestDjangoLaSuiteDocs.test_the_routes_of_the_api_are_guarded`](../../tests/test_django.py#L1535-L1546)
- test [`TestDjangoLaSuiteDocs.test_commands_and_tasks_take_no_guard_from_their_text`](../../tests/test_django.py#L1549-L1558)

</details>

## Rules the models declare are read without a model
<a id="profilesdjango005"></a>

`profiles.django.005` · confirmed · up to date · declared

The system SHALL list, without a model, the rules a Django project declares: route access, unique and check constraints of its models, the choices a field accepts and the validators of its fields and serializers.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A constraint on a document**
- *GIVEN* a model forbidding two accesses of the same user on one document
- *WHEN* the developer lists the declared rules
- *THEN* that uniqueness is listed with the model and its fields

<details><summary>Code and tests (3)</summary>

- code [`declared_facts`](../../diloom/django_profile.py#L1356-L1389)
- code [`declared_rules`](../../diloom/django_profile.py#L1271-L1353)
- test [`TestDjango.test_a_constraint_on_a_document`](../../tests/test_django.py#L460-L481)

</details>

## A screen is linked to the routes it calls
<a id="profilesdjango006"></a>

`profiles.django.006` · confirmed · up to date · links

The system SHALL link a front-end function to the Django route its request names, the API prefix and the path parameters taken into account, making the screen action, the client call and the view one call chain.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Sharing a document**
- *GIVEN* a hook posting to the accesses of a document, under the versioned API prefix
- *WHEN* the entries are read
- *THEN* the hook is linked to the creation route of the accesses view set

<details><summary>Code and tests (3)</summary>

- code [`request_paths`](../../diloom/django_profile.py#L1411-L1425)
- code [`route_path`](../../diloom/django_profile.py#L1405-L1408)
- test [`TestDjango.test_sharing_a_document`](../../tests/test_django.py#L484-L495)

</details>

## Tests of a Django project are recognised
<a id="profilesdjango007"></a>

`profiles.django.007` · confirmed · up to date · tests

The system SHALL count as tests the test modules of each Django app and the end-to-end tests of the front end, each linked to the routes and functions it exercises.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A back-end test and a browser test**
- *GIVEN* a pytest module testing the accesses of a document and a Playwright test of the share dialog
- *WHEN* the graph is built
- *THEN* both are tests, each linked to what it exercises

<details><summary>Code and tests (4)</summary>

- code [`exercises`](../../diloom/django_profile.py#L1448-L1488)
- code [`_test_urls`](../../diloom/django_profile.py#L1176-L1189)
- code [`graph_exercises`](../../diloom/django_profile.py#L1491-L1499)
- test [`TestDjango.test_a_back_end_test_and_a_browser_test`](../../tests/test_django.py#L498-L513)

</details>

## Extraction requests are grouped by function
<a id="profilesdjango008"></a>

`profiles.django.008` · confirmed · up to date · bundle

When it prepares the extraction of a Django unit, the system SHALL cut it by API resource, each request holding the routes of a resource with the models and the front-end code that serve them, not one request per file.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — The sharing of a document**
- *GIVEN* a unit whose accesses, invitations and access requests are three resources, served by twenty front-end files
- *WHEN* the developer prepares its extraction
- *THEN* three requests are written, one per resource, each with its front-end files

<details><summary>Code and tests (2)</summary>

- code [`resource_groups`](../../diloom/django_profile.py#L1506-L1551)
- test [`TestDjango.test_the_sharing_of_a_document`](../../tests/test_django.py#L516-L563)

</details>

## A route no permission guards is public
<a id="profilesdjango009"></a>

`profiles.django.009` · confirmed · up to date · guards

When neither its view, nor its action, nor the project defaults require a signed-in user, a permission or an authentication of its own, the system SHALL report the route as public.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A preview open to anyone**
- *GIVEN* a view set requiring a signed-in user, whose one action allows anyone
- *WHEN* its rules are read
- *THEN* that action is reported as public, the others as guarded

<details><summary>Code and tests (3)</summary>

- code [`_guards`](../../diloom/django_profile.py#L877-L916)
- test [`TestDjango.test_a_preview_open_to_anyone`](../../tests/test_django.py#L958-L966)
- test [`TestDjangoLaSuiteDocs.test_the_routes_of_the_api_are_guarded`](../../tests/test_django.py#L1535-L1546)

</details>

## Routes open for reading only
<a id="profilesdjango010"></a>

`profiles.django.010` · confirmed · up to date · guards

When a route's permission lets anyone read and only signed-in users write, the system SHALL report its reading routes as public and its writing routes as guarded.

Proof: its tests passed on 2026-12-31.

**Scenario — Reading open, writing guarded**
- *GIVEN* a view set whose permission lets anyone read and signed-in users write
- *WHEN* its rules are read
- *THEN* its list and retrieval are public, its creation, update and deletion guarded

<details><summary>Code and tests (2)</summary>

- code [`_guards`](../../diloom/django_profile.py#L877-L916)
- test [`TestDjango.test_reading_open_writing_guarded`](../../tests/test_django.py#L993-L1007)

</details>

## A project's permission granting everyone is public
<a id="profilesdjango011"></a>

`profiles.django.011` · confirmed · up to date · guards

When a permission class written in the project grants every request, the system SHALL report the routes it alone guards as public.

Proof: its tests passed on 2026-12-31.

**Scenario — A permission that always says yes**
- *GIVEN* a view set guarded only by a permission of the project that grants every request
- *WHEN* its rules are read
- *THEN* its routes are reported as public

<details><summary>Code and tests (4)</summary>

- code [`_guards`](../../diloom/django_profile.py#L877-L916)
- code [`_grants_everyone`](../../diloom/django_profile.py#L836-L854)
- code [`_says_yes`](../../diloom/django_profile.py#L829-L833)
- test [`TestDjango.test_a_permission_that_always_says_yes`](../../tests/test_django.py#L1010-L1044)

</details>

## A route authenticated by its own scheme is not public
<a id="profilesdjango012"></a>

`profiles.django.012` · confirmed · up to date · guards

When a route requires its own authentication, such as a server-to-server token, without any permission, the system SHALL report it as guarded by that authentication, not as public.

Proof: its tests passed on 2026-12-31.

**Scenario — A route for another server**
- *GIVEN* an action with no permission, whose authentication requires the token of a partner server
- *WHEN* its rules are read
- *THEN* the action is guarded by that server authentication, not public

<details><summary>Code and tests (5)</summary>

- code [`_guards`](../../diloom/django_profile.py#L877-L916)
- code [`_demanding_authentications`](../../diloom/django_profile.py#L857-L874)
- code [`_Routes.viewset`](../../diloom/django_profile.py#L1011-L1077)
- code [`_func_perms`](../../diloom/django_profile.py#L919-L936)
- test [`TestDjango.test_a_route_for_another_server`](../../tests/test_django.py#L1047-L1082)

</details>

## A front end is extracted by feature
<a id="profilesdjango013"></a>

`profiles.django.013` · confirmed · up to date · bundle

When it prepares the extraction of a front-end unit, the system SHALL group its code by feature folder, each request holding the screens, hooks and client calls of one feature, not one request per file.

Proof: its tests passed on 2026-12-31.

**Scenario — The sharing of a document**
- *GIVEN* a front end whose sharing feature holds twenty files across components, hooks and client calls
- *WHEN* the developer prepares its extraction
- *THEN* one request holds the sharing feature, with its twenty files

<details><summary>Code and tests (3)</summary>

- code [`feature_groups`](../../diloom/django_profile.py#L1608-L1635)
- code [`feature_of`](../../diloom/django_profile.py#L1568-L1582)
- test [`TestDjango.test_the_sharing_of_a_front_end_document`](../../tests/test_django.py#L566-L602)

</details>

## What counts as a feature folder
<a id="profilesdjango014"></a>

`profiles.django.014` · confirmed · up to date · bundle

When it groups a front end by feature, the system SHALL take as a feature each folder under the features folder that sorts its files by kind, and SHALL NOT merge the sub-features of a feature holding others.

Proof: its tests passed on 2026-12-31.

**Scenario — A feature holding others**
- *GIVEN* a docs feature holding the sharing, export and tree features
- *WHEN* its extraction is prepared
- *THEN* one request per sub-feature is written

<details><summary>Code and tests (4)</summary>

- code [`feature_of`](../../diloom/django_profile.py#L1568-L1582)
- code [`feature_groups`](../../diloom/django_profile.py#L1608-L1635)
- code [`ROLE_DIRS`](../../diloom/django_profile.py#L1562-L1565)
- test [`TestDjango.test_a_feature_holding_others`](../../tests/test_django.py#L605-L637)

</details>

## Every extracted capability gets a valid key
<a id="profilesdjango015"></a>

`profiles.django.015` · confirmed · up to date · bundle

When an extraction request is named after a component written with capitals, the system SHALL write its capability and requirement keys in lower case.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — A component named with capitals**
- *GIVEN* a front end whose drop button component is extracted alone
- *WHEN* the developer collects its answers
- *THEN* the capability and its requirements have lower-case keys and the graph has no error

<details><summary>Code and tests (6)</summary>

- code [`cap_key`](../../diloom/django_profile.py#L100-L108)
- code [`cap_dir`](../../diloom/django_profile.py#L111-L123)
- code [`former_answer`](../../diloom/django_profile.py#L126-L139)
- test [`TestDjango.test_a_component_named_with_capitals`](../../tests/test_django.py#L662-L684)
- test [`TestDjango.test_an_answer_written_under_the_former_id`](../../tests/test_django.py#L687-L709)
- test [`TestDjango.test_a_capability_written_under_the_former_id`](../../tests/test_django.py#L712-L726)

</details>

## A capability keeps its key when extracted again
<a id="profilesdjango016"></a>

`profiles.django.016` · confirmed · up to date · bundle

When the extraction of a unit already extracted is prepared again, the system SHALL keep the key of each capability already written and SHALL NOT rename a request whose answer or spec exists.

Proof: its tests passed on 2026-12-31.

**Scenario — Extracting the front end again**
- *GIVEN* a front end whose alert modal capability is written
- *WHEN* its extraction is prepared again
- *THEN* the request keeps the key alertmodal and its answer is collected

<details><summary>Code and tests (3)</summary>

- code [`written_caps`](../../diloom/django_profile.py#L142-L170)
- code [`feature_groups`](../../diloom/django_profile.py#L1608-L1635)
- test [`TestDjango.test_extracting_the_front_end_again`](../../tests/test_django.py#L729-L766)

</details>

## A helper folder stays in its feature
<a id="profilesdjango017"></a>

`profiles.django.017` · confirmed · up to date · bundle

When a folder inside a feature holds its files directly without sorting them by kind, the system SHALL keep its files in the request of the feature around it.

Proof: its tests passed on 2026-12-31.

**Scenario — Block mappings of the export**
- *GIVEN* an export feature holding a folder of block mappings
- *WHEN* its extraction is prepared
- *THEN* the block mappings are in the request of the export feature

<details><summary>Code and tests (4)</summary>

- code [`feature_groups`](../../diloom/django_profile.py#L1608-L1635)
- code [`_parents`](../../diloom/django_profile.py#L1600-L1605)
- code [`_feature_names`](../../diloom/django_profile.py#L1585-L1597)
- test [`TestDjango.test_block_mappings_of_the_export`](../../tests/test_django.py#L769-L791)

</details>

## A capability written per file is folded into its feature
<a id="profilesdjango018"></a>

`profiles.django.018` · confirmed · up to date · bundle

When the developer folds a capability written for one file into its feature, the system SHALL move its requirements there, renumbered, keep the former ids as replaced, and SHALL NOT lose a validation.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — An icon folded into the interface feature**
- *GIVEN* a front end with a capability icon written for one file of the ui feature
- *WHEN* the developer folds icon into its feature
- *THEN* the requirements of icon are in the ui capability, the former ids are marked replaced and the graph has no error

<details><summary>Code and tests (8)</summary>

- code [`fold`](../../diloom/django_profile.py#L1722-L1801)
- code [`feature_cap`](../../diloom/django_profile.py#L1642-L1649)
- code [`main_fold`](../../diloom/django_profile.py#L1804-L1831)
- code [`_moved_block`](../../diloom/django_profile.py#L1666-L1680)
- code [`_append_requirements`](../../diloom/django_profile.py#L1683-L1698)
- code [`_renamed`](../../diloom/django_profile.py#L1701-L1714)
- code [`_write`](../../diloom/django_profile.py#L1717-L1719)
- test [`TestDjango.test_an_icon_folded_into_the_interface_feature`](../../tests/test_django.py#L794-L847)

</details>

## A former id leads to the rule that replaced it
<a id="profilesdjango019"></a>

`profiles.django.019` · confirmed · up to date · bundle

When someone looks up the id of a requirement folded into another capability, the system SHALL show the requirement that replaces it.

Proof: its tests passed on 2026-12-31.

**Scenario — Looking up a folded id**
- *GIVEN* the requirement impress.icon.001 folded into impress.ui as impress.ui.014
- *WHEN* someone looks up impress.icon.001
- *THEN* they are shown impress.ui.014

<details><summary>Code and tests (2)</summary>

- code [`SpecReader.requirement`](../../diloom/mcp_server.py#L97-L117)
- test [`TestDjango.test_looking_up_a_folded_id`](../../tests/test_django.py#L866-L896)

</details>

## Propose the folds after an extraction by feature
<a id="profilesdjango020"></a>

`profiles.django.020` · confirmed · up to date · bundle

After preparing the extraction of a front end grouped by feature, the system SHOULD list the capabilities still written per file inside a feature folder, each with the feature it would be folded into.

Proof: its tests passed on 2026-12-31.

**Scenario — Folds proposed after an extraction**
- *GIVEN* a front end whose feature ui holds the capabilities icon and button written per file
- *WHEN* its extraction by feature is prepared
- *THEN* icon and button are listed, each with the feature ui

<details><summary>Code and tests (3)</summary>

- code [`fold_proposals`](../../diloom/django_profile.py#L1652-L1663)
- code [`feature_cap`](../../diloom/django_profile.py#L1642-L1649)
- test [`TestDjango.test_folds_proposed_after_an_extraction`](../../tests/test_django.py#L899-L916)

</details>

## A proposed fold folds
<a id="profilesdjango021"></a>

`profiles.django.021` · confirmed · up to date · bundle

When the system proposes to fold a capability into a feature, folding that capability without naming where SHALL fold it into the feature proposed.

Proof: its tests passed on 2026-12-31.

**Scenario — An analytics capability proposed for a fold**
- *GIVEN* a front end where analytics is proposed to be folded into doc_management
- *WHEN* the developer folds analytics without naming where
- *THEN* its requirements move into doc_management

<details><summary>Code and tests (3)</summary>

- code [`fold`](../../diloom/django_profile.py#L1722-L1801)
- code [`fold_proposals`](../../diloom/django_profile.py#L1652-L1663)
- test [`TestDjango.test_an_analytics_capability_proposed_for_a_fold`](../../tests/test_django.py#L919-L955)

</details>


---

<!-- sources: cap.profiles.django, profiles.django.001, profiles.django.002, profiles.django.003, profiles.django.004, profiles.django.005, profiles.django.006, profiles.django.007, profiles.django.008, profiles.django.009, profiles.django.010, profiles.django.011, profiles.django.012, profiles.django.013, profiles.django.014, profiles.django.015, profiles.django.016, profiles.django.017, profiles.django.018, profiles.django.019, profiles.django.020, profiles.django.021 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
