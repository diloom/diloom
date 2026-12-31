# Concepts

```text
        written down                 linked                    checked
code ───────────────► requirements ─────────► code and tests ─────────► at every change
        by a model,                  by anchors                "does it still hold?"
     corrected by you
```

## What is written

**Requirement.** One rule the product follows, in one sentence: "The system SHALL refuse to cancel an order that has
shipped." It has an id that never changes (`main.main.002`) and scenarios that show it at work.

**Scenario.** One example of a requirement: *given* a situation, *when* something happens, *then* what is seen.

**Capability.** Requirements that belong together, in one `spec.md` file: orders, sign-in, invoices.

**Unit.** A part of the code read in one go: a package, a Django app, an Odoo addon. Listed in `openspec/config.yaml`.

**Product, role, journey.** A product groups units. A role is someone who uses it. A journey is one task of a role, step
by step, each step citing the requirements it meets.

## What links it to the code

**Anchor.** The `Code:` and `Tests:` lines of a requirement: `main.py::cancel_order`. diloom checks that each one
exists. Rename the function and it tells you, with the new name when it can.

**Graph.** Everything above in one file, `openspec/graph.json`, built and checked by `diloom graph`. Editors, agents and
the generated pages read it.

## What says it is true

**Status.** What people know of a requirement:

| Status | Means |
|---|---|
| `proposed` | wanted, not built yet |
| `assumed` | read in the code, nothing else says so |
| `confirmed` | a test or a document of the project says so |
| `contradictory` | the code says one thing, a test or a document another |

**Proof.** What was really checked, from the weakest to the strongest: `none`, `anchored`, `stated`, `tested`, `passed`,
`played`. A proof holds for the code it was given on: change that code and it becomes stale.

**Suspect.** The code does this, and it looks like a bug. A question for a person.

## What happens when code moves

**Drift.** The code and a requirement no longer agree. Either a **violation**, the code broke the rule, or an
**evolution**, the rule changed on purpose and its text must follow.

## What diloom does not do

- It does not prove your code right. It says what was written, on which code, and what checked it.
- It does not replace your tests. A linked test is the best proof there is.
- It does not decide. A model drafts and gives an opinion; a person reviews.

## Where to go next

- [Writing requirements](writing-requirements.md): what makes a good one.
- [Checking changes](checking-changes.md): drift and proofs in practice.
