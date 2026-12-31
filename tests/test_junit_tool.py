"""tools/junit.py: diloom's own tests written as JUnit, read back as test results."""
import contextlib
import io
import os
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'diloom'))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import junit  # noqa: E402
import test_results  # noqa: E402

FAKE = textwrap.dedent('''\
    import unittest


    class FakeTest(unittest.TestCase):
        def test_ok(self):
            pass

        def test_ko(self):
            self.assertEqual(1, 2)

        @unittest.skip('not here')
        def test_skipped(self):
            pass
    ''')


class JunitToolTest(unittest.TestCase):

    def test_a_run_read_back_as_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'test_fake_junit.py'), 'w', encoding='utf-8') as fh:
                fh.write(FAKE)
            out = os.path.join(tmp, 'out.xml')
            sys.path.insert(0, tmp)
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    code = junit.main([out, 'test_fake_junit'])
            finally:
                sys.path.remove(tmp)
                sys.modules.pop('test_fake_junit', None)
            self.assertEqual(code, 1, 'a test failed')
            got = sorted((cls, meth, outcome) for _hint, cls, meth, outcome in test_results.read([out]))
            self.assertEqual(got, [('FakeTest', 'test_ko', 'failed'), ('FakeTest', 'test_ok', 'passed'),
                                   ('FakeTest', 'test_skipped', 'skipped')])
            matched = test_results.match(test_results.read([out]), ['test_fake_junit.py::FakeTest.test_ok'])
            self.assertEqual(matched, {'test_fake_junit.py::FakeTest.test_ok': 'passed'})


if __name__ == '__main__':
    unittest.main()
