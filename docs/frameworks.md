# Frameworks and languages

What diloom reads without a model: the entry points of an application, who may call them, and the rules it declares.

| Framework | `diloom diff` | Specs (`diloom init`) |
|---|---|---|
| FastAPI, Flask | yes | yes (`fastapi`) |
| Django, REST framework | yes | yes (`django`) |
| Laravel | yes | yes (`laravel`) |
| Next.js | yes | yes (`nextjs`) |
| Odoo | yes | yes (`odoo`) |
| Python without a framework | no | yes (`python`) |
| Spring (Java) | on trial | no |

## Entry points

`diloom entries <unit>` lists every entry point of a unit with no model call:
route, controller action, UI component action, command, job, RPC-callable model
method, mail-gateway hook. For each: route and auth level, guard (`route`,
`server`, `template-only` when the permission only hides the button, `none`),
client inputs (identifiers told apart from form fields), effects over the methods
it calls (write, send, file, external, job), and Semgrep signals. Outputs
`_entries.json` and `_entries.md` (about one line per entry point) next to the
unit's specs. `diloom skeleton <unit>` adds `_skeleton.md`: one draft
requirement per file with anchors, test candidates and suspect candidates, for
the extraction model to name, state and regroup.

What a framework looks like is data, in `diloom/packs/`:

| Profile | Language adapter | Pack |
|---|---|---|
| `odoo` | Python `ast` | `odoo.yml`, `odoo.semgrep.yml` |
| `laravel` | tree-sitter-php (`[laravel]` extra) | `laravel.yml`, `laravel.semgrep.yml` |
| `nextjs` | tree-sitter-typescript (`[nextjs]` extra) | `nextjs.yml`, `nextjs.semgrep.yml` |
| `fastapi` | Python `ast` + tree-sitter-typescript for the front end (`.vue`, `.js`, `.ts`) | `fastapi.yml` |
| `django` | Python `ast` (`django_profile.py`) + tree-sitter-typescript for the front end | `django.yml` |

A pack declares entry kinds, call patterns, guard patterns, client inputs,
effects and a Semgrep rule file (Semgrep is optional: without it, signals are
limited to the pack's regexes). Adding a framework on a supported language is a
new pack; adding a language is a tree-sitter adapter emitting the same symbols.

`diloom init` finds the profile on its own: Odoo addons, `laravel/framework` in
composer.json, `next` in package.json, FastAPI/Flask/Starlette in the Python
dependencies. For `fastapi` it proposes one unit per Python package (tests
attached) and one per front end, and roles from the code (`require("admin")`
dependencies, `role IN (...)` checks of a SQL schema).

**Back end and front end in one call chain** (`fastapi`). Routes are read from
their decorators, including those nested in an application factory
(`def create_app(): ... @app.get("/api/x")`); their `Depends(...)`, written
directly or through an `Annotated` alias, are their guards. In a Vue component,
the `<script setup>` functions are symbols, the functions a template event runs
(`@click="save"`) are `ui_action` entry points, and the `v-if` conditions around
them are recorded per action. A client object (`api = { save: (x) => put('/x', x) }`)
is linked to the routes its URL strings name (`http_links:` in the pack: prefixes
the client adds, helper names giving the verb). So a screen action, its client
call, the route and the code behind it are one closure, and a screen action is
`route`-guarded when every route it calls checks the role: a button hidden by
the screen over a route that checks nothing stays `template-only`, the case
worth reading. A module holding many entry points (all routes of the app, every
CLI command) is cut into extraction requests by URI segment or command name
(`bundle:` in the pack); an application factory and other groups' entry points
are cited by signature only.

**Django and its front end** (`django`). Chosen when the code holds a settings
module or names Django among its dependencies, before `fastapi` and `nextjs`.
`init` proposes one unit per Django app (its tests inside) and one per front
end (its Playwright tests attached); migrations, settings, static builds and
third-party code are in none. The URL configuration is read once per project:
`path`/`re_path`/`include` and the REST routers, nested ones included, give each
standard and extra action of a view set (inherited from a mixin or not), each
handler of a view class and each function view a `route` symbol with its verb
and full path. Its guards are the permission classes of the action, else of the
view, else the `REST_FRAMEWORK` defaults, plus `login_required`-like decorators,
mixins and `LoginRequiredMiddleware`; a route none of them guards is public.
Front calls are linked to routes with relative URLs and the versioned API prefix
taken into account (`documents/${id}/accesses/` under `/api/v1.0/`). `declared`
lists route access, `UniqueConstraint`/`CheckConstraint`/`unique_together`,
`unique=True`, `choices` and `validators` of models, `validate_<field>` of
serializers. The graph index gains `exercises`: each pytest or Playwright test
with the routes and functions it exercises. `bundle` writes one request per API
resource (its routes, views, serializers, permission classes, models shown
whole, and the front-end functions and screens calling it).

## Declared rules: `diloom declared`

`diloom declared <unit>` (or `--all`) reads the rules the code declares, with
no model, into framework-neutral facts written to
`openspec/specs/<unit>/_declared.json` and `_declared.md`. Each fact has an
anchor and a sentence in requirement form ("The system SHALL ...").

| Kind | Odoo | Laravel | FastAPI + Vue |
|---|---|---|---|
| `access` | `ir.model.access.csv`, `ir.rule` (domain), `groups=` on fields, menus, buttons | route middleware (`can:` / `role:` / `permission:`, inherited from groups; routes without `auth` reported as public) | route dependencies (`require("admin")`, other guards by name; routes without any reported as public), `v-if` conditions around a screen's actions |
| `constraint` | `required`, selection values, `_sql_constraints` / `models.Constraint`, `@api.constrains` and their messages, `ondelete` links | migrations (`unique`, `enum`, foreign keys), `validate([...])` / `rules()` | SQL schemas kept as text (`NOT NULL`, `UNIQUE`, `CHECK (x IN ...)`, `REFERENCES`, unique indexes) |
| `schedule` | `ir.cron` | `routes/console.php`, `Console/Kernel.php` | (not yet) |
| `transition` | a method writing a value of a selection field of its model | (not yet) | (not yet) |

Roles come from the `grants:` lists of `roles.yml` (framework identifiers:
groups, positions, abilities or middleware; `odoo_groups:` is read too); a
schedule goes to the journey-free role.

The facts are also written as a capability of their own,
`openspec/specs/<unit>/declared/spec.md`, with no model: one requirement per
group a reader looks for (access rights of a model, its data model, the
lifecycle of a state field, the routes or menus one role is given, one per
check, unique constraint and schedule, one per validating method), each with
its code anchors, roles and a scenario. Ids are kept by title from one run to
the next; once a person edits the file, the next run writes
`spec.extracted.md` (`--overwrite` to replace). `bundle` writes it too, before
its requests.

What it brings is coverage, not fewer tokens. On the addons we measured, the specs written by a model already held
every check, unique constraint, schedule and state change, about 70 % of the access rules, and only 6 to 28 % of the
required fields, allowed values and links: those are now specified in every unit.

## Other languages

`diloom diff --work` lists the functions changed and their tests in Go, Java,
Ruby, C#, Rust, Kotlin, Scala, Swift, Elixir, Lua, R and Solidity with optional parsers
(tree-sitter-language-pack), downloaded once and only when you ask. Their routes and guards are not read, except
those of Spring in Java:

```sh
pip install "diloom[languages]"
diloom languages --get go java
```

## Where to go next

- [What a change does: `diloom diff`](diff.md)
- [Command line](cli.md)
