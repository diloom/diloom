"""`diloom product`: list, create, move or share units between products (a unit
may serve several products)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import cli  # noqa: E402
import spec_lib as sl  # noqa: E402


def put(root, rel, text=''):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


CREDITS = """---
id: product.credits
type: product
title: Credits
status: draft
modules:
  - sale
  - shop
indicators: []
---
# Credits

## Vision

Sell services per use.
"""


class TestProducts(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        for m in ('sale', 'shop', 'resa', 'report'):
            put(self.root, '%s/__manifest__.py' % m, "{'name': %r}" % m)
        put(self.root, 'openspec/products/credits.md', CREDITS)

    def tearDown(self):
        self.tmp.cleanup()

    def listing(self):
        code, out = run(['product', 'list', '--json', '--repo', self.root])
        self.assertEqual(code, 0, out)
        return json.loads(out)

    def test_single_product_holds_every_unit(self):
        data = self.listing()
        self.assertEqual(data['unassigned'], [])
        self.assertEqual(data['owner']['resa'], 'product.credits')

    def test_new_product_then_move_units_keeps_one_owner(self):
        code, out = run(['product', 'new', 'Reservation files', 'resa', '--repo', self.root])
        self.assertEqual(code, 0, out)
        page = os.path.join(self.root, 'openspec', 'products', 'reservation-files.md')
        self.assertTrue(os.path.exists(page))
        data = self.listing()
        self.assertEqual(data['owner']['resa'], 'product.reservation-files')
        self.assertEqual(data['unassigned'], ['report'])
        self.assertIn('openspec/products/reservation-files.md: Vision still to write', data['problems'])
        # move shop out of credits: the block list keeps its style, the rest of the page is untouched
        code, out = run(['product', 'assign', 'reservation-files', 'shop', '--repo', self.root])
        self.assertEqual(code, 0, out)
        credits = open(os.path.join(self.root, 'openspec/products/credits.md'), encoding='utf-8').read()
        self.assertIn('modules:\n  - sale\nindicators: []', credits)
        self.assertIn('Sell services per use.', credits)
        project = sl.configure(self.root)
        self.assertEqual(project.product_of('shop'), 'product.reservation-files')
        code, out = run(['product', 'assign', '--none', 'resa', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertIn('resa', self.listing()['unassigned'])

    def test_problems_unknown_unit_and_shared_unit_is_fine(self):
        put(self.root, 'openspec/products/zz.md',
            '---\nid: product.zz\ntype: product\ntitle: ZZ\nmodules: [sale, ghost]\n---\n# ZZ\n')
        data = self.listing()
        self.assertTrue(any('ghost is not a unit' in p for p in data['problems']), data['problems'])
        self.assertFalse(any('sale' in p for p in data['problems']), data['problems'])
        self.assertEqual(data['owners']['sale'], ['product.credits', 'product.zz'])
        self.assertEqual(data['owner']['sale'], 'product.credits')

    def test_add_and_remove_share_a_unit(self):
        run(['product', 'new', 'Shop front', 'resa', '--repo', self.root])
        code, out = run(['product', 'add', 'shop-front', 'sale', '--repo', self.root])
        self.assertEqual(code, 0, out)
        data = self.listing()
        self.assertEqual(data['owners']['sale'], ['product.credits', 'product.shop-front'])
        project = sl.configure(self.root)
        self.assertEqual(project.products_of('sale'), ['product.credits', 'product.shop-front'])
        code, out = run(['product', 'remove', 'credits', 'sale', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.listing()['owners']['sale'], ['product.shop-front'])
        self.assertEqual(run(['product', 'add', 'credits', 'ghost', '--repo', self.root])[0], 1)

    def test_refuses_unknown_product_or_unit(self):
        self.assertEqual(run(['product', 'assign', 'nope', 'sale', '--repo', self.root])[0], 1)
        self.assertEqual(run(['product', 'assign', 'credits', 'ghost', '--repo', self.root])[0], 1)


if __name__ == '__main__':
    unittest.main()
