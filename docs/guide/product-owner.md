# Guide — Product owner

Owns what the product does: organises units into products, writes the user journeys, reads the spec site and validates requirements product by product. Does not need to read the code.

Access needed: the specs repository (or the application), the spec site.

## Organise units into products
<!-- journey.organise-products -->

**Goal.** I group the units of the code into the products we sell, without reading the code.

1. I create a product by giving its title; its sheet opens for the vision.
   - You can create a product by giving it a title, and move selected units to an existing product, a new one or none; you are told where they are now and offered to rebuild the site, because the maps change only then. <!-- vscode.extension.009 -->
2. I move a unit into it.
   - You can create a product by giving it a title, and move selected units to an existing product, a new one or none; you are told where they are now and offered to rebuild the site, because the maps change only then. <!-- vscode.extension.009 -->
3. The Specs view shows the unit under its new product.
   - When products exist, units are grouped under their product, with a "No product" group for the rest; otherwise units are listed without grouping. <!-- vscode.units.006 -->
   - Each product shows its title, its number of units and how many are extracted, flags in yellow a vision still to write, and opens the product page when clicked, while the "No product" group asks you to move its units to a product. <!-- vscode.units.007 -->

## Start a user journey
<!-- journey.start-a-journey -->

**Goal.** I write down a task a user does, so that its steps can cite the requirements they meet.

1. I start a journey for a product.
   - You can have the journeys of a product drafted, which is refused with a warning when it has no requirement, and are told when they are there, or start a new journey by choosing a product, a role and a task title. <!-- vscode.extension.011 -->
   - The view lists each product with its journeys, then an "In no product" group for journeys without a product, or says "No product yet: create one in the Specs view." when there is no product. <!-- vscode.journeys.005 -->
2. I pick who does it and name the task, as the user says it.
   - You can have the journeys of a product drafted, which is refused with a warning when it has no requirement, and are told when they are there, or start a new journey by choosing a product, a role and a task title. <!-- vscode.extension.011 -->
3. The journey file opens and the Journeys view counts it.
   - Each product shows its number of journeys and how many of its requirements are met, turns yellow when fewer than half are met, and explains in its tooltip that technical requirements are left out. <!-- vscode.journeys.006 -->
   - Each journey shows its title, its role and number of steps, and whether it is a draft, and clicking it opens the journey file. <!-- vscode.journeys.007 -->


---

<!-- sources: role.product-owner, journey.organise-products, journey.start-a-journey -->
_Generated from the specification graph (version 2e1585715321, sources of 2027-01-01). Do not edit: the next render (`tools/render_views.py`) overwrites it._
