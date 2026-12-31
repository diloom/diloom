---
id: journey.organise-products
type: journey
title: "Organise units into products"
role: role.product-owner
product: product.diloom
status: draft
goal: "I group the units of the code into the products we sell, without reading the code."
played_by: editors/vscode/e2e/journeys/organise-products.js
capabilities: [cap.vscode.extension, cap.vscode.units]
steps:
  - text: "I create a product by giving its title; its sheet opens for the vision."
    requirements: [vscode.extension.009]
  - text: "I move a unit into it."
    requirements: [vscode.extension.009]
  - text: "The Specs view shows the unit under its new product."
    requirements: [vscode.units.006, vscode.units.007]
---
# Organise units into products

I group the units of the code into the products we sell, without reading the code.
