"""Paths are written with slashes on every system: a spec written on one is read on the others."""
import glob
import ntpath
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'diloom'))
import spec_lib as sl  # noqa: E402


class TestPaths(unittest.TestCase):
    def test_slashes_on_windows(self):
        with mock.patch.object(sl.os, 'sep', '\\'), mock.patch.object(sl.os.path, 'relpath', ntpath.relpath):
            self.assertEqual(sl.relpath(r'C:\shop\src\cart.ts', r'C:\shop'), 'src/cart.ts')
            self.assertEqual(sl.relpath(r'C:\specs', r'C:\shop'), '../specs')

    def test_no_module_writes_one_by_itself(self):
        """Except the target of a symbolic link, which Windows reads with its own separator."""
        found = []
        for path in glob.glob(os.path.join(ROOT, 'diloom', '*.py')):
            with open(path, encoding='utf-8') as fh:
                found += ['%s: %s' % (os.path.basename(path), line.strip()) for line in fh
                          if re.search(r'os\.path\.relpath\(', line)]
        self.assertEqual(sorted(found), [
            'assistants.py: target = os.path.relpath(os.path.join(shared, name), link_root)',
            "spec_lib.py: return os.path.relpath(path, start).replace(os.sep, '/')"])


if __name__ == '__main__':
    unittest.main()
