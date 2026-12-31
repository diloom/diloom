"""`diloom diff --work` (diloom/behaviour_work.py): the functions changed, the requirements written on
them, the tests to run and the command that runs them, on small repositories."""
import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import behaviour                # noqa: E402
import behaviour_work           # noqa: E402


class WorkTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = os.path.realpath(tmp.name)
        self.git('init', '-q', '-b', 'main')

    def git(self, *args):
        subprocess.run(['git', '-C', self.repo, '-c', 'user.name=t', '-c', 'user.email=t@t.test', *args],
                       check=True, capture_output=True)

    def write(self, files):
        for path, text in files.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)

    def work(self, before, after, **more):
        self.write(before)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'before')
        self.write(after)
        return behaviour_work.read(self.repo, 'HEAD', **more)

    @staticmethod
    def section(work, kind):
        return {e['label']: e for s in work['sections'] if s['kind'] == 'work-' + kind for e in s['entries']}

    def ran_for(self, work, name):
        entry = self.section(work, 'tested').get(name)
        return sorted(t['label'] for t in entry['routes']) if entry else None

    def test_functions_changed(self):
        """review.work.001"""
        work = self.work(
            {'shop/price.py': 'def total(a):\n    """Old."""\n    return a\n\n\ndef tax(a):\n    return a\n\n\ndef old():\n    return 1\n'},
            {'shop/price.py': '# moved down\n\ndef total(a):\n    """New words."""\n    return a\n\n\ndef tax(a):\n    return a * 2\n',
             'shop/new.py': 'def fresh():\n    return 1\n', 'web/a.ts': 'export function go() { return 1 }\n'})
        self.assertEqual(sorted(self.section(work, 'untested')), ['fresh', 'go', 'tax'])
        self.assertEqual(self.section(work, 'untested')['tax']['line'], 8)
        self.assertEqual(self.section(work, 'untested')['fresh']['detail'], 'new')
        self.assertTrue(self.section(work, 'removed')['old']['gone'])
        self.assertEqual(work['headline'], '3 functions changed, 3 with no test found.')

    def test_tests_that_call_it(self):
        """review.work.002: by name, by a helper or the set-up of the test; a test changed runs too"""
        work = self.work(
            {'shop/price.py': 'def tax(a):\n    return a\n',
             'tests/test_price.py': 'from shop.price import tax\n\n\ndef ask():\n    return tax(1)\n\n\ndef test_tax():\n    assert tax(1)\n\n\n'
                                    'def test_by_a_helper():\n    assert ask()\n\n\ndef test_else():\n    assert "tax"\n',
             'tests/test_set_up.py': 'import unittest\nfrom shop import price\n\n\nclass T(unittest.TestCase):\n    def setUp(self):\n'
                                     '        self.got = price.tax(2)\n\n    def test_got(self):\n        assert self.got\n',
             'tests/test_apart.py': 'def test_apart():\n    assert 1\n'},
            {'shop/price.py': 'def tax(a):\n    return a * 2\n', 'tests/test_apart.py': 'def test_apart():\n    assert 2\n'})
        self.assertEqual(self.ran_for(work, 'tax'), ['T.test_got', 'test_by_a_helper', 'test_tax'])
        self.assertEqual(sorted(self.section(work, 'tests')), ['T.test_got', 'test_apart', 'test_by_a_helper', 'test_tax'])

    def test_through_another_function(self):
        """review.work.002"""
        code = 'def _rate():\n    return %s\n\n\ndef _step():\n    return _rate()\n\n\ndef tax(a):\n    return a * _step()\n'
        work = self.work({'shop/price.py': code % 1, 'tests/test_price.py': 'from shop.price import tax\n\n\ndef test_tax():\n    assert tax(1)\n'},
                         {'shop/price.py': code % 2})
        self.assertEqual(self.ran_for(work, '_rate'), ['test_tax'])
        self.assertEqual(self.section(work, 'tested')['_rate']['detail'], '1 test, through tax')

    def test_a_route_asked_by_its_path(self):
        """review.work.002: the path with its parameters and the prefix of its router, and the verb"""
        code = ('from fastapi import APIRouter\nrouter = APIRouter(prefix="/shop")\n\n\n@router.post("/orders/{id}")\ndef pay(id: int):\n'
                '    return %s\n\n\n@router.get("/{id}")\ndef anything(id: int):\n    return %s\n')
        work = self.work(
            {'requirements.txt': 'fastapi\npytest\n', 'app/orders.py': code % (1, 1),
             'tests/test_orders.py': 'def test_pay(client):\n    assert client.post("/shop/orders/3")\n\n\ndef test_pay_written(client):\n    n = 3\n'
                                     '    assert client.post(f"/shop/orders/{n}?x=1")\n\n\ndef test_read(client):\n    assert client.get("/shop/orders/3")\n\n\n'
                                     'def test_longer(client):\n    assert client.post("/shop/orders/3/lines")\n'},
            {'app/orders.py': code % (2, 2)})
        self.assertEqual(self.ran_for(work, 'pay'), ['test_pay', 'test_pay_written'])
        self.assertIn('anything', self.section(work, 'untested'), 'a path that is only a parameter names nothing')

    def test_a_name_defined_twice(self):
        """review.work.002"""
        one = 'class %s:\n    def load(self):\n        return %s\n'
        test = 'from shop.%s import %s\n\n\ndef test_%s():\n    assert %s().load()\n'
        work = self.work({'shop/cart.py': one % ('Cart', 1), 'shop/stock.py': one % ('Stock', 1),
                          'tests/test_cart.py': test % ('cart', 'Cart', 'cart', 'Cart'),
                          'tests/test_stock.py': test % ('stock', 'Stock', 'stock', 'Stock')},
                         {'shop/cart.py': one % ('Cart', 2)})
        self.assertEqual(self.ran_for(work, 'Cart.load'), ['test_cart'])

    def test_through_other_files(self):
        """review.work.002: from file to file, by an import, an alias of the module or a table of functions;
        a function of the same name in another module is left alone"""
        code = 'def %s(a):\n    return a * %s\n'
        work = self.work(
            {'shop/rates.py': code % ('load', 1), 'shop/other.py': code % ('load', 5),
             'shop/price.py': 'from shop import rates as r\n\n\ndef with_tax(a):\n    return r.load(a)\n\n\nSTEPS = {"tax": with_tax}\n',
             'shop/order.py': 'from shop import price\n\n\ndef order_total(a):\n    return price.STEPS["tax"](a)\n',
             'shop/stock.py': 'from shop.other import load\n\n\ndef in_stock(a):\n    return load(a)\n',
             'tests/test_order.py': 'from shop.order import order_total\n\n\ndef test_order():\n    assert order_total(1)\n',
             'tests/test_stock.py': 'from shop.stock import in_stock\n\n\ndef test_stock():\n    assert in_stock(1)\n'},
            {'shop/rates.py': code % ('load', 2)})
        self.assertEqual(self.ran_for(work, 'load'), ['test_order'])
        self.assertEqual(self.section(work, 'tested')['load']['detail'], '1 test, through order_total')

    def test_a_field_computed(self):
        """review.work.002: a test reads the field, never the method that computes it"""
        code = ("from odoo import api, fields, models\n\n\nclass Offer(models.Model):\n    _name = 'shop.offer'\n\n"
                "    total_due = fields.Float(compute='_compute_due')\n\n    def _compute_due(self):\n        self.total_due = %s\n")
        test = ("from odoo.tests import TransactionCase\n\n\nclass T(TransactionCase):\n    def test_due(self):\n"
                "        self.assertEqual(self.env['shop.offer'].create({}).total_due, 1)\n")
        work = self.work({'shop/__manifest__.py': "{'name': 'shop'}\n", 'shop/__init__.py': '', 'shop/models/offer.py': code % 1,
                          'shop/tests/test_offer.py': test}, {'shop/models/offer.py': code % 2})
        self.assertEqual(self.ran_for(work, 'Offer._compute_due'), ['T.test_due'])

    def test_odoo_from_another_addon(self):
        """review.work.002: a method defined in two models is known by the model the test names, its name
        quoted or not; a constraint runs when a record of its model is created"""
        code = ("from odoo import api, models\n\n\nclass %s(models.Model):\n    _name = '%s'\n\n    def _get_url(self):\n        return %d\n\n"
                "    @api.constrains('name')\n    def _check_name(self):\n        return %d\n")
        test = ("from odoo.tests import TransactionCase\n\n\nclass T(TransactionCase):\n    def test_url(self):\n"
                "        self.env['%s'].browse(1)._get_url()\n\n    def test_quoted(self):\n"
                "        getattr(self.env['%s'], '_get_url')()\n\n    def test_new(self):\n        self.env['%s'].create({})\n")
        manifest = "{'name': 'x'}\n"
        work = self.work({'shop/__manifest__.py': manifest, 'shop/__init__.py': '', 'shop/models/offer.py': code % ('Offer', 'shop.offer', 1, 1),
                          'shop/models/group.py': code % ('Group', 'shop.group', 1, 1), 'site/__manifest__.py': manifest, 'site/__init__.py': '',
                          'site/tests/test_offer.py': test % (('shop.offer',) * 3), 'other/__manifest__.py': manifest, 'other/__init__.py': '',
                          'other/tests/test_group.py': (test % (('shop.group',) * 3)).replace('class T', 'class G')},
                         {'shop/models/offer.py': code % ('Offer', 'shop.offer', 2, 2)})
        self.assertEqual(self.ran_for(work, 'Offer._get_url'), ['T.test_quoted', 'T.test_url'])
        self.assertEqual(self.ran_for(work, 'Offer._check_name'), ['T.test_new'])

    def test_odoo_inherited_by_the_tests(self):
        """review.work.002: a helper of the class a test inherits from, in another file, counts as the test's;
        a class of the same name imported from elsewhere does not"""
        code = "from odoo import models\n\n\nclass Offer(models.Model):\n    _name = 'shop.offer'\n\n    def action_close(self):\n        return %d\n"
        common = ("from odoo.tests import TransactionCase\n\n\nclass ShopCase(TransactionCase):\n    def close(self):\n"
                  "        self.env['shop.offer'].create({}).action_close()\n")
        test = ("from %s import ShopCase\n\n\nclass %s(ShopCase):\n    def test_closed(self):\n        self.close()\n\n"
                "    def test_other(self):\n        self.assertTrue(1)\n")
        manifest = "{'name': 'x'}\n"
        work = self.work({'shop/__manifest__.py': manifest, 'shop/__init__.py': '', 'shop/models/offer.py': code % 1, 'shop/tests/common.py': common,
                          'shop/tests/test_here.py': test % ('.common', 'Here'), 'site/__manifest__.py': manifest, 'site/__init__.py': '',
                          'site/tests/common.py': common.replace('.action_close()', ''),
                          'site/tests/test_there.py': test % ('odoo.addons.shop.tests.common', 'There'),
                          'site/tests/test_apart.py': test % ('.common', 'Apart')}, {'shop/models/offer.py': code % 2})
        self.assertEqual(self.ran_for(work, 'Offer.action_close'), ['Here.test_closed', 'There.test_closed'])

    def test_odoo_the_same_addon_first(self):
        """review.work.002: when they are too many, the tests of the addon come first"""
        code = "from odoo import models\n\n\nclass Offer(models.Model):\n    _name = 'shop.offer'\n\n    def action_close(self):\n        return %d\n"
        test = "from odoo.tests import TransactionCase\n\n\nclass T(TransactionCase):\n" + ''.join(
            "    def test_%%s%d(self):\n        self.env['shop.offer'].action_close()\n\n" % i for i in range(25))
        manifest = "{'name': 'x'}\n"
        work = self.work({'shop/__manifest__.py': manifest, 'shop/__init__.py': '', 'shop/models/offer.py': code % 1, 'shop/tests/test_a.py': test.replace('%s', 'own_'),
                          'app/__manifest__.py': manifest, 'app/__init__.py': '', 'app/tests/test_a.py': test.replace('%s', 'far_')}, {'shop/models/offer.py': code % 2})
        ran = self.ran_for(work, 'Offer.action_close')
        self.assertEqual((len(ran), sum('own_' in t for t in ran)), (behaviour_work.MAX_DIRECT, 25))

    def test_odoo_called_by_odoo(self):
        """review.work.002, review.work.003: what Odoo runs by itself is given the tests that make records of
        its model, said likely; a method nothing calls stays without a test"""
        code = ("from odoo import api, models\n\n\nclass Offer(models.Model):\n    _name = 'shop.offer'\n\n    @api.ondelete(at_uninstall=False)\n"
                "    def _unlink_except_sold(self):\n        return %d\n\n    def _forgotten(self):\n        return %d\n")
        test = ("from odoo.tests import TransactionCase\n\n\nclass T(TransactionCase):\n    def test_new(self):\n"
                "        self.env['shop.offer'].create({}).unlink()\n\n    def test_far(self):\n        self.env['res.partner'].create({})\n")
        work = self.work({'shop/__manifest__.py': "{'name': 'x'}\n", 'shop/__init__.py': '', 'shop/models/offer.py': code % (1, 1),
                          'shop/tests/test_sales.py': test}, {'shop/models/offer.py': code % (2, 2)})
        self.assertEqual(self.ran_for(work, 'Offer._unlink_except_sold'), ['T.test_new'])
        self.assertEqual(self.section(work, 'tested')['Offer._unlink_except_sold']['detail'], '1 test, likely: records of its model')
        self.assertIn('Offer._forgotten', self.section(work, 'untested'))

    def test_odoo_route_extended(self):
        """review.work.002: a route extended without its path is asked by the path of the one it extends"""
        code = "from odoo import http\n\n\nclass %s(%s):\n    @http.route(%s)\n    def shop_offers(self):\n        return %d\n"
        test = "from odoo.tests import HttpCase\n\n\nclass T(HttpCase):\n    def test_page(self):\n        self.url_open('/shop/offers')\n"
        manifest = "{'name': 'x'}\n"
        work = self.work({'shop/__manifest__.py': manifest, 'shop/__init__.py': '', 'shop/controllers/main.py': code % ('Shop', 'http.Controller', "'/shop/offers'", 1),
                          'site/__manifest__.py': manifest, 'site/__init__.py': '', 'site/controllers/main.py': code % ('Site', 'Shop', '', 1),
                          'site/tests/test_page.py': test}, {'site/controllers/main.py': code % ('Site', 'Shop', '', 2)})
        self.assertEqual(self.ran_for(work, 'Site.shop_offers'), ['T.test_page'])

    def test_many_tests_through_it(self):
        """review.work.002: of many tests that may go through a function, those that speak of it"""
        tests = ''.join('def test_%d():\n    assert command("other", %d)\n\n\n' % (i, i) for i in range(30))
        work = self.work(
            {'shop/cli.py': 'def cmd_refund(a):\n    return a\n\n\ndef command(name, a):\n    return {"refund": cmd_refund}[name](a)\n',
             'tests/test_cli.py': 'from shop.cli import command\n\n\n' + tests + 'def test_last():\n    assert command("refund", 1)\n'},
            {'shop/cli.py': 'def cmd_refund(a):\n    return -a\n\n\ndef command(name, a):\n    return {"refund": cmd_refund}[name](a)\n'})
        ran = self.ran_for(work, 'cmd_refund')
        self.assertEqual(len(ran), behaviour_work.MAX_THROUGH)
        self.assertIn('test_last', ran)

    def test_many_tests_that_call_it(self):
        """review.work.002"""
        tests = ''.join('def test_%d():\n    assert tax(%d)\n\n\n' % (i, i) for i in range(40))
        work = self.work({'shop/price.py': 'def tax(a):\n    return a\n', 'tests/test_price.py': 'from shop.price import tax\n\n\n' + tests},
                         {'shop/price.py': 'def tax(a):\n    return a * 2\n'})
        self.assertEqual(len(self.ran_for(work, 'tax')), behaviour_work.MAX_DIRECT)

    def test_helpers_of_the_tests(self):
        """review.work.003: a fixture is not code without a test"""
        work = self.work({'shop/a.py': 'def alone():\n    return 1\n'},
                         {'tests/conftest.py': 'def client():\n    return 1\n', 'e2e/helpers.py': 'def play():\n    return 1\n'})
        self.assertEqual(work['sections'], [])

    def record(self, name, runs, arcs=False):
        """A file as coverage.py writes it: runs = [(file, context, lines run)]."""
        db = sqlite3.connect(os.path.join(self.repo, name))
        db.executescript('create table file (id integer primary key, path text); create table context (id integer primary key, context text);'
                         'create table meta (key text, value text); create table line_bits (file_id integer, context_id integer, numbits blob);'
                         'create table arc (file_id integer, context_id integer, fromno integer, tono integer);')
        db.execute("insert into meta values ('has_arcs', ?)", (str(int(arcs)),))
        ids = {}
        for table, values in (('file', [r[0] for r in runs]), ('context', [r[1] for r in runs])):
            for v in dict.fromkeys(values):
                ids[table, v] = len(ids) + 1
                db.execute('insert into %s values (?, ?)' % table, (ids[table, v], v))
        for path, context, lines in runs:
            at = (ids['file', path], ids['context', context])
            if arcs:
                db.executemany('insert into arc values (?, ?, ?, ?)', [at + (a, b) for a, b in zip([-1] + lines, lines + [-1])])
            else:
                bits = bytearray(max(lines) // 8 + 1)
                for n in lines:
                    bits[n // 8] |= 1 << n % 8
                db.execute('insert into line_bits values (?, ?, ?)', at + (bytes(bits),))
        db.commit()
        db.close()

    CODE = 'def tax(a):\n    """Words."""\n    return a\n\n\ndef fee(a):\n    return a\n\n\ndef idle(a):\n    return a\n'
    TESTS = 'def test_far():\n    assert 1\n\n\nclass T:\n    def test_near(self):\n        assert 1\n'

    def test_what_the_tests_ran(self):
        """review.work.007: the tests recorded, though none names the function and the file moved on since;
        a function not run stays a question"""
        for arcs in (False, True):
            with self.subTest(arcs=arcs):
                self.setUp()
                self.write({'shop/a.py': self.CODE})
                here = os.path.join(self.repo, 'shop/a.py')
                self.record('.coverage', [(here, '', [1, 6, 10]), (here, 'tests.test_a.test_far', [3]), (here, 'tests/test_a.py::T::test_near[2]|call', [3]),
                                          (here, '', [7])], arcs)
                work = self.work({'tests/test_a.py': self.TESTS},
                                 {'shop/a.py': '\n\n\n' + self.CODE.replace('return a', 'return a * 2') + '\n\ndef fresh():\n    return 1\n'})
                self.assertEqual(self.ran_for(work, 'tax'), ['T.test_near', 'test_far'])
                tested, untested = self.section(work, 'tested'), self.section(work, 'untested')
                self.assertEqual(tested['tax']['detail'], '2 tests ran it')
                self.assertEqual(tested['fee']['detail'], 'run by the tests, which ones is not recorded')
                self.assertRegex(untested['idle']['detail'], r'^not run on \d{4}-\d\d-\d\d$')
                self.assertEqual(untested['fresh']['detail'], 'new', 'written since: the recording says nothing of it')

    def test_a_recording_of_another_version(self):
        """review.work.007: lines that are not those of the file say nothing; a path of a container is known by its end"""
        self.record('.coverage', [('/mnt/addons/shop/a.py', 'test_a.test_far', [1, 2, 4, 5, 9])])
        self.record('good', [('/mnt/addons/shop/a.py', 'test_a.test_far', [1, 3, 6, 10])])
        work = self.work({'shop/a.py': self.CODE, 'tests/test_a.py': self.TESTS}, {'shop/a.py': self.CODE.replace('return a', 'return 2')})
        self.assertEqual(sorted(self.section(work, 'untested')), ['fee', 'idle', 'tax'])
        self.assertEqual(self.section(work, 'untested')['tax']['detail'], '')
        good = behaviour_work.read(self.repo, 'HEAD', coverage=os.path.join(self.repo, 'good'))
        self.assertEqual(self.ran_for(good, 'tax'), ['test_far'])
        with self.assertRaises(behaviour.Unreadable):
            behaviour_work.read(self.repo, 'HEAD', coverage=os.path.join(self.repo, 'shop/a.py'))

    def test_no_test_found(self):
        """review.work.003"""
        work = self.work({'shop/a.py': 'LIMIT = 1\n'}, {'shop/a.py': 'LIMIT = 2\n\n\ndef alone():\n    return 1\n'})
        self.assertEqual(list(self.section(work, 'untested')), ['alone'])
        self.assertIn('a question, not a verdict', [s['note'] for s in work['sections'] if s['kind'] == 'work-untested'][0])
        self.assertEqual(self.section(work, 'other')['LIMIT']['detail'], 'constant')
        self.assertEqual(work['run'], {'tests': '', 'command': ''})

    def test_odoo(self):
        """review.work.002, 003, 005: an override shared by every model counts with the name of the model;
        a route extended without its path is not said untested; test tags and no command"""
        model = ("from odoo import models\n\n\nclass Offer(models.Model):\n    _name = 'shop.offer'\n\n    def write(self, vals):\n        return %s\n")
        route = ("from odoo import http\n\n\nclass Shop(Base):\n    @http.route()\n    def login(self):\n        return %s\n\n"
                 "    @http.route('/shop/<int:offer>', type='http')\n    def offer(self, offer):\n        return %s\n")
        test = ("from odoo.tests import TransactionCase\n\n\nclass T(TransactionCase):\n    def test_offer(self):\n"
                "        self.env['shop.offer'].create({}).write({'a': 1})\n\n    def test_page(self):\n        self.url_open('/shop/%s' % 3)\n")
        work = self.work(
            {'shop/__manifest__.py': "{'name': 'shop'}\n", 'shop/__init__.py': '', 'shop/models/offer.py': model % 1,
             'shop/controllers/main.py': route % (1, 1), 'shop/tests/test_offer.py': test,
             'other/__manifest__.py': "{'name': 'other'}\n", 'other/__init__.py': '',
             'other/tests/test_other.py': test.replace('shop.offer', 'other.thing').replace('/shop/', '/other/')},
            {'shop/models/offer.py': model % 2, 'shop/controllers/main.py': route % (2, 2)})
        self.assertEqual(self.ran_for(work, 'Offer.write'), ['T.test_offer'])
        self.assertEqual(self.ran_for(work, 'Shop.offer'), ['T.test_page'])
        self.assertEqual(self.section(work, 'untested'), {})
        self.assertEqual(self.section(work, 'other')['Shop.login']['detail'], 'route of another module')
        self.assertEqual(work['run'], {'tests': '/shop:T.test_page,/shop:T.test_offer', 'command': ''})

    def test_requirements_to_keep_true(self):
        """review.work.004"""
        graph = {'nodes': [{'id': 'shop.price.001', 'type': 'requirement', 'title': 'Tax is `doubled`',
                            'source': 'openspec/specs/shop/price/spec.md:12'}], 'edges': [],
                 'index': {'code': {'shop/price.py::tax': ['shop.price.001']}, 'modules': {},
                           'tests': {'tests/test_far.py::test_far': ['shop.price.001'], 'tests/gone.py::test_x': ['shop.price.001']}}}
        before = {'shop/price.py': 'def tax(a):\n    return a\n', 'tests/test_far.py': '\n\ndef test_far():\n    assert 1\n'}
        after = {'shop/price.py': 'def tax(a):\n    return a * 2\n'}
        self.assertEqual(self.section(self.work(before, after), 'requirements'), {}, 'no specs')
        with tempfile.TemporaryDirectory() as apart:
            os.makedirs(os.path.join(apart, 'openspec'))
            with open(os.path.join(apart, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
                json.dump(graph, fh)
            with open(os.path.join(apart, 'openspec', 'config.yaml'), 'w', encoding='utf-8') as fh:
                fh.write('profile: python\ncode_root: %s\n' % self.repo)
            work = behaviour_work.read(self.repo, 'HEAD', spec_root=apart)
        got = self.section(work, 'requirements')['Tax is doubled']
        self.assertEqual((got['requirement'], got['line'], got['detail'], got['spec']), ('shop.price.001', 12, 'tax', apart))
        self.assertEqual(self.ran_for(work, 'tax'), ['test_far'])
        self.assertEqual(self.section(work, 'tests')['test_far']['line'], 3, 'a test gone is left out')
        self.assertEqual(work['headline'], '1 function changed, each with a test; 1 requirement to keep true.')

    def test_the_command(self):
        """review.work.005"""
        def of(files, *tests):
            self.write(files)
            return behaviour_work.command(self.repo, behaviour_work.Reader(self.repo, behaviour.applications(self.repo)),
                                          [{'file': f, 'name': n} for f, n in tests])['command']
        self.assertEqual(of({'api/pyproject.toml': 'dev = ["pytest"]\n[project]\nname="x"\ndependencies=["fastapi"]\n'},
                            ('api/tests/test_a b.py', 'T.test_x')), "cd api && python -m pytest 'tests/test_a b.py::T::test_x'")
        self.assertEqual(of({'web/package.json': '{"dependencies": {"next": "15"}, "devDependencies": {"vitest": "1"}}'},
                            ('web/src/a.test.ts', 'adds')), 'cd web && npx vitest run src/a.test.ts')
        many = [('api/tests/test_a.py', 'test_%d' % i) for i in range(61)]
        self.assertEqual(of({}, *many), 'cd api && python -m pytest tests/test_a.py')

    def test_the_command_works(self):
        """review.work.005: tests that import each other, in a folder that is not a package"""
        work = self.work({'price.py': 'def tax(a):\n    return a\n', 'tests/shared.py': 'import price\n',
                          'tests/test_price.py': 'import unittest\nimport shared\n\n\nclass T(unittest.TestCase):\n    def test_tax(self):\n'
                                                 '        self.assertEqual(shared.price.tax(1), 2)\n'},
                         {'price.py': 'def tax(a):\n    return a * 2\n'})
        line = work['run']['command']
        self.assertEqual(line, 'PYTHONPATH=tests python -m unittest test_price.T.test_tax')
        res = subprocess.run(line.replace(' python ', ' %s ' % sys.executable), shell=True, cwd=self.repo, capture_output=True, text=True)
        self.assertIn('Ran 1 test', res.stderr)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_only_when_asked(self):
        """review.work.006"""
        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = behaviour.main([*args, '--repo', self.repo])
            return code, out.getvalue(), err.getvalue()
        self.work({'shop/price.py': 'def tax(a):\n    return a\n'}, {'shop/price.py': 'def tax(a):\n    return a * 2\n'})
        plain, asked = json.loads(run('--json')[1]), json.loads(run('--json', '--work')[1])
        self.assertNotIn('run', plain)
        self.assertEqual(plain['sections'], [])
        self.assertEqual([s['title'] for s in asked['sections']], ['No test found'])
        self.assertEqual(asked['headline'], '1 function changed, 1 with no test found.', 'no route here: nothing said of them')
        self.assertIn('No test found (1)\n  tax  shop/price.py:1', run('--work')[1])
        code, _out, err = run('HEAD..HEAD', '--work')
        self.assertEqual(code, 2)
        self.assertIn('reads the working copy', err)


if __name__ == '__main__':
    unittest.main()
