---
id: journey.ask-the-assistant
type: journey
title: "Ask my coding assistant for a test of a requirement"
role: role.developer
product: product.diloom
status: draft
goal: "I get a ready-to-send request so that my assistant writes the test a requirement lacks."
played_by: editors/vscode/e2e/journeys/ask-the-assistant.js
capabilities: [cap.vscode.extension, cap.vscode.panel, cap.vscode.prompts]
steps:
  - text: "I open the sheet of the requirement."
    requirements: [vscode.extension.012, vscode.panel.004]
  - text: "I ask for a test: the request carries the requirement, its code and what to do."
    requirements: [vscode.panel.009, vscode.prompts.001, vscode.prompts.003]
  - text: "The request is in my clipboard, ready to paste into my assistant."
    requirements: [vscode.prompts.008]
---
# Ask my coding assistant for a test of a requirement

I get a ready-to-send request so that my assistant writes the test a requirement lacks.
