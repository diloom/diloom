---
id: journey.let-the-agent-build-a-ticket
type: journey
title: "Let the agent build a ticket"
role: role.developer
product: product.diloom
status: draft
goal: "My assistant builds what a product owner asked for while I keep working, and nothing leaves my machine before I have read it."
played_by: editors/vscode/e2e/journeys/let-the-agent-build-a-ticket.js
objectives: [6]
capabilities: [cap.vscode.builds, cap.agent.local]
steps:
  - text: "I see the tickets waiting for a build."
    requirements: [vscode.builds.001, agent.local.001]
  - text: "I let the agent build one: it takes the ticket and works in its own worktree."
    requirements: [vscode.builds.002, agent.local.002, agent.local.003, agent.local.004]
  - text: "It is ready for review: I read its summary and its diff."
    requirements: [vscode.builds.003, agent.local.005, agent.local.011]
  - text: "I submit it: a pull request closes the ticket."
    requirements: [vscode.builds.004, agent.local.009]
  - text: "Another run asks a question: it goes to the ticket, and I discard the run."
    requirements: [agent.local.006, agent.local.010]
---
# Let the agent build a ticket

My assistant builds what a product owner asked for while I keep working, and
nothing leaves my machine before I have read it.
