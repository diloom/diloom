# A product read at a glance, domain by domain

Capabilities are grouped into a few business domains and the technical ones are set apart, so that a product owner or an executive reads what the product does in one page.

Module `review` · capability `cap.review.summary` · status draft

**In scope:** domains of a product and the capabilities in each; technical capabilities set apart; domains proposed by the assistant; a summary page with counts per domain.

**Out of scope:** the pages of each capability (they stay); validating requirements.

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A product declares its domains](#reviewsummary001) `review.summary.001` | confirmed | up to date | 2 | passed |
| [A technical capability is set apart](#reviewsummary002) `review.summary.002` | confirmed | up to date | 1 | passed |
| [The summary of a product in one page](#reviewsummary003) `review.summary.003` | confirmed | up to date | 1 | passed |
| [The assistant proposes the domains](#reviewsummary004) `review.summary.004` | confirmed | up to date | 3 | anchored |
| [A technical capability in a domain is reported](#reviewsummary005) `review.summary.005` | confirmed | up to date | 1 | passed |
| [A capability shared by several products](#reviewsummary006) `review.summary.006` | confirmed | up to date | 3 | anchored |
| [The summary reached from the overview and the site](#reviewsummary007) `review.summary.007` | confirmed | up to date | 1 | passed |
| [Counts read in the singular for one](#reviewsummary008) `review.summary.008` | confirmed | up to date | 1 | passed |
| [The map of a product has one definition](#reviewsummary009) `review.summary.009` | confirmed | up to date | 1 | passed |
| [The map of the site shows what the journeys cover](#reviewsummary010) `review.summary.010` | confirmed | up to date | 1 | passed |

## A product declares its domains
<a id="reviewsummary001"></a>

`review.summary.001` · confirmed · up to date · product

The system SHALL read from a product's file an ordered list of domains, each with an id and a title, and from each capability's front matter the domain it belongs to, and SHALL report as an error a capability naming a domain its products do not declare.

Proof: its tests passed on 2026-12-31.

Roles: Product owner, Developer.

**Scenario — A capability in an unknown domain**
- *GIVEN* a product declaring the domains share and write
- *WHEN* a capability names the domain search
- *THEN* the graph reports an error on that capability

<details><summary>Code and tests (3)</summary>

- code [`check_domains`](../../diloom/summary.py#L46-L87)
- test [`TestDomains.test_a_capability_in_an_unknown_domain`](../../tests/test_summary.py#L129-L140)
- test [`TestDomains.test_a_domain_without_title_is_an_error`](../../tests/test_summary.py#L142-L146)

</details>

## A technical capability is set apart
<a id="reviewsummary002"></a>

`review.summary.002` · confirmed · up to date · product

When a capability is marked technical in its front matter, the system SHALL leave it out of the domains of the summary and SHALL count it in one line of technical capabilities, and SHALL keep its own page.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — An icon component**
- *GIVEN* a capability for an icon component marked technical
- *WHEN* the summary is rendered
- *THEN* it appears in no domain and is counted among the technical capabilities

<details><summary>Code and tests (3)</summary>

- code [`summary`](../../diloom/summary.py#L124-L142)
- code [`render_summary`](../../diloom/summary.py#L167-L188)
- test [`TestSummary.test_an_icon_component`](../../tests/test_summary.py#L157-L168)

</details>

## The summary of a product in one page
<a id="reviewsummary003"></a>

`review.summary.003` · confirmed · up to date · render

The system SHALL render for each product a summary page listing its domains in order, each with what it does in one sentence, its capabilities, its requirements, how many are confirmed and how many suspects remain, followed by the capabilities in no domain and the technical ones.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — A product of two domains**
- *GIVEN* a product of two domains, five capabilities and one technical capability
- *WHEN* its views are rendered
- *THEN* its summary page shows two domains with their counts and one technical capability

<details><summary>Code and tests (3)</summary>

- code [`render_summary`](../../diloom/summary.py#L167-L188)
- code [`counts`](../../diloom/summary.py#L115-L121)
- test [`TestSummary.test_a_product_of_two_domains`](../../tests/test_summary.py#L170-L194)

</details>

## The assistant proposes the domains
<a id="reviewsummary004"></a>

`review.summary.004` · confirmed · up to date · domains

When a developer asks for it, the system SHALL ask the assistant to group the capabilities of a product into at most nine domains and to name the technical ones, SHALL write its answer for review without changing the specs, and SHALL apply it only when the developer accepts it.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — Domains of a large front end**
- *GIVEN* a product of 180 capabilities in no domain
- *WHEN* the developer asks for domains and collects the answer
- *THEN* a proposal of at most nine domains and a list of technical capabilities is written, and no spec has changed

<details><summary>Code and tests (7)</summary>

- code [`propose`](../../diloom/summary.py#L462-L492)
- code [`check`](../../diloom/summary.py#L380-L409)
- code [`write_proposal`](../../diloom/summary.py#L417-L435)
- code [`accept`](../../diloom/summary.py#L512-L566)
- test [`TestProposal.test_domains_of_a_large_front_end`](../../tests/test_summary.py#L490-L501)
- test [`TestProposal.test_more_than_nine_domains_are_refused`](../../tests/test_summary.py#L503-L507)
- test [`TestProposal.test_accepted_proposal_is_applied`](../../tests/test_summary.py#L509-L521)

</details>

## A technical capability in a domain is reported
<a id="reviewsummary005"></a>

`review.summary.005` · confirmed · up to date · product

The system SHALL report as a warning a capability marked technical that also names a domain, and SHALL count it as technical.

Proof: its tests passed on 2026-12-31.

**Scenario — An icon placed in a domain**
- *GIVEN* a capability marked technical that names the domain share
- *WHEN* the graph is built
- *THEN* a warning names the capability and the summary counts it among the technical ones

<details><summary>Code and tests (3)</summary>

- code [`check_domains`](../../diloom/summary.py#L46-L87)
- code [`summary`](../../diloom/summary.py#L124-L142)
- test [`TestSummary.test_an_icon_placed_in_a_domain`](../../tests/test_summary.py#L196-L209)

</details>

## A capability shared by several products
<a id="reviewsummary006"></a>

`review.summary.006` · confirmed · up to date · product

When a capability serves several products, the system SHALL read its domain against each product, and SHALL let a product place it in its own domain.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

**Scenario — A shared capability**
- *GIVEN* a capability in a module shared by two products, each placing it in its own domain
- *WHEN* the summary of each product is rendered
- *THEN* each summary shows it in that product's domain

<details><summary>Code and tests (7)</summary>

- code [`domain_in`](../../diloom/summary.py#L101-L108)
- code [`check_domains`](../../diloom/summary.py#L46-L87)
- code [`summary`](../../diloom/summary.py#L124-L142)
- code [`accept`](../../diloom/summary.py#L512-L566)
- test [`TestSummary.test_a_shared_capability`](../../tests/test_summary.py#L211-L231)
- test [`TestSummary.test_a_shared_capability_in_a_domain_another_product_does_not_declare`](../../tests/test_summary.py#L233-L243)
- test [`TestSummary.test_an_accepted_proposal_keeps_the_domain_of_the_other_product`](../../tests/test_summary.py#L245-L257)

</details>

## The summary reached from the overview and the site
<a id="reviewsummary007"></a>

`review.summary.007` · confirmed · up to date · render

The list of products and the shared HTML site SHALL link each product to its summary page.

Proof: its tests passed on 2026-12-31.

**Scenario — From the list of products**
- *GIVEN* a product with a summary page
- *WHEN* the list of products and the site are rendered
- *THEN* each links the product to its summary page

<details><summary>Code and tests (3)</summary>

- code [`index_link`](../../diloom/summary.py#L191-L194)
- code [`site_data`](../../diloom/summary.py#L197-L210)
- test [`TestSummary.test_from_the_list_of_products`](../../tests/test_summary.py#L259-L273)

</details>

## Counts read in the singular for one
<a id="reviewsummary008"></a>

`review.summary.008` · confirmed · up to date · render

The system SHALL word every count of the summary page in the singular when it is one and in the plural otherwise.

Proof: its tests passed on 2026-12-31.

**Scenario — One suspect left**
- *GIVEN* a capability with one suspect remaining
- *WHEN* the summary is rendered
- *THEN* its line says 1 suspect

<details><summary>Code and tests (3)</summary>

- code [`count`](../../diloom/summary.py#L145-L148)
- code [`render_summary`](../../diloom/summary.py#L167-L188)
- test [`TestSummary.test_one_suspect_left`](../../tests/test_summary.py#L275-L295)

</details>

## The map of a product has one definition
<a id="reviewsummary009"></a>

`review.summary.009` · confirmed · up to date · map

The system SHALL draw the map of a product, named Map wherever it shows, from left to right: the roles, the journeys they perform, the requirements each journey meets in the order of its steps, and the capabilities that hold them; the requirements no journey meets SHALL stand apart, and a role concerned by a capability that no journey links SHALL be linked to it by a dashed line.

Proof: its tests passed on 2026-12-31.

**Scenario — a product with a gap**
- *GIVEN* a product where one requirement is met by no journey
- *WHEN* a product owner opens its map
- *THEN* the requirement stands apart, and every role, journey and capability of the product shows

<details><summary>Code and tests (4)</summary>

- code [`product_map`](../../diloom/summary.py#L226-L282)
- code [`render_map`](../../diloom/summary.py#L285-L310)
- code [`_print_map`](../../diloom/summary.py#L320-L334)
- test [`TestMap.test_a_product_with_a_gap`](../../tests/test_summary.py#L300-L371)

</details>

## The map of the site shows what the journeys cover
<a id="reviewsummary010"></a>

`review.summary.010` · confirmed · up to date · map

The system SHALL show, on the map of the site, the requirements between the journeys and the capabilities, as the map is defined.

Proof: its tests passed on 2026-12-31.

**Scenario — site without the cockpit**
- *GIVEN* a project whose site is built and no cockpit plugged in
- *WHEN* the developer opens the map of a product from VS Code
- *THEN* the requirements each journey meets show, and those no journey meets stand apart

<details><summary>Code and tests (2)</summary>

- code [`site_maps`](../../diloom/summary.py#L313-L317)
- test [`TestSiteMap.test_site_without_the_cockpit`](../../tests/test_summary.py#L394-L459)

</details>


---

<!-- sources: cap.review.summary, review.summary.001, review.summary.002, review.summary.003, review.summary.004, review.summary.005, review.summary.006, review.summary.007, review.summary.008, review.summary.009, review.summary.010 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
