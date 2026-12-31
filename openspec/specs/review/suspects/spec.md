---
id: cap.review.suspects
type: capability
module: review
title: "Suspects triaged before publication"
description: "Each suspect behaviour the extraction reports is triaged by a person: real or false, its severity, the ticket that already tracks it. What is published leaves out what must stay private."
status: draft
scope:
  in: ["triage of a suspect: verdict, severity, known ticket, note", "the list of suspects and their triage", "a suspect reworded goes back to triage", "suspects left out of what is published"]
  out: ["fixing the code", "reporting a vulnerability to the project's team", "finding new suspects (the extraction and its gate do)"]
---
# Suspects triaged before publication

## Purpose

The extraction writes a Suspect line wherever the code looks wrong. On a large
project they are many, and each must be read by a person before anyone acts on
it: some are false, some are already tracked by a ticket, and some touch security
and must never appear in a page shared outside the team. Without a triage kept
beside the specs, it lives in a spreadsheet that the specs do not know, and a
security finding can reach a published site.

## Requirements

### Requirement: A suspect is triaged
`review.suspects.001` · **confirmed** · triage

When a developer triages the suspect of a requirement, the system SHALL record beside the specs its verdict (real or false), its severity (user, operator, security, accessibility or cosmetic), the ticket that already tracks it if any, a note, who triaged it and when.

- Code: `diloom/review.py::triage`, `diloom/review.py::write`, `diloom/review.py::main_triage`
- Tests: `tests/test_review.py::SuspectsTest.test_a_security_suspect_triaged`, `tests/test_review.py::SuspectsTest.test_a_real_suspect_needs_its_severity`
- Roles: `role.developer`

#### Scenario: A security suspect triaged
- **GIVEN** a requirement holding one Suspect line
- **WHEN** the developer triages it as real, of severity security, with a note
- **THEN** the triage is kept in the spec project and the suspect is listed as real, security

### Requirement: The suspects are listed with their triage
`review.suspects.002` · **confirmed** · triage

The system SHALL list every suspect of the spec project with its requirement, the file and line it names and its triage, SHALL say which are not triaged yet, and SHALL answer in JSON when asked.

- Code: `diloom/review.py::rows`, `diloom/review.py::where`, `diloom/review.py::main`
- Tests: `tests/test_review.py::SuspectsTest.test_two_suspects_one_triaged`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: Two suspects, one triaged
- **GIVEN** two suspects, one triaged as real and one not triaged
- **WHEN** the developer lists the suspects
- **THEN** both are listed, the second one marked as to triage

### Requirement: A reworded suspect is triaged again
`review.suspects.003` · **confirmed** · triage

When the text of a triaged suspect changes, the system SHALL no longer apply its former triage and SHALL list it as to triage.

- Code: `diloom/review.py::fingerprint`, `diloom/review.py::rows`, `diloom/review.py::check`
- Tests: `tests/test_review.py::SuspectsTest.test_the_extraction_rewords_a_suspect`
- Roles: `role.developer`

#### Scenario: The extraction rewords a suspect
- **GIVEN** a suspect triaged as false
- **WHEN** a new extraction rewrites its text
- **THEN** it is listed as to triage

### Requirement: A false suspect is not counted
`review.suspects.004` · **confirmed** · graph

The system SHALL NOT count a suspect triaged as false among the suspects of the graph and of the views, and SHALL keep it in the spec with its triage.

- Code: `diloom/review.py::split`, `diloom/review.py::check`
- Tests: `tests/test_review.py::SuspectsTest.test_suspects_view_after_triage`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: Suspects view after triage
- **GIVEN** three suspects, one triaged as false
- **WHEN** the graph is built
- **THEN** two suspects are counted

### Requirement: What is published leaves out sensitive suspects
`review.suspects.005` · **confirmed** · render

When it renders a site for publication, the system SHALL leave out the text of every suspect triaged as security and of every suspect not triaged yet, and SHALL say on the page how many were left out.

- Code: `diloom/review.py::publishable`, `diloom/review.py::withheld_notice`
- Tests: `tests/test_review.py::SuspectsTest.test_a_public_site_of_a_project_with_a_security_suspect`
- Roles: `role.product-owner`

#### Scenario: A public site of a project with a security suspect
- **GIVEN** a spec project with one real security suspect, one untriaged suspect and one real user suspect
- **WHEN** the public site is rendered
- **THEN** only the user suspect's text appears, and the page says two suspects were left out

### Requirement: A suspect already tracked shows its ticket
`review.suspects.006` · **confirmed** · render

When a suspect is triaged with the ticket that tracks it, the system SHALL show that ticket as a link beside the suspect wherever the suspect is shown.

- Code: `diloom/review.py::ticket_url`, `diloom/review.py::mark`
- Tests: `tests/test_review.py::SuspectsTest.test_a_suspect_known_to_the_team`, `tests/test_review.py::SuspectsTest.test_a_ticket_address_on_other_trackers`
- Roles: `role.developer`, `role.product-owner`

#### Scenario: A suspect known to the team
- **GIVEN** a suspect triaged with the ticket 2589 of the project's tracker
- **WHEN** its capability page is rendered
- **THEN** the suspect carries a link to that ticket

### Requirement: What counts as published
`review.suspects.007` · **confirmed** · render

When it renders the pages of the specifications that may be read outside the team (the HTML site and the pages written in the repository), the system SHALL leave out the text of every suspect triaged as security and of every suspect not triaged yet.

- Code: `diloom/review.py::publishable`, `diloom/review.py::withheld_quote`
- Tests: `tests/test_review.py::SuspectsTest.test_the_pages_of_the_repository`
- Roles: `role.product-owner`

#### Scenario: The pages of the repository
- **GIVEN** a requirement with one security suspect and one untriaged suspect
- **WHEN** the views are rendered in the repository
- **THEN** the capability page holds neither text and says two suspects were left out

### Requirement: The severity of a suspect judged false
`review.suspects.008` · **confirmed** · triage

A suspect triaged as false MAY have no severity; one triaged as real SHALL have one.

- Code: `diloom/review.py::triage`
- Tests: `tests/test_review.py::SuspectsTest.test_a_false_suspect`, `tests/test_review.py::SuspectsTest.test_a_real_suspect_needs_its_severity`
- Roles: `role.developer`

#### Scenario: A false suspect
- **GIVEN** a requirement holding one Suspect line
- **WHEN** the developer triages it as false without a severity
- **THEN** the triage is recorded

### Requirement: Show the former triage of a reworded suspect
`review.suspects.009` · **confirmed** · triage

When a reworded suspect is listed as to triage, the system SHALL show beside it the verdict, severity and ticket of its former triage, for the developer to confirm or change.

- Code: `diloom/review.py::rows`, `diloom/review.py::former_label`, `diloom/review.py::main`
- Tests: `tests/test_review.py::SuspectsTest.test_a_reworded_suspect`
- Roles: `role.developer`

#### Scenario: A reworded suspect
- **GIVEN** a suspect triaged real, security, with the ticket 1942, then reworded
- **WHEN** the developer lists the suspects
- **THEN** it is to triage and shows real, security, #1942 as its former triage
