---
name: diloom
description: Functional specs kept in step with the code (openspec/ + diloom). Use when the user asks whether a change breaks the specs, wants specs for part of the code, wants the spec site regenerated, or when a diloom git hook reports something. Routes to diloom-extract, diloom-write, diloom-drift, diloom-render and diloom-build.
---

# diloom

`openspec/` holds versioned functional specs reverse-engineered from the code:
capabilities, requirements (`<unit>.<capability>.<NNN>`, status confirmed /
assumed / contradictory, `- Code:` anchors, `- Suspect:` lines when the code
looks wrong, `- Contradiction:` lines saying why a requirement is contradictory),
journeys, roles.
`diloom` is the CLI that builds, checks and renders them. It never needs a
model connector here: every model task is *delegated* to you.

## How delegation works

1. A step run with `--delegate` writes self-contained requests under
   `.diloom/requests/<step>/` and records them.
2. `diloom next` lists what is waiting: each request, the exact file where
   its answer goes, and the command to run afterwards.
3. Answer each request: read it, write ONLY the answer (YAML or JSON, as the
   request says) to the answer path. Requests carry everything needed; do not
   explore the code base to answer them. They are independent: if you can run
   sub-agents, answer them in parallel.
4. Run the `then:` command printed by `diloom next` (`--collect`). It
   validates the answers and continues; it may write a second round of requests.
5. Repeat until `diloom next` says nothing is waiting.

## Specs of OpenSpec

A project may keep its specs as OpenSpec writes them (`openspec/diloom-links.yml` exists, or the
specs have no front matter). Never add ids, `- Code:` or `- Tests:` lines to them. After a change is
archived, or when the user asks to link the specs to the code:

1. `diloom link --delegate`, then answer the request `diloom next` names: choose only among the
   candidates it gives.
2. `diloom link --collect`, then show the user each requirement with the code and tests proposed.
3. `diloom link --accept [<id>...]` only for what the user agrees with; to correct one:
   `diloom link <id> --code <file>::<function> --tests <file>::<test>`. Then `diloom graph`.

## Which skill

| The user wants | Skill |
|---|---|
| specs for a unit (first time, or refresh) | `diloom-extract` |
| to add, reword or split a requirement by hand | `diloom-write` |
| to know whether the branch or the staged changes break the specs | `diloom-drift` |
| the docs / HTML site regenerated after a spec change | `diloom-render` |
| to build a ticket a product owner requested from Odoo | `diloom-build` |

## Deterministic commands (no model)

- `diloom entries <unit>`: entry points with guard, inputs, effects, signals
  (`openspec/specs/<unit>/_entries.md`).
- `diloom check <unit>`, `diloom report <unit>`: format and coverage.
- `diloom graph`: rebuild `openspec/graph.json` (refuses on broken anchors).
- `diloom precommit` / `diloom prepush`: what the git hooks run (broken
  anchors with rename hints, access changes, graph/docs freshness). They never
  call a model by default: when the pre-push hook reminds that the drift check
  was not run, offer to run it (skill diloom-drift).

## Rules

- Never edit generated files (`_facts.json`, `_entries.*`, `_bundle/`,
  `_extraction_report.md`, `graph.json`, `docs/`, `.diloom/requests/`).
- Specs, amendments and answers are written in English.
- A requirement is one observable rule: one SHALL, 40 words at most, no how
  (commands, classes, screens) and no why ("so that"); see `diloom-write`.
- A `- Suspect:` line is a claim about the code: re-read the code before
  presenting it to the user as verified.
- A `contradictory` requirement says on a `- Contradiction:` line what the code,
  the tests and the docs each say; keep that apart from the Suspect lines.
