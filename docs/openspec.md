# diloom and OpenSpec

[OpenSpec](https://github.com/Fission-AI/OpenSpec) is a format and a workflow to agree with your coding assistant on a
change before it is written. diloom takes over once the change is in: it links each requirement to the code that
applies it and the tests that prove it, and tells you when a later change breaks one.

```text
OPENSPEC   propose  →  apply  →  archive        what the product should do now
DILOOM                              link  →  graph  →  drift     and whether it still does
```

## On a project that uses OpenSpec

```sh
diloom init        # adds its keys to openspec/config.yaml, keeps yours
diloom link        # an id for each requirement, and the code it could be linked to
```

```text
main.orders.002  Order cancellation
    not linked to its code yet
    could be (the change 2026-12-31-add-order-cancellation, then the closest words):
      code  main.py::cancel_order, main.py::ORDERS, main.py::list_orders
      tests tests/test_orders.py::test_a_shipped_order_is_not_cancelled
```

Then ask your coding assistant to **"link the specs to the code"**. It chooses among those functions and tests, and
shows you what it proposes. You have the last word:

```sh
diloom link --accept                     # all of them are right
diloom link --accept main.orders.002     # or only this one
diloom link main.orders.002 --code main.py::cancel_order --tests tests/test_orders.py::test_a_shipped_order_is_not_cancelled
diloom graph
```

If the change wrote the first tests of the project, `diloom link` may say they are in no unit: add their folder to the
unit in `openspec/config.yaml`, so that diloom reads them.

No assistant at hand: `diloom link --run` asks the [model you configured](assistants.md). Until you accept a link, its
requirement never counts as confirmed.

**Your specs do not change.** OpenSpec replaces the whole text of a requirement when a change is archived, so diloom
writes nothing in it: the ids, the code and the tests are in `openspec/diloom-links.yml`. Commit that file. Delete it
and OpenSpec notices nothing.

## After a change is archived

Nothing breaks and nothing has to be run. When the assistant archives the change, it proposes the links of the new
requirements by itself: `diloom init` wrote that guidance in `openspec/config.yaml` (`operations.archive.guidance`), where
OpenSpec reads it. If your file already had `operations`, it was left alone: add the line yourself. Run `diloom link` when
you want to see what moved:

| The change | What diloom does |
|---|---|
| rewords a requirement | keeps its links, and says they are to check: `diloom link --accept` once they are right |
| renames one | follows it: same id, same links |
| adds one | gives it an id, to link |
| removes one | takes it out; its id is never given again |

When the code changes a rule on purpose, `diloom drift` writes an OpenSpec change under `openspec/changes/`:
`openspec archive <id>` merges it into the spec like any other.

## Or move the specs into the layout of diloom

`diloom link` is for a project that goes on with OpenSpec. To leave it, or to take in the specs of another folder,
`diloom import openspec` writes them again in the layout of diloom, described below.

## What OpenSpec reads

diloom writes what OpenSpec 2.x reads (checked with the `openspec` CLI 2.3.0):
`openspec validate --all` passes on diloom specs (the `Code:` / `Tests:` /
`Roles:` lines count as requirement text, hence "very long" warnings), and a
drift change under `openspec/changes/<id>/` (`proposal.md` plus
`specs/<module>/<capability>/spec.md` with `## MODIFIED` / `## ADDED
Requirements`) is merged by `openspec archive <id>` without a model, the id
line and anchors kept. Violations write no delta: they are code fixes. The
project file is `openspec/config.yaml`, the name OpenSpec and its editor
extensions look for; diloom's keys (`profile`, `code_root`, `units`...) sit
next to OpenSpec's, and an older `config.yml` is still read. Specs kept
outside the code (`--spec-root`) match OpenSpec stores; worksets (beta) are a
local list of folders and need nothing from diloom.

## Bring OpenSpec specs into diloom

The other way needs one pass: a spec written for OpenSpec has no id line, no
anchors and no unit, and the graph rejects it. `diloom import openspec
<source> --unit <unit>` (a project, its `openspec/`, its `specs/` or one
`spec.md`) shows what it would write; `--write` writes each spec to
`openspec/specs/<unit>/<capability>/spec.md`, word for word, with a front matter
and each requirement given an id line `<unit>.<capability>.NNN` · **proposed**
(an id already written for that capability is kept); scenario steps become
GIVEN/WHEN/THEN/AND. `--move` removes the originals it wrote again (specs kept in
the project's own `openspec/specs/<capability>/`), `--force` overwrites a
capability that exists. Specs already in diloom's layout are left out, and the
changes still open under `openspec/changes/` are named, to `openspec archive`
first. Then anchor each requirement in its code (`- Code:`, `- Tests:`) and make
it `assumed`, or `confirmed` when a test proves it.

## Where to go next

- [Writing requirements](writing-requirements.md): the lines diloom adds to a requirement.
- [Checking changes](checking-changes.md): where the amendments come from.
