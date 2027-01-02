# Command line

`diloom <command> --help` gives the options of a command. Two are found nearly everywhere: `--repo`, the folder of the
code, and `--spec-root`, the folder holding `openspec/` (by default the code itself).

The **Model** column says when a model is called. Everything else runs offline.

## Start

| Command | Does | Model |
|---|---|---|
| `diloom init [--dry-run] [--json]` | writes `openspec/` for the application found: units, roles, product, CI job | no |
| `diloom doctor` | says whether the project is ready, and what to run | no |
| `diloom estimate` | the size of each unit and the tokens it takes | no |
| `diloom tools`, `diloom update` | the assistants supported; refreshes the skills installed | no |

## Write the specs

| Command | Does | Model |
|---|---|---|
| `diloom bundle <unit> --delegate`, then `--collect` | extracts a unit with your assistant | yours |
| `diloom bundle <unit> --run` | the same in one go | yes |
| `diloom declared <unit>` | the rules the code declares: access, constraints, schedules | no |
| `diloom check <unit>` | checks the spec files | no |
| `diloom prove [<unit>]` | links requirements to the tests already written | yes |
| `diloom suspects` | the suspected bugs, and their triage | no |
| `diloom add`, `edit`, `remove` | changes a requirement, a journey or a product, the graph kept valid | no |
| `diloom link`, `--accept` | links the specs of OpenSpec to the code, their files left as they are | no |
| `diloom link --delegate`, `--collect`, `--run` | proposes the code and the tests of each requirement, to accept | your assistant, or yes with `--run` |
| `diloom import openspec <source> --unit U` | moves OpenSpec specs into the layout of diloom | no |
| `diloom next` | the requests waiting for your assistant | no |

## Read them

| Command | Does | Model |
|---|---|---|
| `diloom graph [--check]` | builds and checks `openspec/graph.json` | no |
| `diloom query show <id>` | one requirement and everything linked to it | no |
| `diloom query levels`, `untested`, `orphans`, `cases` | what is proved, what is not | no |
| `diloom history <id>` | who changed it, and when | no |
| `diloom render [--site public]` | the pages of `docs/`, and one HTML site | for the plain-language texts; `--no-llm` without |
| `diloom lsp`, `diloom mcp` | serve the specs to an editor, to an agent | no |

## Check a change

| Command | Does | Model |
|---|---|---|
| `diloom drift [--staged]` | does the code still meet the requirements it touches? | yes, or `--delegate` |
| `diloom hooks install` | checks at each commit and push | no, unless asked |
| `diloom proofs stamp --results <junit>` | records a test run as proof | no |
| `diloom diff [BASE[..HEAD]]` | what a change does to routes, guards and rules (experimental) | no |
| `diloom diff --accept ROUTE --reason WHY` | this alert is meant: kept with the reason in `.diloom-accepted.yml` | no |
| `diloom diff --withdraw ROUTE` | an alert accepted is one again | no |
| `diloom diff --work` | also the functions changed, those with no test found, and the tests to run | no |
| `diloom story` | a product told release by release, on one HTML page | no |

## Organise a product

| Command | Does | Model |
|---|---|---|
| `diloom product`, `domains`, `roles` | products, their domains, who uses them | for the drafts |
| `diloom journeys list`, `new`, `draft` | the tasks of each role | `draft` |
| `diloom validate <product>` | what the business accepted | no |
| `diloom split <module>` | cuts a large Odoo addon into units | no |

## Connect

| Command | Does | Model |
|---|---|---|
| `diloom connectors --check` | the tools plugged in, and whether they answer | no |
| `diloom ticket`, `diloom change` | tickets and change requests, in JSON | no |
| `diloom agent queue`, `run`, `status`, `submit`, `discard` | the local agent builds a ticket | your assistant |
| `diloom publish` | the specs as Confluence pages, read-only | no |

`diloom --help` lists the rest.

## Where to go next

- [Getting started](getting-started.md)
- [Working with your assistant](assistants.md)
