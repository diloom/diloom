---
id: journey.read-what-a-file-implements
type: journey
title: "See what the file I edit implements"
role: role.developer
product: product.diloom
status: draft
goal: "Before changing a file, I see which requirements each of its functions implements."
played_by: editors/vscode/e2e/journeys/read-what-a-file-implements.js
capabilities: [cap.vscode.views, cap.vscode.projects, cap.vscode.graph, cap.vscode.panel]
steps:
  - text: "I open a code file: the status bar counts its requirements."
    requirements: [vscode.views.010, vscode.projects.007]
  - text: "The This file view lists, function by function, the requirements it implements."
    requirements: [vscode.views.006, vscode.graph.007]
  - text: "I click one of them and read its sheet."
    requirements: [vscode.views.009, vscode.panel.004]
---
# See what the file I edit implements

Before changing a file, I see which requirements each of its functions implements.
