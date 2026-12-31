# The local agent

A ticket labelled `diloom` is built by a developer's own coding assistant, on their machine, and reviewed before anything is shared.

This page names Diloom Cockpit, a separate web application for product owners. It is not part of this repository, and
nothing here needs it: the tickets live on your tracker.

A product owner asked for a build (Diloom Cockpit); a ticket labelled
`diloom` waits on the tracker. The developer lets their own coding assistant
build it, on their machine and with their own session (a Claude subscription
works as is):

```
diloom agent queue               # tickets waiting: open, labelled diloom, nobody's
diloom agent run 12              # taken in your name, built in its own worktree
diloom agent status              # ready for review, asks a question, or failed
diloom agent submit 12           # push, open the pull request that closes #12
diloom agent discard 12          # drop it, the ticket given back
diloom agent watch               # listen: resume the answered, build the waiting, one at a time
```

A run works in `~/.diloom/worktrees/`, on a branch `build/12-…` started from
the base branch of the project (`agent.base`, else the default branch): your
checkout is never touched. The assistant (Claude Code
in print mode by default) may read, edit, commit, run diloom and the test
commands you list; it may not push. It ends ready for review with its commits
and a summary, or with a question posted on the ticket; past the time limit it
is stopped. Nothing leaves your machine before you submit.

What the agent says on the ticket is signed (`taken`, `question`, `failed`,
`not-submitted` when the specs of its branch have errors, `built` with the summary,
`given-back`), so that Diloom Cockpit shows it to the product
owner. Once the question is answered on the ticket (from Diloom Cockpit, or by anyone
there), `diloom agent queue` lists it first and `diloom agent run 12` resumes
the run on its branch with the answer. The same holds for the changes the
product owner asks in their review (from Diloom Cockpit): the run goes on on its branch
and its new commits update the same change request. `diloom ticket comment 12 --event
answer --body-file -` is how an application answers.

The automatic loop: with `submit: auto`, a run ready becomes its change
request at once, and `diloom agent watch` keeps building the tickets as they
come, with your session, without the editor (Ctrl+C stops it, and the run in
progress with it). The review then happens on the change request: protect the
base branch on the code host (approval required, no direct push) so that
nothing is merged before a developer has read it.
The specs must live in the code repository: a project whose specs are apart
(`code_root:`) is refused for now.

```yaml
agent:
  base: "19.0"                                    # where runs start and change requests go
                                                  # (default: the default branch of origin)
  submit: auto                                    # open the change request as soon as ready:
                                                  # the review happens there, before the merge
  interval: 5                                     # minutes between two looks of watch
  tests: .venv/bin/python -m pytest               # how the assistant runs the tests (allowed)
  allow: ["Bash(npm test *)"]                     # other commands it may run
  minutes: 30                                     # time limit of a run
  # command: my-agent --print                     # another assistant (prompt on stdin)
```

In VS Code, the Builds view lists the tickets waiting and the runs: "Build
with the agent", then review (summary and a diff per file), submit or discard.
`diloom.agent.auto` resumes an answered run, or takes the next ticket, by
itself when no run is going on.
The token may come from the CLI you are signed in with (`gh`, `glab`). Specs: `cap.agent.local`,
`cap.vscode.builds`.

## Where to go next

- [Connect your tools](connectors.md)
- [Working with your assistant](assistants.md)
