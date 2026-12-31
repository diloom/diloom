# Suspects triaged before publication: design notes

How the rules of `spec.md` are built. Not rules themselves.

## Commands (`diloom/review.py`)

    diloom suspects [--json] [--to-triage]        the suspects and their triage (review.suspects.002)
    diloom suspects triage REQ [--suspect N] --verdict real|false [--severity S]
                    [--ticket T] [--ticket-url URL] [--note TEXT] [--by NAME]
                    [--commit --author "Name <mail>"]               (review.suspects.001)

`--suspect N` (1-based, in the order of the Suspect lines) is needed only when
the requirement holds several. A real suspect needs its severity; a false one
may go without (review.suspects.008). `--by` defaults to the git user, as `diloom validate` does, and
`--commit` commits the file with a `Diloom-Requirement` trailer.

## Where the triage lives

`openspec/suspects.yml`, one entry per suspect, beside the specs and versioned
with them; the spec file keeps the Suspect line as the extraction wrote it.

    - requirement: shop.orders.003
      suspect: "3f2a9c0b1d4e"     # sha256 of the text, spaces folded, 12 chars
      verdict: "real"             # quoted: a bare false reads as a boolean
      severity: security
      ticket: "2589"
      url: "https://gitlab.example.com/team/shop/-/issues/2589"
      note: "..."
      by: "Marie Dupont"
      date: 2026-12-06

An entry is keyed by the requirement and the fingerprint of the suspect's text,
the way `validations/<product>.yml` keeps the fingerprint of a wording. A
reworded suspect has another fingerprint: no entry applies, it is listed to
triage, marked `reworded` when its requirement still holds a triage of a former
text, and the graph warns about the entry left behind (review.suspects.003).

Beside a suspect to triage, `diloom suspects` shows the triages of its
requirement whose text is no longer there (`former` in JSON: verdict, severity,
ticket, url, by, date; `formerly real, security, #1942` in the list), for the
developer to confirm or change (review.suspects.009). A fingerprint cannot tell
which former text a new one rewords: when several suspects of a requirement were
reworded, each shows every triage left behind by its requirement. The former
entry stays in the file until the suspect is triaged again; the new triage is
written under the new fingerprint.

The file and line a suspect names are read from its text (`path.ext:12` or
`path.ext:L12`, the form the extraction is asked to write).

## The ticket's address

Resolved once, when the suspect is triaged, and kept in the entry: the graph
and the views then show the same link wherever they are built (an address
computed at render time would depend on the environment of the machine). A full
address given as `--ticket` is kept; otherwise the tracker of the project
(`diloom connectors`): GitHub and Gitea `<web>/<project>/issues/<n>`, GitLab
`<web>/<project>/-/issues/<n>`, Jira `<tracker_url>/browse/<KEY>`, where `<web>`
is `tracker_url` without its `/api/...` suffix, else the host of the origin
remote. No tracker: the ticket is shown without a link, unless `--ticket-url`
gives it (review.suspects.006).

## In the graph

A requirement node holds `suspect` (the texts counted), `suspect_triage`
(aligned with it: verdict, severity, ticket, url; `{}` when not triaged; absent
when none is triaged) and `suspect_dismissed` (the texts triaged as false). Every
count (indicators, the site's badges, the editor's code lens) reads `suspect`,
so a false suspect is counted nowhere and still kept with its triage
(review.suspects.004). The graph refuses an unknown verdict or severity.

## What is published

The HTML site (`diloom render --site`) is the page meant for publication (CI
artifact, Pages): before it is written, each requirement node drops the text of
its suspects triaged as security and of those not triaged yet, keeps their
number in `suspect_withheld`, and drops `suspect_dismissed`; the page says at
its top how many suspects were left out, and each requirement concerned says it
too (review.suspects.005). The Markdown pages of `docs/` may be read outside
the team as well (a public repository, its forge's file view): the capability
page applies the same `publishable` to each requirement, shows the kept suspects
with their triage, and says, at its top and under each requirement concerned,
how many were left out (review.suspects.007). The other pages of `docs/` show no
suspect text (the summary only counts them). The Confluence pages
(`diloom publish`) show no suspect. The views of the team (`diloom suspects`,
the editor's hover, the MCP answer) still show every suspect.

## Where a suspect shows its ticket

The capability pages of `docs/product/`, the requirement page of the site, the
hover of the editor (`diloom lsp`), the MCP answer (`suspect_triage`) and
`diloom suspects` (review.suspects.006).
