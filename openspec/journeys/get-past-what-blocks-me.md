---
id: journey.get-past-what-blocks-me
type: journey
title: "Get past what blocks me"
role: role.developer
product: product.diloom
status: draft
goal: "When something stops diloom, I read what it is where I look, and the way out works."
played_by: editors/vscode/e2e/journeys/get-past-what-blocks-me.js
capabilities: [cap.vscode.changes, cap.vscode.extension, cap.vscode.projects, cap.vscode.views]
steps:
  - text: "My folder has no git: Changes says so, and starts a repository in one click."
    requirements: [vscode.changes.005]
  - text: "My setting names a file that is gone: I am told which one, and what to do."
    requirements: [vscode.extension.016, vscode.extension.018]
  - text: "My graph cannot be read: the view says so, and the command that rebuilds it brings my file back."
    requirements: [vscode.projects.006, vscode.views.007]
  - text: "A spec names a function that is gone: the rebuild says it stopped, and works once the spec is right."
    requirements: [vscode.extension.018]
---
# Get past what blocks me

When something stops diloom, I read what it is where I look, and the way out works.
