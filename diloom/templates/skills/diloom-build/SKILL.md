---
name: diloom-build
description: Build what a product owner requested from Odoo (Diloom Cockpit): read the build ticket of the tracker (GitHub issue, GitLab issue or Jira work item), implement its requirements with their tests, and open the change request that closes it. Use when the user gives a ticket number or link to build, says "/diloom-build #42", or asks to take a diloom ticket.
---

# Build a requested ticket

A product owner validated requirements in Odoo and asked for their build: Odoo
opened a ticket on the forge, and follows it until its change request is
merged. The ticket is the whole contract. You build what it asks, nothing
more, and you never change what was validated.

## 1. Read the ticket

- Any tracker: `diloom ticket read <n|KEY>` (JSON: open, assignee, last
  comment, change requests), with the tracker the project plugs
  (`diloom connectors` says which).
- GitHub: `gh issue view <n> --json number,title,body,assignees,url`
- GitLab: `glab issue view <n> --output json`
- Jira: the work item `SHOP-12` in the browser, or the Jira tool of your
  assistant, if any.

Its body ends with the block Odoo wrote, hidden in a comment on GitHub and
GitLab:

```
<!-- diloom
request: 12
project: shop
product: product.shop
journey: journey.place-an-order
requirements: [shop.orders.001, shop.orders.002]
-->
```

On Jira it is the same lines in a code block of language `diloom` (Jira has no
hidden comments):

````
```diloom
request: 12
...
```
````

No block: this is not a diloom ticket; say so and stop.

Take the ticket on the forge if nobody has (`gh issue edit <n> --add-assignee
@me`, `glab issue update <n> --assignee @me`): Odoo shows the request as taken
by you. On Jira, assign the work item to yourself.

## 2. Read the specs, not only the ticket

The ticket copies the rules for the reader; the source is `openspec/` in your
checkout, up to date with the base branch (below).

- For each key: `diloom query show <key>`. Read the requirement in its
  `spec.md`, its scenarios, the Purpose of its capability and its
  `design.md` (the how is there).
- The journey, if any: `openspec/journeys/<name>.md`, its steps and its
  `played_by` test.
- A key missing, or a requirement neither `proposed` nor validated in
  `openspec/validations/<product>.yml`: the ticket is stale. Ask (step 7)
  rather than guess.

## 3. Branch

`git switch -c build/<n>-<short-title>` from the base branch, freshly
pulled. The base branch is `agent.base` in `openspec/config.yaml` (an Odoo
series such as `19.0`, or the integration branch of the team); when none is
named, the default branch of the repository.

## 4. Build

- The code does what each statement says and each scenario shows: one test per
  scenario at least, named after it, in the project's tests (`tests:` in
  `openspec/config.yaml`).
- Then the anchors of each requirement: `- Code:` the symbols that implement
  it, `- Tests:` the tests of its scenarios (`<path>::<Class>.<method>`).
  Status `proposed` becomes `confirmed` once a test states it, `assumed` if
  only the code does. Use `diloom edit requirement <id> ...` or edit the
  lines by hand, every other byte kept.
- Never reword a statement, a title or a scenario: the product owner validated
  that wording, and a change sends it back to review. If the rule cannot be
  built as written, or contradicts another, stop and ask (step 7).
- Design choices go in the `design.md` of the capability, with the ids they
  serve.

## 5. Check

Run, and fix until clean:

1. The project's tests for what you touched, then the whole suite when it
   is affordable.
2. `diloom graph` (broken anchors refuse) and `diloom check <unit>`.
3. The journey of the ticket, if it has a `played_by` test.
4. The drift check of the branch (skill diloom-drift): every drift is a
   violation to fix; there is no intended evolution in a build ticket.

## 6. Commit and open the change request

- Commits carry a trailer per requirement they build, for the history Odoo
  reads: `git commit -m "<what>" --trailer "Diloom-Requirement: shop.orders.001"`.
  An agent's commits also say so (`Diloom-Agent`, `Diloom-Model`,
  `Diloom-Session`, `Diloom-Ticket`); the local agent adds them itself.
- Push the branch, then open the change request against the base branch.
  Its description says `Closes #<n>` (Odoo links it to the request through
  that) and serves two reviews:
  - `## For the product owner`: requirement by requirement, in plain
    language, what a user can now do and how to check it in the application;
    no file, class or command names. Odoo shows it to the owner.
  - `## For the technical review`: what changed and where, how each
    requirement is tested, what could not be run. A Jira ticket
  is closed by no forge: name its key (`SHOP-12`) in the branch and in the
  title, which is how the change request is found:
  - `gh pr create --fill --body "Closes #<n> ..."`
  - `glab mr create --fill --description "Closes #<n> ..."`
- Never merge it yourself: a developer reviews and merges. Once merged, Odoo
  marks the request delivered and asks the product owner to check it.

## 7. When something is unclear

The product owner answers in Odoo, not in the code. Comment on the ticket: the
key, what is unclear, the options you see. Then:

- with a developer beside you: tell them, and wait;
- alone (a CI run, no one to answer): stop there, without a change request.

To refuse the ticket (the rule is wrong, or already built), close it with a
comment that says why: Odoo marks the request refused, with that comment as its
reason, and gives it back to the product owner.
