import unittest

from shop.orders import check_quantity


class TestOrders(unittest.TestCase):
    def test_refuses_zero(self):
        with self.assertRaises(ValueError):
            check_quantity(0)
