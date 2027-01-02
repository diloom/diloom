---
id: journey.see-what-my-change-does
type: journey
title: "See what my change does before I commit it"
role: role.developer
product: product.diloom
status: draft
goal: "In a repository without specs nor configuration, I see which routes my change opened, and I read their code."
played_by: editors/vscode/e2e/journeys/see-what-my-change-does.js
capabilities: [cap.vscode.changes, cap.review.behaviour]
steps:
  - text: "I open the diloom side bar: Changes says that nothing changes yet."
    requirements: [vscode.changes.001]
  - text: "My assistant edits the routes: the one that lost its guard comes first, in red."
    requirements: [vscode.changes.002, vscode.changes.004, review.behaviour.013]
  - text: "I click it and land on its code."
    requirements: [vscode.changes.003]
  - text: "The same is written above the route, in its code."
    requirements: [vscode.changes.009]
  - text: "I open its file before and after the change."
    requirements: [vscode.changes.003]
  - text: "I hand the alert to my assistant, to know what still checks the callers."
    requirements: [vscode.changes.012]
  - text: "The other one is meant: I say why, and it leaves the alerts."
    requirements: [vscode.changes.011, review.behaviour.020]
---
# See what my change does before I commit it

In a repository without specs nor configuration, I see which routes my change opened, and I read their code.
