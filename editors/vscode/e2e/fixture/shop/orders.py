"""Orders of a small shop: the code the e2e fixture specifies."""

MAX_QUANTITY = 50


def check_quantity(quantity):
    if quantity < 1:
        raise ValueError('quantity must be at least 1')
    if quantity > MAX_QUANTITY:
        raise ValueError('quantity above %d' % MAX_QUANTITY)
    return quantity


def place_order(user, item, quantity):
    if not user.get('signed_in'):
        raise PermissionError('sign in to order')
    return {'item': item, 'quantity': check_quantity(quantity), 'by': user['login']}


def cancel_order(user, order):
    if order['by'] != user['login'] and not user.get('admin'):
        raise PermissionError('only its author or an admin cancels an order')
    order['cancelled'] = True
    return order
