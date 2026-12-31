"""The languages read with the optional parsers of tree-sitter-language-pack (diloom/languages.py), and
`diloom diff --work` on them."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'diloom')]
import languages                # noqa: E402
import test_behaviour_work      # noqa: E402

MISSING = [n for n in languages.LANGUAGES if not languages.ready(n)]
# language: (file, code with a function `total` of `Shop` whose body starts with a comment, the names expected)
CODE = {
    'go': ('shop.go', 'package m\n\nfunc (s *Shop) total(a int) int {\n\t// why\n\treturn a + 1\n}\n\nfunc free() int {\n\treturn 1\n}\n', ['Shop.total', 'free']),
    'java': ('Shop.java', 'class Shop {\n  int total(int a) {\n    // why\n    return a + 1;\n  }\n}\n', ['Shop.total']),
    'ruby': ('shop.rb', 'class Shop\n  def total(a)\n    # why\n    a + 1\n  end\n\n  def self.free\n    1\n  end\nend\n', ['Shop.total', 'Shop.free']),
    'csharp': ('Shop.cs', 'class Shop {\n  int total(int a) {\n    // why\n    return a + 1;\n  }\n}\n', ['Shop.total']),
    'rust': ('shop.rs', 'impl Shop {\n    fn total(a: i32) -> i32 {\n        // why\n        a + 1\n    }\n}\n\nfn free() {}\n', ['Shop.total', 'free']),
    'kotlin': ('Shop.kt', 'class Shop {\n  fun total(a: Int): Int {\n    // why\n    return a + 1\n  }\n}\n\nfun free() {}\n', ['Shop.total', 'free']),
    'scala': ('Shop.scala', 'class Shop {\n  def total(a: Int): Int = {\n    // why\n    a + 1\n  }\n}\n', ['Shop.total']),
    'swift': ('Shop.swift', 'class Shop {\n  func total(a: Int) -> Int {\n    // why\n    return a + 1\n  }\n}\n\nfunc free() {}\n', ['Shop.total', 'free']),
    'elixir': ('shop.ex', 'defmodule Shop do\n  def total(a) do\n    # why\n    a + 1\n  end\nend\n', ['Shop.total']),
    'lua': ('shop.lua', 'function total(a)\n  -- why\n  return a + 1\nend\n', ['total']),
    'r': ('shop.R', 'total <- function(a) {\n  # why\n  a + 1\n}\n', ['total']),
    'solidity': ('Shop.sol', 'contract Shop {\n  function total(uint a) public returns (uint) {\n    // why\n    return a + 1;\n  }\n}\n', ['Shop.total']),
}


@unittest.skipIf(MISSING, 'pip install "diloom[languages]" && diloom languages --get all')
class LanguagesTest(unittest.TestCase):

    def test_every_language(self):
        """review.work.008: whole functions with their owner; a comment or the layout changes nothing"""
        self.assertEqual(set(CODE), set(languages.LANGUAGES))
        for name, (path, code, expected) in CODE.items():
            with self.subTest(name):
                found = languages.parse(path, code)
                self.assertEqual([s.name for s in found], expected)
                total = found[0]
                self.assertIn('+ 1', '\n'.join(code.split('\n')[total.start - 1:total.end]))
                self.assertEqual(languages.parse(path, '\n' + code.replace('why', 'other words'))[0].norm, total.norm)
                self.assertNotEqual(languages.parse(path, code.replace('+ 1', '+ 2'))[0].norm, total.norm)

    def test_the_text_of_a_string(self):
        """review.work.008"""
        for name, text in (('ruby', 'def a\n  "%s"\nend\n'), ('java', 'class A { String a() { return "%s"; } }'),
                           ('go', 'package m\nfunc a() string { return `%s` }'), ('elixir', 'defmodule A do\n def a, do: "%s"\nend\n'),
                           ('swift', 'func a() -> String { return "%s" }'), ('kotlin', 'fun a() = "%s"')):
            with self.subTest(name):
                path = 'a' + languages.LANGUAGES[name][1][0]
                self.assertNotEqual(*[languages.parse(path, text % word)[0].norm for word in ('one', 'two')])

    def test_what_is_a_test(self):
        """review.work.008: by its name, by what is written on it, or the file when it has no function"""
        kinds = lambda path, code: {s.name: s.kind for s in languages.parse(path, code)}        # noqa: E731
        self.assertEqual(kinds('a/shop_test.go', 'package a\nfunc TestTotal(t *testing.T) {}\nfunc testing() {}\nfunc help() {}\n'),
                         {'TestTotal': 'test', 'testing': 'function', 'help': 'function'})
        self.assertEqual(kinds('src/test/java/ShopTest.java', 'class ShopTest {\n @Test\n void adds() {}\n void help() {}\n}\n'),
                         {'ShopTest.adds': 'test', 'ShopTest.help': 'method'})
        self.assertEqual(kinds('Shop.Tests/ShopTests.cs', 'class ShopTests {\n [Fact]\n void Adds() {}\n}\n'), {'ShopTests.Adds': 'test'})
        self.assertEqual(kinds('src/shop.rs', 'fn total() {}\n#[cfg(test)]\nmod tests {\n #[test]\n fn adds() {}\n}\n'),
                         {'total': 'function', 'tests.adds': 'test'})
        self.assertEqual(kinds('spec/shop_spec.rb', 'describe Shop do\n it("adds") { Shop.new.total(1) }\nend\n'), {'shop_spec': 'test'})
        for path in ('src/latest/a.go', 'contest/a.rb', 'src/Greatest.java', 'inspect/a.rs'):
            self.assertFalse(languages.is_test(path), path)

    def test_nothing_downloaded_while_reading(self):
        """review.work.008"""
        pack = mock.Mock()
        pack.downloaded_languages.return_value = []
        languages._engine.cache_clear()
        self.addCleanup(languages._engine.cache_clear)
        with mock.patch.object(languages, '_pack', return_value=pack):
            self.assertEqual(languages.parse('a.go', 'package a\nfunc A() {}\n'), [])
        pack.get_language.assert_not_called()
        pack.download.assert_not_called()


@unittest.skipIf(MISSING, 'pip install "diloom[languages]" && diloom languages --get all')
class WorkLanguagesTest(unittest.TestCase):
    setUp, git, write, work = (getattr(test_behaviour_work.WorkTest, n) for n in ('setUp', 'git', 'write', 'work'))
    ran_for = test_behaviour_work.WorkTest.ran_for
    section = staticmethod(test_behaviour_work.WorkTest.section)

    def test_go(self):
        """review.work.008: a test that calls it, one through another function, and no test"""
        code = ('package shop\n\nfunc taxRate() int {\n\treturn %d\n}\n\nfunc PriceOf(a int) int {\n\treturn a * taxRate()\n}\n\n'
                'func (c *Cart) Close() int {\n\treturn %d\n}\n')
        test = ('package shop\n\nfunc TestPrice(t *testing.T) {\n\tPriceOf(1)\n}\n\nfunc TestFile(t *testing.T) {\n\tf.Close()\n}\n')
        work = self.work({'shop/shop.go': code % (1, 1), 'shop/shop_test.go': test}, {'shop/shop.go': code % (2, 2)})
        self.assertEqual(self.ran_for(work, 'taxRate'), ['TestPrice'])
        self.assertEqual(self.section(work, 'tested')['taxRate']['detail'], '1 test, through PriceOf')
        self.assertEqual(list(self.section(work, 'untested')), ['Cart.Close'])      # Close of something else
        self.assertEqual(work['run'], {'tests': 'TestPrice', 'command': ''})

    def test_java_and_ruby(self):
        """review.work.008: the class says which `find`; an overload changed is said once, where it is"""
        java = 'class %s {\n  int find(int a) {\n    return 1;\n  }\n  int find(String a) {\n    return %d;\n  }\n}\n'
        test = 'class %sTest {\n  @Test\n  void finds() {\n    new %s().find(1);\n  }\n}\n'
        ruby = 'class Cart\n  def total\n    %d\n  end\nend\n'
        work = self.work(
            {'src/main/java/Owners.java': java % ('Owners', 1), 'src/main/java/Pets.java': java % ('Pets', 1),
             'src/test/java/OwnersTest.java': test % ('Owners', 'Owners'), 'src/test/java/PetsTest.java': test % ('Pets', 'Pets'),
             'app/cart.rb': ruby % 1, 'spec/cart_spec.rb': 'describe Cart do\n  it("adds") { Cart.new.total }\nend\n'},
            {'src/main/java/Owners.java': java % ('Owners', 2), 'app/cart.rb': ruby % 2})
        self.assertEqual(self.ran_for(work, 'Owners.find'), ['OwnersTest.finds'])
        self.assertEqual(self.section(work, 'tested')['Owners.find']['line'], 5)
        self.assertEqual(self.ran_for(work, 'Cart.total'), ['cart_spec'])

    def test_a_function_of_another_module(self):
        """review.work.008: a common name counts where its module is written before it, or imported"""
        test = 'package %s\n\nfunc Test%s(t *testing.T) {\n\t%s\n}\n'
        code = 'package %s\n\nfunc Routes() int {\n\treturn %d\n}\n'
        work = self.work({'web/web.go': code % ('web', 1), 'api/api.go': code % ('api', 1),
                          'tests/a_test.go': test % ('tests', 'Web', 'web.Routes()'),
                          'tests/b_test.go': test % ('tests', 'Api', 'api.Routes() // for the web')}, {'web/web.go': code % ('web', 2)})
        self.assertEqual(self.ran_for(work, 'Routes'), ['TestWeb'])

    def test_rust_tests_beside_the_code(self):
        """review.work.008"""
        code = 'pub fn price_of(a: i32) -> i32 {\n    a * %d\n}\n\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn adds() {\n        super::price_of(1);\n    }\n}\n'
        work = self.work({'src/shop.rs': code % 1}, {'src/shop.rs': code % 2})
        self.assertEqual(self.ran_for(work, 'price_of'), ['tests.adds'])


class NotReadyTest(unittest.TestCase):
    setUp, git, write, work = (getattr(test_behaviour_work.WorkTest, n) for n in ('setUp', 'git', 'write', 'work'))
    section = staticmethod(test_behaviour_work.WorkTest.section)

    def test_said_with_what_to_do(self):
        """review.work.009: without the parser the files are named, and the rest is read"""
        with mock.patch.object(languages, 'ready', return_value=False):
            work = self.work({'a.go': 'package a\n', 'b.py': 'def b():\n    return 1\n'},
                             {'a.go': 'package b\n', 'b.py': 'def b():\n    return 2\n'})
        entry = self.section(work, 'unread')['Go: 1 file']
        self.assertEqual(entry['file'], 'a.go')
        self.assertTrue(entry['detail'].endswith('diloom languages --get go'))
        self.assertEqual(list(self.section(work, 'untested')), ['b'])

    def test_the_command(self):
        """review.work.009"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(languages, 'ready', return_value=False), \
                mock.patch.object(languages, 'get') as get, mock.patch.object(languages, 'installed', return_value=False):
            self.assertEqual(languages.main([]), 0)
            self.assertIn(languages.INSTALL, out.getvalue())
            self.assertEqual(languages.main(['--get', 'cobol']), 2)
            self.assertEqual(languages.main(['--get', 'go']), 1)
            get.assert_not_called()
        self.assertIn('not read: cobol', err.getvalue())


if __name__ == '__main__':
    unittest.main()
