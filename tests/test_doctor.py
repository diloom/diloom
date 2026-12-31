"""diloom doctor: whether a project is ready (cap.connectors.setup)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import assistants  # noqa: E402
import build_graph  # noqa: E402
import doctor  # noqa: E402
import spec_lib as sl  # noqa: E402
from test_graph import FILES  # noqa: E402

MODEL = {'SPEC_LLM_PROVIDER': 'cmd', 'SPEC_LLM_CMD': 'cat'}


class DoctorTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, 'repo')
        self.home = os.path.join(self.tmp.name, 'home')
        os.makedirs(self.home)
        for path, text in FILES.items():
            self.write(path, text)
        env = mock.patch.dict(os.environ, dict(MODEL, HOME=self.home))
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text, root=None):
        full = os.path.join(root or self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def ready(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_graph.main(['--repo', self.repo]), 0)
        with contextlib.redirect_stdout(io.StringIO()):
            assistants.install(self.repo, ['claude'])

    def checks(self):
        project = sl.configure(self.repo)
        return {c['check']: c for c in doctor.run(project, self.home)}

    def main(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = doctor.main(['--repo', self.repo] + list(argv))
        return code, out.getvalue()

    def test_a_project_ready(self):
        self.ready()
        checks = self.checks()
        self.assertEqual(list(checks), ['python', 'specs', 'profile', 'skills', 'mcp', 'model', 'graph', 'proofs'])
        self.assertEqual({k: c['state'] for k, c in checks.items()},
                         {'python': 'ok', 'specs': 'warn', 'profile': 'ok', 'skills': 'ok', 'mcp': 'info',
                          'model': 'ok', 'graph': 'ok', 'proofs': 'info'})
        self.assertIn('read as an Odoo project', checks['specs']['message'])
        self.assertIn('claude mcp add diloom -- diloom mcp --repo', checks['mcp']['fix'])
        code, out = self.main('--json')
        self.assertEqual(code, 0, out)
        self.assertTrue(json.loads(out)['ready'])
        code, out = self.main()
        self.assertEqual(code, 0, out)
        self.assertIn('ok    graph    0 errors', out)
        self.assertTrue(out.rstrip().endswith('ready'), out)

    def test_a_project_without_specs(self):
        bare = os.path.join(self.tmp.name, 'bare')
        self.write('app.py', 'def f():\n    return 1\n', root=bare)
        self.repo = bare
        checks = self.checks()
        self.assertEqual(checks['specs']['state'], 'fail')
        self.assertEqual(checks['specs']['fix'], 'diloom init --repo %s' % sl.PROJECT.code_root)
        self.assertNotIn('skills', checks)
        self.assertNotIn('graph', checks)
        code, out = self.main()
        self.assertEqual(code, 1, out)
        self.assertIn('-> diloom init --repo', out)
        self.assertIn('not ready: fix what fails', out)

    def test_a_graph_with_errors(self):
        self.ready()
        path = 'openspec/specs/m/integrity/spec.md'
        self.write(path, FILES[path].replace('Offer._check_qty`', 'Offer._gone`'))
        checks = self.checks()
        self.assertEqual(checks['graph']['state'], 'fail')
        self.assertIn('anchors no longer resolve', checks['graph']['message'])
        self.assertEqual(checks['graph']['fix'], 'diloom graph lists them')
        self.assertEqual(self.main()[0], 1)

    def test_proofs_that_no_longer_hold(self):
        """connectors.setup.005"""
        self.ready()
        self.assertEqual(self.checks()['proofs']['fix'],
                         'after a test run writing JUnit: diloom proofs stamp --results <junit.xml>')
        _graph, g = build_graph.build(self.repo)
        printed = g.prints['m.integrity.001']
        def proofs_yml(*entries):
            self.write('openspec/proofs.yml', ''.join(
                '- requirement: %s\n  result: %s\n  date: 2026-12-11\n%s' % (rid, result, '  code: "%s"\n' % code if code else '')
                for rid, result, code in entries))
        proofs_yml(('m.integrity.001', 'passed', printed))
        ok = self.checks()['proofs']
        self.assertEqual((ok['state'], ok['message']),
                         ('ok', '1 requirement(s) proved by a run on the current code, 0 journey(s) played on it'))

        proofs_yml(('m.integrity.001', 'passed', 'aaaaaaaaaaaa'))
        stale = self.checks()['proofs']
        self.assertEqual((stale['state'], stale['message']),
                         ('warn', '1 proof(s) stale, their code or wording changed (m.integrity.001)'))
        self.assertEqual(stale['fix'], 'run the tests again, then diloom proofs stamp --results <junit.xml>')

        proofs_yml(('m.integrity.001', 'failed', printed))
        self.assertEqual(self.checks()['proofs']['message'], '1 requirement(s) whose tests failed (m.integrity.001)')

        proofs_yml(('m.integrity.001', 'passed', printed))
        self.write('play/order.js', '// plays the order\n')
        self.write('openspec/journeys/order.md', FILES['openspec/journeys/order.md'].replace(
            'role: role.client', 'role: role.client\nplayed_by: play/order.js'))
        self.write('openspec/journeys/_played.json', json.dumps({'journey.order': {
            'journey': 'journey.order', 'script': 'play/order.js', 'result': 'passed', 'date': '2026-12-11',
            'code': {'m.integrity.001': 'bbbbbbbbbbbb'}}}))
        other = self.checks()['proofs']
        self.assertEqual((other['state'], other['message'], other['fix']),
                         ('warn', '1 journey(s) played on other code (journey.order)', 'play the journeys again'))
        self.assertEqual(self.main()[0], 0, 'a proof to run again fails nothing')

    def test_a_graph_not_written_again(self):
        self.ready()
        self.write('openspec/journeys/order.md', FILES['openspec/journeys/order.md'].replace('title: Order', 'title: Order online'))
        checks = self.checks()
        self.assertEqual((checks['graph']['state'], checks['graph']['fix']), ('warn', 'diloom graph'))
        self.assertIn('openspec/graph.json is not current', checks['graph']['message'])

    def test_skills_left_behind(self):
        self.ready()
        skill = os.path.join(self.repo, '.agents', 'skills', 'diloom', 'SKILL.md')
        with open(skill, 'a', encoding='utf-8') as fh:
            fh.write('\nan older line\n')
        checks = self.checks()
        self.assertEqual((checks['skills']['state'], checks['skills']['fix']), ('warn', 'diloom update'))
        self.assertIn('diloom not as this diloom writes it', checks['skills']['message'])
        with contextlib.redirect_stdout(io.StringIO()):
            assistants.install(self.repo, ['claude'])
        os.remove(os.path.join(self.repo, '.claude', 'skills', 'diloom-build'))
        self.assertIn('not linked for claude', self.checks()['skills']['message'])

    def test_the_mcp_server_declared(self):
        self.ready()
        self.write('.mcp.json', json.dumps({'mcpServers': {'specs': {'command': 'diloom', 'args': ['mcp', '--repo', '.']}}}))
        checks = self.checks()
        self.assertEqual(checks['mcp']['state'], 'ok')
        self.assertIn('.mcp.json', checks['mcp']['message'])
        os.remove(os.path.join(self.repo, '.mcp.json'))
        self.write('.claude.json', json.dumps({'projects': {sl.PROJECT.code_root: {'mcpServers': {
            'diloom': {'command': '/usr/local/bin/diloom', 'args': ['mcp']}}}}}), root=self.home)
        self.assertIn('Claude Code settings', self.checks()['mcp']['message'])
        os.remove(os.path.join(self.home, '.claude.json'))
        self.write('.codex/config.toml', '[mcp_servers.diloom]\ncommand = "diloom"\nargs = ["mcp"]\n', root=self.home)
        self.assertIn('Codex settings', self.checks()['mcp']['message'])
        self.write('.codex/config.toml', '[mcp_servers.other]\ncommand = "other"\n', root=self.home)
        self.assertEqual(self.checks()['mcp']['state'], 'info')

    def test_an_old_python_fails_first(self):
        self.assertEqual(doctor.check_python((3, 9, 1))['state'], 'fail')
        self.assertEqual(doctor.check_python((3, 12, 0))['state'], 'ok')


if __name__ == '__main__':
    unittest.main()
