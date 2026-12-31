"""Test results as drift evidence: JUnit XML and Odoo logs, matched to graph
test keys, settle verdicts without a model (no model, no network)."""
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import entries as en  # noqa: E402
import spec_drift  # noqa: E402
import spec_lib as sl  # noqa: E402
import test_results as tr  # noqa: E402

PYTEST = """<?xml version="1.0"?><testsuites><testsuite name="pytest">
<testcase classname="app.tests.test_credit.TestCredit" name="test_debit"/>
<testcase classname="app.tests.test_credit.TestCredit" name="test_expire"><failure message="x"/></testcase>
<testcase classname="app.tests.test_credit.TestCredit" name="test_later"><skipped/></testcase>
<testcase classname="app.tests.test_credit.TestCredit" name="test_param[a-1]"/>
</testsuite></testsuites>"""

PHPUNIT = """<?xml version="1.0"?><testsuites><testsuite name="Feature">
<testcase name="test_save with data set #0" class="Tests\\Feature\\OfferTest" classname="Tests.Feature.OfferTest"
 file="/builds/app/tests/Feature/OfferTest.php"/>
</testsuite></testsuites>"""

ODOO = """\
2026-12-02 21:35:05,915 6114 INFO db odoo.addons.shop_credits.tests.test_a: Starting TestA.test_ok ...
2026-12-02 21:35:05,916 6114 INFO db odoo.addons.shop_credits.tests.test_a: Starting TestA.test_ko ...
2026-12-02 21:35:05,917 6114 ERROR db odoo.addons.shop_credits.tests.test_a: FAIL: TestA.test_ko
Traceback (most recent call last):
2026-12-02 21:35:05,918 6114 INFO db odoo.addons.shop_credits.tests.test_a: Starting TestA.test_skip ...
2026-12-02 21:35:05,919 6114 INFO db odoo.addons.shop_credits.tests.test_a: skipped TestA.test_skip : later
2026-12-02 21:35:05,920 6114 INFO db odoo.addons.other.tests.test_a: Starting TestA.test_ok ...
2026-12-02 21:35:05,921 6114 ERROR db odoo.addons.other.tests.test_a: ERROR: Subtest TestA.test_ok (x=1)
2026-12-02 21:35:06,000 6114 ERROR db odoo.tests.suite: ERROR: setUpClass (odoo.addons.shop_credits.tests.test_b.TestB)
"""


class TestResults(unittest.TestCase):

    def write(self, root, name, text):
        path = os.path.join(root, name)
        with open(path, 'w') as fh:
            fh.write(text)
        return path

    def test_junit_pytest_and_phpunit(self):
        keys = ['app/tests/test_credit.py::TestCredit.test_debit',
                'app/tests/test_credit.py::TestCredit.test_expire',
                'app/tests/test_credit.py::TestCredit.test_later',
                'app/tests/test_credit.py::TestCredit.test_param',
                'tests/Feature/OfferTest.php::OfferTest.test_save']
        with tempfile.TemporaryDirectory() as root:
            self.write(root, 'a.xml', PYTEST)
            self.write(root, 'b.xml', PHPUNIT)
            got = tr.match(tr.read([os.path.join(root, '*.xml')]), keys)
        self.assertEqual(got, {keys[0]: 'passed', keys[1]: 'failed', keys[2]: 'skipped',
                               keys[3]: 'passed', keys[4]: 'passed'})

    def test_odoo_log_and_homonyms(self):
        keys = ['shop_credits/tests/test_a.py::TestA.test_ok', 'shop_credits/tests/test_a.py::TestA.test_ko',
                'shop_credits/tests/test_a.py::TestA.test_skip', 'other/tests/test_a.py::TestA.test_ok']
        keys += ['shop_credits/tests/test_b.py::TestB.test_1', 'shop_credits/tests/test_b.py::TestB.test_2']
        with tempfile.TemporaryDirectory() as root:
            log = self.write(root, 'odoo.log', ODOO)
            got = tr.match(tr.read([log], en.load_pack('odoo')), keys)
            self.assertEqual(tr.read([log]), [])            # a log needs the pack's patterns
        self.assertEqual(got, {keys[0]: 'passed', keys[1]: 'failed', keys[2]: 'skipped',
                               keys[3]: 'failed', keys[4]: 'failed', keys[5]: 'failed'})


class TestVerdictsByTests(unittest.TestCase):

    def setUp(self):
        self.previous = sl.PROJECT
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, 'openspec'))
        sl.configure(self.tmp.name)               # odoo profile by default
        self.log = os.path.join(self.tmp.name, 'odoo.log')
        with open(self.log, 'w') as fh:
            fh.write(ODOO)

    def tearDown(self):
        sl.PROJECT = self.previous
        self.tmp.cleanup()

    def test_failing_passing_and_left_to_model(self):
        t = 'shop_credits/tests/test_a.py::TestA.'
        links = {'tests': {t + 'test_ok': ['m.c.001', 'm.c.003', 'm.c.004'], t + 'test_ko': ['m.c.002'],
                           t + 'test_skip': ['m.c.005']},
                 'requirements': {'m.c.001': {'status': 'confirmed'}, 'm.c.002': {'status': 'confirmed'},
                                  'm.c.003': {'status': 'assumed'}, 'm.c.004': {'status': 'confirmed'},
                                  'm.c.005': {'status': 'confirmed'}, 'm.c.006': {'status': 'confirmed'}}}
        code = types.SimpleNamespace(key='shop_credits/models/a.py::A.run', kind='method')
        test = types.SimpleNamespace(key=t + 'test_ok', kind='test')
        touched = {'m.c.001': [code], 'm.c.002': [code], 'm.c.003': [code], 'm.c.004': [code, test],
                   'm.c.005': [code], 'm.c.006': [code]}
        got = spec_drift.by_tests([self.log], links, touched)
        self.assertEqual(got['m.c.001']['verdict'], 'compliant')
        self.assertEqual((got['m.c.002']['verdict'], got['m.c.002']['nature']), ('drift', 'violation'))
        self.assertIn('test_ko', got['m.c.002']['justification'])
        # assumed, test changed by the diff, skipped, no test: the model decides
        self.assertEqual(sorted(got), ['m.c.001', 'm.c.002'])
        self.assertEqual(spec_drift.by_tests([], links, touched), {})


if __name__ == '__main__':
    unittest.main()
