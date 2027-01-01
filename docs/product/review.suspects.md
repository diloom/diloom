# Suspects triaged before publication

Each suspect behaviour the extraction reports is triaged by a person: real or false, its severity, the ticket that already tracks it. What is published leaves out what must stay private.

Module `review` · capability `cap.review.suspects` · status draft

**In scope:** triage of a suspect: verdict, severity, known ticket, note; the list of suspects and their triage; a suspect reworded goes back to triage; suspects left out of what is published.

**Out of scope:** fixing the code; reporting a vulnerability to the project's team; finding new suspects (the extraction and its gate do).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [A suspect is triaged](#reviewsuspects001) `review.suspects.001` | confirmed | up to date | 2 | anchored |
| [The suspects are listed with their triage](#reviewsuspects002) `review.suspects.002` | confirmed | up to date | 1 | passed |
| [A reworded suspect is triaged again](#reviewsuspects003) `review.suspects.003` | confirmed | up to date | 1 | anchored |
| [A false suspect is not counted](#reviewsuspects004) `review.suspects.004` | confirmed | up to date | 1 | anchored |
| [What is published leaves out sensitive suspects](#reviewsuspects005) `review.suspects.005` | confirmed | up to date | 1 | passed |
| [A suspect already tracked shows its ticket](#reviewsuspects006) `review.suspects.006` | confirmed | up to date | 2 | anchored |
| [What counts as published](#reviewsuspects007) `review.suspects.007` | confirmed | up to date | 1 | passed |
| [The severity of a suspect judged false](#reviewsuspects008) `review.suspects.008` | confirmed | up to date | 2 | passed |
| [Show the former triage of a reworded suspect](#reviewsuspects009) `review.suspects.009` | confirmed | up to date | 1 | passed |

## A suspect is triaged
<a id="reviewsuspects001"></a>

`review.suspects.001` · confirmed · up to date · triage

When a developer triages the suspect of a requirement, the system SHALL record beside the specs its verdict (real or false), its severity (user, operator, security, accessibility or cosmetic), the ticket that already tracks it if any, a note, who triaged it and when.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — A security suspect triaged**
- *GIVEN* a requirement holding one Suspect line
- *WHEN* the developer triages it as real, of severity security, with a note
- *THEN* the triage is kept in the spec project and the suspect is listed as real, security

<details><summary>Code and tests (5)</summary>

- code [`triage`](../../diloom/review.py#L182-L206)
- code [`write`](../../diloom/review.py#L85-L97)
- code [`main_triage`](../../diloom/review.py#L322-L356)
- test [`SuspectsTest.test_a_security_suspect_triaged`](../../tests/test_review.py#L71-L87)
- test [`SuspectsTest.test_a_real_suspect_needs_its_severity`](../../tests/test_review.py#L89-L94)

</details>

## The suspects are listed with their triage
<a id="reviewsuspects002"></a>

`review.suspects.002` · confirmed · up to date · triage

The system SHALL list every suspect of the spec project with its requirement, the file and line it names and its triage, SHALL say which are not triaged yet, and SHALL answer in JSON when asked.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — Two suspects, one triaged**
- *GIVEN* two suspects, one triaged as real and one not triaged
- *WHEN* the developer lists the suspects
- *THEN* both are listed, the second one marked as to triage

<details><summary>Code and tests (4)</summary>

- code [`rows`](../../diloom/review.py#L136-L156)
- code [`where`](../../diloom/review.py#L53-L56)
- code [`main`](../../diloom/review.py#L293-L319)
- test [`SuspectsTest.test_two_suspects_one_triaged`](../../tests/test_review.py#L96-L113)

</details>

## A reworded suspect is triaged again
<a id="reviewsuspects003"></a>

`review.suspects.003` · confirmed · up to date · triage

When the text of a triaged suspect changes, the system SHALL no longer apply its former triage and SHALL list it as to triage.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — The extraction rewords a suspect**
- *GIVEN* a suspect triaged as false
- *WHEN* a new extraction rewrites its text
- *THEN* it is listed as to triage

<details><summary>Code and tests (4)</summary>

- code [`fingerprint`](../../diloom/review.py#L48-L50)
- code [`rows`](../../diloom/review.py#L136-L156)
- code [`check`](../../diloom/review.py#L209-L229)
- test [`SuspectsTest.test_the_extraction_rewords_a_suspect`](../../tests/test_review.py#L115-L131)

</details>

## A false suspect is not counted
<a id="reviewsuspects004"></a>

`review.suspects.004` · confirmed · up to date · graph

The system SHALL NOT count a suspect triaged as false among the suspects of the graph and of the views, and SHALL keep it in the spec with its triage.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer, Product owner.

**Scenario — Suspects view after triage**
- *GIVEN* three suspects, one triaged as false
- *WHEN* the graph is built
- *THEN* two suspects are counted

<details><summary>Code and tests (3)</summary>

- code [`split`](../../diloom/review.py#L121-L133)
- code [`check`](../../diloom/review.py#L209-L229)
- test [`SuspectsTest.test_suspects_view_after_triage`](../../tests/test_review.py#L133-L144)

</details>

## What is published leaves out sensitive suspects
<a id="reviewsuspects005"></a>

`review.suspects.005` · confirmed · up to date · render

When it renders a site for publication, the system SHALL leave out the text of every suspect triaged as security and of every suspect not triaged yet, and SHALL say on the page how many were left out.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — A public site of a project with a security suspect**
- *GIVEN* a spec project with one real security suspect, one untriaged suspect and one real user suspect
- *WHEN* the public site is rendered
- *THEN* only the user suspect's text appears, and the page says two suspects were left out

<details><summary>Code and tests (3)</summary>

- code [`publishable`](../../diloom/review.py#L232-L250)
- code [`withheld_notice`](../../diloom/review.py#L279-L284)
- test [`SuspectsTest.test_a_public_site_of_a_project_with_a_security_suspect`](../../tests/test_review.py#L146-L160)

</details>

## A suspect already tracked shows its ticket
<a id="reviewsuspects006"></a>

`review.suspects.006` · confirmed · up to date · render

When a suspect is triaged with the ticket that tracks it, the system SHALL show that ticket as a link beside the suspect wherever the suspect is shown.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer, Product owner.

**Scenario — A suspect known to the team**
- *GIVEN* a suspect triaged with the ticket 2589 of the project's tracker
- *WHEN* its capability page is rendered
- *THEN* the suspect carries a link to that ticket

<details><summary>Code and tests (4)</summary>

- code [`ticket_url`](../../diloom/review.py#L159-L179)
- code [`mark`](../../diloom/review.py#L263-L271)
- test [`SuspectsTest.test_a_suspect_known_to_the_team`](../../tests/test_review.py#L179-L192)
- test [`SuspectsTest.test_a_ticket_address_on_other_trackers`](../../tests/test_review.py#L255-L271)

</details>

## What counts as published
<a id="reviewsuspects007"></a>

`review.suspects.007` · confirmed · up to date · render

When it renders the pages of the specifications that may be read outside the team (the HTML site and the pages written in the repository), the system SHALL leave out the text of every suspect triaged as security and of every suspect not triaged yet.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — The pages of the repository**
- *GIVEN* a requirement with one security suspect and one untriaged suspect
- *WHEN* the views are rendered in the repository
- *THEN* the capability page holds neither text and says two suspects were left out

<details><summary>Code and tests (3)</summary>

- code [`publishable`](../../diloom/review.py#L232-L250)
- code [`withheld_quote`](../../diloom/review.py#L287-L290)
- test [`SuspectsTest.test_the_pages_of_the_repository`](../../tests/test_review.py#L194-L204)

</details>

## The severity of a suspect judged false
<a id="reviewsuspects008"></a>

`review.suspects.008` · confirmed · up to date · triage

A suspect triaged as false MAY have no severity; one triaged as real SHALL have one.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A false suspect**
- *GIVEN* a requirement holding one Suspect line
- *WHEN* the developer triages it as false without a severity
- *THEN* the triage is recorded

<details><summary>Code and tests (3)</summary>

- code [`triage`](../../diloom/review.py#L182-L206)
- test [`SuspectsTest.test_a_false_suspect`](../../tests/test_review.py#L225-L234)
- test [`SuspectsTest.test_a_real_suspect_needs_its_severity`](../../tests/test_review.py#L89-L94)

</details>

## Show the former triage of a reworded suspect
<a id="reviewsuspects009"></a>

`review.suspects.009` · confirmed · up to date · triage

When a reworded suspect is listed as to triage, the system SHALL show beside it the verdict, severity and ticket of its former triage, for the developer to confirm or change.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A reworded suspect**
- *GIVEN* a suspect triaged real, security, with the ticket 1942, then reworded
- *WHEN* the developer lists the suspects
- *THEN* it is to triage and shows real, security, #1942 as its former triage

<details><summary>Code and tests (4)</summary>

- code [`rows`](../../diloom/review.py#L136-L156)
- code [`former_label`](../../diloom/review.py#L258-L260)
- code [`main`](../../diloom/review.py#L293-L319)
- test [`SuspectsTest.test_a_reworded_suspect`](../../tests/test_review.py#L236-L253)

</details>


---

<!-- sources: cap.review.suspects, review.suspects.001, review.suspects.002, review.suspects.003, review.suspects.004, review.suspects.005, review.suspects.006, review.suspects.007, review.suspects.008, review.suspects.009 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
