# Code of a Django project read: design notes

How the rules of `spec.md` are built. Not rules themselves.

- The code is `diloom/django_profile.py` and the pack `diloom/packs/django.yml`;
  the shared tools only call it when the profile is `django` (`spec_lib`
  parsing and unit files, `entries` URL matching, `declared`, `bundle`, the
  graph).
- Detection (`profiles.django.001`) runs before `fastapi` and `nextjs`, so a
  Django back end beside a Next.js front end is `django`. It looks up to four
  folders deep: a dependency file naming `django` or `djangorestframework`
  (not `django-environ` and the like), a `manage.py` setting
  `DJANGO_SETTINGS_MODULE`, or a settings module holding `INSTALLED_APPS`.
- Units (`profiles.django.002`): an app is a package holding `apps.py` (else
  `models.py`), not the project package (the one with `settings`, `wsgi.py` or
  `asgi.py`); its tests are inside it, or in `tests/<app>` beside it. A front
  end is a folder whose `package.json` names Next.js, React, Vue, Nuxt, Angular
  or Svelte; a package naming only Playwright or Cypress is the browser tests of
  the only front end (its own unit when there are several). `migrations/`,
  `static/`, `staticfiles/`, `.next/`, `dist/`, `build/`, `out/`, `public/`,
  `node_modules/`, virtual environments and settings are in no unit. A Node
  service beside them (a collaboration or conversion server: a `package.json`
  depending on Express, Fastify, Koa, Nest, Hocuspocus, `ws`, Socket.IO,
  `y-websocket`, `@y/hub` or Hono, or whose `start` script runs node) is a unit
  as a front end is. Load and performance tests (`loadtest/`, `load-tests/`,
  `perf-tests/`, `benchmarks/`, `locust/`...) make no unit, whether a Django app
  seeding their data or a browser canary, and are never put in a front end's
  unit.
- Routes (`profiles.django.003`): the URL configuration is evaluated once per
  project from `ROOT_URLCONF` (else every `urls.py` no other includes): `path`,
  `re_path`, `url`, `include` of a module, of a list or of `router.urls`,
  f-strings with module constants and `settings.X` read from the settings
  module. The settings are the assignments of the settings module and the
  attributes of its django-configurations classes (`class Base(Configuration)`,
  then the classes deriving from it; the first value wins, so the base's).
  `urlpatterns` is the first list plus what each `+=`, `append`, `extend` and
  reassignment adds, in `if`, `else`, `try` and `with` blocks alike;
  `urlpatterns = urlpatterns + static(...)` keeps the patterns it can read and
  drops what an unknown call adds, and a reassignment to what cannot be read
  keeps the list. Path converters and regex groups become `{name}`. A view set gives its
  standard actions (from the DRF mixins it inherits, or the methods it defines)
  and its `@action` extras (`detail`, `methods`, `url_path`, `@x.mapping.<verb>`),
  with the lookup of the view (`{pk}` by default) and the router's trailing
  slash. The route symbol is the method when the class defines it, else a
  symbol on the class line named `<View>.<action>`. The table is kept per
  project while its Python files are unchanged (checked at most every two
  seconds); the symbol cache depends on it.
- Guards (`profiles.django.004`, `profiles.django.009` to `profiles.django.012`): the permission classes
  of the `@action` (`permission_classes=`), else those a `get_permissions`
  returns for `self.action`, else the view's `permission_classes`, else, for a
  REST view only, `DEFAULT_PERMISSION_CLASSES` (DRF's own default being
  AllowAny). `AllowAny`, and `IsAuthenticatedOrReadOnly` on a reading verb, guard
  nothing. Decorators (`login_required`, `permission_required`,
  `user_passes_test`, `staff_member_required`, through `method_decorator` on the
  class or around `as_view()` in the URL configuration), the mixins
  `LoginRequiredMixin`, `PermissionRequiredMixin`, `UserPassesTestMixin`, and
  `LoginRequiredMiddleware` (unless `login_not_required`) are guards too. A
  route with none is `public`. A permission class written in the project counts
  as a guard whatever its code, except one granting every request
  (`profiles.django.011`): its `has_permission` is only `return True` (a
  docstring aside), and so is its `has_object_permission`, unless it inherits
  that one from `BasePermission` or `AllowAny` alone; such a class guards
  nothing. A class that overrides neither method (`pass`) still counts as a
  guard: the reading does not assume what a stub means. Reading open
  (`profiles.django.010`) is `IsAuthenticatedOrReadOnly` on GET, HEAD and
  OPTIONS; its writing routes keep it as their guard (a signed-in user). A
  route no permission guards takes as guard its own authentication classes
  (`profiles.django.012`: `authentication_classes=` of the `@action`, else of
  the view, else `@authentication_classes` on a function view; never the REST
  defaults) when one is written in the project and its `authenticate` raises
  and never returns None, so a request without its credentials is turned away.
  Guards come only from this reading: the pack
  has no `guards.server` regex, so no guard is ever a string found in a module
  (`user.is_authenticated` in a management command or a Celery task gives it
  none: they are entry points, not routes). A guarded route's evidence is the
  guards the table gives it; a front-end action is as guarded as the routes it
  calls.
- Python newer than the one running: a module that does not parse is parsed
  again with `except A, B:` (Python 3.14, PEP 758) read as `except (A, B):` on
  the same line (`spec_lib.parse_module`), so its symbols, settings and models
  are read with their line numbers kept.
- Declared rules (`profiles.django.005`): route access (public, signed-in users,
  or the permissions asked, mapped to roles through `grants:`), `unique=True`,
  `unique_together`, `UniqueConstraint` (fields, condition, message),
  `CheckConstraint`, `choices` (a list of pairs or a `TextChoices` class of the
  unit), `validators=` of model and serializer fields, `validate_<field>` and
  `validate` of serializers with the message they raise.
- Links (`profiles.django.006`): the pack's `http_links` says `relative: true`
  (a string `documents/${docId}/accesses/` is a path) and `strip:` the versioned
  API prefix, removed from both the route paths and the requested paths. The
  verb comes from the method string (`method: 'POST'`) or the helper called.
- Tests (`profiles.django.007`): test modules of the apps (`tests/`,
  `test_*.py`, `*_tests.py`, `tests.py`) and front-end tests (`e2e/`,
  `__tests__/`, `*.spec.ts`, `*.test.ts`). A test's URLs (f-strings with `{X}`,
  Playwright globs `**/x/*/`, path fragments `/accesses/`) and HTTP verbs link
  it to routes; a project function or class it calls by a name no other symbol
  has links it to that symbol. The graph keeps them in `index.exercises`.
- Requests (`profiles.django.008`): a resource is a router registration (its
  last segment, `ask-for-access` -> `ask_for_access`), else the last segment of
  the path; two views sharing a name are told apart by the segment before. A
  request holds the routes, the other methods of their views, the serializer
  and permission classes they name, their models shown whole, and the
  front-end functions requesting the routes with the screens calling those.
  Entry points that are not routes keep the requests per file.
- Front-end requests (`profiles.django.013`): the pack's `bundle: {by_feature:
  true}` makes the bundle of a unit gather its front-end files under a
  `features/` (or `feature/`) folder into one request per feature folder. The
  feature folder is the one under `features/` whose next folder sorts files by
  role (`components`, `hooks`, `api`, `services`, `utils`, `stores`, `types`...)
  or holds the file itself, so `features/docs/doc-share/api/x.ts` and
  `features/docs/doc-share/components/Y.tsx` are both `doc_share`, while
  `features/docs/doc-editor/` is another request. Its name is the folder's own,
  its parents joined when two features share it. Files outside a features
  folder keep the requests per file; the requests by API resource of a back-end
  unit keep the front-end files calling their routes.
- Feature folders (`profiles.django.014`): the walk down stops at the first
  folder whose next one sorts files by kind, so a feature holding others
  (`docs/` with `doc-share/`, `doc-export/`, `doc-tree/`) gives one request per
  sub-feature, and its own kind folders (`docs/components/`) one more, `docs`.
  Kind folders are also known in the singular (`hook/`, `service/`, `util/`,
  `type/`, `page/`...): La Suite Docs sorts `doc-editor/hook/`, which was
  otherwise taken for a feature of its own.
- Request names (`profiles.django.015`): a request named after a file
  (`DropButton.tsx`, out of any features folder) keeps the id it had, its
  capitals lowered and no separator inserted (`DropButton` -> `dropbutton`,
  `AlertModal` -> `alertmodal`; `usedate` and `__init__` unchanged), so
  `cap.<unit>.<cap>` and `<unit>.<cap>.001` are valid keys and a project already
  extracted keeps its keys and their history; only a character no key allows
  (`use-doc`) becomes `_`. Splitting the words (`drop_button`) was tried and
  dropped: on La Suite Docs it renamed every request and 52 answers no longer
  matched one.
- Written under the former id (`profiles.django.015`): a delegated answer
  named after the id the request had (`DropButton.yml` for `dropbutton`) is
  collected when none is named after the new one, and a capability whose answer
  or spec sits in a folder of the former id (`DropButton/`) keeps that folder:
  its spec is written there again, with the lower-case keys. On a disk ignoring
  case (macOS) both are found directly under the new id.
- Helper folders (`profiles.django.017`): a folder `feature_of` gives that holds
  its files directly, with no kind folder (`doc-export/blocks-mapping/`), joins
  the nearest folder around it, under the features folder, that sorts its own
  files by kind (`doc-export/`). With no such folder around it (`features/auth/`
  holding `Login.tsx`) it stays a feature of its own. Request names are computed
  once the helpers are merged.
- Extracted again (`profiles.django.016`): the capabilities already written are
  the folders of `specs/<unit>/` holding a `spec.yml` or `spec.md` (their key is
  the folder's name lowered, so a former id counts) and the delegated answers of
  `extract-<unit>` not collected yet; their files are the anchors of their spec
  and of their request map left in `_bundle/` by the previous extraction. A file
  cited by a written capability named after it (`AlertModal.tsx` in
  `alertmodal`, extracted per file before features were grouped) is not taken
  into a feature's request: it stays in its own. A feature request keeps the name
  it had when that name is written, even if the merge of helper folders would
  change it, and a helper folder whose own request is written is not merged
  (`profiles.django.016` wins over `profiles.django.017` on a project already
  extracted).
- Folded into its feature (`profiles.django.018`): `diloom fold <unit> <cap>`
  takes the feature of the files the capability's anchors cite, named as an
  extraction names it (`feature_groups`); `--into` names it when the files sit
  in no feature folder or in several. The capability of that feature must be
  written (its `spec.md`), else the fold is refused: extract the feature first.
  Each requirement is copied as it is written, appended to the requirements of
  the feature's capability under the next free numbers, its former id on a
  `- Replaces:` line (extended when it already replaced one). Title, statement
  and scenarios are unchanged, so the wording fingerprint of a validation still
  matches: the validations, journeys, products and other specs citing a former
  id (or the former capability id) are rewritten to the new one, a one-line list
  keeping each id once. The folder of the folded capability (spec, answer,
  design, appended to the feature's design under `## Folded from`), its request
  in `_bundle/` and its delegated request and answer are removed, so the next
  extraction takes its file into the feature's request (`profiles.django.016`
  no longer keeps it apart). The graph keeps `replaces` on the requirement node
  and refuses a replaced id still used by a requirement.
- A former id looked up (`profiles.django.019`): the graph view maps each id of
  a `replaces` list to the requirement holding it, followed when that one was
  replaced in turn. `diloom query show <former id>` says `<former> is replaced
  by <new>` and shows the new requirement; the `requirement` tool of the MCP
  server answers with the new one and `replaces: <former id>`. An id no
  requirement replaces stays unknown. The lookup is `GraphView.replacing` in
  `diloom/graph_query.py`, a file of no unit, so it is not an anchor.
- Folds proposed (`profiles.django.020`): once the requests by feature are
  computed, the bundle prints the capabilities already written
  (`written_caps`) whose files sit in one feature request other than their own,
  as `<cap> -> <feature>`, the feature named as `fold` would find it
  (`feature_cap`, on the same groups). Only listed: the developer folds them,
  once the feature's capability is written. A capability kept as a helper
  folder's own request (`profiles.django.016`) is that request, so not listed.
  The list is printed by `bundle` in `diloom/pipeline.py`, a file of no unit.
- A proposed fold folds (`profiles.django.021`): the proposal reads the files
  of `written_caps` (the spec's anchors and the request map of the extraction),
  `fold` only the spec's anchors, so a capability whose spec cites a shared
  library while its request covered a feature's component was proposed but
  refused. Without `--into`, `fold` now takes the feature `fold_proposals`
  gives it, and falls back on its own anchors (`feature_cap`) only for a
  capability not proposed.
