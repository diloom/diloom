---
id: journey.describe-my-code
type: journey
title: "Describe a code base that has no specs"
role: role.developer
product: product.diloom
status: draft
goal: "From a repository without specs, I read the first requirements of my code a few minutes later."
played_by: editors/vscode/e2e/journeys/describe-my-code.js
capabilities: [cap.connectors.init, cap.vscode.extension, cap.vscode.panel, cap.vscode.projects, cap.vscode.units, cap.vscode.views]
steps:
  - text: "I set up the specs from the Specs view and pick the application to describe."
    requirements: [vscode.extension.015, connectors.init.001, connectors.init.002]
  - text: "I choose where the specs are kept, and I am told the unit to start with."
    requirements: [vscode.extension.004, vscode.units.011, vscode.views.010]
  - text: "I extract it, knowing what is sent to the model."
    requirements: [vscode.extension.008, vscode.extension.007]
  - text: "I am told what was written and read it."
    requirements: [vscode.extension.017, vscode.panel.004]
---
# Describe a code base that has no specs

From a repository without specs, I read the first requirements of my code a few minutes later.
