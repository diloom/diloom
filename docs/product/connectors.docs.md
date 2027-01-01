# Specs published to the team's documentation

The specs of each product are published as pages of the team's documentation space (Confluence), read-only, and replaced at each publication; git stays the only source of truth.

Module `connectors` · capability `cap.connectors.docs` · status draft

**In scope:** a page per product and per capability on Confluence; the generated-from-git banner; replacing a page published before; rules of a page imported as proposed requirements.

**Out of scope:** the spec site of diloom render; editing the specs (git, the editor, Diloom Cockpit).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A page per product and per capability](#connectorsdocs001) `connectors.docs.001` | confirmed | up to date | 1 | passed |
| [Each page says where it comes from](#connectorsdocs002) `connectors.docs.002` | confirmed | up to date | 1 | passed |
| [A page published again is replaced](#connectorsdocs003) `connectors.docs.003` | confirmed | up to date | 1 | passed |
| [What a product owner reads](#connectorsdocs004) `connectors.docs.004` | confirmed | up to date | 1 | passed |
| [The documentation never changes the specs by itself](#connectorsdocs005) `connectors.docs.005` | confirmed | up to date | 1 | passed |
| [A page imported becomes proposals](#connectorsdocs006) `connectors.docs.006` | confirmed | up to date | 2 | passed |
| [An indicator not measured is said, a zero is shown](#connectorsdocs007) `connectors.docs.007` | confirmed | up to date | 1 | passed |

## A page per product and per capability
<a id="connectorsdocs001"></a>

`connectors.docs.001` · confirmed · up to date · Page publishing

When asked to publish, the system SHALL write a page per product and, under it, a page per capability of that product, under the page given.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — The shop**
- *GIVEN* the shop, with one capability on orders, and an empty Confluence space
- *WHEN* its specs are published
- *THEN* the space holds a page for the shop and, under it, a page for orders

<details><summary>Code and tests (3)</summary>

- code [`publish`](../../diloom/docs_publish.py#L174-L196)
- code [`Confluence.put`](../../diloom/docs_publish.py#L63-L77)
- test [`TestDocs.test_a_page_per_product_and_capability_replaced_next_time`](../../tests/test_connectors.py#L591-L608)

</details>

## Each page says where it comes from
<a id="connectorsdocs002"></a>

`connectors.docs.002` · confirmed · up to date · Page content

The system SHALL open each published page saying it is generated from git, at which commit, and where the specs are changed.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — Read in Confluence**
- *GIVEN* the pages of the shop published from a commit
- *WHEN* a reader opens one
- *THEN* it says it is generated from git at that commit, and changed in the specs, not here

<details><summary>Code and tests (2)</summary>

- code [`banner`](../../diloom/docs_publish.py#L88-L91)
- test [`TestDocs.test_a_page_per_product_and_capability_replaced_next_time`](../../tests/test_connectors.py#L591-L608)

</details>

## A page published again is replaced
<a id="connectorsdocs003"></a>

`connectors.docs.003` · confirmed · up to date · Page publishing

When a page of the same title exists under the same parent, the system SHALL replace its content rather than add another page.

Proof: its tests passed on 2026-12-31.

Roles: System.

**Scenario — Published twice**
- *GIVEN* the pages of the shop published once
- *WHEN* they are published again after a requirement changed
- *THEN* the space holds the same pages, with the new wording

<details><summary>Code and tests (3)</summary>

- code [`Confluence.put`](../../diloom/docs_publish.py#L63-L77)
- code [`Confluence.find`](../../diloom/docs_publish.py#L58-L61)
- test [`TestDocs.test_a_page_per_product_and_capability_replaced_next_time`](../../tests/test_connectors.py#L591-L608)

</details>

## What a product owner reads
<a id="connectorsdocs004"></a>

`connectors.docs.004` · confirmed · up to date · Page content

The system SHALL show on a product page its vision, its objectives with their indicators, and its journeys with their last play, and on a capability page each requirement with its scenarios and validation.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — The page of orders**
- *GIVEN* a requirement on stock limits validated for the shop
- *WHEN* the page of orders is published
- *THEN* it shows the rule, its scenarios and that it is validated for the shop

<details><summary>Code and tests (3)</summary>

- code [`product_page`](../../diloom/docs_publish.py#L102-L136)
- code [`capability_page`](../../diloom/docs_publish.py#L139-L157)
- test [`TestDocs.test_a_page_per_product_and_capability_replaced_next_time`](../../tests/test_connectors.py#L591-L608)

</details>

## The documentation never changes the specs by itself
<a id="connectorsdocs005"></a>

`connectors.docs.005` · confirmed · up to date · Page import

The system SHALL NOT change the specs from what was written in the documentation space, unless asked to import a page.

Proof: its tests passed on 2026-12-31.

Roles: System.

**Scenario — A page edited in Confluence**
- *GIVEN* a published page of orders edited by hand in Confluence
- *WHEN* the specs are published again
- *THEN* the page holds the specs again, and the specs did not change

<details><summary>Code and tests (2)</summary>

- code [`main`](../../diloom/docs_publish.py#L209-L252)
- test [`TestDocs.test_a_page_imported_becomes_proposed_requirements`](../../tests/test_connectors.py#L614-L631)

</details>

## A page imported becomes proposals
<a id="connectorsdocs006"></a>

`connectors.docs.006` · confirmed · up to date · Page import

When asked to import a page into a capability, the system SHALL add each rule of the page as a proposed requirement of that capability.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — A specification written in Confluence**
- *GIVEN* a Confluence page listing two rules for deliveries
- *WHEN* it is imported into the capability of orders
- *THEN* orders holds two more requirements, proposed, for the product owner to validate

<details><summary>Code and tests (4)</summary>

- code [`rules_of`](../../diloom/docs_publish.py#L199-L206)
- code [`main`](../../diloom/docs_publish.py#L209-L252)
- test [`TestDocs.test_a_page_imported_becomes_proposed_requirements`](../../tests/test_connectors.py#L614-L631)
- test [`TestDocs.test_the_rules_of_a_page`](../../tests/test_connectors.py#L633-L638)

</details>

## An indicator not measured is said, a zero is shown
<a id="connectorsdocs007"></a>

`connectors.docs.007` · confirmed · up to date · Page content

The system SHALL write "not measured" on a product page for an indicator that has no value, and SHALL show a value of zero as zero, never as an empty place.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — A product with no journey yet**
- *GIVEN* a product whose journeys passed indicator has no value, no journey being written, and whose suspects indicator is zero
- *WHEN* its page is published
- *THEN* the first reads not measured and the second reads 0

<details><summary>Code and tests (2)</summary>

- code [`product_page`](../../diloom/docs_publish.py#L102-L136)
- test [`TestDocs.test_an_indicator_not_measured_and_a_zero`](../../tests/test_connectors.py#L580-L589)

</details>


---

<!-- sources: cap.connectors.docs, connectors.docs.001, connectors.docs.002, connectors.docs.003, connectors.docs.004, connectors.docs.005, connectors.docs.006, connectors.docs.007 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
