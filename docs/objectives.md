# Objectives and indicators

Requirements say what the product does. Objectives say what for, and indicators whether it gets there.

A product says what it is for in its Vision and what it guarantees in its
Objectives; each objective is measured by at least one indicator, in the product's
front matter, tied to the objective by its number:

```yaml
indicators:
  - id: validated
    title: "Requirements validated"
    objective: 1
    measure: validated
    target: ">= 90"
  - id: folders-a-day
    title: "Folders taken over a day"
    objective: 2
    measure: manual
    unit: "folders"
    target: ">= 200"
```

| measure | what it counts | computed by |
|---|---|---|
| `validated` | requirements of the product validated, in % | the graph |
| `journeys_passed` | journeys of the product whose last play passed on the current code, in % | the graph |
| `to_review` | requirements whose validation is to review | the graph |
| `proposed` | requirements proposed, not built yet | the graph |
| `suspect` | requirements the code may no longer meet | the graph |
| `stale` | requirements whose recorded proof no longer holds for their code or wording | the graph |
| `proved` | requirements of the product with a proof that holds (tested, passed or played), in % | the graph |
| `review_days` | days the oldest review of the owner has been waiting | Diloom Cockpit, a separate application |
| `manual` | a figure of the real use of the product, entered by hand | a person |

The target is one comparison (`>=`, `<=`, `>`, `<`, `=`) and a number. `diloom graph`
writes each indicator's value and whether it is met in `graph.json`, warns on a
missed target and on an objective no indicator measures, and refuses an indicator
naming no objective. `diloom edit product <id> --indicators-json '[...]'` replaces
the list; objectives that would leave an indicator without its objective are refused.
A journey names the objectives of its product it serves (`objectives: [1, 3]` in its
front matter, `diloom edit journey <id> --objectives 1 3`); the graph refuses a number
the product has no objective for, and `diloom edit product --objectives` refuses
objectives that would leave a journey serving one that is gone.
This closes the loop: an objective sets a target, requirements and journeys serve it,
the code meets them, and a missed target is a decision for the product owner (a new
requirement, a fixed journey, or another target).

## Where to go next

- [Set up a project with your team](team-setup.md)
- [Writing requirements](writing-requirements.md)
