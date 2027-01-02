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

    def test_a_name_defined_once(self):
        """review.work.002: a name of several words defined once is this one, whatever object it is called on"""
        code = 'class Cart:\n    def load_lines(self):\n        return %d\n'
        work = self.work({'shop/cart.py': code % 1, 'tests/test_all.py': 'def test_lines(shop):\n    assert shop.basket.load_lines()\n'},
                         {'shop/cart.py': code % 2})
        self.assertEqual(self.ran_for(work, 'Cart.load_lines'), ['test_lines'])

    def test_what_a_javascript_test_goes_through(self):
        """review.work.002: a function or a component of the test file, a set-up, in their block only; a table of cases"""
        page = 'export function %s() { return <b>%s</b> }\n'
        work = self.work({'package.json': '{"dependencies": {"next": "15"}}', 'src/Cart.tsx': page % ('Cart', 1), 'src/Total.tsx': page % ('Total', 1),
                          'src/reset.ts': 'export function reset() { return 1 }\n', 'src/add.ts': 'export const add = (a) => a + 1\n',
                          'src/all.test.tsx': """import { Cart } from "./Cart"; import { Total } from "./Total"; import { reset } from "./reset"; import { add } from "./add";
function Page() { return <Cart /> }
const show = () => render(<Page />);
describe("cart", () => {
  beforeEach(() => { reset(); });
  it("shows the cart", () => { show(); });
});
describe("total", () => {
  const view = { element: <Total /> };
  it("shows the total", () => { render(view.element); });
});
it.each([1, 2])("adds to %s", n => { expect(add(n)).toBe(n + 1); });
it("does nothing", () => {});
"""},
                         {'src/Cart.tsx': page % ('Cart', 2), 'src/Total.tsx': page % ('Total', 2),
                          'src/reset.ts': 'export function reset() { return 2 }\n', 'src/add.ts': 'export const add = (a) => a + 2\n'})
        self.assertEqual({n: self.ran_for(work, n) for n in ('Cart', 'Total', 'reset', 'add')},
                         {'Cart': ['shows the cart'], 'Total': ['shows the total'], 'reset': ['shows the cart'], 'add': ['adds to %s']})

    def test_javascript_tests_of_every_extension(self):
        """review.work.002: .mts, .cts, .cjs and .mjs; a test file without `test` is one test, a helper beside it is none"""
        code = 'export function %s() { return %d }\n'
        names = ('one', 'two', 'three', 'four', 'five')
        run = 'import { %s } from "../src/%s";\n'
        work = self.work({**{'src/%s.ts' % n: code % (n, 1) for n in names},
                          'tests/a.test.mts': run % ('one', 'one.ts') + 'test("is one", () => one());\n',
                          'tests/b.test.cts': run % ('two', 'two') + 'test("is two", () => two());\n',
                          'tests/c.test.cjs': 'const { three } = require("../src/three");\ntest("is three", () => three());\n',
                          'tests/d.test.mjs': 'const { four } = await import("../src/four.js");\nassert.equal(four(), 1);\n',
                          'tests/helpers.mjs': run % ('five', 'five') + 'five();\n'},
                         {'src/%s.ts' % n: code % (n, 2) for n in names})
        self.assertEqual({n: self.ran_for(work, n) for n in names},
                         {'one': ['is one'], 'two': ['is two'], 'three': ['is three'], 'four': ['d.test.mjs'], 'five': None})

    def test_through_a_helper_kept_in_another_file(self):
        """review.work.002: a fixture of a conftest.py above the test, a function of a file of helpers; only where it is used"""
        code = 'def open_shop(a):\n    return %d\n\n\ndef close_shop(a):\n    return %d\n'
        work = self.work(
            {'requirements.txt': 'pytest\n', 'shop/door.py': code % (1, 1), 'src/Cart.tsx': 'export function Cart() { return <b>1</b> }\n',
             'tests/conftest.py': 'import pytest\nfrom shop.door import open_shop, close_shop\n\n\ndef _opened():\n    return open_shop(1)\n\n\n'
                                  '@pytest.fixture\ndef shop():\n    yield _opened()\n\n\n@pytest.fixture\ndef closed():\n    return close_shop(1)\n',
             'tests/unit/test_door.py': 'def test_open(shop):\n    assert shop\n\n\ndef test_word():\n    assert "a shop" and "closed"\n',
             'other/test_far.py': 'def test_far(shop):\n    assert shop\n',
             'tests/render.tsx': 'import { Cart } from "../src/Cart";\nexport const showCart = () => render(<Cart />);\n',
             'tests/cart.test.ts': 'import { showCart } from "./render";\nit("shows", () => { showCart(); });\nit("does not", () => {});\n'},
            {'shop/door.py': code % (2, 2), 'src/Cart.tsx': 'export function Cart() { return <b>2</b> }\n'})
        self.assertEqual({n: self.ran_for(work, n) for n in ('open_shop', 'close_shop', 'Cart')},
                         {'open_shop': ['test_open'], 'close_shop': None, 'Cart': ['shows']})

    def test_what_laravel_calls_by_itself(self):
        """review.work.002: a job, a request and a scope are named by their class or without the prefix, never by their method"""
        php = lambda space, name, method, n, more='': ('<?php\nnamespace App\\%s;\nclass %s%s {\n    public function %s($q) { return %d; }\n}\n'       # noqa: E731
                                                       % (space, name, more, method, n))
        files = lambda n: {'app/Jobs/SendBill.php': php('Jobs', 'SendBill', 'handle', n, ' implements ShouldQueue'),        # noqa: E731
                           'app/Jobs/SendNothing.php': php('Jobs', 'SendNothing', 'handle', n, ' implements ShouldQueue'),
                           'app/Models/Bill.php': php('Models', 'Bill', 'scopeUnpaid', n, ' extends Model')}
        work = self.work({'composer.json': '{"require": {"laravel/framework": "11"}}', 'artisan': '', **files(1),
                          'tests/Feature/BillTest.php': "<?php\nclass BillTest extends TestCase {\n    public function test_sent() { SendBill::dispatch(1); }\n"
                                                        "    public function test_unpaid() { Bill::query()->unpaid()->get(); }\n"
                                                        "    public function test_word() { $this->handle('unpaid'); }\n}\n"}, files(2))
        self.assertEqual({n: self.ran_for(work, n) for n in ('SendBill.handle', 'SendNothing.handle', 'Bill.scopeUnpaid')},
                         {'SendBill.handle': ['BillTest.test_sent'], 'SendNothing.handle': None, 'Bill.scopeUnpaid': ['BillTest.test_unpaid']})

    def test_a_name_defined_twice_in_javascript(self):
        """review.work.002: the module imported tells them apart, also when the import is a call"""
        code = 'export function listOrders() { return %d }\n'
        work = self.work({'src/near-store.js': code % 1, 'src/far-store.js': code % 1,
                          'tests/near.test.js': 'const { listOrders } = await import(\n  "../src/near-store.js"\n);\ntest("near", () => listOrders());\n'},
                         {'src/near-store.js': code % 2, 'src/far-store.js': code % 2})
        self.assertEqual([(e['file'], e['label']) for s in work['sections'] if s['kind'] == 'work-untested' for e in s['entries']],
                         [('src/far-store.js', 'listOrders')])
        self.assertEqual(self.ran_for(work, 'listOrders'), ['near'])

    def test_a_script_built_by_a_tool(self):
        """review.work.001: what a bundler writes is nobody's code; each file is read once"""
        built = 'function a(){return %d}' + 'var b=1;' * 2000 + '\n'
        reads, read = [], behaviour_work.Reader._symbols
        behaviour_work.Reader._symbols = lambda it, path, source: reads.append((path, source)) or read(it, path, source)
        self.addCleanup(setattr, behaviour_work.Reader, '_symbols', read)
        work = self.work({'public/app.js': built % 1, 'shop/a.py': 'def tax_rate():\n    return 1\n\n\ndef total():\n    return tax_rate()\n',
                          'tests/test_a.py': 'from shop.a import total\n\n\ndef test_total():\n    assert total()\n'},
                         {'public/app.js': built % 2, 'shop/a.py': 'def tax_rate():\n    return 2\n\n\ndef total():\n    return tax_rate()\n'})
        self.assertEqual(self.ran_for(work, 'tax_rate'), ['test_total'])
        self.assertEqual(work['headline'], '1 function changed, each with a test.')
        self.assertEqual(len(reads), len(set(reads)))
        self.assertNotIn('public/app.js', [path for path, _source in reads])

    def test_what_is_not_a_call(self):
        """review.work.016: the same word in another language, in the name of a file, of a route, or the name of a type"""
        work = self.work(
            {'requirements.txt': 'fastapi\n', 'composer.json': '{"require": {"laravel/framework": "11"}}', 'artisan': '',
             'ui/src/Player.tsx': 'export function ScorePlayer() { return <b>1</b> }\n', 'ui/src/json.ts': 'export function json() { return 1 }\n',
             'ui/src/Status.tsx': 'export function JobStatus() { return <b>1</b> }\n', 'ui/src/jobs.ts': 'export type JobStatus = "a";\nexport function jobs(s: JobStatus) { return s }\n',
             'app/Faces.php': '<?php\nclass Faces {\n    public function people() { return 1; }\n}\n',
             'tests/test_page.py': 'def test_page():\n    assert "ScorePlayer" in page()\n',
             'ui/src/all.test.ts': 'import { jobs } from "./jobs";\nit("names a file", () => { expect(name("wave")).toBe("wave.json"); jobs("a"); });\n',
             'tests/FacesTest.php': "<?php\nclass FacesTest extends TestCase {\n    public function test_gone() { Faces::class; route('bibs.people.gone'); }\n}\n"},
            {'ui/src/Player.tsx': 'export function ScorePlayer() { return <b>2</b> }\n', 'ui/src/json.ts': 'export function json() { return 2 }\n',
             'ui/src/Status.tsx': 'export function JobStatus() { return <b>2</b> }\n',
             'app/Faces.php': '<?php\nclass Faces {\n    public function people() { return 2; }\n}\n'})
        self.assertEqual(sorted(self.section(work, 'untested')), ['Faces.people', 'JobStatus', 'ScorePlayer', 'json'])

    def test_what_looks_like_a_call(self):
        """review.work.016: a value compared, a variable, the error a script throws, `Auth::guard()` for `guard()`"""
        work = self.work(
            {'composer.json': '{"require": {"laravel/framework": "11"}}', 'artisan': '', 'ui/src/error.tsx': 'export function Error() { return <b>1</b> }\n',
             'tools/locks.php': '<?php\nfunction guard($root) { return 1; }\n', 'py/stock.py': 'def over_stock(n):\n    return n\n\n\nclass Store:\n    def url(self, name):\n        return 1\n',
             'ui/src/all.test.ts': 'it("throws", () => { expect(() => { throw new Error("no") }).toThrow() });\n',
             'py/tests/test_all.py': 'def test_all(pages, log):\n    for url in pages:\n        assert get(url) and log.action == "over_stock"\n',
             'tests/AllTest.php': "<?php\nclass AllTest extends TestCase {\n    public function test_out() { Auth::guard('web')->logout(); }\n}\n"},
            {'ui/src/error.tsx': 'export function Error() { return <b>2</b> }\n', 'tools/locks.php': '<?php\nfunction guard($root) { return 2; }\n',
             'py/stock.py': 'def over_stock(n):\n    return n + 1\n\n\nclass Store:\n    def url(self, name):\n        return 2\n'})
        self.assertEqual(sorted(self.section(work, 'untested')), ['Error', 'Store.url', 'guard', 'over_stock'])

    def test_a_method_of_the_same_name_elsewhere(self):
        """review.work.016: what a method is called on is known by the class it is declared of"""
        service = '<?php\nclass Reviews {\n    public function __construct(private Revisions $revisions) {}\n    public function approve($ad) { return %d; }\n' \
                  '    public function other($ad) { return $this->revisions->approve($ad); }\n}\n'
        work = self.work(
            {'composer.json': '{"require": {"laravel/framework": "11"}}', 'artisan': '', 'app/Reviews.php': service % 1,
             'app/Revisions.php': '<?php\nclass Revisions {\n    public function approve($ad) { return 1; }\n}\n',
             'app/Desk.php': '<?php\nclass Desk {\n    public function __construct(private Reviews $reviews) {}\n    public function sign($ad) { return $this->reviews->approve($ad); }\n}\n',
             'tests/DeskTest.php': "<?php\nclass DeskTest extends TestCase {\n    public function test_signed() { app(Desk::class)->sign(1); }\n"
                                   "    public function test_other() { app(Reviews::class)->other(1); }\n}\n"}, {'app/Reviews.php': service % 2})
        self.assertEqual(self.ran_for(work, 'Reviews.approve'), ['DeskTest.test_signed'])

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

    def untested(self, before, after):
        """What the command says untested, in its order."""
        self.write(before)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'before')
        self.write(after)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(behaviour.main(['HEAD', '--work', '--json', '--repo', self.repo]), 0)
        said = json.loads(out.getvalue())
        return [(e['label'], e['detail']) for s in said['sections'] if s['kind'] == 'work-untested' for e in s['entries']], said

    def test_behind_a_route_first(self):
        """review.work.010: the functions that answer a route, those one goes through, the others, the scripts last"""
        code = ('from fastapi import FastAPI\nfrom app.cart import total\napp = FastAPI()\n\n\n@app.get("/orders")\ndef orders():\n    return %d\n\n\n'
                '@app.post("/orders")\ndef order():\n    return total(%d)\n')
        cart = 'def unused():\n    return %d\n\n\ndef _tax():\n    return %d\n\n\ndef total(a):\n    return a + _tax()\n'
        files = lambda n: {'requirements.txt': 'fastapi\n', 'app/cart.py': cart % (n, n), 'app/main.py': code % (n, n),       # noqa: E731
                           'a_first/scripts/fill.py': 'def fill():\n    return %d\n' % n}
        got, said = self.untested(files(1), files(2))
        self.assertEqual(got, [('order', 'answers POST /orders'), ('orders', 'answers GET /orders'), ('_tax', 'used by POST /orders'),
                               ('unused', ''), ('fill', '')])
        self.assertIn('5 functions changed, 5 with no test found, 3 of them behind a route.', said['headline'])

    def test_behind_a_laravel_route(self):
        """review.work.010: the controller a route names, whatever the way it is written"""
        controller = ('<?php\nnamespace App\\Http\\Controllers;\nclass %sController {\n    public function __construct(private Bank $bank) {}\n'
                      '    public function store() { return %d; }\n    public function helper() { return %d; }\n}\n')
        files = lambda n: {'app/Http/Controllers/%sController.php' % c: controller % (c, n, n) for c in ('Order', 'Bill', 'Line')}     # noqa: E731
        routes = ("<?php\nuse App\\Http\\Controllers\\OrderController;\nRoute::post('/orders', [OrderController::class, 'store']);\n"
                  "Route::post('/bills', 'BillController@store');\nRoute::apiResource('lines', LineController::class);\n")
        got, _said = self.untested({'composer.json': '{"require": {"laravel/framework": "11"}}', 'artisan': '', 'routes/web.php': routes, **files(1)}, files(2))
        self.assertEqual(got[:3], [('BillController.store', 'answers POST /bills'), ('LineController.store', 'answers POST /lines'),
                                   ('OrderController.store', 'answers POST /orders')])
        self.assertEqual({d for _l, d in got[3:]}, {''})

    def test_a_laravel_controller_asked_by_its_route(self):
        """review.work.002: by the path of its route, its verb, or the name of the route"""
        controller = '<?php\nnamespace App\\Http\\Controllers;\nclass LineController {\n%s}\n'
        body = lambda n: controller % ''.join('    public function %s() { return %d; }\n' % (m, n) for m in ('index', 'store', 'show', 'destroy'))      # noqa: E731
        test = ("<?php\nnamespace Tests\\Feature;\nclass LineTest extends TestCase {\n"
                "    public function test_made() { $this->postJson('/shop/lines', []); }\n    public function test_read() { $this->get('/shop/lines/3'); }\n"
                "    public function test_gone() { $this->delete(route('shop.lines.destroy', 3)); }\n}\n")
        work_ = {'composer.json': '{"require": {"laravel/framework": "11"}}', 'artisan': '', 'tests/Feature/LineTest.php': test,
                 'routes/web.php': "<?php\nRoute::prefix('shop')->name('shop.')->group(function () {\n    Route::apiResource('lines', LineController::class);\n});\n"}
        self.write({**work_, 'app/Http/Controllers/LineController.php': body(1)})
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'before')
        self.write({'app/Http/Controllers/LineController.php': body(2)})
        served = []
        behaviour.compare(self.repo, 'HEAD', served=served)
        work = behaviour_work.read(self.repo, 'HEAD', served=served)
        self.assertEqual({n: self.ran_for(work, 'LineController.' + n) for n in ('index', 'store', 'show', 'destroy')},
                         {'index': None, 'store': ['LineTest.test_made'], 'show': ['LineTest.test_read'], 'destroy': ['LineTest.test_gone']})

    def test_a_django_view_asked_by_its_route(self):
        """review.work.002: a view is served by another file, and asked by its path or by the name of its route"""
        view = 'from django.http import HttpResponse\n\n\ndef lines(request):\n    return HttpResponse(%d)\n\n\ndef bills(request, pk):\n    return HttpResponse(%d)\n'
        self.write({'manage.py': 'import django\n', 'requirements.txt': 'django\n', 'shop/__init__.py': '', 'shop/views.py': view % (1, 1),
                    'shop/urls.py': 'from django.urls import path\nfrom . import views\nurlpatterns = [path("shop/lines/", views.lines), '
                                    'path("shop/bills/<int:pk>/", views.bills, name="bill-detail")]\n',
                    'shop/tests/test_pages.py': 'from django.test import TestCase\nfrom django.urls import reverse\n\n\nclass T(TestCase):\n'
                                                '    def test_lines(self):\n        self.client.get("/shop/lines/")\n\n'
                                                '    def test_bill(self):\n        self.client.get(reverse("shop:bill-detail", args=[1]))\n'})
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'before')
        self.write({'shop/views.py': view % (2, 2)})
        served = []
        behaviour.compare(self.repo, 'HEAD', served=served)
        work = behaviour_work.read(self.repo, 'HEAD', served=served)
        self.assertEqual({n: self.ran_for(work, n) for n in ('lines', 'bills')}, {'lines': ['T.test_lines'], 'bills': ['T.test_bill']})

    def test_no_test_asked(self):
        """review.work.003: a migration, a factory, a method only declared, a constructor that keeps its arguments"""
        work = self.work(
            {'shop/a.py': ''},
            {'shop/a.py': 'class Port:\n    def __init__(self, a, b=1):\n        """Kept."""\n        self.a = a\n        self.b = b\n\n'
                          '    def load(self):\n        """Loads."""\n        ...\n\n    def drop(self):\n        raise NotImplementedError\n\n'
                          'class Real:\n    def __init__(self, a):\n        self.a = a * 2\n',
             'migrations/versions/1_first.py': 'def upgrade():\n    op.add()\n',
             'database/factories/OrderFactory.php': '<?php\nclass OrderFactory {\n    public function definition() { return [1]; }\n}\n'})
        self.assertEqual(list(self.section(work, 'untested')), ['Real.__init__'])
        self.assertEqual({k: v['detail'] for k, v in self.section(work, 'other').items()},
                         {'Port.__init__': 'keeps its arguments, new', 'Port.load': 'only declared, new', 'Port.drop': 'only declared, new',
                          'upgrade': 'migration, new', 'OrderFactory.definition': 'test data, new'})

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
