"""`diloom split`: an Odoo addon too big for one pass, cut into parts along the
links of its code, and the parts as units of the Odoo profile."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import cli  # noqa: E402
import estimate  # noqa: E402
import spec_lib as sl  # noqa: E402
import split_odoo  # noqa: E402


def put(root, rel, text=''):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def model(name, cls, n, extra=''):
    methods = ''.join('    def m%d(self):\n        return %d\n\n' % (i, i) for i in range(n))
    return ('from odoo import fields, models\n%s\n\nclass %s(models.Model):\n    _name = %r\n\n%s'
            % (extra, cls, name, methods))


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


def make_addon(root, n=30):
    """Two families that never name each other: sales (order, line, report)
    and stock (move, picking, a parser in utils)."""
    put(root, 'big/__manifest__.py', "{'name': 'Big'}")
    put(root, 'big/__init__.py', 'from . import models\n')
    put(root, 'big/models/sale_order.py', model('big.sale.order', 'Order', n))
    put(root, 'big/models/sale_line.py', model(
        'big.sale.line', 'Line', n, "\nORDER = 'big.sale.order'\n"))
    put(root, 'big/models/sale_report.py', model(
        'big.sale.report', 'Report', n // 2, "\nSRC = ('big.sale.order', 'big.sale.line')\n"))
    put(root, 'big/models/stock_move.py', model(
        'big.stock.move', 'Move', n, '\nfrom ..utils.parser import parse\n'))
    put(root, 'big/models/stock_picking.py', model(
        'big.stock.picking', 'Picking', n, "\nMOVES = 'big.stock.move'\n"))
    put(root, 'big/utils/parser.py', ''.join(
        'def parse%d(x):\n    return x\n\n' % i for i in range(n)) + 'def parse(x):\n    return x\n')
    put(root, 'big/security/ir.model.access.csv',
        'id,name,model_id:id,group_id:id,perm_read\n'
        'a1,a1,model_big_sale_order,base.group_user,1\n'
        'a2,a2,model_big_stock_move,base.group_user,1\n')
    put(root, 'big/data/communes.csv', 'id,name\n' + ''.join('c%d,C%d\n' % (i, i) for i in range(500)))
    put(root, 'big/tests/test_sale.py',
        'from odoo.tests import TransactionCase\n\nclass T(TransactionCase):\n'
        "    def test_order(self):\n        self.env['big.sale.order'].create({})\n")
    put(root, 'big/tests/test_stock.py',
        'from odoo.tests import TransactionCase\nfrom ..utils.parser import parse\n\n'
        'class T(TransactionCase):\n'
        "    def helper(self):\n        return 1\n\n"
        "    def test_move(self):\n        self.env['big.stock.move'].create({})\n")


class TestSplit(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        make_addon(self.root)
        self.project = sl.configure(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_data_rows_and_test_files_do_not_count(self):
        symbols = sl.module_symbols(self.root, 'big')
        self.assertGreater(len(symbols), 600)          # 500 commune rows among them
        self.assertLess(estimate.counted(symbols), 220)

    def test_cuts_along_the_links_and_tests_follow_their_part(self):
        parts, left = split_odoo.propose(self.project, 'big', budget=120)
        by_name = {name: paths for name, _size, _tests, paths in parts}
        self.assertEqual(set(by_name), {'big__sale_order', 'big__stock_move'}, parts)
        sale, stock = by_name['big__sale_order'], by_name['big__stock_move']
        self.assertIn('big/models/sale_line.py', sale)
        self.assertIn('big/tests/test_sale.py', sale)
        self.assertIn('big/models/stock_picking.py', stock)
        self.assertIn('big/utils', stock)              # a whole folder: one prefix
        self.assertIn('big/tests/test_stock.py', stock)
        self.assertFalse(set(sale) & set(stock))

    def test_written_parts_are_units_and_the_addon_keeps_the_rest(self):
        code, out = run(['split', 'big', '--budget', '120', '--write', '--repo', self.root])
        self.assertEqual(code, 0, out)
        project = sl.configure(self.root)
        self.assertEqual(project.profile, 'odoo')
        self.assertEqual(project.all_units(), ['big', 'big__sale_order', 'big__stock_move'])
        self.assertEqual(project.unit_of('big/models/stock_picking.py'), 'big__stock_move')
        self.assertEqual(project.unit_of('big/__manifest__.py'), 'big')
        self.assertNotIn('big/models/sale_order.py', project.unit_files('big'))
        self.assertIn('big/data/communes.csv', project.unit_files('big'))   # linked to nothing
        self.assertEqual(project.module_dir('big__sale_order'), 'big')
        self.assertEqual(project.anchor_key('big__sale_order', 'models/sale_order.py::Order.m1'),
                         'big/models/sale_order.py::Order.m1')

    def test_a_second_split_replaces_the_first(self):
        run(['split', 'big', '--budget', '120', '--write', '--repo', self.root])
        put(self.root, 'openspec/config.yaml', open(os.path.join(
            self.root, 'openspec', 'config.yaml'), encoding='utf-8').read() + '# mine\n')
        code, out = run(['split', 'big', '--budget', '120', '--write', '--repo', self.root])
        self.assertEqual(code, 0, out)
        conf = open(os.path.join(self.root, 'openspec', 'config.yaml'), encoding='utf-8').read()
        self.assertEqual(conf.count('big__sale_order:'), 1, conf)
        self.assertEqual(conf.count('split by `diloom split`'), 1, conf)
        self.assertIn('# mine', conf)

    def test_nothing_to_split_under_the_threshold(self):
        code, out = run(['split', '--all', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertIn('no addon above', out)


class TestInitSplits(unittest.TestCase):

    def test_init_cuts_an_addon_above_the_threshold(self):
        with tempfile.TemporaryDirectory() as root:
            make_addon(root, n=420)                    # ~2 300 counted symbols, 2 parts under 1 500
            put(root, 'README.md', '# Big\n\nDoes a lot.\n')
            code, out = run(['init', '--repo', root, '--ci', 'none', '--tools', 'none'])
            self.assertEqual(code, 0, out)
            project = sl.configure(root)
            self.assertIn('big__sale_order', project.units)
            self.assertIn('big__stock_move', project.units)
            code, out = run(['estimate', '--repo', root, '--json'])
            self.assertNotIn('"split": true', out)


if __name__ == '__main__':
    unittest.main()


class TestProductOf(unittest.TestCase):

    def test_product_comes_from_modules_never_from_file_order(self):
        with tempfile.TemporaryDirectory() as root:
            make_addon(root)
            put(root, 'other/__manifest__.py', "{'name': 'Other'}")
            put(root, 'openspec/products/a_credits.md',
                '---\nid: product.credits\ntype: product\ntitle: Credits\nmodules: [sale]\n---\n')
            put(root, 'openspec/products/b_big.md',
                '---\nid: product.big\ntype: product\ntitle: Big\nmodules:\n  - big\n---\n')
            run(['split', 'big', '--budget', '120', '--write', '--repo', root])
            project = sl.configure(root)
            self.assertEqual(project.product_of('big'), 'product.big')
            self.assertEqual(project.product_of('big__stock_move'), 'product.big')   # a part: its addon
            self.assertIsNone(project.product_of('other'))     # two products, none lists it
            os.remove(os.path.join(root, 'openspec/products/b_big.md'))
            self.assertEqual(project.product_of('other'), 'product.credits')   # the only product
