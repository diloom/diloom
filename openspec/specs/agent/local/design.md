# An agent builds a ticket on the developer's machine: design notes

How the rules of `spec.md` are built. Not rules themselves.

## Commands (`diloom/agent.py`)

    diloom agent queue [--json]          tickets waiting (agent.local.001)
    diloom agent run REF [--command C] [--minutes N]
    diloom agent status [--json]         runs of the repository (011)
    diloom agent submit REF              push + change request (009)
    diloom agent discard REF             worktree, branch, ticket given back (010)

All answer JSON with `--json` (`ok: false`, `tool`, `error` on failure), like
`diloom ticket`.

## Tickets

- The tracker adapters of `connectors.py` gain `waiting()` (open, label
  `diloom`, no assignee), `fetch(ref)` (title and body), `take(ref)` (assigned
  to the account of the token: GitHub `GET /user`, GitLab `GET /user`, Jira
  `GET /myself`), `give_back(ref)` and `comment(ref, text)`. The code hosts
  gain `open_change(branch, base, title, body)`.
- On the developer's machine the GitHub token may come from `gh auth token`,
  the GitLab one from `glab config get token --host <host>`, when no variable
  gives one: only in `diloom agent`, never in `settings()` (an application
  such as Diloom Cockpit must not pick up the tokens of its server).
- Claude Code is looked for on the PATH, then in `~/.local/bin` and
  `~/.claude/local`: an editor or a service often runs without them on its PATH.
  For the same reason the assistant gets a PATH starting with the folder of
  the running diloom and `~/.local/bin`, so that `diloom ...`, allowed to it,
  runs (found on the first real run: it could neither query the specs nor
  rebuild the graph).

## A run

- State in `.diloom/agent/<ref>/run.json` under the spec root (git-ignored):
  `state` running, ready, question, failed, submitted; `branch`, `worktree`,
  `base`, `started`, `ended`, `pid`, `reason`, `commits`, `files`, `summary`,
  `question`, `change_url`; the assistant's output in `agent.log`.
- Worktree: `git worktree add -b build/<ref>-<slug> <dir> origin/<default>`,
  `<dir>` = `.diloom/agent/<ref>/work` (inside the git-ignored `.diloom/`).
  The base (`019`): `agent.base` of the config (quote it when YAML would read
  a number wrongly: `"18.10"`; `19.0` reads fine) or `DILOOM_AGENT_BASE`,
  `origin/<base>` else the local branch, refused if neither; with none named,
  `origin/HEAD`, else the current branch. The change request targets it.
  Why: the default branch of a repository is not always where the team
  integrates (an abandoned `development` left as default, Odoo series
  `17.0`/`18.0`/`19.0`).
- The assistant: `agent.command` of `openspec/config.yaml`, `--command`, or
  the default
  `claude -p --permission-mode acceptEdits --allowedTools "<allowed>"
  --disallowedTools "Bash(git push *)" --output-format stream-json --verbose`,
  `<allowed>` = Read, Edit, Write, Glob, Grep, `Bash(git add|commit|status|diff|log|show *)`,
  `Bash(diloom *)`, plus `agent.tests` (the command running the tests of
  the project, allowed and named in the prompt) and `agent.allow` of the
  config (other commands, e.g. `Bash(npm test *)`). The prompt goes on stdin; it names the
  ticket, carries its body, asks for the diloom-build skill, and tells the
  assistant not to take, push nor open anything, and to write
  `.diloom-agent/summary.md` (what was built, how it was tested) or
  `.diloom-agent/question.md` (and stop). That folder is excluded from the
  commits through `.git/info/exclude` of the worktree.
- End: commits ahead of the base → ready; else a question → posted on the
  ticket, question; else failed. Time limit (`agent.minutes`, default 30): the
  process group is killed, failed.
- One run in state running per repository (008), checked from the run files
  and the liveness of their pid.

## Submit and discard

- Submit: `git push -u origin <branch>` (the developer's own git
  credentials), then `open_change` on the code host, title `<ticket title>`
  (prefixed by the key on Jira), body: the summary, then `Closes #<n>` on a
  forge tracker. No code host: pushed, and the answer says to open it. The
  worktree is removed; the branch stays.
- The specs first (`030`): before the push, by hand or automatic, `diloom
  check` on the specs of the worktree (the errors it prints, in a process of
  its own since the checker configures a global project; a checker that
  fails without saying an error counts as one). With errors, the same check
  on the base the run started from (`base_sha`, the fork point, in a
  detached worktree of its own, removed after); errors are compared by their
  message, which names files relative to the repository. An error the base
  does not have: nothing pushed, no change request, the state kept
  (`ready`), `reason` naming those errors, and `submit` raises, so the
  automatic submission keeps it ready, "ready, but not submitted: ...". The
  errors the base has already do not stop it: the change request names them
  under "Errors of the specs already on the base". The warnings (a proposed
  requirement without scenario...) do not stop it.
- Pushed again (`032`): a rework push (`024`) on an open change request
  writes its description again, the same body as when it was opened (the
  reports of the run, the errors of the base checked anew, `Closes #<n>`),
  by `update_change` on the code host: GitHub and Gitea `PATCH` the pull
  request's body, GitLab `PUT`s the merge request's description, Bitbucket
  `PUT`s its title and description. The title stays. The description not
  written (no code host, the host refusing): the push stands, the answer
  says so.
- Notes by hand kept (`033`): what diloom writes on a change request sits
  between two hidden marks (`WRITTEN`, HTML comments: hidden on GitHub,
  Gitea and GitLab). On a new push, `submit` reads the description as it is
  now (`description(url)` of the code host) and `merge_description` replaces
  only what lies between the marks: what a developer wrote above or below is
  kept as is; an edit made inside the marks is replaced. Without the marks
  (removed by hand, or a change request opened before them) nothing is
  dropped: the whole description is kept, below the new part. The
  description not read: it is not written either, the answer says so.
- Where notes go, said visibly (`034`): the marks are hidden, so the part
  diloom writes opens on a visible line (`WHERE_NOTES`, a quote in
  Markdown) saying it is replaced on each push and notes go above or below
  it. It lies inside the marks: replaced with the rest, never repeated.
- Not submitted is not failed (`031`): the ticket is told by a signed
  `not-submitted` event, the errors listed, never `failed`; the cockpit shows
  the run waiting for the developer.
- Discard: `git worktree remove --force`, `git branch -D`, the ticket given
  back with a comment.
- The base taken in (`046`): first thing of `submit`, by hand or automatic,
  `take_in_base` fetches `origin/<base>` again (else the local branch; neither:
  nothing done) and, when it is not in the branch yet, merges it into the
  worktree of the run (`--no-ff --no-commit`), and the specs' base into the
  specs worktree when the specs apart changed. Found on the real runs: two
  runs both rebuilding `openspec/graph.json` always conflict, and the
  developer merged the base by hand, rebuilding the generated files. The files
  diloom generates are never merged line by line: `openspec/graph.json` is
  taken from the run's side then rebuilt by `build_graph` (`--repo` the code
  worktree, `--spec-root` the spec root of the run) whenever the tree holding
  it was merged, conflict or not; `openspec/journeys/_played.json` (one entry
  per journey) is rebuilt from both sides, the latest run of each journey
  kept. One merge commit per repository, `Merge <base> into <branch>:
  generated files rebuilt`. A conflict on any other file aborts every merge of
  the submission (code and specs alike): nothing pushed, the run `ready`, its
  `reason` and a signed `not-submitted` comment naming the files (`(the code)`
  or `(the specs)` after each on specs apart), as for the errors of `030`.
  The base merged is kept in the run (`base_in`, and `specs.base_in`): the
  errors of the base (`030`) are those of the base the branch now holds, and
  the modules to upgrade (`035`) count the changes from it, so that the base's
  own are not the run's; the version before stays the one at `base_sha`
  (`036`, `037`). The ready-made graph of a merge whose specs have errors is
  not written (`build_graph` refuses): the check of the specs then refuses
  the submission, as for any error.
- A graph git ignores (`055`): rebuilt all the same (the views are rendered
  from it), when it is on disk or ignored, but staged only when git tracks it
  (`git ls-files --error-unmatch`, `_tracked`); `git add` on an ignored path
  fails, which stopped the submission of a project whose `.gitignore` holds
  `openspec/graph.json`. Tracked wins over ignored: a graph committed before
  it was ignored is still staged.
- The views taken in (`047`): the pages `render` writes (`docs/overview.md`,
  `docs/overview/`, `docs/guide/`, `docs/product/`) are generated as the
  graph is: in conflict, taken from the run's side (a page gone on that side
  stays gone), then, once the graph is rebuilt, rendered again by
  `render_views` (`_render_views`) and staged, pages removed included. Only
  when the project commits the views (`docs/overview.md` in the spec root of
  the run). No model is asked during a submission (`--no-llm`): the plain
  texts of `openspec/narrative.json`, keyed by a hash of what they were
  written from, are kept from both sides (`_narrative_of_both`), render
  dropping those no page uses; a text neither side wrote falls back to the
  requirement's own sentence, as `diloom render --no-llm` does.
- A project without capabilities (`048`): a product and its roles, no
  capability yet, render no page under `docs/product/`; cleaning the pages
  no longer rendered skips a folder that was never written, rather than
  stopping on it. Found on a new project, whose views a submission rendered.
- A merge committed by hand (`049`): when the base is already in the branch,
  `_merge_base` has nothing to merge; `_taken_by_hand` then compares the base
  held (`origin/<base>`, an ancestor of `HEAD`, no merge in progress) with the
  base the run last took in (`base_in`, else `base_sha`). Another one: the
  developer merged it, the generated files as they resolved them, so the graph
  is rebuilt and the views rendered as in `046` and `047`, and committed apart
  (`Base <base> merged into <branch> by hand: generated files rebuilt`), only
  the generated files (`_generated`, `commit --only`), never what the developer
  staged besides; nothing changed, no commit. `base_in` is kept as for a merge
  of diloom's.
- A render that fails (`050`): `_render_views` returns the last line `render`
  wrote on failure (the error, at most 300 characters) and stages nothing. The
  submission stops before anything is pushed: the merges diloom began are
  aborted (one the developer began is kept, vscode.builds.014), the generated
  files staged over a merge by hand put back as committed (`_undo_rebuild`),
  the run left `ready` with `reason` "not submitted: the views could not be
  rendered again after taking in its base <base>: <error>". Said on the run
  only, as the rule asks: no comment on the ticket.
- The ticket told of it (`051`): `_refuse_render` comments on the ticket as
  `_refuse_conflicts` (`046`) and `_refuse_errors` (`030`) do, signed
  `not-submitted` (never `failed`, `031`), the error of the render as its one
  item. A tracker out of reach does not change the outcome: the reason of the
  run ends with "(not said on the ticket: <error>)".
- The base merged from the line of a held run (vscode.builds.014):
  `diloom agent merge-base <ref>` (`merge_base`) merges the base into the
  worktree of a ready run (and into its specs worktree when the specs apart
  changed) as `_merge_base` does for a submission, the generated files taken
  the same way, but leaves the merge uncommitted, the other files in
  conflict; it answers them with their path on disk. A merge in progress
  (`MERGE_HEAD`, `_merging`) is never started again nor aborted by the next
  submission: once the developer resolved and staged the files, `submit`
  concludes it, the generated files rebuilt and the merge committed as in
  `046`; a file still in conflict refuses it, what the developer resolved so
  far kept.

## Specs apart from the code (option A, 012 and 038 to 040)

- `check_layout` (`012`): specs inside the code repository, `None`; apart,
  the toplevel of the git repository holding them; apart and in none, refused
  before the ticket is fetched or taken.
- Two worktrees (`038`): the code's as before; the specs' (`_specs_worktree`)
  under `worktree_of(<specs repository>)`, on the same branch name, from
  `agent.spec_base` (`default_base(..., key='spec_base')`; no environment
  variable, `DILOOM_AGENT_BASE` is the code's), else origin's default branch.
  Its record is `run['specs']`: `repo`, `worktree`, `root` (the spec root in
  that worktree), `branch`, `base`, `base_sha`, `run_sha`, `commits`, `files`,
  `change_url`. Failing to take the ticket removes both.
- The specs name the code of the run: `code_root` of the config is
  committed and points at the developer's checkout, so it is never rewritten.
  `<spec root>/.diloom/code_root` (the folder git ignores, `runs_dir`) holds
  the path of the code worktree, and `spec_lib.Project` reads it over the
  config. Any `diloom` run there, by the assistant or by the developer
  looking at the worktree, reads the code of the run. The check of the base
  (`base_errors`) does the same with the two worktrees of the bases.
- The assistant: its working directory is the code worktree; Claude Code
  gets `--add-dir <specs worktree>` and `Bash(git -C <specs worktree>
  add|commit|status|diff|log|show *)` (still no push); `DILOOM_SPEC_ROOT` and
  the prompt name the spec root of the run. A command of the config gets the
  prompt and the variable only.
- `finish` and `sign_commits` cover both: the commits of the specs after the
  code's, `%h [specs] %s`; their files `specs:<path>` (the editor diffs those
  in the specs repository, from the run's `specs`: vscode.builds.009); both
  signed; ready when either has commits.
- Submit (`039`): `diloom check` of the spec root of the run (which names the
  code worktree). When the specs have commits since their base, their branch
  is pushed and their change request opened first (`specs_host`: the tool,
  server and token of the code host, the project of the specs' origin; none
  without one, the developer is told), titled `<title> (specs)`, never
  `Closes #n` (a forge would close the issue of that number in the specs
  repository), naming the ticket by its URL. Then the code's, with `## The
  specs` naming that one; then the specs' description written again naming
  the code's (`update_change`, the marks of `033`). The `built` event carries
  `change` and `specs_change`; `announced` returns both, and `changes` reads
  a change request of another repository of the same server (`other`).
  Specs unchanged: one change request, as before. A push again updates both.
- Discard and archive (`040`): `discard` removes both worktrees, and both
  branches unless submitted (as `010`). `queue` archives a submitted run when
  no change request but the specs' is open (`in_review(..., but=)`) and the
  specs' is not open either (`specs_open`, asked of `specs_host`). Otherwise
  the run is listed under `review` (`waiting: specs`), apart from `tickets`,
  so that neither `watch` nor the editor's automatic mode starts it again.
  `close_delivered` closes the ticket on the merge of the code's change
  request, not of the specs'.
- The code closed (`041`): while the run waits for its specs, `queue` asks the
  code host the state of the code's change request (`change`); `closed` (not
  merged) is said on the specs' change request (`comment_change` of
  `specs_host`, a comment rather than the description, which `039` writes
  again), naming the code's. Once: the run remembers it in
  `specs.code_closed_told`, and stays submitted, not archived, until the
  specs' change request is merged or closed (`040`). The ticket is not closed.
- The run says it (`043`): `code_closed` asks the code host at each listing
  (a closed change request may be reopened; `code_closed_told` only keeps the
  comment from being said twice), and the queue's `review` entry carries
  `code_closed`, which `diloom agent queue` prints before the specs it waits
  for. The Builds view lists runs from `status` and tickets from `queue`: it
  lays the queue's `review` over the runs (`withReview` of `runs.ts`), so a
  submitted run whose code was closed reads `!9 · code closed without merge,
  its specs still open` instead of `submitted`. Nothing more is saved on the run.

## The automatic loop (013 to 018)

The product owner asks from Diloom Cockpit; the developer's agent builds; the developer
reviews on the change request before merging. The cockpit learns everything from the
ticket, so the agent signs what it says there (`connectors.tickets.009`):

- `taken` when a run starts or resumes, `question` (the run stops),
  `failed` with the reason, `not-submitted` when the specs of the branch have
  errors (`031`), `built` with the summary and the change request on
  submit, `given-back` on discard.
- Resume (`014`): `run` on a ticket whose run is in state `question` reads the
  events after the last `question`; the answers are the `answer` events and
  the comments of people. None → refused. Otherwise the same worktree and
  branch, `taken` signed again, and the prompt carries the question and the
  answers. The worktree must still exist.
- `queue` (`015`) returns first the answered runs with `resume: true`, then the
  tickets waiting; the Builds view resumes them first in its automatic mode.

- Automatic submission (`016`): `agent.submit: auto` in the config,
  `DILOOM_AGENT_SUBMIT`, or `--submit`; `run` then calls `submit` when the
  run is ready. A refusal (push, code host) leaves it ready, `reason` saying
  why. The review moves to the change request: the branch protection of the
  code host (approval required, no direct push, for the agent's account too)
  is what guarantees a human reads it before the merge.
- Listening (`017`): `diloom agent watch [--interval M] [--once] [--submit]`,
  `agent.interval` (default 5 minutes). Each look works until nothing is left:
  `next_ticket` gives the answered runs, then the tickets waiting with no run
  here; none while a run is in progress (the same run files as the editor, so
  watch and the automatic mode of the editor never run two at once). An error
  of a tool waits for the next look. SIGINT or SIGTERM stops the assistant of
  the run in progress (its process group), signs `failed` on the ticket and
  ends. It runs where the developer's assistant is signed in: a terminal, or
  a service of their session (launchd, systemd --user).
- JSON only (`044`): with `--json`, `main` gives `watch` a `say` that writes
  on the standard error, the `stopped` line too; the standard output carries
  only `{"ok": true, "runs": [...]}` at the end of `--once`. Stopped prints no
  JSON: the exit code says it.
- Failed in JSON (`045`): with `--once`, an error of a tool while looking for
  the next ticket (the tracker out of reach) stops `watch` rather than waiting
  for a next look that will not come: the error is raised, carrying the runs
  done before it (`runs`). `main` prints `{"ok": false, "tool", "error",
  "runs"}` with `--json`, as the other commands, exit code 1. Without
  `--once`, the error still waits for the next look. An error of a tool while
  building a ticket (`run`) stays a line: the ticket is not built, the others
  go on.

## The kinds of work (018)

- `kind: build | update | fix | tests | draft` in the block of the ticket (`kind_of`;
  none says `build`, the tickets the cockpit opened before). `prompt` says it
  to the assistant in `## The kind of work`, with the method of each (`WORK`):
  build as the skill says; update: read what changed (the history of their
  spec, the drift of the branch) and bring code and tests in line; fix: a
  test failing on the defect first, committed, then the fix apart, the
  requirement left as it is; tests (`067`): a test per scenario against the
  code as it is, and the anchors, no code changed; a scenario the code does
  not meet keeps its test, marked expected to fail, and the defect is named
  in both reports. The skill still follows, for the anchors and the reports;
  the method of the kind wins over its "build the code".
- draft (`068`): a need in its owner's words, or a rewording, written from the
  specs. `_run` hands it to `draft` once the kind is read: no branch, worktrees
  detached at the base branch (`_review_trees`, as a review) and removed
  after; the assistant gets `draft_prompt`, not the skill, and the tools of a
  review (`REVIEWING`: it commits nothing). It writes `.diloom-agent/draft.md`,
  posted as it is on the ticket under a signed `draft` event with the cost
  (`cost_fields`), its proposals as a run's (`025`). The run stays `drafted`
  (not an open state: `run` never submits it, `watch` never takes it again,
  the ticket being taken). No draft written: `failed`, said on the ticket. A
  question has no resume here: the assistant says what is unclear at the end
  of the draft, and the owner answers by a new ticket.
- A kind diloom does not know is refused by `_run` before the ticket is taken
  or a worktree made: a newer cockpit than this diloom, say; nothing to give back.
- Writing `kind:` in the block is the side of Diloom Cockpit.
- `queue` lists each ticket with its `kind` (`001`): `build` when the block
  says none, an unknown kind as it is written (listing refuses nothing; the
  run does). A run keeps the kind it started with in its record, so a ticket
  to resume shows it too (`''` for the runs started before).

## A module changed in its database (035)

- The profile is the one the specs read (`profile_of`: `profile:` of
  `openspec/config.yaml`, odoo when it names none, as `spec_lib.Project`).
  With odoo, `prompt` adds a rule (`ODOO_VERSION`): raise the version in the
  `__manifest__.py` of a module whose stored fields, data or access rules
  change, and name the modules in summary.md.
- `submit` does not trust the assistant alone: `upgrades` reads the commits of
  the run (`base_sha..HEAD`) and puts the modules found under `## Modules to
  upgrade`, in the technical part of the change request, each with its
  version before and now, or `version ... not raised`. A module is the nearest
  folder holding a `__manifest__.py`; it asks an upgrade when the commits
  touch a file of its `data` (before or now), a file under `security/`, or add
  or remove a `fields.X(` line in its Python, except a computed one not
  stored on that line. A field written over several lines counts when its
  first line is changed: an upgrade asked for nothing costs less than one missed.
- Versions compare number by number (`19.0.1.1.0` > `19.0.1.0.0`).

## The modules to upgrade named for the review (036)

- `upgrades_text` writes each module as `` `shop`: before → after ``, the
  versions of its manifest at the commit the run started from (`base_sha`, the
  base) and at the head of the run; `?` when the manifest has none (a module
  new on the branch). A version not higher than on the base (equal, lowered or
  missing) ends with `, **version not raised**`: the flag stands out in the
  rendered description without a symbol a forge may not show.
- The list is in the part of the description diloom writes, so a push again
  (033) writes it up to date.

## The version compared with the base at submission (037)

- `submit` fetches the base branch again (`origin/<base>`) and reads the
  version of each module there (`versions_on_base`: every `__manifest__.py`,
  by the name of its folder, as `upgrades` names them). Unreachable (no
  origin, fetch refused): `{}`, and the comparison stays the one of 036.
- When the base holds a version other than the one the run started from, the
  base moved: the version of the run must be higher than both, else the line
  ends with `, **version not raised**: <version> on the base`. The line keeps
  the versions of 036 (before → after); the base is named only in the flag.
- A push again (033) fetches again, so the flag follows the base.

## The entry of the release notes (056)

- diloom writes it, not the assistant: `submit`, by hand or automatic, after
  the base is merged in (046) and before the specs are checked (030). Written
  on the base as it is now, the entries other runs merged since are already
  there: two runs never conflict on the release notes at their submission.
- The release notes: `agent.release_notes` of the config (a path from the top
  of the repository of the code), else `CHANGELOG.md`. Missing, it is made
  (`# Release notes`); without an `## Unreleased` section (`## [Unreleased]`
  read too), one is made before the first version.
- The words (`release_entry`): the titles of the requirements the commits of
  the run name in their `Diloom-Requirement` trailers (`requirements_of_run`,
  those of the specs apart too), as the specs of the run hold them, joined by
  `. `: the wording the product owner validated, for the people who use the
  product, never a key nor a symbol. None found: the title of the ticket
  without its `[product]` prefix. The ticket follows, `(#12)` or `(SHOP-12)`.
- One entry per run (`with_entry`): the line of the same ticket under
  Unreleased is replaced, so a run submitted again (024) never adds a second
  one; the notes unchanged, no commit. The commit holds the release notes
  only, `Release notes: the entry of #12`, with the trailers of the
  requirements and the ticket.
- The description of the change request quotes the entry under `## Release
  notes`, in the part diloom writes (033), after the part for the product
  owner.

## A release gathers the entries (057)

- The developer releases a version: `diloom agent release <version>
  [--date YYYY-MM-DD]`, the date today by default. The release notes are the
  ones of 056 (`agent.release_notes`, else `CHANGELOG.md`), in the checkout of
  `--repo`.
- `released`: what Unreleased holds (its entries, and any line between them)
  moves under `## <version> - <date>`, a section put right after Unreleased,
  so above the versions before it; `## Unreleased` stays, empty, for the next
  runs. The heading follows the one the notes already use (`## 1.3.0 -
  2026-11-30`). No Unreleased: one is made as 056 does, the version below it,
  empty.
- A version the notes already hold is refused (`AgentError`), the notes
  untouched: a release done twice never splits its entries.
- The notes are written, not committed: the developer commits them with the
  rest of the release (version number, tag), which diloom does not do.

## The guides written by hand (058)

- A guide written by hand: a Markdown file git tracks under a `docs/` folder
  that `render` does not write (`written_guides`, the pages of `VIEWS` apart).
- The assistant is told which they are (`guides_rule`, in the rules of the
  prompt, a run resumed or reworked too): when its work changes what one
  describes, it updates it in its commits and names it in both reports. diloom
  writes no guide itself: no model is asked at the submission.
- At the submission (`guides_of_run`), a guide describes what the run changes
  when it names one of the files the run changes (its path or its file name,
  as a whole word: `install.sh`, never `reinstall.sh`), one of the requirements
  of its trailers or their capability (`shop.orders`, `cap.shop.orders`). The
  files of `docs/` and `openspec/` are not matched; the changes are counted
  from the base merged in (046). A guide the run changes is listed too.
- The description of the change request names them under `## Guides written
  by hand`, each `updated by this change` or `**not updated**: to update with
  this change`; one left out of date is said to the developer at the
  submission as well. The submission is not refused: the reviewer decides.

## Two reviews and the trace (020 to 023)

- The assistant writes `.diloom-agent/product.md` (for the product owner,
  plain language, no code names) and `summary.md` (for the developer). The
  change request: `## For the product owner`, `## For the technical review`,
  `## How it was built`, then `Closes #n`. The `built` event on the ticket
  carries the product part and the report: the cockpit shows it to the owner, who
  does the product review there (Diloom Cockpit); the technical review is on
  the change request.
- `report(log)` reads Claude Code's stream-json: the `init` message (model,
  session), the `result` message (duration, turns, `total_cost_usd`: on a
  subscription, the price the tokens would have cost, not a bill), the
  `tool_use` blocks (files read and edited, commands). Another assistant
  gives an empty report. The full log stays on the machine (it may hold the
  content of files); only the report leaves it.
- agent.local.052: the tokens are those of the `result` message, summed over
  its `modelUsage` (one entry per model; its `usage` when it has none):
  input, output, cache read, cache write. The log is written anew by each
  session, so `finish` adds the cost and the tokens of the report kept on the
  run (`summed`): a run resumed after a question, or for changes asked,
  counts all its sessions; agent.local.053: its time and its turns too. The
  model, the session, the files and the commands are those of the last
  session. The report text states the total and its four parts beside the
  cost, only when there are tokens.
- agent.local.054: the signed block of the `built`, `failed` and
  `not-submitted` comments carries `cost_usd` and `tokens` (the total), with
  `tokens_input`, `tokens_output`, `tokens_cache_read` and
  `tokens_cache_write`, flat lines a program reads as the other fields
  (`cost_fields`). A field the assistant said nothing of is left out: another
  assistant, or a run stopped before its result, signs no cost.
- `sign_commits`: `git rebase --autostash --exec "git commit --amend --no-edit
  --trailer ..."` over the commits of this run only (`run_sha`, the head when
  the assistant started; a resumed run signs its new commits with its new
  session). Failure leaves the commits unsigned and says so in `reason`.
- `discard` moves `.diloom/agent/<ref>/` to
  `.diloom/agent-archive/<ref>-<time>/` instead of deleting it.
- The session of Claude Code stays in `~/.claude/projects/`: `claude --resume
  <session>` in the worktree asks the assistant why it did what it did.

## Changes asked (024)

- The product review is the signed event `product-review` with
  `verdict: changes` or `accepted` in its block (`signed(event, text,
  **fields)`; `events` gives the fields back). `changes_asked` keeps the
  changes asked since the last `built`, emptied by a later acceptance, and
  only while a change request closing the ticket is open (`in_review`).
- `queue` lists them first with `resume: true, why: changes`; a submitted run
  whose change request is merged or closed is archived there.
- `rework`: the worktree made again on the branch (`origin/<branch>` when
  pushed), `taken` signed, the prompt carries the changes asked and asks for
  both reports again; `run_sha` makes only the new commits signed and counted.
  No new commit: failed. `submit` with a `change_url` pushes only: the change
  request is updated, no second one is opened.
- Planned: the remarks of the technical review (comments on the change
  request) taken the same way.

## Delivered (027)

Found on the first real run: GitLab and GitHub close a ticket from `Closes #n`
only on a merge into the default branch; with `agent.base` another branch, the
ticket stayed open and the cockpit never saw it delivered. `queue`, archiving a
submitted run whose change request is no longer open, closes the ticket when
one of its change requests is merged and the ticket is still open
(`close_delivered`), with a note naming it and the base. Closed without merge:
the ticket stays open (given back to the queue only by the developer).

Found on the second real run: GitLab does not even link the merge request to
the issue then (`closed_by` empty), so the run was archived one second after
its submission and the cockpit never saw it in review. The `built` event now carries
`change: <url>`, and `changes(ref)` adds the change requests the `built`
events announce, read from the code host by their number
(`connectors.tickets.011`; older events: the URL in their text).

## Proposals (025)

- The prompt allows, apart from the ticket, at most `PROPOSALS` (3)
  improvements in `.diloom-agent/proposals.md` (never committed, never in the
  specs): `## <kind>: <title>` with `- About:` (a capability or requirement
  key), `- Statement:`, `- Why:`, `- Evidence:`; a line under a field
  continues it. Kinds: `rule` (a missing rule), `wording`, `contradiction`,
  `idea` (for the product).
- `finish` reads it at the end of every run, whatever its state; a proposal of
  another kind, or without why or evidence, is left out. Each one is posted as
  the signed event `proposal`, its fields in the block (`kind`, `title`,
  `about`, `statement`, `why`, `evidence`, one line each) and in plain words
  above it for the owner. `record['proposals']` keeps those posted: a resumed
  or reworked run posts only new ones, and three in all.
- Never in the change request: `submit` writes only the two reports and the
  trace; the `built` event carries the product report only.

## The review of the specs of a product (026)

    diloom agent review PRODUCT [--command C] [--minutes N] [--json]
    diloom agent findings PRODUCT [--json]      what a review starts from

- The findings (`findings_of`), read without a model at the base branch, from
  the graph built anew (`allow_obsolete`: a broken anchor is drift, not a
  stop) and the declared rules of the units of the product (`declared.build`):
  - contradictions: the requirements `contradictory`, or with a
    `- Contradiction:` line;
  - no test: the requirements built (not `proposed`) that no `verifies` edge
    reaches, neither them nor their scenarios;
  - the rules only the code knows: the declared facts whose anchor is no
    `- Code:` anchor of any requirement, nor a member of one (`Order` covers
    `Order._check_quantity`);
  - the drift: of the whole product, not of a branch (`diloom drift` compares
    two commits): anchors that no longer resolve (`obsolete`), an amendment
    pending, and the suspects counted by the graph (those triaged false left
    out, review.suspects.004);
  - the objectives behind target: the indicators of the product computed from
    git whose target is missed (`met: false`); those entered in the cockpit
    have no value here.
  `findings` runs it in a process of its own, as `spec_errors` does: the graph
  configures a global project.
- The assistant works in a worktree detached at the base branch
  (`_review_trees`, and the specs apart in a second one naming it), not in the
  developer's checkout and its work in progress; both are removed after. Its
  tools are those of reading (`REVIEWING`): no edit of the code, no commit;
  Write for its reports. The prompt (`review_prompt`) carries the findings,
  asks it to check them against the specs and the code, and to propose, as a
  run does (025), at most `PROPOSALS`, the code (`path::Symbol`) as evidence
  of a rule only the code knows.
- The same way as 025: the proposals are parsed by `proposals` and posted by
  `post_proposals`, signed `proposal` events. A review has no ticket, so one is
  opened for it on the tracker, `[<product>] Review of the specs`, its block
  `kind: review` and `product:`, the count of each finding in its body, and
  taken at once in the developer's name: unassigned and labelled diloom, the
  queue would offer it for a build. Nothing proposed: no ticket. No tracker:
  refused before the assistant runs, the proposals could reach no one.
- One run at a time (008): refused while a run is in progress. The record of
  the review (findings, summary, proposals, ticket, report) and the log of the
  assistant stay in `.diloom/agent-reviews/<product>-<time>/`.

## Roadmap (agreed 2026-12-05)

1. Consolidate: push, merge the first real change request, update diloom for
   the cockpit where it runs.
2. A second real run with the cockpit in the loop: request, watch, two reports,
   product review, changes asked, merge.
3. Proposals during a run (`025`): `.diloom-agent/proposals.md`, kinds rule,
   wording, contradiction, idea; posted as the signed event `proposal` (kind,
   capability or requirement, title, statement, why, evidence), at most three,
   never in the change request.
4. Specs apart from the code (option A above), to bring the loop to the
   projects of the team; specs of the Odoo addons that have none.
5. The kinds of work, update and fix (`018`).
6. Later: the release cycle with the product review as a gate; the review of
   the specs by an agent (`026`); the remarks of the technical review taken
   by the agent.
