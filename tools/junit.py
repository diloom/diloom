#!/usr/bin/env python3
"""Run diloom's tests (unittest) and write their results as JUnit XML.

    python tools/junit.py OUT.xml [unittest names...]     (default: every test of tests/)

unittest writes no JUnit; `diloom proofs stamp --results OUT.xml` and
`diloom drift --tests OUT.xml` read it. Each test is one <testcase>, its
classname the module and class, its file the test file: a failure or an error
is a <failure>, a skip a <skipped>. The exit code is that of the run.
"""
import os
import sys
import time
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Recorder(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []
        self._started = {}

    def startTest(self, test):
        self._started[test.id()] = time.time()
        super().startTest(test)

    def _record(self, test, outcome, detail=''):
        seconds = time.time() - self._started.get(test.id(), time.time())
        self.cases.append((test, outcome, detail, seconds))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, 'passed')

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, 'failed', self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, 'failed', self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, 'skipped', reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, 'passed')

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, 'failed', 'unexpected success')


def junit(cases, root=HERE):
    """The JUnit XML text of recorded cases."""
    suite = ET.Element('testsuite', name='diloom', tests=str(len(cases)),
                       failures=str(sum(1 for c in cases if c[1] == 'failed')),
                       skipped=str(sum(1 for c in cases if c[1] == 'skipped')))
    for test, outcome, detail, seconds in cases:
        parts = test.id().split('.')
        classname, name = '.'.join(parts[:-1]), parts[-1]
        module = sys.modules.get(type(test).__module__)
        path = getattr(module, '__file__', None)
        attrs = {'classname': classname, 'name': name, 'time': '%.3f' % seconds}
        if path:
            attrs['file'] = os.path.relpath(path, root).replace(os.sep, '/')
        case = ET.SubElement(suite, 'testcase', **attrs)
        if outcome == 'failed':
            ET.SubElement(case, 'failure', message=detail.strip().split('\n')[-1][:200]).text = detail
        elif outcome == 'skipped':
            ET.SubElement(case, 'skipped', message=str(detail)[:200])
    return ET.tostring(suite, encoding='unicode')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__.strip())
        return 2
    out, names = argv[0], argv[1:]
    sys.path[:0] = [HERE, os.path.join(HERE, 'tests')]       # tests.test_x and test_x both load
    loader = unittest.defaultTestLoader
    suite = loader.loadTestsFromNames(names) if names else loader.discover(os.path.join(HERE, 'tests'),
                                                                           top_level_dir=os.path.join(HERE, 'tests'))
    runner = unittest.TextTestRunner(resultclass=Recorder, verbosity=1)
    result = runner.run(suite)
    with open(out, 'w', encoding='utf-8') as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n' + junit(result.cases) + '\n')
    print('JUnit written to %s (%d tests)' % (out, len(result.cases)), file=sys.stderr)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
