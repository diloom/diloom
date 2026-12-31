# Set up a project with your team

[Getting started](getting-started.md) takes one unit from code to a first requirement. This page is the whole road
for a real application: who decides what, in which order, up to the check on every merge request.

`diloom doctor` checks a project at any step, changing nothing: Python and
PyYAML, `openspec/` and its `config.yaml`, the packages the profile needs, the
skills installed for the coding assistants (and whether `diloom update` would
change them), the MCP server declared for Claude Code (`.mcp.json` or its
settings) or Codex, the model diloom would call, the graph built in memory, and
the proofs that no longer hold (stale, failed, a journey played on other code).
Each problem comes with the command to run; `--json` for a script or an agent,
exit code 1 when a check fails.

What costs human time is in **bold**; the rest is tooling.

0. **Prerequisites** (once): Python 3.10+, git; an OpenAI-compatible model key
   (`SPEC_LLM_API_KEY`, optional: without it everything runs except verdicts and
   generated prose); a CI runner and a project token for MR comments.
1. **Scaffold, then correct**: `diloom init --repo CODE [--spec-root SPECS]`
   detects the profile (see [Frameworks](frameworks.md)),
   proposes units (Odoo: modules, the ones too big for one pass cut into parts;
   Laravel: Livewire and controller folders, domain
   folders under `app/`, plus `donnees` for models/migrations and `socle` as catch-all),
   role candidates (Odoo groups, spatie roles, permission prefixes), a product page from
   the README, `.gitignore` entries and the CI job template. It never overwrites a file
   without `--force`; `--dry-run` says what it would propose first, and in a repository
   that holds several applications it names each with the command that sets it up.
   Then `diloom estimate` prints per unit the files, lines,
   symbols, tests and expected tokens (`bundle`, what the editor runs; agent; single-call
   draft) and names a small one to start with; units flagged
   `split` are too large for one pass (more than 2 000 symbols; rows of data CSV
   files and test files do not count). On Odoo, `diloom split <module> --write`
   (or `--all`) cuts such an addon along the links of its code: files naming a
   model the addon defines join the file defining it, Python imports join their
   files, and the strongest links merge first while a part stays under 1 500
   symbols; each test file follows the part it uses most. The parts are written
   as `<module>__<model>` units in `openspec/config.yaml` (what no part claims
   stays in the addon); `init` already does it. Re-read `openspec/config.yaml`:

   ```yaml
   profile: laravel            # or odoo, fastapi, django, nextjs, python
   code_root: ../../my-app     # relative to the spec root; omit when specs live in the code
   language: English
   tests: [tests/]
   units:                      # laravel: unit -> path prefixes (odoo: addons, plus parts from `diloom split`)
     listings: [app/Listings, app/Livewire/Listings, routes/listings.php, tests/Feature/Listings]
   ```
2. **Products and roles, with the product owner** (1-2 h): one
   `openspec/products/<slug>.md` per product (vision, objectives, units) and
   `openspec/roles.yml` (user profiles mapped to groups or permissions). A unit
   belongs to the product listing it in `modules:` (one product at most; the only
   product when there is one); `diloom product list|new|assign` manages them, and
   a capability no product lists is on no map (the graph warns). Journeys
   (`openspec/journeys/*.md`: one task of one role, steps citing requirements)
   draw the map: `diloom journeys list` shows, per product, how many requirements
   a journey meets; `diloom journeys draft <product> --run` (or `--delegate`, then
   `--collect`) has a model write the missing ones from the product's roles,
   requirements, existing journeys and what the code offers (Odoo: portal routes,
   menus and their buttons), and refuses the whole answer when it cites an id
   that does not exist or belongs to another product; `journeys new` starts one
   by hand.
   A role marked `journeys: false` in `roles.yml` (e.g. `role.system`: crons,
   hooks, connectors, agent tools) performs no journey: a requirement it
   concerns (next to the roles the mechanism serves) is technical, left out of
   the count, of the "met by no journey" warnings and of the drafts.
   `diloom nodes <unit>` proposes role and journey candidates from the code.
   On Laravel `diloom nodes` (no unit, after `diloom graph`) reads the whole app:
   role enums and their `get<Profile>Roles()` groups, menu config arrays
   (`menu*.php`, one key per profile), routes and their controllers, Spatie
   model state machines; each candidate carries the requirements anchored in its
   code (`openspec/_nodes_candidates.md`). `diloom nodes --delegate` asks the
   coding assistant for roles, a map from the old role ids and the journeys;
   `diloom nodes --collect` writes `roles.yml`, `journeys/*.md` and remaps the
   `Roles:` lines, refusing any requirement id outside the candidates.
3. Inventory: `diloom facts <unit>` for each unit; pick a mid-sized,
   tested unit as pilot.
4. Extraction: `diloom draft <unit>` (model) or an agent per unit, then
   `check <unit>` until 0 errors and `report <unit>` until coverage ≥ 90 %.
5. **Human review** (½ day per 100 requirements): `review-sheet <unit>`, one
   verdict per requirement (correct / partial / wrong, plus `missing-N` rows),
   `score <unit>` (target ≥ 70 %). Handle every `Suspect:` line: fix the code or
   confirm the behaviour. Switch reviewed capabilities to `status: validated`.
6. **User journeys** (1-2 h per role): `openspec/journeys/<slug>.md`, one per real
   task, each step listing the requirements met. `diloom graph` rejects a broken link.
7. Generate and commit: `diloom graph`, `diloom render` (re-read the plain-language
   rules it writes), `diloom render --site public` for the HTML page.
8. CI in advisory mode: `init` wrote the drift job (GitLab:
   `openspec/ci/gitlab-spec-drift.yml`, to `include:` from `.gitlab-ci.yml`; GitHub:
   `.github/workflows/spec-drift.yml`; templates in `diloom/templates/`). Add the
   masked variables and keep the verdict cache between runs.
9. **Calibration** (½ day): a throw-away branch with 6-10 deliberate changes
   (violations, refactors, intended evolutions, access changes); measure detections and
   false positives before making the job blocking.
10. Day to day: on a drift, fix the code or accept the proposed amendment into the
    spec (`openspec archive <id>`), rebuild the graph and views, commit them in
    the same MR.

## Where to go next

- [Checking changes](checking-changes.md): the hooks, the check in CI, the proofs.
- [Objectives and indicators](objectives.md): what the product is for, measured.
- [Writing requirements](writing-requirements.md): for whoever reviews them.
