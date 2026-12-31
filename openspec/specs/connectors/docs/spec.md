---
id: cap.connectors.docs
type: capability
module: connectors
title: "Specs published to the team's documentation"
description: "The specs of each product are published as pages of the team's documentation space (Confluence), read-only, and replaced at each publication; git stays the only source of truth."
status: draft
scope:
  in: ["a page per product and per capability on Confluence", "the generated-from-git banner", "replacing a page published before", "rules of a page imported as proposed requirements"]
  out: ["the spec site of diloom render", "editing the specs (git, the editor, Diloom Cockpit)"]
---
# Specs published to the team's documentation

## Purpose

Readers who never open git or Diloom Cockpit, support, sales, management, read the
documentation space of the company. Publishing the specs there puts the rules
where they look, without a second source: the pages are written from git, say
so, and are replaced at each publication. What is written in that space comes
back to the specs only when asked, as proposals a product owner validates.

## Requirements

### Requirement: A page per product and per capability
`connectors.docs.001` · **confirmed** · Page publishing

When asked to publish, the system SHALL write a page per product and, under it, a page per capability of that product, under the page given.

- Code: `diloom/docs_publish.py::publish`, `diloom/docs_publish.py::Confluence.put`
- Tests: `tests/test_connectors.py::TestDocs.test_a_page_per_product_and_capability_replaced_next_time`
- Roles: `role.developer`

#### Scenario: The shop
- **GIVEN** the shop, with one capability on orders, and an empty Confluence space
- **WHEN** its specs are published
- **THEN** the space holds a page for the shop and, under it, a page for orders

### Requirement: Each page says where it comes from
`connectors.docs.002` · **confirmed** · Page content

The system SHALL open each published page saying it is generated from git, at which commit, and where the specs are changed.

- Code: `diloom/docs_publish.py::banner`
- Tests: `tests/test_connectors.py::TestDocs.test_a_page_per_product_and_capability_replaced_next_time`
- Roles: `role.product-owner`

#### Scenario: Read in Confluence
- **GIVEN** the pages of the shop published from a commit
- **WHEN** a reader opens one
- **THEN** it says it is generated from git at that commit, and changed in the specs, not here

### Requirement: A page published again is replaced
`connectors.docs.003` · **confirmed** · Page publishing

When a page of the same title exists under the same parent, the system SHALL replace its content rather than add another page.

- Code: `diloom/docs_publish.py::Confluence.put`, `diloom/docs_publish.py::Confluence.find`
- Tests: `tests/test_connectors.py::TestDocs.test_a_page_per_product_and_capability_replaced_next_time`
- Roles: `role.system`

#### Scenario: Published twice
- **GIVEN** the pages of the shop published once
- **WHEN** they are published again after a requirement changed
- **THEN** the space holds the same pages, with the new wording

### Requirement: What a product owner reads
`connectors.docs.004` · **confirmed** · Page content

The system SHALL show on a product page its vision, its objectives with their indicators, and its journeys with their last play, and on a capability page each requirement with its scenarios and validation.

- Code: `diloom/docs_publish.py::product_page`, `diloom/docs_publish.py::capability_page`
- Tests: `tests/test_connectors.py::TestDocs.test_a_page_per_product_and_capability_replaced_next_time`
- Roles: `role.product-owner`

#### Scenario: The page of orders
- **GIVEN** a requirement on stock limits validated for the shop
- **WHEN** the page of orders is published
- **THEN** it shows the rule, its scenarios and that it is validated for the shop

### Requirement: The documentation never changes the specs by itself
`connectors.docs.005` · **confirmed** · Page import

The system SHALL NOT change the specs from what was written in the documentation space, unless asked to import a page.

- Code: `diloom/docs_publish.py::main`
- Tests: `tests/test_connectors.py::TestDocs.test_a_page_imported_becomes_proposed_requirements`
- Roles: `role.system`

#### Scenario: A page edited in Confluence
- **GIVEN** a published page of orders edited by hand in Confluence
- **WHEN** the specs are published again
- **THEN** the page holds the specs again, and the specs did not change

### Requirement: A page imported becomes proposals
`connectors.docs.006` · **confirmed** · Page import

When asked to import a page into a capability, the system SHALL add each rule of the page as a proposed requirement of that capability.

- Code: `diloom/docs_publish.py::rules_of`, `diloom/docs_publish.py::main`
- Tests: `tests/test_connectors.py::TestDocs.test_a_page_imported_becomes_proposed_requirements`, `tests/test_connectors.py::TestDocs.test_the_rules_of_a_page`
- Roles: `role.product-owner`

#### Scenario: A specification written in Confluence
- **GIVEN** a Confluence page listing two rules for deliveries
- **WHEN** it is imported into the capability of orders
- **THEN** orders holds two more requirements, proposed, for the product owner to validate

### Requirement: An indicator not measured is said, a zero is shown
`connectors.docs.007` · **confirmed** · Page content

The system SHALL write "not measured" on a product page for an indicator that has no value, and SHALL show a value of zero as zero, never as an empty place.

- Code: `diloom/docs_publish.py::product_page`
- Tests: `tests/test_connectors.py::TestDocs.test_an_indicator_not_measured_and_a_zero`
- Roles: `role.product-owner`

#### Scenario: A product with no journey yet
- **GIVEN** a product whose journeys passed indicator has no value, no journey being written, and whose suspects indicator is zero
- **WHEN** its page is published
- **THEN** the first reads not measured and the second reads 0
