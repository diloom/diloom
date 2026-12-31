---
id: journey.find-a-requirement
type: journey
title: "Find a requirement and go to its code"
role: role.developer
product: product.diloom
status: draft
goal: "I find the rule I am about to change, read it, and land on the code and the spec that hold it."
played_by: editors/vscode/e2e/journeys/find-a-requirement.js
capabilities: [cap.vscode.views, cap.vscode.units, cap.vscode.journeys, cap.vscode.extension, cap.vscode.panel, cap.vscode.graph]
steps:
  - text: "I open the diloom side bar: my product, its units and its journeys are listed."
    requirements: [vscode.views.001, vscode.units.006, vscode.units.008, vscode.journeys.005]
  - text: "I search the requirement by its id or its words."
    requirements: [vscode.extension.012, vscode.panel.001]
  - text: "I read its sheet: statement, scenarios, code and tests."
    requirements: [vscode.panel.004, vscode.panel.005]
  - text: "I click a linked function and land on its line."
    requirements: [vscode.panel.007]
  - text: "I open the requirement where it is written in its spec."
    requirements: [vscode.panel.007, vscode.graph.006, vscode.panel.012]
  - text: "I copy its id to quote it in a commit."
    requirements: [vscode.panel.008]
---
# Find a requirement and go to its code

I find the rule I am about to change, read it, and land on the code and the spec that hold it.
