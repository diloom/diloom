"""Delegation protocol and skill installation (no model, no network)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
os.environ.setdefault('SPEC_LLM_USAGE_LOG', os.devnull)   # delegated requests log their size
import assistants  # noqa: E402
import delegate  # noqa: E402
import spec_lib as sl  # noqa: E402


class TestDelegate(unittest.TestCase):

    def test_request_answer_status_cycle(self):
        with tempfile.TemporaryDirectory() as root:
            project = sl.configure(root, None)
            item = delegate.write_request(project, 'drift', 'grp-1', 'judge this', 'json', 'judge')
            delegate.register(project, 'drift', [item], 'diloom drift --collect')
            self.assertEqual(delegate.status(project)[0]['answered'], 0)
            with open(os.path.join(root, item['request']), encoding='utf-8') as fh:
                self.assertIn(item['answer'], fh.read())     # the request says where to answer
            with open(os.path.join(root, '.diloom', '.gitignore'), encoding='utf-8') as fh:
                self.assertIn('*', fh.read())
            with open(os.path.join(root, item['answer']), 'w', encoding='utf-8') as fh:
                fh.write('{"verdicts": []}')
            self.assertEqual(delegate.status(project)[0]['answered'], 1)
            delegate.clear(project, 'drift')
            self.assertEqual(delegate.status(project), [])


class TestAssistants(unittest.TestCase):

    def test_shared_skills_and_links(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, '.claude'))
            self.assertIn('claude', assistants.detect(root))
            assistants.install(root, ['claude', 'codex'])
            skill = os.path.join(root, '.agents', 'skills', 'diloom-drift', 'SKILL.md')
            self.assertTrue(os.path.exists(skill))
            link = os.path.join(root, '.claude', 'skills', 'diloom-drift')
            if os.name != 'nt':
                self.assertTrue(os.path.islink(link))
            self.assertTrue(os.path.exists(os.path.join(link, 'SKILL.md')))
            self.assertEqual(assistants.configured(root), ['claude', 'codex'])
            self.assertFalse(os.path.exists(os.path.join(root, '.codex')))   # codex reads .agents
            with self.assertRaises(SystemExit):
                assistants.resolve(root, 'claude,nope')


if __name__ == '__main__':
    unittest.main()
