# Specs of OpenSpec linked to the code

A project on OpenSpec keeps its specs as OpenSpec writes them: the ids, the code and the tests of each requirement live in a file apart, and follow the requirement when a change is archived.

Module `connectors` · capability `cap.connectors.links` · status draft

**In scope:** the specs of OpenSpec in this project; ids, code and tests kept apart; requirements reworded, renamed, added or removed by a change; editing a linked requirement; code and tests proposed for a requirement, and accepted by a person.

**Out of scope:** specs moved into the layout of diloom (cap.connectors.imports); archiving a change (openspec archive).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [The files of OpenSpec are left as they are](#connectorslinks001) `connectors.links.001` | confirmed | up to date | 4 | passed |
| [A requirement reworded keeps its links](#connectorslinks002) `connectors.links.002` | confirmed | up to date | 2 | passed |
| [Renamed and removed requirements are followed](#connectorslinks003) `connectors.links.003` | confirmed | up to date | 2 | passed |
| [Each part of a change goes where it belongs](#connectorslinks004) `connectors.links.004` | confirmed | up to date | 2 | passed |
| [Candidates for a requirement not linked yet](#connectorslinks005) `connectors.links.005` | confirmed | up to date | 8 | passed |
| [Proposed links wait for a person](#connectorslinks006) `connectors.links.006` | confirmed | up to date | 4 | passed |
| [The assistant told to propose links after an archive](#connectorslinks007) `connectors.links.007` | confirmed | up to date | 2 | anchored |

## The files of OpenSpec are left as they are
<a id="connectorslinks001"></a>

`connectors.links.001` · confirmed · up to date · links

When a developer links the specs of OpenSpec, the system SHALL keep the id, status, code and tests of each requirement in a file apart, refuse a link to code that does not exist, and leave every spec unchanged.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A first spec linked**
- *GIVEN* a spec of OpenSpec with two requirements
- *WHEN* the developer links each to a function and a test
- *THEN* both count as tested in the graph
- *AND* the spec has not changed by one byte

**Scenario — Code that does not exist**
- *GIVEN* a requirement not linked yet
- *WHEN* the developer links it to a function the code does not hold
- *THEN* the link is refused, and the function named

<details><summary>Code and tests (9)</summary>

- code [`main`](../../diloom/links.py#L518-L580)
- code [`sync`](../../diloom/links.py#L340-L397)
- code [`set_links`](../../diloom/links.py#L430-L447)
- code [`rows`](../../diloom/links.py#L132-L162)
- code [`divide`](../../diloom/links.py#L193-L238)
- test [`TestLinks.test_a_spec_linked_and_its_file_untouched`](../../tests/test_links.py#L128-L149)
- test [`TestLinks.test_the_whole_text_and_back`](../../tests/test_links.py#L151-L161)
- test [`TestLinks.test_a_link_to_nothing_refused`](../../tests/test_links.py#L163-L169)
- test [`TestLinks.test_the_unit_asked_for_when_there_are_several`](../../tests/test_links.py#L171-L177)

</details>

## A requirement reworded keeps its links
<a id="connectorslinks002"></a>

`connectors.links.002` · confirmed · up to date · links

When a change archived with OpenSpec rewords a requirement, the system SHALL keep it linked to its code without any command, and say that its links are to check again until someone accepts them.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — The rule asks for more**
- *GIVEN* the cancellation of an order linked to its function
- *WHEN* a change that asks for a reason is archived
- *THEN* a change of that function still finds the requirement
- *AND* the graph says it was reworded since it was linked

**Scenario — Checked by someone**
- *GIVEN* a requirement reworded since it was linked
- *WHEN* the developer accepts its links
- *THEN* nothing is asked about it any more

<details><summary>Code and tests (5)</summary>

- code [`entry`](../../diloom/links.py#L93-L96)
- code [`to_link`](../../diloom/links.py#L278-L284)
- code [`accept`](../../diloom/links.py#L450-L466)
- test [`TestLinks.test_a_requirement_reworded_keeps_its_links`](../../tests/test_links.py#L179-L195)
- test [`TestWithOpenSpec.test_two_changes_archived`](../../tests/test_links.py#L467-L484)

</details>

## Renamed and removed requirements are followed
<a id="connectorslinks003"></a>

`connectors.links.003` · confirmed · up to date · links

When the specs are read again, the system SHALL give a requirement renamed by a change its former id, and never give the id of a requirement removed to another one.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Another title for the same rule**
- *GIVEN* the requirement "Order list" linked to its code
- *WHEN* a change renames it "Orders of a customer"
- *THEN* it keeps its id and its links

**Scenario — A requirement removed**
- *GIVEN* a requirement shop.orders.002 removed by a change
- *WHEN* a requirement is added
- *THEN* it is given shop.orders.003

<details><summary>Code and tests (4)</summary>

- code [`sync`](../../diloom/links.py#L340-L397)
- code [`archived_renames`](../../diloom/links.py#L299-L314)
- test [`TestLinks.test_renamed_and_removed`](../../tests/test_links.py#L197-L214)
- test [`TestWithOpenSpec.test_two_changes_archived`](../../tests/test_links.py#L467-L484)

</details>

## Each part of a change goes where it belongs
<a id="connectorslinks004"></a>

`connectors.links.004` · confirmed · up to date · links

When a linked requirement is edited or an amendment is proposed for it, the system SHALL write its words in the spec of OpenSpec, without id nor link, and the rest in the file apart.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A role added**
- *GIVEN* a linked requirement
- *WHEN* a person says which role it concerns
- *THEN* the spec of OpenSpec is unchanged and the role is kept apart

**Scenario — An amendment**
- *GIVEN* a change of the code that changes the rule on purpose
- *WHEN* an amendment is proposed
- *THEN* it names the folder of the spec and holds no id, so that OpenSpec merges it

<details><summary>Code and tests (5)</summary>

- code [`rewrite`](../../diloom/links.py#L241-L261)
- code [`plain`](../../diloom/links.py#L169-L190)
- code [`key_of`](../../diloom/links.py#L421-L423)
- test [`TestLinks.test_an_edit_goes_where_it_belongs`](../../tests/test_links.py#L216-L227)
- test [`TestLinks.test_an_amendment_openspec_can_merge`](../../tests/test_links.py#L229-L245)

</details>

## Candidates for a requirement not linked yet
<a id="connectorslinks005"></a>

`connectors.links.005` · confirmed · up to date · proposed links

When a requirement of OpenSpec waits to be linked, the system SHALL show the functions and tests it could be linked to, what its archived change wrote before what is closest to its words, without a model.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A change just archived**
- *GIVEN* a change that added the cancellation of an order, its function and its test
- *WHEN* the developer reads what is left to link
- *THEN* that function and that test come first for the requirement

**Scenario — A rule the code already held**
- *GIVEN* a change that also describes the list of orders, written long before
- *WHEN* the developer reads what is left to link
- *THEN* the function that lists the orders comes first for that requirement

**Scenario — Tests diloom does not read**
- *GIVEN* a change that wrote the first tests of the project, in a folder no unit holds
- *WHEN* the developer reads what is left to link
- *THEN* the answer names those files and where to declare them

<details><summary>Code and tests (12)</summary>

- code [`Search.candidates`](../../diloom/link_search.py#L171-L188)
- code [`written`](../../diloom/link_search.py#L79-L97)
- code [`span`](../../diloom/link_search.py#L56-L76)
- code [`told`](../../diloom/link_search.py#L302-L310)
- test [`TestCandidates.test_what_the_change_wrote`](../../tests/test_links.py#L293-L302)
- test [`TestCandidates.test_a_change_in_several_commits`](../../tests/test_links.py#L304-L320)
- test [`TestCandidates.test_a_file_not_added_yet`](../../tests/test_links.py#L322-L327)
- test [`TestCandidates.test_tests_no_unit_holds`](../../tests/test_links.py#L329-L341)
- test [`TestCandidates.test_a_rule_the_code_already_held`](../../tests/test_links.py#L343-L352)
- test [`TestCandidates.test_without_a_change_nor_git`](../../tests/test_links.py#L354-L366)
- test [`TestCandidates.test_the_unit_the_change_wrote_in`](../../tests/test_links.py#L368-L376)
- test [`TestCandidates.test_what_a_reworded_requirement_brought`](../../tests/test_links.py#L378-L387)

</details>

## Proposed links wait for a person
<a id="connectorslinks006"></a>

`connectors.links.006` · confirmed · up to date · proposed links

When the coding assistant or a model chooses the links of a requirement, the system SHALL keep only code and tests among its candidates, and count the requirement as confirmed only once a person has accepted them.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Accepted**
- *GIVEN* a function and a test proposed for a requirement
- *WHEN* the developer accepts them
- *THEN* the requirement counts as confirmed

**Scenario — Something that does not exist**
- *WHEN* the assistant names a function that is not among the candidates
- *THEN* that function is left out

<details><summary>Code and tests (9)</summary>

- code [`choose`](../../diloom/link_search.py#L261-L299)
- code [`check_answer`](../../diloom/link_search.py#L236-L248)
- code [`keep`](../../diloom/link_search.py#L251-L258)
- code [`set_links`](../../diloom/links.py#L430-L447)
- code [`accept`](../../diloom/links.py#L450-L466)
- test [`TestProposed.test_chosen_by_the_assistant_accepted_by_a_person`](../../tests/test_links.py#L398-L417)
- test [`TestProposed.test_an_answer_refused`](../../tests/test_links.py#L419-L428)
- test [`TestProposed.test_chosen_by_a_model`](../../tests/test_links.py#L430-L438)
- test [`TestProposed.test_a_change_written_later_replaces_a_proposal`](../../tests/test_links.py#L440-L445)

</details>

## The assistant told to propose links after an archive
<a id="connectorslinks007"></a>

`connectors.links.007` · confirmed · up to date · proposed links

When diloom is set up in a project on OpenSpec that gives no guidance to its assistant, the system SHALL add the guidance that makes the assistant propose the links after each archive.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — The next archive**
- *GIVEN* a project on OpenSpec where diloom was just set up
- *WHEN* its assistant asks OpenSpec how to archive a change
- *THEN* OpenSpec tells it to propose the links and to wait for the person's agreement

<details><summary>Code and tests (3)</summary>

- code [`complete_config`](../../diloom/init_project.py#L467-L494)
- test [`TestWithOpenSpec.test_the_assistant_told_to_link_after_an_archive`](../../tests/test_links.py#L486-L495)
- test [`TestInitOnOpenSpec.test_its_own_guidance_kept`](../../tests/test_init_estimate.py#L277-L281)

</details>


---

<!-- sources: cap.connectors.links, connectors.links.001, connectors.links.002, connectors.links.003, connectors.links.004, connectors.links.005, connectors.links.006, connectors.links.007 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
