# What the work in progress asks to look after

`diloom diff --work` adds, for the developer who is changing code: the functions changed, the requirements written on them, the tests that exercise them, those no test was found for, and the command that runs the tests.

Module `review` · capability `cap.review.work` · status draft

**In scope:** the functions changed in the working copy since the base; the requirements of the graph written on them, when the project has specs; the tests that call them or ask for their route, straight or through other functions; what coverage.py recorded of the last run of the tests; the command that runs those tests.

**Out of scope:** running the tests (the developer, their editor); measuring coverage (it reads a recording that exists); saying that a requirement still holds (`diloom drift`); comparing two commits.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [The functions changed](#reviewwork001) `review.work.001` | confirmed | up to date | 1 | played |
| [The tests to run](#reviewwork002) `review.work.002` | confirmed | up to date | 15 | played |
| [No test found is said, not judged](#reviewwork003) `review.work.003` | confirmed | up to date | 4 | played |
| [The requirements to keep true](#reviewwork004) `review.work.004` | confirmed | up to date | 1 | played |
| [The command that runs them](#reviewwork005) `review.work.005` | confirmed | up to date | 3 | played |
| [Only asked for the work in progress](#reviewwork006) `review.work.006` | confirmed | up to date | 1 | passed |
| [What the tests really ran](#reviewwork007) `review.work.007` | confirmed | up to date | 2 | passed |
| [Other languages, with parsers diloom did not write](#reviewwork008) `review.work.008` | confirmed | up to date | 7 | passed |
| [Nothing downloaded without being asked](#reviewwork009) `review.work.009` | confirmed | up to date | 3 | passed |
| [What a route needs comes first](#reviewwork010) `review.work.010` | confirmed | up to date | 2 | passed |
| [What a JavaScript test goes through](#reviewwork011) `review.work.011` | confirmed | up to date | 3 | passed |
| [Fixtures and helpers kept in another file](#reviewwork012) `review.work.012` | confirmed | up to date | 1 | passed |
| [A route declared in another file](#reviewwork013) `review.work.013` | confirmed | up to date | 2 | passed |
| [What Laravel calls by itself](#reviewwork014) `review.work.014` | confirmed | up to date | 1 | passed |
| [Large projects](#reviewwork015) `review.work.015` | confirmed | up to date | 1 | passed |
| [The same word is not the same function](#reviewwork016) `review.work.016` | confirmed | up to date | 3 | passed |

## The functions changed
<a id="reviewwork001"></a>

`review.work.001` · confirmed · up to date · code

When a developer asks for the work in progress, the system SHALL list the functions added, changed or removed in the working copy since the base, files not yet added to git included, in the languages diloom reads and with or without a framework, and SHALL leave out those where only a comment, a docstring, the layout or the place in the file changes.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — A docstring reworded**
- *GIVEN* a function whose docstring alone changes, and another whose computation changes
- *WHEN* the work in progress is asked
- *THEN* only the second is listed

<details><summary>Code and tests (4)</summary>

- code [`changed_files`](../../diloom/behaviour_work.py#L73-L81)
- code [`changed_code`](../../diloom/behaviour_work.py#L168-L198)
- code [`Reader.symbols`](../../diloom/behaviour_work.py#L145-L150)
- test [`WorkTest.test_functions_changed`](../../tests/test_behaviour_work.py#L52-L62)

</details>

## The tests to run
<a id="reviewwork002"></a>

`review.work.002` · confirmed · up to date · tests

The system SHALL list the tests that exercise a changed function: those that call it, ask for its route by its path and verb, or are linked to one of its requirements, what their helpers and set-up do, those of the classes they inherit from included, counted as theirs; when none does, those of the nearest functions of the code that call it, from file to file, saying through which; the ones that speak most of it when they are many (thirty that call it, twelve that go through others), those of its own addon first in Odoo; and the tests changed themselves. A name defined in several places SHALL count only where its module is imported, its class is named or, in Odoo, in its addon or beside its model; a method that computes an Odoo field is reached through the field, a constraint by a test that creates a record of its model, a route extended without its path by the path of the one it extends; a method Odoo runs by itself that no test reaches otherwise is given the tests of its addon named after it, else those that create records of its model, said to be likely.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — A route tested by its address**
- *GIVEN* a test that posts to /orders/3 and another that reads it
- *WHEN* the function that answers POST /orders/{id} changes
- *THEN* only the first test is listed

**Scenario — The same name elsewhere**
- *GIVEN* two classes with a method `load`, each with its test
- *WHEN* one of the methods changes
- *THEN* the test of the other is not listed

**Scenario — Tested two files away**
- *GIVEN* a function called by another module, itself called by the function a test names
- *WHEN* the first function changes
- *THEN* that test is listed, with the function it goes through

<details><summary>Code and tests (26)</summary>

- code [`Sources.of`](../../diloom/behaviour_work.py#L638-L657)
- code [`Sources._call`](../../diloom/behaviour_work.py#L450-L496)
- code [`Sources._concerns`](../../diloom/behaviour_work.py#L544-L554)
- code [`Sources._read`](../../diloom/behaviour_work.py#L558-L603)
- code [`Sources.exercised`](../../diloom/behaviour_work.py#L746-L782)
- code [`Sources.callers`](../../diloom/behaviour_work.py#L661-L681)
- code [`Sources._nearest`](../../diloom/behaviour_work.py#L730-L744)
- code [`Sources._bases`](../../diloom/behaviour_work.py#L386-L410)
- code [`Sources._extended`](../../diloom/behaviour_work.py#L605-L617)
- code [`Sources._about`](../../diloom/behaviour_work.py#L796-L814)
- code [`uri_re`](../../diloom/behaviour_work.py#L219-L225)
- test [`WorkTest.test_tests_that_call_it`](../../tests/test_behaviour_work.py#L64-L75)
- test [`WorkTest.test_through_another_function`](../../tests/test_behaviour_work.py#L77-L83)
- test [`WorkTest.test_a_route_asked_by_its_path`](../../tests/test_behaviour_work.py#L85-L96)
- test [`WorkTest.test_a_name_defined_twice`](../../tests/test_behaviour_work.py#L98-L106)
- test [`WorkTest.test_a_name_defined_once`](../../tests/test_behaviour_work.py#L123-L128)
- test [`WorkTest.test_through_other_files`](../../tests/test_behaviour_work.py#L108-L121)
- test [`WorkTest.test_many_tests_through_it`](../../tests/test_behaviour_work.py#L338-L347)
- test [`WorkTest.test_many_tests_that_call_it`](../../tests/test_behaviour_work.py#L349-L354)
- test [`WorkTest.test_a_field_computed`](../../tests/test_behaviour_work.py#L261-L269)
- test [`WorkTest.test_odoo_from_another_addon`](../../tests/test_behaviour_work.py#L271-L286)
- test [`WorkTest.test_odoo_inherited_by_the_tests`](../../tests/test_behaviour_work.py#L288-L302)
- test [`WorkTest.test_odoo_the_same_addon_first`](../../tests/test_behaviour_work.py#L304-L313)
- test [`WorkTest.test_odoo_called_by_odoo`](../../tests/test_behaviour_work.py#L315-L326)
- test [`WorkTest.test_odoo_route_extended`](../../tests/test_behaviour_work.py#L328-L336)
- test [`WorkTest.test_odoo`](../../tests/test_behaviour_work.py#L514-L532)

</details>

## No test found is said, not judged
<a id="reviewwork003"></a>

`review.work.003` · confirmed · up to date · tests

The system SHALL list apart the functions added or changed that no test was found for, saying that a test may reach them another way, and SHALL not count there what it cannot know (fields, constants, records, an Odoo route that extends one of another module without its path) nor the fixtures and helpers of the tests. What nobody writes a test for SHALL be with the other code changed, saying why: a migration, the data made for tests or to fill a database, a method only declared, a constructor that only keeps its arguments.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — A function nobody tests**
- *GIVEN* a new function no test names
- *WHEN* the work in progress is asked
- *THEN* it is under "No test found"

<details><summary>Code and tests (7)</summary>

- code [`_shown`](../../diloom/behaviour_work.py#L1158-L1210)
- code [`_helps_tests`](../../diloom/behaviour_work.py#L89-L91)
- code [`no_test_asked`](../../diloom/behaviour_work.py#L1112-L1132)
- test [`WorkTest.test_no_test_found`](../../tests/test_behaviour_work.py#L420-L426)
- test [`WorkTest.test_helpers_of_the_tests`](../../tests/test_behaviour_work.py#L356-L360)
- test [`WorkTest.test_no_test_asked`](../../tests/test_behaviour_work.py#L500-L512)
- test [`WorkTest.test_odoo`](../../tests/test_behaviour_work.py#L514-L532)

</details>

## The requirements to keep true
<a id="reviewwork004"></a>

`review.work.004` · confirmed · up to date · requirements

Where the project has specs, in the repository or in the folder given, the system SHALL list the requirements written on the functions changed or removed, each with its id, the line of its spec and those functions; without specs it SHALL say nothing of them.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — The code of a requirement changes**
- *GIVEN* a requirement anchored on a function
- *WHEN* the function changes
- *THEN* the requirement is listed with the function, and its tests are among the tests to run

<details><summary>Code and tests (2)</summary>

- code [`requirements`](../../diloom/behaviour_work.py#L936-L972)
- test [`WorkTest.test_requirements_to_keep_true`](../../tests/test_behaviour_work.py#L534-L554)

</details>

## The command that runs them
<a id="reviewwork005"></a>

`review.work.005` · confirmed · up to date · tests

The system SHALL give the command that runs the tests listed with the tool the project uses (pytest, unittest, Django, artisan, Vitest, Jest), file names quoted for the shell, by file when they are more than sixty; when it cannot tell the command, as in Odoo, it SHALL give the tests as the tool names them and no command.

Proof: played in a journey on the current code.

Journeys: Look after what I am changing.

Roles: Developer.

**Scenario — An Odoo addon**
- *GIVEN* a method of an addon tested in it
- *WHEN* it changes
- *THEN* its tests are given as test tags, without a command

<details><summary>Code and tests (4)</summary>

- code [`command`](../../diloom/behaviour_work.py#L994-L1045)
- test [`WorkTest.test_the_command`](../../tests/test_behaviour_work.py#L556-L567)
- test [`WorkTest.test_the_command_works`](../../tests/test_behaviour_work.py#L569-L579)
- test [`WorkTest.test_odoo`](../../tests/test_behaviour_work.py#L514-L532)

</details>

## Only asked for the work in progress
<a id="reviewwork006"></a>

`review.work.006` · confirmed · up to date · diff

The system SHALL add these sections to `diloom diff` only when asked with `--work`, the comparison without it unchanged, and SHALL refuse `--work` with two revisions or for a change request.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — Two commits**
- *WHEN* a developer asks `diloom diff v1..v2 --work`
- *THEN* the command says that it reads the working copy

<details><summary>Code and tests (3)</summary>

- code [`main`](../../diloom/behaviour.py#L1918-L1997)
- code [`text`](../../diloom/behaviour_work.py#L1213-L1228)
- test [`WorkTest.test_only_when_asked`](../../tests/test_behaviour_work.py#L581-L597)

</details>

## What the tests really ran
<a id="reviewwork007"></a>

`review.work.007` · confirmed · up to date · tests

Where coverage.py left a recording, `.coverage` at the root of the repository or of the application or the file given with `--coverage`, the system SHALL count for a changed function the tests the recording says ran it, before those found by names, even when the function has moved since; a function run without the tests being recorded SHALL not be under "No test found"; one not run SHALL say on which day. A recording made on another version of the file SHALL say nothing, and the file SHALL only be read, without coverage.py installed.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A function no test names**
- *GIVEN* a recording where two tests ran a function neither of them names
- *WHEN* the function changes
- *THEN* both tests are listed, and it is not under "No test found"

**Scenario — A recording out of date**
- *GIVEN* a recording whose lines are not those of the file, now or at the base
- *WHEN* a function of the file changes
- *THEN* its tests are looked for by names

<details><summary>Code and tests (6)</summary>

- code [`Recording`](../../diloom/coverage_data.py#L18-L61)
- code [`ran`](../../diloom/coverage_data.py#L107-L123)
- code [`tests_of`](../../diloom/coverage_data.py#L126-L138)
- code [`Recorded`](../../diloom/behaviour_work.py#L867-L918)
- test [`WorkTest.test_what_the_tests_ran`](../../tests/test_behaviour_work.py#L389-L406)
- test [`WorkTest.test_a_recording_of_another_version`](../../tests/test_behaviour_work.py#L408-L418)

</details>

## Other languages, with parsers diloom did not write
<a id="reviewwork008"></a>

`review.work.008` · confirmed · up to date · code

Where the optional parsers of a language are on the machine, the system SHALL read its functions for the work in progress as it does in the languages it reads itself, with the class that holds them, the tests known by their name, by what is written on them or, in a file of tests without such a function, as the whole file: Go, Java, Ruby, C#, Rust, Kotlin, Scala, Swift, Elixir, Lua, R and Solidity, those for which the pack gives whole functions. A function SHALL be linked to a test of the same language only when its name is of several words and defined once, or its class is named, or it is in the same folder, or its module is written before it or imported. Their routes and guards SHALL not be read here (for Spring, see `review.behaviour.016`), nor a command given for their tests.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A common name in Go**
- *GIVEN* two packages with a function `Routes`, each called by a test
- *WHEN* one of the functions changes
- *THEN* only the test that writes its package before the name is listed

<details><summary>Code and tests (12)</summary>

- code [`parse`](../../diloom/languages.py#L183-L204)
- code [`by_name`](../../diloom/languages.py#L213-L223)
- code [`is_test`](../../diloom/languages.py#L46-L47)
- code [`Sources._call_there`](../../diloom/behaviour_work.py#L498-L520)
- code [`Sources._definitions_there`](../../diloom/behaviour_work.py#L522-L536)
- test [`LanguagesTest.test_every_language`](../../tests/test_languages.py#L36-L46)
- test [`LanguagesTest.test_the_text_of_a_string`](../../tests/test_languages.py#L48-L55)
- test [`LanguagesTest.test_what_is_a_test`](../../tests/test_languages.py#L57-L69)
- test [`WorkLanguagesTest.test_go`](../../tests/test_languages.py#L89-L98)
- test [`WorkLanguagesTest.test_java_and_ruby`](../../tests/test_languages.py#L100-L112)
- test [`WorkLanguagesTest.test_a_function_of_another_module`](../../tests/test_languages.py#L114-L121)
- test [`WorkLanguagesTest.test_rust_tests_beside_the_code`](../../tests/test_languages.py#L123-L127)

</details>

## Nothing downloaded without being asked
<a id="reviewwork009"></a>

`review.work.009` · confirmed · up to date · code

The system SHALL download the parser of a language only when asked by `diloom languages --get`, never while it reads code; without it, it SHALL name the language of the files changed that it did not read and give the command, and read the rest.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A Go file without its parser**
- *GIVEN* a change to a Go file and to a Python file
- *WHEN* the work in progress is asked and the Go parser is not on the machine
- *THEN* the Python functions are listed, and the Go file is under "Files not read" with the command

<details><summary>Code and tests (7)</summary>

- code [`_engine`](../../diloom/languages.py#L63-L71)
- code [`fix`](../../diloom/languages.py#L83-L85)
- code [`main`](../../diloom/languages.py#L226-L246)
- code [`changed_code`](../../diloom/behaviour_work.py#L168-L198)
- test [`NotReadyTest.test_said_with_what_to_do`](../../tests/test_languages.py#L134-L142)
- test [`NotReadyTest.test_the_command`](../../tests/test_languages.py#L144-L154)
- test [`LanguagesTest.test_nothing_downloaded_while_reading`](../../tests/test_languages.py#L71-L80)

</details>

## What a route needs comes first
<a id="reviewwork010"></a>

`review.work.010` · confirmed · up to date · tests

Among the functions no test was found for, the system SHALL give first those that answer a route, those that change something before those that only read, then those a route goes through without a doubt, naming the route for both, then the others, the components of the screens, and last the scripts and tools beside the application; and SHALL say how many are behind a route.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A computation two calls below a route**
- *GIVEN* a function no test names, called by another that POST /orders calls
- *WHEN* it changes
- *THEN* it is listed as "used by POST /orders", before a function no route reaches

<details><summary>Code and tests (6)</summary>

- code [`Sources.route_of`](../../diloom/behaviour_work.py#L784-L794)
- code [`Served`](../../diloom/behaviour_work.py#L835-L864)
- code [`_first`](../../diloom/behaviour_work.py#L1135-L1140)
- code [`_shown`](../../diloom/behaviour_work.py#L1158-L1210)
- test [`WorkTest.test_behind_a_route_first`](../../tests/test_behaviour_work.py#L440-L450)
- test [`WorkTest.test_behind_a_laravel_route`](../../tests/test_behaviour_work.py#L452-L462)

</details>

## What a JavaScript test goes through
<a id="reviewwork011"></a>

`review.work.011` · confirmed · up to date · tests

In JavaScript and TypeScript, the system SHALL count for a test the functions, components and values it uses of its file, in the blocks around it, with what runs before and after it, and a test file that declares no test as one test.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A component shown by a helper**
- *GIVEN* a test that calls `show()`, a function of its file that renders a component
- *WHEN* the component changes
- *THEN* that test is listed

<details><summary>Code and tests (5)</summary>

- code [`Sources._read`](../../diloom/behaviour_work.py#L558-L603)
- code [`Sources._call`](../../diloom/behaviour_work.py#L450-L496)
- test [`WorkTest.test_what_a_javascript_test_goes_through`](../../tests/test_behaviour_work.py#L130-L152)
- test [`WorkTest.test_javascript_tests_of_every_extension`](../../tests/test_behaviour_work.py#L154-L167)
- test [`WorkTest.test_a_name_defined_twice_in_javascript`](../../tests/test_behaviour_work.py#L198-L206)

</details>

## Fixtures and helpers kept in another file
<a id="reviewwork012"></a>

`review.work.012` · confirmed · up to date · tests

In Python, JavaScript and TypeScript, the system SHALL count for a test the fixtures it is given by a `conftest.py` above it and the functions it uses of a file of helpers.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A fixture that calls the function**
- *GIVEN* a fixture `shop` that calls `open_shop`, and two tests, one of which is given `shop`
- *WHEN* `open_shop` changes
- *THEN* only that test is listed

<details><summary>Code and tests (4)</summary>

- code [`Sources._helping`](../../diloom/behaviour_work.py#L344-L369)
- code [`Sources._helpers`](../../diloom/behaviour_work.py#L327-L342)
- code [`Sources._is_helper`](../../diloom/behaviour_work.py#L321-L325)
- test [`WorkTest.test_through_a_helper_kept_in_another_file`](../../tests/test_behaviour_work.py#L169-L182)

</details>

## A route declared in another file
<a id="reviewwork013"></a>

`review.work.013` · confirmed · up to date · tests

Where a route is declared apart from the function that answers it, as in Laravel and Django, the system SHALL find the tests that ask for it by the path the application serves or by the name of the route.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A route asked by its name**
- *GIVEN* a test that calls `reverse("shop:bill-detail")`
- *WHEN* the view of that route changes
- *THEN* that test is listed

<details><summary>Code and tests (4)</summary>

- code [`Sources._asked_at`](../../diloom/behaviour_work.py#L629-L636)
- code [`Served.of`](../../diloom/behaviour_work.py#L859-L864)
- test [`WorkTest.test_a_laravel_controller_asked_by_its_route`](../../tests/test_behaviour_work.py#L464-L481)
- test [`WorkTest.test_a_django_view_asked_by_its_route`](../../tests/test_behaviour_work.py#L483-L498)

</details>

## What Laravel calls by itself
<a id="reviewwork014"></a>

`review.work.014` · confirmed · up to date · tests

The system SHALL know a job, a middleware and the authorization of a request by their class, and a scope by its name without the prefix.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A job dispatched**
- *GIVEN* a test that calls `SendBill::dispatch(1)`
- *WHEN* `SendBill.handle` changes
- *THEN* that test is listed

<details><summary>Code and tests (2)</summary>

- code [`searched`](../../diloom/behaviour_work.py#L237-L246)
- test [`WorkTest.test_what_laravel_calls_by_itself`](../../tests/test_behaviour_work.py#L184-L196)

</details>

## Large projects
<a id="reviewwork015"></a>

`review.work.015` · confirmed · up to date · tests

The system SHALL read each file once, and SHALL leave out the scripts a bundler wrote.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A built script in git**
- *GIVEN* a script of a few lines of thousands of characters
- *WHEN* it is built again
- *THEN* none of its functions is listed

<details><summary>Code and tests (3)</summary>

- code [`Reader.symbols`](../../diloom/behaviour_work.py#L145-L150)
- code [`_built`](../../diloom/behaviour_work.py#L94-L96)
- test [`WorkTest.test_a_script_built_by_a_tool`](../../tests/test_behaviour_work.py#L208-L220)

</details>

## The same word is not the same function
<a id="reviewwork016"></a>

`review.work.016` · confirmed · up to date · tests

The system SHALL not link a function to a test, nor to another function, by a word of another language, of the name of a file or of a route, by the name of a type, by a method called on an object declared of another class, by a value compared, by a variable, or by what the language itself names so.

Proof: its tests passed on 2027-01-02.

Roles: Developer.

**Scenario — A file name that ends like a function**
- *GIVEN* a function `json`, and a test that expects the name "wave.json"
- *WHEN* the function changes
- *THEN* that test is not listed

<details><summary>Code and tests (6)</summary>

- code [`Sources._call`](../../diloom/behaviour_work.py#L450-L496)
- code [`Sources._types`](../../diloom/behaviour_work.py#L721-L728)
- code [`_family`](../../diloom/behaviour_work.py#L99-L101)
- test [`WorkTest.test_what_is_not_a_call`](../../tests/test_behaviour_work.py#L222-L235)
- test [`WorkTest.test_what_looks_like_a_call`](../../tests/test_behaviour_work.py#L237-L247)
- test [`WorkTest.test_a_method_of_the_same_name_elsewhere`](../../tests/test_behaviour_work.py#L249-L259)

</details>


---

<!-- sources: cap.review.work, review.work.001, review.work.002, review.work.003, review.work.004, review.work.005, review.work.006, review.work.007, review.work.008, review.work.009, review.work.010, review.work.011, review.work.012, review.work.013, review.work.014, review.work.015, review.work.016 -->
_Generated from the specification graph (version 3f8cf3d651ee, sources of 2027-01-02). Do not edit: the next render (`tools/render_views.py`) overwrites it._
