# Design — a product read at a glance, domain by domain

## Where domains are written (review.summary.001, review.summary.002)

- A product declares its domains in the front matter of
  `openspec/products/<slug>.md`, in the order the summary shows them:

  ```yaml
  domains:
    - id: share
      title: Sharing
      description: Give others access to a document.
  ```

  `id` and `title` are required (an error otherwise, as is an id declared
  twice); `description` is the one sentence of the summary page.
- A capability names its domain with `domain: <id>` in its front matter, or is
  marked `technical: true`. Both land on the capability node of the graph.
- The check runs after the compositions are applied (`check_domains`, called by
  the graph build): the products of a capability are those holding it then. A
  capability naming a domain that any of its products does not declare, or held
  by no product, is an error of the graph.
- A capability both technical and in a domain counts as technical: the
  summary leaves it out of its domain, and the graph build warns, naming it
  and its domain (review.summary.005). A warning, not an error: the summary
  is still right.

## A capability shared by several products (review.summary.006)

- A capability of a module several products list serves each of them. Its
  `domain:` is either one id, read against every product holding it, or a
  mapping, one domain per product, the key the product id or its slug:

  ```yaml
  domain:
    product.docs: share
    notes: publish
  ```

  A product the mapping leaves out sees the capability in no domain.
- The check reads the domain against each product: a domain that product
  does not declare, or a key naming a product not holding the capability, is
  an error of the graph.
- `diloom domains accept <product>` on a capability other products hold
  writes the mapping: the accepted product's domain, the others' kept.

## The summary reached from the list of products and the site (review.summary.007)

- `docs/overview.md`: each product line ends with a `[Summary]` link to
  `docs/summary/<product>.md`.
- The HTML site (`--site`) has a summary page per product (`#/summary/<id>`),
  built from the same summary as the Markdown page and inlined in its data;
  the overview cards, the navigation and the product page link to it.

## The summary page (review.summary.002, review.summary.003)

- `docs/summary/<product>.md`, rendered with the other views (no model asked):
  one section per domain in the declared order (its sentence, its number of
  capabilities, requirements, confirmed ones and suspects remaining, then each
  capability linked to its own page), then `In no domain`, then one line
  counting the technical capabilities. Every capability keeps its page under
  `docs/product/`.
- Suspects remaining: the Suspect lines of the requirements in the graph. When
  the triage of suspects leaves the false ones out of the graph
  (review.suspects.004), the count follows.
- The local agent treats `docs/summary/` as a generated view like the others
  (rendered again after taking in its base, never a conflict).
- Counts in the singular for one (review.summary.008): `count(n, word,
  plural)` words every count of the Markdown page, the plural for zero and
  more (`0 suspects`, `1 suspect`), the technical line included (`Technical
  capability: 1`). `confirmed` is an adjective and does not vary. The summary
  page of the HTML site (`pageSummary` in `diloom/spec_site.html`, a file of no
  unit) words its counts the same way.

## The proposal (review.summary.004)

- `diloom domains propose <product> --run|--delegate` writes one request listing
  the capabilities of the product (id, title, description, number of
  requirements); with `--delegate` the coding assistant answers it (see
  `diloom next`), with `--run` the configured model does.
- `--collect` checks the answer (at most nine domains, a slug id and a title for
  each, known capabilities, none placed twice) and writes it to
  `.diloom/domains/<product>.yml`, git-ignored, for review: no spec changes. A
  refused answer writes nothing and says why.
- `diloom domains accept <product>` applies the proposal, edited or not: the
  `domains:` block of the product and the `domain:` or `technical: true` line of
  each capability placed, every other byte kept; then the proposal is removed.

## The map of a product (review.summary.009)

- One definition, `product_map(view, product)`, that every view draws: the
  terminal (`diloom domains map <product> [--json]`), and the site and the
  cockpit from the same data (the site draws it as review.summary.010 says, below).
  Its title is `Map`, its columns from left to right Roles, Journeys,
  Requirements, Capabilities.
- What shows: every capability of the product (technical ones included), the
  journeys using one of them or naming the product, the roles performing those
  journeys or concerned by a requirement of the product.
- The requirements in the column are those the journeys meet, in the order of
  the journeys (by title) then of their steps, each once; a requirement of
  another product a journey meets is not on this map. The capabilities holding a
  met requirement come first, in the order they are met; the others after.
- Apart (`apart`): the product's requirements no journey meets, by id, each with
  its capability, and no link: they stand outside the flow.
- Links: `performs` (role → journey), `meets` (journey → requirement, with the
  first step meeting it), `held_by` (requirement → capability), and `concerns`,
  `dashed: true` (role → capability), when a requirement of the capability
  concerns the role and no journey the role performs meets a requirement of
  that capability. The path drawn through the requirements is what counts, not
  the `capabilities:` a journey lists: a capability a journey lists without
  meeting any of its requirements leaves the role dashed to it.

## The map of the site (review.summary.010)

- The site draws the map it is given, it computes none: the build inlines
  `product_map` of every product in its data (`maps`, by product id, from
  `site_maps`), and the map page (`#/graph?product=<id>`, the page VS Code's
  `Open map` opens) draws it in four columns, the titles of `columns`. No
  cockpit is needed: `diloom render --site public --no-llm` is enough.
- A requirement shows its id and title (the full text on hover), and opens its
  page on a click, as every other node.
- Apart: the requirements no journey meets, under the met ones in the
  Requirements column, after a gap and the title `Met by no journey`, their
  box dashed, and no line to or from them.
- The links are those of the map (`performs`, `meets`, `held_by`, and
  `concerns` drawn dashed); the `uses` of a journey no longer draw a line.
- The drawing lives in `pageGraph` of `diloom/spec_site.html`, a file of no
  unit.
