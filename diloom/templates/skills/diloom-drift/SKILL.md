---
name: diloom-drift
description: Check whether code changes break the functional specs (openspec/), before committing or pushing, with you judging the delegated requests. Use when the user asks if a change breaks the specs, before a push, or when the diloom pre-push hook reports drift.
---

# Drift check

1. Choose the scope:
   - staged changes: `diloom drift --staged --delegate`
   - the whole branch: `diloom drift --delegate` (merge base from the
     branch name, or add `--base origin/<target>`).
   Comment-only and formatting changes are filtered before any request; a
   requirement already judged for the same change is taken from the cache.
   When the tests of the touched modules were just run on this code, add
   `--tests <results>` (JUnit XML, or the Odoo server log of the test run):
   a failing linked test is a drift and a confirmed requirement whose linked
   tests all pass is compliant, with no request written. Never pass results
   of a run on older code.
2. `diloom next`; answer each request of step `drift` / `drift-staged`
   in the JSON format it gives (`verdicts`: compliant / drift / uncertain,
   nature violation or evolution, justification, lines, amendment). Judge
   only from the requirement text and the code shown in the request.
3. Run the `then:` command (`diloom drift --collect ...`) and read the report.
4. For each drift: if the code is wrong (violation), fix it; if the change
   is intended (evolution), review the delta proposed under
   `openspec/changes/<id>/specs/<module>/<capability>/spec.md` with the user,
   then merge it with `openspec archive <id> -y` when the OpenSpec CLI is
   installed (deterministic, no model) or by replacing the requirement block
   by hand; then `diloom graph && diloom render` and commit specs with the code.
   Ask the user which case it is when the intent is not clear.
