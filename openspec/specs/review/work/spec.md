---
id: cap.review.work
type: capability
module: review
title: "What the work in progress asks to look after"
description: "`diloom diff --work` adds, for the developer who is changing code: the functions changed, the requirements written on them, the tests that exercise them, those no test was found for, and the command that runs the tests."
status: draft
scope:
  in: ["the functions changed in the working copy since the base", "the requirements of the graph written on them, when the project has specs", "the tests that call them or ask for their route, straight or through other functions", "what coverage.py recorded of the last run of the tests", "the command that runs those tests"]
  out: ["running the tests (the developer, their editor)", "measuring coverage (it reads a recording that exists)", "saying that a requirement still holds (`diloom drift`)", "comparing two commits"]
---
# What the work in progress asks to look after

## Purpose

Most changes touch no route and no declared rule: a computation corrected, a
check added inside a function. `diloom diff` then says that nothing changes,
and the developer is left with the two questions of every change: which rules
must still be true, and which tests should I run. The names in the code and the
anchors of the specs answer both, without a model and in a few seconds.

## Requirements

### Requirement: The functions changed
`review.work.001` · **confirmed** · code

When a developer asks for the work in progress, the system SHALL list the functions added, changed or removed in the working copy since the base, files not yet added to git included, in the languages diloom reads and with or without a framework, and SHALL leave out those where only a comment, a docstring, the layout or the place in the file changes.

- Code: `diloom/behaviour_work.py::changed_files`, `diloom/behaviour_work.py::changed_code`, `diloom/behaviour_work.py::Reader.symbols`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_functions_changed`
- Roles: `role.developer`

#### Scenario: A docstring reworded
- **GIVEN** a function whose docstring alone changes, and another whose computation changes
- **WHEN** the work in progress is asked
- **THEN** only the second is listed

### Requirement: The tests to run
`review.work.002` · **confirmed** · tests

The system SHALL list the tests that exercise a changed function: those that call it, ask for its route by its path and verb, or are linked to one of its requirements, what their helpers and set-up do, those of the classes they inherit from included, counted as theirs; when none does, those of the nearest functions of the code that call it, from file to file, saying through which; the ones that speak most of it when they are many (thirty that call it, twelve that go through others), those of its own addon first in Odoo; and the tests changed themselves. A name defined in several places SHALL count only where its module is imported, its class is named or, in Odoo, in its addon or beside its model; a method that computes an Odoo field is reached through the field, a constraint by a test that creates a record of its model, a route extended without its path by the path of the one it extends; a method Odoo runs by itself that no test reaches otherwise is given the tests of its addon named after it, else those that create records of its model, said to be likely.

- Code: `diloom/behaviour_work.py::Sources.of`, `diloom/behaviour_work.py::Sources._call`, `diloom/behaviour_work.py::Sources._concerns`, `diloom/behaviour_work.py::Sources._read`, `diloom/behaviour_work.py::Sources.exercised`, `diloom/behaviour_work.py::Sources.callers`, `diloom/behaviour_work.py::Sources._nearest`, `diloom/behaviour_work.py::Sources._bases`, `diloom/behaviour_work.py::Sources._extended`, `diloom/behaviour_work.py::Sources._about`, `diloom/behaviour_work.py::uri_re`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_tests_that_call_it`, `tests/test_behaviour_work.py::WorkTest.test_through_another_function`, `tests/test_behaviour_work.py::WorkTest.test_a_route_asked_by_its_path`, `tests/test_behaviour_work.py::WorkTest.test_a_name_defined_twice`, `tests/test_behaviour_work.py::WorkTest.test_a_name_defined_once`, `tests/test_behaviour_work.py::WorkTest.test_through_other_files`, `tests/test_behaviour_work.py::WorkTest.test_many_tests_through_it`, `tests/test_behaviour_work.py::WorkTest.test_many_tests_that_call_it`, `tests/test_behaviour_work.py::WorkTest.test_a_field_computed`, `tests/test_behaviour_work.py::WorkTest.test_odoo_from_another_addon`, `tests/test_behaviour_work.py::WorkTest.test_odoo_inherited_by_the_tests`, `tests/test_behaviour_work.py::WorkTest.test_odoo_the_same_addon_first`, `tests/test_behaviour_work.py::WorkTest.test_odoo_called_by_odoo`, `tests/test_behaviour_work.py::WorkTest.test_odoo_route_extended`, `tests/test_behaviour_work.py::WorkTest.test_odoo`
- Roles: `role.developer`

#### Scenario: A route tested by its address
- **GIVEN** a test that posts to /orders/3 and another that reads it
- **WHEN** the function that answers POST /orders/{id} changes
- **THEN** only the first test is listed

#### Scenario: The same name elsewhere
- **GIVEN** two classes with a method `load`, each with its test
- **WHEN** one of the methods changes
- **THEN** the test of the other is not listed

#### Scenario: Tested two files away
- **GIVEN** a function called by another module, itself called by the function a test names
- **WHEN** the first function changes
- **THEN** that test is listed, with the function it goes through

### Requirement: No test found is said, not judged
`review.work.003` · **confirmed** · tests

The system SHALL list apart the functions added or changed that no test was found for, saying that a test may reach them another way, and SHALL not count there what it cannot know (fields, constants, records, an Odoo route that extends one of another module without its path) nor the fixtures and helpers of the tests. What nobody writes a test for SHALL be with the other code changed, saying why: a migration, the data made for tests or to fill a database, a method only declared, a constructor that only keeps its arguments.

- Code: `diloom/behaviour_work.py::_shown`, `diloom/behaviour_work.py::_helps_tests`, `diloom/behaviour_work.py::no_test_asked`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_no_test_found`, `tests/test_behaviour_work.py::WorkTest.test_helpers_of_the_tests`, `tests/test_behaviour_work.py::WorkTest.test_no_test_asked`, `tests/test_behaviour_work.py::WorkTest.test_odoo`
- Roles: `role.developer`

#### Scenario: A function nobody tests
- **GIVEN** a new function no test names
- **WHEN** the work in progress is asked
- **THEN** it is under "No test found"

### Requirement: The requirements to keep true
`review.work.004` · **confirmed** · requirements

Where the project has specs, in the repository or in the folder given, the system SHALL list the requirements written on the functions changed or removed, each with its id, the line of its spec and those functions; without specs it SHALL say nothing of them.

- Code: `diloom/behaviour_work.py::requirements`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_requirements_to_keep_true`
- Roles: `role.developer`

#### Scenario: The code of a requirement changes
- **GIVEN** a requirement anchored on a function
- **WHEN** the function changes
- **THEN** the requirement is listed with the function, and its tests are among the tests to run

### Requirement: The command that runs them
`review.work.005` · **confirmed** · tests

The system SHALL give the command that runs the tests listed with the tool the project uses (pytest, unittest, Django, artisan, Vitest, Jest), file names quoted for the shell, by file when they are more than sixty; when it cannot tell the command, as in Odoo, it SHALL give the tests as the tool names them and no command.

- Code: `diloom/behaviour_work.py::command`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_the_command`, `tests/test_behaviour_work.py::WorkTest.test_the_command_works`, `tests/test_behaviour_work.py::WorkTest.test_odoo`
- Roles: `role.developer`

#### Scenario: An Odoo addon
- **GIVEN** a method of an addon tested in it
- **WHEN** it changes
- **THEN** its tests are given as test tags, without a command

### Requirement: Only asked for the work in progress
`review.work.006` · **confirmed** · diff

The system SHALL add these sections to `diloom diff` only when asked with `--work`, the comparison without it unchanged, and SHALL refuse `--work` with two revisions or for a change request.

- Code: `diloom/behaviour.py::main`, `diloom/behaviour_work.py::text`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_only_when_asked`
- Roles: `role.developer`

#### Scenario: Two commits
- **WHEN** a developer asks `diloom diff v1..v2 --work`
- **THEN** the command says that it reads the working copy

### Requirement: What the tests really ran
`review.work.007` · **confirmed** · tests

Where coverage.py left a recording, `.coverage` at the root of the repository or of the application or the file given with `--coverage`, the system SHALL count for a changed function the tests the recording says ran it, before those found by names, even when the function has moved since; a function run without the tests being recorded SHALL not be under "No test found"; one not run SHALL say on which day. A recording made on another version of the file SHALL say nothing, and the file SHALL only be read, without coverage.py installed.

- Code: `diloom/coverage_data.py::Recording`, `diloom/coverage_data.py::ran`, `diloom/coverage_data.py::tests_of`, `diloom/behaviour_work.py::Recorded`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_what_the_tests_ran`, `tests/test_behaviour_work.py::WorkTest.test_a_recording_of_another_version`
- Roles: `role.developer`

#### Scenario: A function no test names
- **GIVEN** a recording where two tests ran a function neither of them names
- **WHEN** the function changes
- **THEN** both tests are listed, and it is not under "No test found"

#### Scenario: A recording out of date
- **GIVEN** a recording whose lines are not those of the file, now or at the base
- **WHEN** a function of the file changes
- **THEN** its tests are looked for by names

### Requirement: Other languages, with parsers diloom did not write
`review.work.008` · **confirmed** · code

Where the optional parsers of a language are on the machine, the system SHALL read its functions for the work in progress as it does in the languages it reads itself, with the class that holds them, the tests known by their name, by what is written on them or, in a file of tests without such a function, as the whole file: Go, Java, Ruby, C#, Rust, Kotlin, Scala, Swift, Elixir, Lua, R and Solidity, those for which the pack gives whole functions. A function SHALL be linked to a test of the same language only when its name is of several words and defined once, or its class is named, or it is in the same folder, or its module is written before it or imported. Their routes and guards SHALL not be read here (for Spring, see `review.behaviour.016`), nor a command given for their tests.

- Code: `diloom/languages.py::parse`, `diloom/languages.py::by_name`, `diloom/languages.py::is_test`, `diloom/behaviour_work.py::Sources._call_there`, `diloom/behaviour_work.py::Sources._definitions_there`
- Tests: `tests/test_languages.py::LanguagesTest.test_every_language`, `tests/test_languages.py::LanguagesTest.test_the_text_of_a_string`, `tests/test_languages.py::LanguagesTest.test_what_is_a_test`, `tests/test_languages.py::WorkLanguagesTest.test_go`, `tests/test_languages.py::WorkLanguagesTest.test_java_and_ruby`, `tests/test_languages.py::WorkLanguagesTest.test_a_function_of_another_module`, `tests/test_languages.py::WorkLanguagesTest.test_rust_tests_beside_the_code`
- Roles: `role.developer`

#### Scenario: A common name in Go
- **GIVEN** two packages with a function `Routes`, each called by a test
- **WHEN** one of the functions changes
- **THEN** only the test that writes its package before the name is listed

### Requirement: Nothing downloaded without being asked
`review.work.009` · **confirmed** · code

The system SHALL download the parser of a language only when asked by `diloom languages --get`, never while it reads code; without it, it SHALL name the language of the files changed that it did not read and give the command, and read the rest.

- Code: `diloom/languages.py::_engine`, `diloom/languages.py::fix`, `diloom/languages.py::main`, `diloom/behaviour_work.py::changed_code`
- Tests: `tests/test_languages.py::NotReadyTest.test_said_with_what_to_do`, `tests/test_languages.py::NotReadyTest.test_the_command`, `tests/test_languages.py::LanguagesTest.test_nothing_downloaded_while_reading`
- Roles: `role.developer`

#### Scenario: A Go file without its parser
- **GIVEN** a change to a Go file and to a Python file
- **WHEN** the work in progress is asked and the Go parser is not on the machine
- **THEN** the Python functions are listed, and the Go file is under "Files not read" with the command

### Requirement: What a route needs comes first
`review.work.010` · **confirmed** · tests

Among the functions no test was found for, the system SHALL give first those that answer a route, those that change something before those that only read, then those a route goes through without a doubt, naming the route for both, then the others, the components of the screens, and last the scripts and tools beside the application; and SHALL say how many are behind a route.

- Code: `diloom/behaviour_work.py::Sources.route_of`, `diloom/behaviour_work.py::Served`, `diloom/behaviour_work.py::_first`, `diloom/behaviour_work.py::_shown`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_behind_a_route_first`, `tests/test_behaviour_work.py::WorkTest.test_behind_a_laravel_route`
- Roles: `role.developer`

#### Scenario: A computation two calls below a route
- **GIVEN** a function no test names, called by another that POST /orders calls
- **WHEN** it changes
- **THEN** it is listed as "used by POST /orders", before a function no route reaches

### Requirement: What a JavaScript test goes through
`review.work.011` · **confirmed** · tests

In JavaScript and TypeScript, the system SHALL count for a test the functions, components and values it uses of its file, in the blocks around it, with what runs before and after it, and a test file that declares no test as one test.

- Code: `diloom/behaviour_work.py::Sources._read`, `diloom/behaviour_work.py::Sources._call`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_what_a_javascript_test_goes_through`, `tests/test_behaviour_work.py::WorkTest.test_javascript_tests_of_every_extension`, `tests/test_behaviour_work.py::WorkTest.test_a_name_defined_twice_in_javascript`
- Roles: `role.developer`

#### Scenario: A component shown by a helper
- **GIVEN** a test that calls `show()`, a function of its file that renders a component
- **WHEN** the component changes
- **THEN** that test is listed

### Requirement: Fixtures and helpers kept in another file
`review.work.012` · **confirmed** · tests

In Python, JavaScript and TypeScript, the system SHALL count for a test the fixtures it is given by a `conftest.py` above it and the functions it uses of a file of helpers.

- Code: `diloom/behaviour_work.py::Sources._helping`, `diloom/behaviour_work.py::Sources._helpers`, `diloom/behaviour_work.py::Sources._is_helper`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_through_a_helper_kept_in_another_file`
- Roles: `role.developer`

#### Scenario: A fixture that calls the function
- **GIVEN** a fixture `shop` that calls `open_shop`, and two tests, one of which is given `shop`
- **WHEN** `open_shop` changes
- **THEN** only that test is listed

### Requirement: A route declared in another file
`review.work.013` · **confirmed** · tests

Where a route is declared apart from the function that answers it, as in Laravel and Django, the system SHALL find the tests that ask for it by the path the application serves or by the name of the route.

- Code: `diloom/behaviour_work.py::Sources._asked_at`, `diloom/behaviour_work.py::Served.of`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_a_laravel_controller_asked_by_its_route`, `tests/test_behaviour_work.py::WorkTest.test_a_django_view_asked_by_its_route`
- Roles: `role.developer`

#### Scenario: A route asked by its name
- **GIVEN** a test that calls `reverse("shop:bill-detail")`
- **WHEN** the view of that route changes
- **THEN** that test is listed

### Requirement: What Laravel calls by itself
`review.work.014` · **confirmed** · tests

The system SHALL know a job, a middleware and the authorization of a request by their class, and a scope by its name without the prefix.

- Code: `diloom/behaviour_work.py::searched`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_what_laravel_calls_by_itself`
- Roles: `role.developer`

#### Scenario: A job dispatched
- **GIVEN** a test that calls `SendBill::dispatch(1)`
- **WHEN** `SendBill.handle` changes
- **THEN** that test is listed

### Requirement: Large projects
`review.work.015` · **confirmed** · tests

The system SHALL read each file once, and SHALL leave out the scripts a bundler wrote.

- Code: `diloom/behaviour_work.py::Reader.symbols`, `diloom/behaviour_work.py::_built`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_a_script_built_by_a_tool`
- Roles: `role.developer`

#### Scenario: A built script in git
- **GIVEN** a script of a few lines of thousands of characters
- **WHEN** it is built again
- **THEN** none of its functions is listed

### Requirement: The same word is not the same function
`review.work.016` · **confirmed** · tests

The system SHALL not link a function to a test, nor to another function, by a word of another language, of the name of a file or of a route, by the name of a type, by a method called on an object declared of another class, by a value compared, by a variable, or by what the language itself names so.

- Code: `diloom/behaviour_work.py::Sources._call`, `diloom/behaviour_work.py::Sources._types`, `diloom/behaviour_work.py::_family`
- Tests: `tests/test_behaviour_work.py::WorkTest.test_what_is_not_a_call`, `tests/test_behaviour_work.py::WorkTest.test_what_looks_like_a_call`, `tests/test_behaviour_work.py::WorkTest.test_a_method_of_the_same_name_elsewhere`
- Roles: `role.developer`

#### Scenario: A file name that ends like a function
- **GIVEN** a function `json`, and a test that expects the name "wave.json"
- **WHEN** the function changes
- **THEN** that test is not listed
