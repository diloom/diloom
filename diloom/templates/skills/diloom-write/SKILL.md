---
name: diloom-write
description: Write or change a requirement, a scenario or a journey by hand in openspec/ (specs written forward, with a code change). Use when the user asks to add, reword, split or review a requirement, or when a code change adds or changes a behaviour that the specs must say.
---

# Write a requirement

A requirement is one observable rule. Read the capability's `spec.md` first:
its Purpose, its requirements, its design notes.

## The rules

- One rule: "[When/While/If <condition>,] the system SHALL <response>."
  One SHALL (with its SHALL NOT, if any), at most 40 words, no parentheses.
- The title states the rule in 3-8 words, as a sentence: "A rejection says
  why", not "Rejections".
- Only what a user, an API client or another unit observes. Never name
  commands, classes, methods, fields, files, tables, transactions, locks,
  widgets, menus or screen positions: the `- Code:` anchors point at the code,
  and the how goes in the `## Design notes` of the capability.
- No "so that", no "for instance": the why goes in the Purpose.
- Two outcomes joined by "and" are two requirements.
- Scenarios: declarative, one behaviour each. GIVEN a state, WHEN one event,
  THEN one observable outcome (AND for more of the same outcome). One scenario
  per outcome: the main case, then each refusal that matters. No clicks, no
  field names.
- One generic cast of examples per project (a product owner, an
  administrator, a customer); never a client's names.

## Changing what exists

- A fixed bug or a new edge case adds a scenario, or a requirement; it never
  lengthens a statement.
- Never renumber or delete an id: validations and journeys cite it. A split
  keeps the id on the main rule and gives the next free number to the others,
  with the same status; anchors go to the part they belong to.
- New behaviour from Odoo or the CLI: `diloom add requirement <capability>
  --title ... --statement ...` (status proposed), then add its scenarios.

## Objectives and indicators

- An objective of a product is what it guarantees its users, in one line, and
  something you can measure: "A product owner validates a product without git",
  not "Better specs".
- Each objective has at least one indicator in the product's front matter
  (`objective:` is its number): a measure of the graph (`validated`,
  `journeys_passed`, `to_review`, `proposed`, `suspect`), of Odoo
  (`review_days`) or `manual` (a figure of the real use), and a target such as
  `">= 90"`. A new objective comes with its indicator.
- A missed target is a decision, not a rewording: a new requirement, a journey
  to fix, or another target, said in the commit.

## Check

`diloom check <unit>` warns on a statement that is too
long, holds several SHALL, parentheses or a "so that". Fix every warning on
the requirements you touched.
