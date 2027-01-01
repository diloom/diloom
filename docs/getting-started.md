# Getting started

From an application without specs to a first requirement, then a change that breaks it. The outputs below come from a
real run on a small FastAPI shop; some are shortened.

## Your first five minutes

Two places, and mixing them up is the usual stumble: `diloom ...` runs in your **terminal**; the requests it writes go
to your **coding assistant**.

```text
TERMINAL    diloom init                       looks at the code, proposes units
TERMINAL    diloom estimate                   names a small unit to start with
TERMINAL    diloom bundle main --delegate     writes a request
ASSISTANT   "answer what diloom next lists"   writes the requirements
TERMINAL    diloom bundle main --collect      checks them and files them
TERMINAL    diloom graph                      links everything together
```

## 1. Install

```sh
uv tool install --python ">=3.10" "diloom[lsp]"   # or: pipx install "diloom[lsp]"
diloom --version
```

It needs Python 3.10 or later and git.

## 2. Look at the project

```sh
cd shop
diloom init --dry-run     # what it would propose; writes nothing
diloom init
```

`init` recognises the framework, cuts the code into **units** (one is about a package or an addon) and writes an
`openspec/` folder. It changes none of your code. It also installs instructions for your assistant in
`.agents/skills/`.

Then ask for the size of each unit:

```text
$ diloom estimate
unit                        files    lines  symbols behaviour  tests   bundle      agent      draft
main                            2       35        4         3      1       4k       100k        20k

Start with a small one: diloom bundle main --run
```

`bundle` is the tokens this guide's way of extracting takes, about 4,000 here.

## 3. Extract a unit

```text
$ diloom bundle main --delegate
1 request(s) written, 0 capabilities up to date (about 1k tokens to read)

$ diloom next
extract-main: 0/1 answered — one YAML answer per capability of unit main
  answer .diloom/requests/extract-main/main.md  ->  .diloom/answers/extract-main/main.yml
  then: diloom bundle main --collect
```

Now, in your assistant, in the same folder:

> Answer the requests that `diloom next` lists.

Then collect. diloom refuses an answer that cites code that does not exist:

```text
$ diloom bundle main --collect
openspec/specs/main/main/spec.md: 3 requirements, 0 errors, 0 warnings
```

> **Shorter:** `diloom bundle main --run` does it all in one go, with the assistant of your terminal or an API key.
> Either way, the code of the unit is sent to the model you use. [What leaves your machine](assistants.md).

## 4. Read what was written

Open `openspec/specs/main/main/spec.md`:

```markdown
### Requirement: A customer sees only their own orders
`main.main.001` · **assumed** · Order list

The system SHALL list the orders of the customer who asks, and no other order.

- Code: `main.py::list_orders`, `main.py::signed_in`
- Suspect: main.py:7: the customer is a name given in the request, so anyone can act as anyone
```

This is the moment that matters: **a model wrote this, and you are the one who knows.** For each requirement:

- the sentence is right: keep it;
- it describes a bug: a `Suspect` line often says so; fix the code, or confirm that it is wanted;
- it is wrong: correct the sentence, it is only Markdown.

**assumed** means that only the code says so. When a test proves the rule, add it and the requirement gets stronger:

```markdown
- Tests: `tests/test_orders.py::test_a_shipped_order_is_not_cancelled`
```

Then build the graph and count what is proved:

```text
$ diloom graph
0 error(s), 5 warning(s)

$ diloom query levels
none 0 · anchored 3 · stated 0 · tested 1 · passed 0 · played 0
```

Errors are links that break. Warnings, here, are requirements no user journey meets yet: they can wait.
Commit `openspec/` with your code.

## 5. Break a rule

Remove the check on shipped orders from `cancel_order`, stage the file, and ask:

```sh
git add main.py
diloom drift --staged --delegate     # then your assistant answers what `diloom next` lists
diloom drift --staged --collect
```

```text
1 drift(s) — the code no longer meets the spec. Fix the code.

❌ main.main.002      A shipped order cannot be cancelled        drift (violation)
   The check on the shipped status is gone: a shipped order is now cancelled. (main.py:L18-L24)
✅ main.declared.001  Routes reserved to members of `signed_in`  compliant
✅ main.main.003      An order of someone else is not found      compliant
```

Only the three requirements written on that function were read again, not the whole application.

> **Shorter:** `diloom drift --staged` alone does it in one go, with the assistant of your terminal or an API key.

## What diloom wrote

```text
openspec/
├── config.yaml             the units, and how to read the code
├── roles.yml               who uses the product
├── products/shop.md        what the product is for
├── specs/main/main/spec.md the requirements: the files you read and correct
└── graph.json              everything linked; built by `diloom graph`
```

## Where to go next

- [Concepts](concepts.md): the words used here, one paragraph each.
- [Checking changes](checking-changes.md): have step 5 run at each commit and on each merge request.
- [Set up a project with your team](team-setup.md): roles, journeys, review, CI.
- [Troubleshooting](troubleshooting.md): when a step does not go as shown.
