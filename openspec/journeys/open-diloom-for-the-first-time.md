---
id: journey.open-diloom-for-the-first-time
type: journey
title: "Open diloom for the first time"
role: role.developer
product: product.diloom
status: draft
goal: "With the extension alone, I install the command it needs and see what my change does, without a terminal."
played_by: editors/vscode/e2e/journeys/open-diloom-for-the-first-time.js
capabilities: [cap.vscode.extension, cap.vscode.changes]
steps:
  - text: "I open the diloom side bar: Changes offers to install the command it misses."
    requirements: [vscode.changes.005, vscode.extension.001]
  - text: "I open the first steps, which start with this installation."
    requirements: [vscode.extension.016]
  - text: "I read what will run, and agree."
    requirements: [vscode.extension.020]
  - text: "The command is installed, its step is ticked, and the route that lost its guard is shown."
    requirements: [vscode.extension.020, vscode.extension.018, vscode.changes.002]
---
# Open diloom for the first time

With the extension alone, I install the command it needs and see what my change does, without a terminal.
