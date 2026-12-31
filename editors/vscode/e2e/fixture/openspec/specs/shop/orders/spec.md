---
id: cap.shop.orders
module: shop
title: Orders
---
# Orders

## Purpose

Customers place orders; their author or an admin cancels them.

## Requirements

### Requirement: Quantity between 1 and `MAX_QUANTITY`
`shop.orders.001` · **confirmed** · validation

The system SHALL refuse an order quantity below 1 or above 50.

- Code: `shop/orders.py::check_quantity`
- Tests: `tests/test_orders.py::TestOrders.test_refuses_zero`
- Roles: `role.customer`

#### Scenario: Zero
- **WHEN** a customer orders 0 items
- **THEN** the order is refused

### Requirement: Only signed-in customers order
`shop.orders.002` · **assumed** · access

The system SHALL refuse an order from a visitor who is not signed in.

- Code: `shop/orders.py::place_order`
- Roles: `role.customer`

#### Scenario: Visitor
- **GIVEN** a visitor who is not signed in
- **WHEN** they place an order
- **THEN** the order is refused

### Requirement: Cancelled by its author or an admin
`shop.orders.003` · **assumed** · access

The system SHALL let only the author of an order, or an admin, cancel it.

- Code: `shop/orders.py::cancel_order`
- Roles: `role.customer`, `role.admin`

#### Scenario: Another customer
- **GIVEN** an order of Anna
- **WHEN** Ben cancels it
- **THEN** the cancellation is refused
