"""Files OpenSpec's own CLI and editor extensions read: openspec/config.yaml,
and change folders `openspec archive` merges (no model, no network)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import spec_drift  # noqa: E402
import spec_lib as sl  # noqa: E402

SPEC = """# Purchase

## Requirements

### Requirement: Offer sale order line
`m.purchase.001` · **confirmed** · purchase

The system SHALL create a line.

### Requirement: Other
`m.purchase.007` · **assumed** · purchase

The system SHALL do more.
"""

AMENDED = """### Requirement: Offer sale order line
`m.purchase.001` · **assumed** · purchase

The system SHALL create two lines.

#### Scenario: s
- **WHEN** x
- **THEN** y
"""

NEW = """### Requirement: Refund
`m.purchase.NEW` · **assumed** · purchase

The system SHALL refund.

#### Scenario: s
- **WHEN** x
- **THEN** y
"""


class TestConfigName(unittest.TestCase):

    def test_yaml_first_yml_kept(self):
        previous = sl.PROJECT
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, 'openspec'))
            self.assertEqual(os.path.basename(sl.config_path(root)), 'config.yaml')   # for new projects
            with open(os.path.join(root, 'openspec', 'config.yml'), 'w') as fh:
                fh.write('profile: laravel\nunits:\n  u: [app]\n')
            try:
                self.assertEqual(sl.configure(root).profile, 'laravel')                 # older name still read
                with open(os.path.join(root, 'openspec', 'config.yaml'), 'w') as fh:
                    fh.write('schema: spec-driven\nprofile: nextjs\n')                  # next to OpenSpec's keys
                self.assertEqual(sl.configure(root).profile, 'nextjs')
            finally:
                sl.PROJECT = previous


class TestAmendments(unittest.TestCase):

    def setUp(self):
        self.previous = sl.PROJECT
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, 'openspec', 'specs', 'm', 'purchase'))
        with open(os.path.join(self.root, 'openspec', 'specs', 'm', 'purchase', 'spec.md'), 'w') as fh:
            fh.write(SPEC)
        sl.configure(self.root)
        self.links = {'requirements': {'m.purchase.001': {'spec': 'openspec/specs/m/purchase/spec.md'},
                                       'm.purchase.002': {'spec': 'openspec/specs/m/purchase/spec.md'}}}

    def tearDown(self):
        sl.PROJECT = self.previous
        self.tmp.cleanup()

    def write(self, modified, added):
        return spec_drift.write_amendments(self.root, 'drift-x', 'x', modified, added,
                                           'openspec/changes', self.links)

    def test_layout_numbering_and_violations(self):
        modified = [{'id': 'm.purchase.001', 'nature': 'evolution', 'markdown': AMENDED, 'justification': 'j'},
                    {'id': 'm.purchase.002', 'nature': 'violation', 'markdown': None, 'justification': 'bug'}]
        added = [{'module': 'm', 'symbol': 's', 'justification': 'new', 'markdown': NEW}]
        folder = self.write(modified, added)
        self.assertEqual(folder, os.path.join('openspec', 'changes', 'drift-x'))
        with open(os.path.join(self.root, folder, 'specs', 'm', 'purchase', 'spec.md')) as fh:
            delta = fh.read()
        self.assertTrue(delta.startswith('## MODIFIED Requirements'))
        self.assertIn('## ADDED Requirements', delta)
        self.assertIn('`m.purchase.008`', delta)             # after the highest id of the spec
        with open(os.path.join(self.root, folder, 'proposal.md')) as fh:
            proposal = fh.read()
        self.assertIn('## Why', proposal)
        self.assertNotIn('m.purchase.002', proposal)          # a violation is a code fix
        # a later run with only a violation: no change left
        self.assertIsNone(self.write(modified[1:], []))
        self.assertFalse(os.path.exists(os.path.join(self.root, folder)))

    def test_an_amendment_leaves_itself_out_of_git(self):
        """connectors.init.009: written again by each check, unlike a change someone wrote beside it."""
        import subprocess
        subprocess.run(['git', 'init', '-q', self.root], check=True)
        self.write([], [{'module': 'm', 'symbol': 's', 'justification': 'new', 'markdown': NEW}])
        mine = os.path.join(self.root, 'openspec', 'changes', 'add-refunds')
        os.makedirs(mine)
        with open(os.path.join(mine, 'proposal.md'), 'w') as fh:
            fh.write('# Refunds')
        seen = subprocess.run(['git', '-C', self.root, 'status', '--porcelain', '-uall', 'openspec/changes'],
                              capture_output=True, text=True, check=True).stdout
        self.assertEqual(seen, '?? openspec/changes/add-refunds/proposal.md\n')

    def test_an_archived_change_is_no_longer_pending(self):
        """connectors.init.009"""
        import build_graph
        for name in ('archive/2026-01-01-old', 'raise-credit'):
            folder = os.path.join(self.root, 'openspec', 'changes', name, 'specs', 'm', 'purchase')
            os.makedirs(folder)
            with open(os.path.join(folder, 'spec.md'), 'w') as fh:
                fh.write('## MODIFIED Requirements\n\n' + AMENDED)
        g = build_graph.Graph()
        self.assertEqual(build_graph.load_amendments(self.root, g), {'m.purchase.001': ['raise-credit']})


if __name__ == '__main__':
    unittest.main()
