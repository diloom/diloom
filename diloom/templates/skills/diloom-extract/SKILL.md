---
name: diloom-extract
description: Write or refresh the functional specs of one unit of the code with diloom, the model work being done by you through delegated requests. Use when the user asks for specs of a module, area or unit, or after a large change of one.
---

# Extract the specs of a unit

1. `diloom estimate` if the unit is new: size and expected tokens. Units
   flagged `split` should be split in `openspec/config.yaml` first.
2. `diloom bundle <unit> --delegate`: one request per capability group
   (code cut per symbol, entry-point sheet, skeleton, rules), only for the
   groups whose request changed since their last answer. "up to date: nothing
   to ask" means no work: do not use `--force` unless the user asks.
3. `diloom next`, then answer every request of step `extract-<unit>`:
   a YAML document as described at the top of the request, citing code by the
   `[n]` numbers of its headers. Write only the YAML to the answer path.
   - One requirement per business rule, at least one scenario each.
   - Each statement one observable rule (the rules of `diloom-write`): no
     method or field names in it, no "so that"; the code goes on its anchors.
   - Keep a suspect candidate only after checking it in the code shown.
4. `diloom bundle <unit> --collect`: emits the Markdown specs, checks them
   and runs the gate. A `spec.md` edited by a person is kept: the new
   extraction is written to `spec.extracted.md` next to it. Merge the two with
   the user (keep reviewed statuses, `Tests:` lines and settled Suspect
   decisions), then delete `spec.extracted.md`; never overwrite unasked. If the gate writes a `verify-<unit>` request, answer it
   (`findings: [{entry: n, issue: ... or "none"}]`) and run `--collect` again.
5. Read `openspec/specs/<unit>/_extraction_report.md` (coverage, suspects)
   with the user. Then `diloom graph && diloom render` (see diloom-render).
