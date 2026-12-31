# Builds view: design notes

How the rules of `spec.md` are built. Not rules themselves.

## What a project shows (`editors/vscode/src/runs.ts`)

- The view reads `diloom agent status --json` (the runs) and `diloom agent
  queue --json` (the tickets waiting), once per spec project, kept until a
  refresh: a run started (and again 1.5 s after), ended, submitted or
  discarded refreshes the view. With several projects, each is a node of its
  own; with one, its lines are at the top (vscode.builds.001).
- `projectLines` of `runs.ts` gives the lines of a project: the groups Waiting
  and Runs, each with its count (`groupLine`: `no ticket waits` or `none`
  when empty). When the queue answers that the project has no tracker, a
  message says so and how to plug one (`connectors:` of
  `openspec/config.yaml`, `diloom connectors`) instead of Waiting; Runs stays
  when there are runs already. Another error of the queue shows as it is
  (vscode.builds.001).

## What a run shows (`editors/vscode/src/runs.ts`)

- The line of a run and its report are computed in `runs.ts`, which does not
  import `vscode`: the tests of diloom (`tests/test_vscode_builds.py`) run it
  with node, which strips the types, without a VS Code.
- The reference of a change request comes from its url, by the paths the code
  hosts give (`CHANGE_PATHS` of `diloom/connectors.py`): `-/merge_requests/9`
  is `!9`; `pull/9` (GitHub), `pulls/9` (Gitea) and `pull-requests/9`
  (Bitbucket) are `#9`. A url of no known shape shows no reference
  (vscode.builds.007).
- The description of a submitted run is `!9 · submitted`: the side bar cuts
  the end of a description that does not fit, so the reference goes first
  (vscode.builds.007).
- A submitted run with a change request opens it when its line is clicked, and
  by the inline action "Open the change request"; its report stays in the
  context menu (vscode.builds.007).
- On specs apart, once the specs have a change request (`specs.change_url`),
  the line reads `!9 !4 · submitted`, the code's first; `runLine` lists both in
  `changes` (`of` code or specs). A click on the line and the inline action run
  the same `openChange`: with two, a quick pick names each by its reference and
  what it holds, the code's first; with one, it opens at once, as before. The
  reference of the specs follows the code's on the line of a run whose code was
  closed too (agent.local.043) (vscode.builds.012).
- A run held by its base: when the base conflicts with it on a file the
  agent does not rebuild, the submission leaves it ready and the record names
  the files (`held_by_base`, set by the refusal, dropped at the start of each
  submission). Its line then reads `waits for a merge of its base main`
  instead of `ready for review · N files`; its tooltip, built by `runLine`
  (`tooltip`) as the others are, says so above the files, one per line (with
  `(the code)` or `(the specs)` on specs apart). It stays a ready run (context
  `build-run-ready`): reviewed and submitted again as one (vscode.builds.013).
- Its tree item takes the context `build-run-ready.held` (`getTreeItem`; the
  line of `runLine` keeps `build-run-ready`), which every action of a ready run
  matches too, and on which alone the inline action Merge the base
  (`diloom.builds.mergeBase`) shows. It runs `diloom agent merge-base <ref>`:
  the base merged in the worktree of the run, left uncommitted; each file still
  in conflict opens in the editor (`mergedBase` of `runs.ts` picks them and the
  message), and the developer, once they resolved and staged them, submits the
  run again, which concludes the merge (vscode.builds.014).

## The report of a run (`editors/vscode/src/builds.ts`)

- The report is served by a content provider of scheme `diloom-run`, at the
  path `/<ref> <title>` (a slash of the title becomes `∕`): the editor names the
  tab after the run and the document is read-only, never dirty, so it closes
  without asking to be saved (vscode.builds.008). Opened again, the report is
  read anew.
- A submitted run names its change request in its report, linked to it
  (vscode.builds.010); on specs apart, once the specs have one
  (`specs.change_url`), the line reads `Change request: [!9](…) for the code,
  [!4](…) for the specs`. Specs apart left unchanged open no change request,
  and the line stays the code's alone (vscode.builds.011).

## The diff of a changed file

- Both sides are read from git by the content provider of scheme
  `diloom-base` (repository, revision, path in its query). `diffSides` of
  `runs.ts` picks them: a file listed `specs:<path>` (the specs apart of
  agent.local.038) is diffed in the specs repository of the run (`specs.repo`),
  between `specs.base_sha` and the branch of the specs worktree
  (`specs.branch`), its path without `specs:`; any other file in the code
  repository, between `base_sha` and the run's branch (vscode.builds.009).
  The branch rather than the worktree: it is still there once submitted, when
  the worktrees are gone.
