---
id: cap.review.summary
type: capability
module: review
title: "A product read at a glance, domain by domain"
description: "Capabilities are grouped into a few business domains and the technical ones are set apart, so that a product owner or an executive reads what the product does in one page."
status: draft
scope:
  in: ["domains of a product and the capabilities in each", "technical capabilities set apart", "domains proposed by the assistant", "a summary page with counts per domain"]
  out: ["the pages of each capability (they stay)", "validating requirements"]
---
# A product read at a glance, domain by domain

## Purpose

A large project yields hundreds of capabilities, many of them small technical
pieces of the interface. The rendered pages are right for engineers, but a
product owner or an executive needs one page saying what the product does, in a
handful of business domains, with how much of it is confirmed and how many
suspects remain. Today that grouping is made by hand outside the specs.

## Requirements

### Requirement: A product declares its domains
`review.summary.001` · **confirmed** · product

The system SHALL read from a product's file an ordered list of domains, each with an id and a title, and from each capability's front matter the domain it belongs to, and SHALL report as an error a capability naming a domain its products do not declare.

- Code: `diloom/summary.py::check_domains`
- Tests: `tests/test_summary.py::TestDomains.test_a_capability_in_an_unknown_domain`, `tests/test_summary.py::TestDomains.test_a_domain_without_title_is_an_error`
- Roles: `role.product-owner`, `role.developer`

#### Scenario: A capability in an unknown domain
- **GIVEN** a product declaring the domains share and write
- **WHEN** a capability names the domain search
- **THEN** the graph reports an error on that capability

### Requirement: A technical capability is set apart
`review.summary.002` · **confirmed** · product

When a capability is marked technical in its front matter, the system SHALL leave it out of the domains of the summary and SHALL count it in one line of technical capabilities, and SHALL keep its own page.

- Code: `diloom/summary.py::summary`, `diloom/summary.py::render_summary`
- Tests: `tests/test_summary.py::TestSummary.test_an_icon_component`
- Roles: `role.product-owner`

#### Scenario: An icon component
- **GIVEN** a capability for an icon component marked technical
- **WHEN** the summary is rendered
- **THEN** it appears in no domain and is counted among the technical capabilities

### Requirement: The summary of a product in one page
`review.summary.003` · **confirmed** · render

The system SHALL render for each product a summary page listing its domains in order, each with what it does in one sentence, its capabilities, its requirements, how many are confirmed and how many suspects remain, followed by the capabilities in no domain and the technical ones.

- Code: `diloom/summary.py::render_summary`, `diloom/summary.py::counts`
- Tests: `tests/test_summary.py::TestSummary.test_a_product_of_two_domains`
- Roles: `role.product-owner`

#### Scenario: A product of two domains
- **GIVEN** a product of two domains, five capabilities and one technical capability
- **WHEN** its views are rendered
- **THEN** its summary page shows two domains with their counts and one technical capability

### Requirement: The assistant proposes the domains
`review.summary.004` · **confirmed** · domains

When a developer asks for it, the system SHALL ask the assistant to group the capabilities of a product into at most nine domains and to name the technical ones, SHALL write its answer for review without changing the specs, and SHALL apply it only when the developer accepts it.

- Code: `diloom/summary.py::propose`, `diloom/summary.py::check`, `diloom/summary.py::write_proposal`, `diloom/summary.py::accept`
- Tests: `tests/test_summary.py::TestProposal.test_domains_of_a_large_front_end`, `tests/test_summary.py::TestProposal.test_more_than_nine_domains_are_refused`, `tests/test_summary.py::TestProposal.test_accepted_proposal_is_applied`
- Roles: `role.developer`

#### Scenario: Domains of a large front end
- **GIVEN** a product of 180 capabilities in no domain
- **WHEN** the developer asks for domains and collects the answer
- **THEN** a proposal of at most nine domains and a list of technical capabilities is written, and no spec has changed

### Requirement: A technical capability in a domain is reported
`review.summary.005` · **confirmed** · product

The system SHALL report as a warning a capability marked technical that also names a domain, and SHALL count it as technical.

- Code: `diloom/summary.py::check_domains`, `diloom/summary.py::summary`
- Tests: `tests/test_summary.py::TestSummary.test_an_icon_placed_in_a_domain`

#### Scenario: An icon placed in a domain
- **GIVEN** a capability marked technical that names the domain share
- **WHEN** the graph is built
- **THEN** a warning names the capability and the summary counts it among the technical ones

### Requirement: A capability shared by several products
`review.summary.006` · **confirmed** · product

When a capability serves several products, the system SHALL read its domain against each product, and SHALL let a product place it in its own domain.

- Code: `diloom/summary.py::domain_in`, `diloom/summary.py::check_domains`, `diloom/summary.py::summary`, `diloom/summary.py::accept`
- Tests: `tests/test_summary.py::TestSummary.test_a_shared_capability`, `tests/test_summary.py::TestSummary.test_a_shared_capability_in_a_domain_another_product_does_not_declare`, `tests/test_summary.py::TestSummary.test_an_accepted_proposal_keeps_the_domain_of_the_other_product`

#### Scenario: A shared capability
- **GIVEN** a capability in a module shared by two products, each placing it in its own domain
- **WHEN** the summary of each product is rendered
- **THEN** each summary shows it in that product's domain

### Requirement: The summary reached from the overview and the site
`review.summary.007` · **confirmed** · render

The list of products and the shared HTML site SHALL link each product to its summary page.

- Code: `diloom/summary.py::index_link`, `diloom/summary.py::site_data`
- Tests: `tests/test_summary.py::TestSummary.test_from_the_list_of_products`

#### Scenario: From the list of products
- **GIVEN** a product with a summary page
- **WHEN** the list of products and the site are rendered
- **THEN** each links the product to its summary page

### Requirement: Counts read in the singular for one
`review.summary.008` · **confirmed** · render

The system SHALL word every count of the summary page in the singular when it is one and in the plural otherwise.

- Code: `diloom/summary.py::count`, `diloom/summary.py::render_summary`
- Tests: `tests/test_summary.py::TestSummary.test_one_suspect_left`

#### Scenario: One suspect left
- **GIVEN** a capability with one suspect remaining
- **WHEN** the summary is rendered
- **THEN** its line says 1 suspect

### Requirement: The map of a product has one definition
`review.summary.009` · **confirmed** · map

The system SHALL draw the map of a product, named Map wherever it shows, from left to right: the roles, the journeys they perform, the requirements each journey meets in the order of its steps, and the capabilities that hold them; the requirements no journey meets SHALL stand apart, and a role concerned by a capability that no journey links SHALL be linked to it by a dashed line.

- Code: `diloom/summary.py::product_map`, `diloom/summary.py::render_map`, `diloom/summary.py::_print_map`
- Tests: `tests/test_summary.py::TestMap.test_a_product_with_a_gap`

#### Scenario: a product with a gap
- **GIVEN** a product where one requirement is met by no journey
- **WHEN** a product owner opens its map
- **THEN** the requirement stands apart, and every role, journey and capability of the product shows

### Requirement: The map of the site shows what the journeys cover
`review.summary.010` · **confirmed** · map

The system SHALL show, on the map of the site, the requirements between the journeys and the capabilities, as the map is defined.

- Code: `diloom/summary.py::site_maps`
- Tests: `tests/test_summary.py::TestSiteMap.test_site_without_the_cockpit`

#### Scenario: site without the cockpit
- **GIVEN** a project whose site is built and no cockpit plugged in
- **WHEN** the developer opens the map of a product from VS Code
- **THEN** the requirements each journey meets show, and those no journey meets stand apart
