# Release notes

## 0.1.5

- On a computer where uv finds only a Python older than 3.10, as on many Macs, "Install the diloom command" no longer
  ends with "No solution found": uv is asked for a later Python, and downloads it if there is none. A pipx that runs on such
  a Python is given a later one of the computer; without one, the page of uv is offered.
- **First steps**: what was done before the guide was opened is ticked, the installation of the command first. It
  stayed unticked.
- **Changes**: after starting a repository from the view, it reads it at once, and says when there is no commit yet. It
  went on saying that the folder is not in a git repository.
- **Changes**: an alert is answered from its line. Accept it with the reason, kept in the repository for your team, or ask
  your coding assistant to look at it. This needs the diloom command 0.1.4 (`uv tool upgrade diloom`); with an
  older one, the two buttons are not there.
- **Changes**: "No test found" begins with the functions a route needs, and names the route.

## 0.1.4

- The diloom command is installed from the editor, in one click: with uv, pipx or your Python 3.10 or later, after
  showing what will run.
- What a change does to a route is written above it, in its code: the guard it lost, the one that took its place, a new
  route, a response that differs. A click shows the file before and after. `diloom.changesInCode` turns it off.
- A file opened from the sheet of a requirement stays the active one when the window comes back to the front.
- In the Builds view, an action clicked while the view refreshes is no longer lost, and a run that has just ended no
  longer stays shown as running.
- The description says that the comparison is experimental, and how often its alerts are right.

## 0.1.3

- No change in what the extension does. It goes with the diloom command 0.1.3, which finds the code again on Windows and
  fixes a security problem of the HTML site: update the command too.

## 0.1.2

- No change in what the extension does. It goes with the diloom command 0.1.2, which keeps each token with its own tool:
  update the command too.

## 0.1.1

- The "…" menu of each view opens the first steps, the documentation, and a report of a problem: an issue on GitHub
  with the versions filled in and nothing of your code, that you complete before you send it.
- When the diloom command is not found, the message also leads to the troubleshooting page.

## 0.1.0

First version published. What it does is in the description; the changes of the diloom command are in
[its own release notes](https://github.com/diloom/diloom/blob/main/CHANGELOG.md).
