"""tools/release_check.py: a release is refused before its tag exists when its version or its notes are not ready."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import release_check  # noqa: E402


class TestReleaseCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.write('pyproject.toml', '[project]\nname = "diloom"\nversion = "0.1.3"\n')
        self.write('editors/vscode/package.json', json.dumps({'version': '0.1.4'}))
        self.write('editors/vscode/package-lock.json',
                   json.dumps({'version': '0.1.4', 'packages': {'': {'version': '0.1.4'}}}))
        self.write('CHANGELOG.md', '# Notes\n\n## VS Code extension 0.1.4 - 2027-01-01\n\n- A view\n\n'
                                   '## 0.1.3 - 2027-01-01\n\n- A fix\n\n## 0.1.2 - 2027-01-01\n\n- Older\n')
        self.write('editors/vscode/CHANGELOG.md', '# Notes\n\n## 0.1.4\n\n- The view\n\n## 0.1.1\n\n- Older\n')

    def write(self, path, text):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def bad(self, tag):
        return release_check.check(tag, self.root)[0]

    def test_ready(self):
        self.assertEqual(release_check.check('v0.1.3', self.root), ([], '- A fix'))
        self.assertEqual(release_check.check('extension-0.1.4', self.root), ([], '- The view'))
        self.assertEqual(self.bad('extension-0.1.4-2'), [], 'a version made again before it went out')

    def test_no_release_tag(self):
        for tag in ('0.1.3', 'v0.1', 'v0.1.3-x', 'v0.1.3-1', 'extension-0.1.4-22', 'v0.1.3\n'):
            self.assertEqual(len(self.bad(tag)), 1, tag)

    def test_another_version(self):
        self.assertIn('the tag is v0.1.4 and pyproject.toml says 0.1.3', self.bad('v0.1.4'))
        self.write('editors/vscode/package-lock.json',
                   json.dumps({'version': '0.1.4', 'packages': {'': {'version': '0.1.3'}}}))
        self.assertEqual(self.bad('extension-0.1.4'),
                         ['the tag is extension-0.1.4 and editors/vscode/package-lock.json (packages) says 0.1.3'])

    def test_notes_missing_or_empty(self):
        self.write('editors/vscode/CHANGELOG.md', '# Notes\n\n## 0.1.1\n\n- Older\n')
        self.assertEqual(self.bad('extension-0.1.4'),
                         ['the newest notes of editors/vscode/CHANGELOG.md are for 0.1.1, not 0.1.4'])
        self.write('CHANGELOG.md', '# Notes\n\n## 0.1.3\n\n## 0.1.2\n\n- Older\n')
        self.assertEqual(self.bad('v0.1.3'), ['the notes of 0.1.3 in CHANGELOG.md are empty'])

    def test_notes_left_without_a_version(self):
        text = '# Notes\n\n## Unreleased\n\n%s## 0.1.3\n\n- A fix\n'
        self.write('CHANGELOG.md', text % '- Forgotten\n\n')
        self.assertEqual(self.bad('v0.1.3'), ['CHANGELOG.md still has notes under "Unreleased": give them their version'])
        self.write('CHANGELOG.md', text % '')
        self.assertEqual(self.bad('v0.1.3'), [])


if __name__ == '__main__':
    unittest.main()
