---
name: diloom-render
description: Rebuild the spec graph, the docs/ views and the HTML site after the specs changed, with you writing the delegated plain-language texts. Use after editing openspec/, after accepting an amendment, or when the pre-commit hook says graph.json or docs/ are stale.
---

# Render

1. `diloom graph` - must report 0 errors (a broken anchor names the
   requirement; fix the anchor, the hook may suggest the renamed symbol).
2. `diloom render --delegate [--site public]` - only capabilities whose text
   changed need a new plain-language text; the rest comes from
   `openspec/narrative.json`.
3. `diloom next`; answer each request of step `render` in the JSON it asks
   (`rules: [{id, text}]` or the overview). Plain language for business
   readers: no class, method or field names. A small, fast model is enough.
4. `diloom render --collect [--site public]`, then stage `openspec/graph.json`,
   `openspec/narrative.json` and `docs/` with the spec change.
