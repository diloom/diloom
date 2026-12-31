# Writing requirements

A requirement says one thing the product does, in a sentence someone who does not read code can check. diloom drafts
them from the code; this page is for whoever corrects them or writes the next one.

## What a capability file looks like

OpenSpec layout, one file per capability:

```markdown
---
id: cap.<unit>.<capability>
module: <unit>
product: product.<slug>
title: ...
status: draft
---
# Title

## Purpose
...

## Requirements

### Requirement: Debit expiring credits first
`<unit>.<capability>.003` · **confirmed** · debit

The system SHALL debit ...

- Code: `<symbol key>`
- Tests: `<test key>`
- Roles: `role.customer`
- Suspect: only when the behaviour looks like a bug

#### Scenario: ...
- **GIVEN** ...
- **WHEN** ...
- **THEN** ...

## Design notes
- `<unit>.<capability>.003`: how it is done, when worth keeping (optional)
```

## Writing a requirement

A requirement is one observable rule; the same rules are given to the models
that extract specs and, through the `diloom-write` skill, to the assistant that
writes them with the code (`diloom/style.py`):

- "[When/While/If <condition>,] the system SHALL <response>.": one SHALL, at
  most 40 words, no parentheses.
- The title states the rule ("A rejection says why"), not a topic.
- Only what a user, an API client or another unit observes: no commands,
  classes, fields, files, transactions, widgets, menus or screen positions. The
  code is on the anchors; the how, when worth keeping, in `## Design notes`.
- No "so that" or "for instance": the why goes in the Purpose.
- Scenarios declarative, one behaviour each, one per outcome (the main case and
  each refusal); one generic cast of examples, never a client's names.
- A fixed bug adds a scenario or a requirement; it never lengthens a statement.

`diloom check` warns on a statement over 40 words, with several SHALL,
parentheses or a "so that".

## Status, and changing a requirement

`confirmed` (a test or a project document states it), `assumed` (code
alone), `contradictory`, or `proposed`: written before its code, as specs to
build. A proposed requirement needs no code anchor, and its scenarios may come
later; once its code exists, make it `assumed` or `confirmed` (the graph warns
about a proposed requirement that already has code). `diloom add requirement
<capability> --title T --statement S [--roles ...] [--scenario NAME --when W --then T]
[--commit --author "Name <mail>"]` appends one with the next free id. Anchors are symbol keys `<path>::<name>`: relative to the
addon on the odoo profile, to the code root otherwise.

A rule and its examples change together: `diloom edit requirement <id> --scenario NAME
[--given G] [--when W] [--then T] [--rename-scenario NEW]` rewrites a step of a
scenario (with its AND lines; an empty value removes the step) or adds the scenario,
and `--drop-scenario NAME` removes one. `diloom validate` keeps in each entry of
`openspec/validations/<product>.yml` a fingerprint (`wording`) of what was validated:
the title, the statement and the scenarios. Reworded afterwards, the requirement is
to review again for that product: the graph marks the validation `reworded` and warns,
and `diloom validate <product>` shows it.
`diloom history <id> --json --diff` adds to each commit what it changed in the
element: its block (or its validation entry) before and after.
`diloom edit journey <journey.id> [--title T] [--goal G] [--role R] [--status S]
[--steps-json '[{"text": "...", "requirements": ["id", ...]}, ...]']` changes a
journey: the steps are given as a whole, written in the indentation the file uses,
and the capabilities of the requirements they cite are added to `capabilities:` (so
the graph stays valid); a new title or goal follows in the markdown body.
`diloom add journey <product> --role R --title T [--goal G]` writes a journey with a
first step to fill, `diloom add product --title T [--vision V] [--units ...]` a product
page (its units stay in their other products). `diloom remove requirement|journey|product
<id>` keeps the graph valid: a requirement leaves the journeys citing it and the
validations given on it, in the same commit; the last requirement of a capability stays
(removed with its code); a product stays while journeys name it or while it alone holds
a unit. All take `--commit --author "Name <mail>"`.

## Where to go next

- [Concepts](concepts.md): anchors, proofs, journeys.
- [Checking changes](checking-changes.md): what happens when the code moves.
