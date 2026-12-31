---
id: product.diloom
type: product
title: "diloom"
status: draft
modules: [vscode, connectors, agent, profiles, review]
indicators:
  - id: setups-failing
    title: "Tool setups failing a journey"
    objective: 5
    measure: manual
    unit: "setups"
    target: "= 0"
---
# diloom

## Vision

Versioned functional specifications for an existing code base, kept in step with
the code. Developers keep the specs where the code lives (git), product owners
read and validate them, and every requirement points at the code that implements
it and the tests that verify it.

## Objectives

- A developer sees, in the editor, which requirements the code under the cursor implements.
- A broken spec is reported where it is written, with what to write instead.
- A product owner organises units into products and journeys without reading the code.
- Every user journey of diloom is played in the real editor before a release.
- A team plugs diloom into the tools it has, none, GitHub, GitLab, Jira or Confluence, and loses nothing when one is missing.
- A requested build is built by the developer's own assistant, and nothing reaches the shared code before a developer has reviewed it.
