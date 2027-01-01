# Proofs bound to the code they checked

A played journey, a test run and the tests linked to a requirement hold for the code and the wording they checked. When either changes, the graph says the proof no longer holds, without a model.

Module `review` · capability `cap.review.proofs` · status draft

**In scope:** fingerprint of the code of a requirement; played journeys recorded with the fingerprints of the requirements they meet; test runs and linked tests recorded with the fingerprints of what they proved; proofs that no longer hold, in the graph and in the indicators.

**Out of scope:** running the tests or the journeys; choosing which tests prove a requirement (diloom prove); the business validation of a requirement (diloom validate).

| Requirement | Status | Conformance | Tests | Proof |
|---|---|---|---:|---|
| [The fingerprint of the code of a requirement](#reviewproofs001) `review.proofs.001` | confirmed | up to date | 1 | passed |
| [A played journey keeps the code it played](#reviewproofs002) `review.proofs.002` | confirmed | up to date | 3 | passed |
| [A test run proves the requirements whose tests passed](#reviewproofs003) `review.proofs.003` | confirmed | up to date | 2 | passed |
| [Linked tests keep the code they were chosen for](#reviewproofs004) `review.proofs.004` | confirmed | up to date | 1 | passed |
| [A proof that no longer holds is said](#reviewproofs005) `review.proofs.005` | confirmed | up to date | 3 | passed |
| [Each requirement has the level of its strongest proof that holds](#reviewproofs006) `review.proofs.006` | confirmed | up to date | 2 | passed |
| [The weakest proved requirements are listed](#reviewproofs007) `review.proofs.007` | confirmed | up to date | 1 | passed |
| [A product measures how strongly its requirements are proved](#reviewproofs008) `review.proofs.008` | confirmed | up to date | 1 | passed |
| [How a requirement is proved is said where it is read](#reviewproofs009) `review.proofs.009` | confirmed | up to date | 2 | passed |
| [An agent asks what to test first](#reviewproofs010) `review.proofs.010` | confirmed | up to date | 1 | anchored |
| [The requirements without a negative case are listed](#reviewproofs011) `review.proofs.011` | confirmed | up to date | 1 | passed |

## The fingerprint of the code of a requirement
<a id="reviewproofs001"></a>

`review.proofs.001` · confirmed · up to date · fingerprint

The system SHALL compute for each requirement a fingerprint of the source of its Code anchors, spaces ignored, an anchor that no longer resolves counted as absent, so that the fingerprint changes when that code changes and only then.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — The code of a requirement changes**
- *GIVEN* a requirement anchored on one function
- *WHEN* only the spaces of that function change, then its body changes
- *THEN* the fingerprint is the same after the first change and differs after the second

<details><summary>Code and tests (3)</summary>

- code [`code_print`](../../diloom/proofs.py#L81-L88)
- code [`current`](../../diloom/proofs.py#L91-L95)
- test [`ProofsTest.test_the_fingerprint_follows_the_code`](../../tests/test_proofs.py#L184-L199)

</details>

## A played journey keeps the code it played
<a id="reviewproofs002"></a>

`review.proofs.002` · confirmed · up to date · journeys

When a journey is played, the system SHALL give the runner the fingerprints of the requirements the journey meets, and the graph SHALL say that a journey was played on other code when one of them has changed since, or when it meets a requirement it did not meet then, and SHALL NOT count such a journey as passed in the indicators. A run recorded without fingerprints SHALL be read as it is.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — A journey played before its code changed**
- *GIVEN* a journey that passed, recorded with the fingerprints of its requirements
- *WHEN* the code of one of those requirements changes and the graph is built
- *THEN* the journey is said played on other code, the changed requirement named, and the journeys passed indicator no longer counts it

<details><summary>Code and tests (6)</summary>

- code [`journey_prints`](../../diloom/proofs.py#L107-L119)
- code [`check_journeys`](../../diloom/proofs.py#L126-L150)
- code [`main`](../../diloom/proofs.py#L378-L438)
- test [`ProofsTest.test_a_journey_played_on_other_code`](../../tests/test_proofs.py#L201-L212)
- test [`ProofsTest.test_a_run_without_fingerprints_is_read_as_it_is`](../../tests/test_proofs.py#L221-L227)
- test [`ProofsTest.test_a_journey_meeting_a_requirement_it_did_not_meet_then`](../../tests/test_proofs.py#L214-L219)

</details>

## A test run proves the requirements whose tests passed
<a id="reviewproofs003"></a>

`review.proofs.003` · confirmed · up to date · tests

When test results are given (JUnit XML or a log the framework pack reads), the system SHALL record in openspec/proofs.yml, for each requirement whose tests all appear in them, whether they passed or one failed, with the tests, the date and the fingerprints of its code and wording, and SHALL leave a requirement some of whose tests did not run as it is.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — A run where one requirement's test failed**
- *GIVEN* two requirements, each with one test, and the JUnit results of a run where the first passed and the second failed
- *WHEN* the developer records the run
- *THEN* openspec/proofs.yml holds the first as passed and the second as failed, each with its fingerprints

<details><summary>Code and tests (6)</summary>

- code [`stamp`](../../diloom/proofs.py#L359-L371)
- code [`outcomes`](../../diloom/proofs.py#L346-L356)
- code [`write`](../../diloom/proofs.py#L298-L313)
- code [`main`](../../diloom/proofs.py#L378-L438)
- test [`ProofsTest.test_a_test_run_is_recorded`](../../tests/test_proofs.py#L229-L243)
- test [`ProofsTest.test_a_requirement_some_tests_of_which_did_not_run_is_left`](../../tests/test_proofs.py#L245-L249)

</details>

## Linked tests keep the code they were chosen for
<a id="reviewproofs004"></a>

`review.proofs.004` · confirmed · up to date · tests

When diloom prove links tests to a requirement, the system SHALL record them in openspec/proofs.yml as linked, not run, with the date and the fingerprints of the code and wording they were chosen for.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — Tests linked by a model**
- *GIVEN* an assumed requirement and a test that checks its rule
- *WHEN* diloom prove links that test
- *THEN* openspec/proofs.yml holds the requirement as linked to that test, with its fingerprints

<details><summary>Code and tests (2)</summary>

- code [`record`](../../diloom/proofs.py#L316-L329)
- test [`ProofsTest.test_prove_records_the_linked_tests`](../../tests/test_proofs.py#L277-L293)

</details>

## A proof that no longer holds is said
<a id="reviewproofs005"></a>

`review.proofs.005` · confirmed · up to date · graph

When the code or the wording of a requirement has changed since its recorded proof, the graph SHALL mark the proof stale, say what changed and when the proof was made, and SHALL count the requirement in the stale measure of the indicators; a current failed run SHALL be said as well. An entry for a requirement that does not exist SHALL be a warning.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — The code changes after a passing run**
- *GIVEN* a requirement recorded as passed with the fingerprint of its code
- *WHEN* its code changes and the graph is built
- *THEN* its proof is stale because of the code, a warning gives the date of the run, and the stale indicator counts it

**Scenario — The requirement is reworded after a passing run**
- *GIVEN* a requirement recorded as passed
- *WHEN* its statement is reworded and the graph is built
- *THEN* its proof is stale because of the wording

<details><summary>Code and tests (4)</summary>

- code [`check_requirements`](../../diloom/proofs.py#L153-L175)
- test [`ProofsTest.test_a_proof_goes_stale_when_the_code_changes`](../../tests/test_proofs.py#L251-L261)
- test [`ProofsTest.test_a_proof_goes_stale_when_the_requirement_is_reworded`](../../tests/test_proofs.py#L263-L270)
- test [`ProofsTest.test_an_entry_for_no_requirement_is_a_warning`](../../tests/test_proofs.py#L272-L275)

</details>

## Each requirement has the level of its strongest proof that holds
<a id="reviewproofs006"></a>

`review.proofs.006` · confirmed · up to date · strength

The system SHALL give each requirement in the graph the level of its strongest proof that still holds, from the weakest: none (no anchor that resolves), anchored, stated (a Stated fragment still in its code), tested (linked tests whose proof is neither stale nor a failed run), passed (its tests passed in a run recorded on the current code and wording) and played (a journey meeting it passed on the current code); a proof that no longer holds SHALL NOT count.

Proof: its tests passed on 2026-12-31.

Roles: Developer, Product owner.

**Scenario — A requirement goes down when its code changes**
- *GIVEN* a requirement whose tests passed in a recorded run and that a journey played on the same code
- *WHEN* its code changes and the graph is built
- *THEN* its level goes down from played to anchored, the run and the journey no longer counting

<details><summary>Code and tests (4)</summary>

- code [`level`](../../diloom/proofs.py#L178-L194)
- code [`check_levels`](../../diloom/proofs.py#L197-L208)
- test [`ProofsTest.test_each_requirement_gets_the_level_of_its_strongest_proof`](../../tests/test_proofs.py#L299-L321)
- test [`ProofsTest.test_a_failed_run_is_no_proof`](../../tests/test_proofs.py#L323-L327)

</details>

## The weakest proved requirements are listed
<a id="reviewproofs007"></a>

`review.proofs.007` · confirmed · up to date · strength

The system SHALL count the requirements of the graph by level and SHALL list, weakest first, those under a level the developer gives, in text or in JSON, and SHALL give the level and the recorded proof of a requirement to an agent asking for it.

Proof: its tests passed on 2026-12-31.

Roles: Developer.

**Scenario — The requirements not tested yet**
- *GIVEN* one requirement tested and one only anchored
- *WHEN* the developer lists the requirements below tested
- *THEN* the counts by level are given and only the anchored requirement is listed

<details><summary>Code and tests (3)</summary>

- code [`at_least`](../../diloom/proofs.py#L240-L241)
- code [`SpecReader.requirement`](../../diloom/mcp_server.py#L97-L117)
- test [`ProofsTest.test_the_requirements_under_a_level_are_listed`](../../tests/test_proofs.py#L329-L344)

</details>

## A product measures how strongly its requirements are proved
<a id="reviewproofs008"></a>

`review.proofs.008` · confirmed · up to date · strength

The graph SHALL give each product the number of its requirements at each level, and the proved measure of its indicators SHALL be the share of its requirements whose level is tested or above, unmeasured when the product has no requirement.

Proof: its tests passed on 2026-12-31.

Roles: Product owner.

**Scenario — Half of the requirements proved**
- *GIVEN* a product of two requirements, one tested and one only anchored, and an indicator measuring proved
- *WHEN* the graph is built
- *THEN* the product counts one requirement tested and one anchored, and the indicator is 50 %

<details><summary>Code and tests (2)</summary>

- code [`at_least`](../../diloom/proofs.py#L240-L241)
- test [`ProofsTest.test_a_product_measures_how_strongly_it_is_proved`](../../tests/test_proofs.py#L346-L353)

</details>

## How a requirement is proved is said where it is read
<a id="reviewproofs009"></a>

`review.proofs.009` · confirmed · up to date · strength

The system SHALL say how each requirement is proved, in words, its level first, then a proof that no longer holds and what changed, or a run that failed: on the published capability page, in the generated views, in the hover of the editor and on the requirement sheet and tooltip of the VS Code extension, marking there a stale or failed proof; and SHALL give on the published page and the overview of a product the number of its requirements at each level.

Proof: its tests passed on 2026-12-31.

Roles: Product owner, Developer.

**Scenario — A product owner reads a capability whose code changed**
- *GIVEN* a requirement whose tests passed in a recorded run, its code changed since
- *WHEN* the capability page is published and the views are generated
- *THEN* both say that the proof of that day no longer holds because its code changed, and the product page counts its requirements by level

<details><summary>Code and tests (8)</summary>

- code [`says`](../../diloom/proofs.py#L221-L232)
- code [`counts`](../../diloom/proofs.py#L235-L237)
- code [`product_page`](../../diloom/docs_publish.py#L102-L136)
- code [`capability_page`](../../diloom/docs_publish.py#L139-L157)
- code [`proofSays`](../../editors/vscode/src/graph.ts#L129-L146)
- code [`proofWeak`](../../editors/vscode/src/graph.ts#L149-L151)
- test [`ProofsTest.test_how_a_requirement_is_proved_is_said_where_it_is_read`](../../tests/test_proofs.py#L355-L382)
- test [`ProofsTest.test_the_extension_says_the_same`](../../tests/test_proofs.py#L384-L402)

</details>

## An agent asks what to test first
<a id="reviewproofs010"></a>

`review.proofs.010` · confirmed · up to date · strength

The system SHALL answer an agent asking for the requirements proved the least with those under a level it gives (tested by default), weakest first, each with its level, how it is proved, its statement and its code, at most a number it may give, with the count of requirements at each level, for the whole project or one capability; and SHALL give the level of each requirement a file implements.

Proof: code anchored, no test; the proof of 2026-12-31 no longer holds: its code changed.

Roles: Developer.

**Scenario — An agent looks for what to test**
- *GIVEN* three requirements, played, tested on a stale proof, and only anchored
- *WHEN* an agent asks for the requirements below played
- *THEN* it gets the anchored one, then the tested one with its stale proof said, and the count at each level

<details><summary>Code and tests (3)</summary>

- code [`SpecReader.weakest`](../../diloom/mcp_server.py#L163-L181)
- code [`SpecReader.file`](../../diloom/mcp_server.py#L119-L140)
- test [`TestAgentsReadTheSpecs.test_the_requirements_proved_the_least`](../../tests/test_mcp.py#L121-L152)

</details>

## The requirements without a negative case are listed
<a id="reviewproofs011"></a>

`review.proofs.011` · confirmed · up to date · cases

The system SHALL, on `diloom query cases`, list the requirements, not proposed, that have scenarios none of which describes a refusal, an error or what does not happen (a word of refusal, failure or negation in the title of a scenario or in its WHEN and THEN steps, an AND or BUT continuing the step before it), with how many requirements with scenarios were read, for the whole project or one capability, as text or JSON; the list is information for whoever writes the scenarios: the graph raises no warning for it.

Proof: its tests passed on 2026-12-31.

Roles: Product owner, Developer.

**Scenario — Only the happy path**
- *GIVEN* a requirement whose only scenario saves an order, and another one with a scenario where an empty cart is refused
- *WHEN* the product owner asks for the requirements without a negative case
- *THEN* only the first is listed, out of two read

**Scenario — A negation in the setting only**
- *GIVEN* a requirement whose scenario starts from no order and ends with the order saved
- *WHEN* the requirements without a negative case are asked for
- *THEN* it is listed: what is given does not make a case negative

<details><summary>Code and tests (3)</summary>

- code [`negative`](../../diloom/proofs.py#L257-L268)
- code [`without_negative`](../../diloom/proofs.py#L271-L282)
- test [`NegativeCasesTest.test_the_requirements_without_a_negative_case`](../../tests/test_proofs.py#L407-L456)

</details>


---

<!-- sources: cap.review.proofs, review.proofs.001, review.proofs.002, review.proofs.003, review.proofs.004, review.proofs.005, review.proofs.006, review.proofs.007, review.proofs.008, review.proofs.009, review.proofs.010, review.proofs.011 -->
_Generated from the specification graph (version 9db91cb0b357, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
