---
id: journey.look-after-what-i-change
type: journey
title: "Look after what I am changing"
role: role.developer
product: product.diloom
status: draft
goal: "While I change a function that no route shows, I see the requirements to keep true, what no test covers, and I run the right tests."
played_by: editors/vscode/e2e/journeys/look-after-what-i-change.js
capabilities: [cap.vscode.changes, cap.review.work]
steps:
  - text: "I change a function and add another: Changes lists the requirements written on the first, and the second as having no test found."
    requirements: [vscode.changes.007, review.work.001, review.work.003, review.work.004]
  - text: "I click a requirement and read its sheet."
    requirements: [vscode.changes.007]
  - text: "I unfold a function and see the tests that exercise it."
    requirements: [vscode.changes.007, review.work.002]
  - text: "I click the beaker: these tests, and only these, run in a terminal."
    requirements: [vscode.changes.008, review.work.005]
---
# Look after what I am changing

While I change a function that no route shows, I see the requirements to keep true, what no test covers, and I run the right tests.
