"""Suspects triaged before publication (cap.review.suspects): the triage kept
beside the specs, the list, a reworded suspect, the counts and what a published
site leaves out."""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # test_graph, test_journeys, by any runner
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import render_views  # noqa: E402
import spec_lib as sl  # noqa: E402
from graph_query import GraphView  # noqa: E402
from test_graph import FILES  # noqa: E402
from test_journeys import run  # noqa: E402

SPEC = 'openspec/specs/m/integrity/spec.md'
SECURITY = '`models/o.py:8` the quantity is written without any access check.'
UNTRIAGED = '`models/o.py:9` the check is skipped on import.'
USER = '`models/o.py:10` the error message names the wrong field.'
TRACKER = {'DILOOM_TRACKER': 'gitlab', 'DILOOM_TRACKER_URL': 'https://gitlab.example.com',
           'DILOOM_TRACKER_PROJECT': 'team/app'}


class SuspectsTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        for path, text in FILES.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)

    def tearDown(self):
        self.tmp.cleanup()

    def suspects(self, *texts):
        """The requirement of the fixture holding these Suspect lines."""
        path = os.path.join(self.repo, SPEC)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        lines = ''.join('- Suspect: %s\n' % t for t in texts)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.replace("- Roles: `role.client`\n", "- Roles: `role.client`\n" + lines))

    def triage(self, *args, env=None):
        code, out = run(['suspects', 'triage', 'm.integrity.001'] + list(args) + ['--by', 'Marie',
                                                                                   '--repo', self.repo], env)
        self.assertEqual(code, 0, out)
        return out

    def listed(self):
        code, out = run(['suspects', '--json', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        return json.loads(out)

    def graph(self):
        sl.configure(self.repo)
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        return graph, g

    def requirement(self, graph):
        return next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')

    def test_a_security_suspect_triaged(self):
        """review.suspects.001"""
        self.suspects(SECURITY)
        self.triage('--verdict', 'real', '--severity', 'security', '--note', 'Anyone can write it.')
        with open(os.path.join(self.repo, 'openspec/suspects.yml'), encoding='utf-8') as fh:
            kept = fh.read()
        self.assertIn('requirement: m.integrity.001', kept)
        self.assertIn('severity: security', kept)
        [row] = self.listed()
        self.assertEqual((row['verdict'], row['severity'], row['note'], row['by'], row['to_triage']),
                         ('real', 'security', 'Anyone can write it.', 'Marie', False))
        self.assertRegex(row['date'], r'^\d{4}-\d{2}-\d{2}$')
        code, out = run(['suspects', '--repo', self.repo])
        self.assertIn('real, security', out)
        # the spec keeps its line as the extraction wrote it
        with open(os.path.join(self.repo, SPEC), encoding='utf-8') as fh:
            self.assertIn('- Suspect: ' + SECURITY, fh.read())

    def test_a_real_suspect_needs_its_severity(self):
        self.suspects(SECURITY)
        code, out = run(['suspects', 'triage', 'm.integrity.001', '--verdict', 'real', '--by', 'M',
                         '--repo', self.repo])
        self.assertEqual(code, 1)
        self.assertIn('severity', out)

    def test_two_suspects_one_triaged(self):
        """review.suspects.002"""
        self.suspects(USER, UNTRIAGED)
        code, out = run(['suspects', 'triage', 'm.integrity.001', '--verdict', 'real', '--severity', 'user',
                         '--by', 'M', '--repo', self.repo])
        self.assertEqual(code, 1, 'two suspects: which one must be said')
        self.triage('--suspect', '1', '--verdict', 'real', '--severity', 'user')
        first, second = self.listed()
        self.assertEqual((first['requirement'], first['file'], first['line'], first['verdict']),
                         ('m.integrity.001', 'models/o.py', 10, 'real'))
        self.assertEqual((second['file'], second['line'], second['verdict']), ('models/o.py', 9, None))
        self.assertFalse(first['to_triage'])
        self.assertTrue(second['to_triage'])
        code, out = run(['suspects', '--repo', self.repo])
        self.assertIn('to triage', out)
        self.assertIn('2 suspect(s), 1 to triage', out)
        code, out = run(['suspects', '--to-triage', '--json', '--repo', self.repo])
        self.assertEqual([r['text'] for r in json.loads(out)], [UNTRIAGED])

    def test_the_extraction_rewords_a_suspect(self):
        """review.suspects.003"""
        self.suspects(UNTRIAGED)
        self.triage('--verdict', 'false')
        self.assertFalse(self.listed()[0]['to_triage'])
        path = os.path.join(self.repo, SPEC)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.replace(UNTRIAGED, '`models/o.py:9` the check is skipped when importing a file.'))
        [row] = self.listed()
        self.assertTrue(row['to_triage'])
        self.assertTrue(row['reworded'])
        self.assertIsNone(row['verdict'])
        graph, g = self.graph()
        self.assertEqual(len(self.requirement(graph)['suspect']), 1, 'its former false triage no longer applies')
        self.assertTrue(any('reworded since: to triage' in w for w in g.warnings), g.warnings)

    def test_suspects_view_after_triage(self):
        """review.suspects.004"""
        self.suspects(SECURITY, UNTRIAGED, USER)
        self.triage('--suspect', '2', '--verdict', 'false', '--note', 'Import goes through the same check.')
        graph, g = self.graph()
        req = self.requirement(graph)
        self.assertEqual(sum(len(n.get('suspect') or []) for n in graph['nodes']), 2)
        self.assertEqual(req['suspect'], [SECURITY, USER])
        self.assertEqual(req['suspect_dismissed'], [UNTRIAGED])
        with open(os.path.join(self.repo, SPEC), encoding='utf-8') as fh:
            self.assertIn('- Suspect: ' + UNTRIAGED, fh.read())
        self.assertEqual(self.listed()[1]['verdict'], 'false')

    def test_a_public_site_of_a_project_with_a_security_suspect(self):
        """review.suspects.005"""
        self.suspects(SECURITY, UNTRIAGED, USER)
        self.triage('--suspect', '1', '--verdict', 'real', '--severity', 'security')
        self.triage('--suspect', '3', '--verdict', 'real', '--severity', 'user')
        graph, _g = self.graph()
        view = GraphView(graph)
        view.forge = 'none'
        path = render_views.render_site(self.repo, view, {}, {}, os.path.join(self.repo, 'public'))
        with open(path, encoding='utf-8') as fh:
            html = fh.read()
        self.assertIn('the error message names the wrong field', html)
        self.assertNotIn('without any access check', html)
        self.assertNotIn('skipped on import', html)
        self.assertIn('2 suspects were left out of this publication', html)

    def test_an_identifier_runs_nothing_in_the_site(self):
        """An id of a spec goes into an onclick: encodeURIComponent alone keeps the apostrophe that ends its string."""
        page = os.path.join(os.path.dirname(render_views.__file__), 'spec_site.html')
        with open(page, encoding='utf-8') as fh:
            text = fh.read()
        self.assertIn("""const enc = s => encodeURIComponent(s).replace(/'/g, "%27");""", text)
        self.assertEqual(text.count('encodeURIComponent('), 1, 'an id or a search goes through enc')
        for handler in re.findall(r'onclick="([^"]*)"', text):
            self.assertNotRegex(handler, r'\$\{(?!enc\(|type\})')

    def test_the_address_of_a_ticket_is_a_web_one(self):
        """suspects.yml is a file of the repository: a link made from it runs nothing."""
        import review
        for url in ('javascript:alert(1)', ' javascript:alert(1)', 'data:text/html,x', 'file:///etc/passwd'):
            self.assertEqual(review.triage_of({'verdict': 'real', 'ticket': '7', 'url': url}), {'verdict': 'real', 'ticket': '7'})
        self.assertEqual(review.triage_of({'url': 'HTTPS://x.example/7'}), {'url': 'HTTPS://x.example/7'})

    def test_a_suspect_known_to_the_team(self):
        """review.suspects.006"""
        self.suspects(USER)
        self.triage('--verdict', 'real', '--severity', 'user', '--ticket', '2589', env=TRACKER)
        url = 'https://gitlab.example.com/team/app/-/issues/2589'
        self.assertEqual(self.listed()[0]['url'], url)
        graph, _g = self.graph()
        view = GraphView(graph)
        view.forge = 'none'
        page = '\n'.join(render_views.render_capability(view, view.nodes['cap.m.integrity']))
        self.assertIn('the error message names the wrong field. — _real, user_ · [#2589](%s)' % url, page)
        path = render_views.render_site(self.repo, view, {}, {}, os.path.join(self.repo, 'public'))
        with open(path, encoding='utf-8') as fh:
            self.assertIn(url, fh.read())

    def test_the_pages_of_the_repository(self):
        """review.suspects.007"""
        self.suspects(SECURITY, UNTRIAGED)
        self.triage('--suspect', '1', '--verdict', 'real', '--severity', 'security')
        graph, _g = self.graph()
        view = GraphView(graph)
        view.forge = 'none'
        page = '\n'.join(render_views.render_capability(view, view.nodes['cap.m.integrity']))
        self.assertNotIn('without any access check', page)
        self.assertNotIn('skipped on import', page)
        self.assertIn('2 suspects were left out of this publication', page)

    def test_a_statement_with_angle_brackets(self):
        """A "<s>" of a statement, a scenario or a suspect is text on the page, not the HTML tag that strikes through."""
        path = os.path.join(self.repo, SPEC)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        head, first = 'The system SHALL', text.index('The system SHALL')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text[:first] + 'The system SHALL label a module "<n> requirement(s)" plus "<s> to review", as `<b>` does, and' + text[first + len(head):])
        self.suspects('the label shows <s> even when it is 0, see `list<int>`.')
        self.triage('--verdict', 'real', '--severity', 'user')
        graph, _g = self.graph()
        view = GraphView(graph)
        view.forge = 'none'
        page = '\n'.join(render_views.render_capability(view, view.nodes['cap.m.integrity']))
        self.assertIn('"&lt;n> requirement(s)" plus "&lt;s> to review", as `<b>` does', page)
        self.assertIn('the label shows &lt;s> even when it is 0, see `list<int>`.', page)
        self.assertNotIn('<s>', page)
        self.assertIn('<details><summary>', page)          # the tags the page writes itself stay

    def test_a_false_suspect(self):
        """review.suspects.008"""
        self.suspects(UNTRIAGED)
        self.triage('--verdict', 'false')
        [row] = self.listed()
        self.assertEqual((row['verdict'], row['severity'], row['to_triage']), ('false', None, False))
        with open(os.path.join(self.repo, 'openspec/suspects.yml'), encoding='utf-8') as fh:
            kept = fh.read()
        self.assertIn('verdict: "false"', kept)
        self.assertNotIn('severity', kept.split('- requirement:', 1)[1])

    def test_a_reworded_suspect(self):
        """review.suspects.009"""
        self.suspects(SECURITY)
        self.triage('--verdict', 'real', '--severity', 'security', '--ticket', '1942', '--ticket-url',
                    'https://tracker.example/1942')
        path = os.path.join(self.repo, SPEC)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.replace(SECURITY, '`models/o.py:8` the quantity is written with no access check.'))
        [row] = self.listed()
        self.assertTrue(row['to_triage'])
        self.assertIsNone(row['verdict'])
        [former] = row['former']
        self.assertEqual((former['verdict'], former['severity'], former['ticket']), ('real', 'security', '1942'))
        code, out = run(['suspects', '--repo', self.repo])
        self.assertIn('to triage', out)
        self.assertIn('formerly real, security, #1942', out)

    def test_a_ticket_address_on_other_trackers(self):
        import review
        project = sl.configure(self.repo)
        self.assertEqual(review.ticket_url(project, 'https://x.example/1'), 'https://x.example/1')
        cases = [({'DILOOM_TRACKER': 'jira', 'DILOOM_TRACKER_URL': 'https://acme.atlassian.net'}, 'SHOP-12',
                  'https://acme.atlassian.net/browse/SHOP-12'),
                 ({'DILOOM_TRACKER': 'github', 'DILOOM_CODE_HOST': 'github', 'DILOOM_TRACKER_PROJECT': 'acme/shop'},
                  '#7', 'https://github.com/acme/shop/issues/7'),
                 ({'DILOOM_TRACKER': 'none'}, '7', None)]
        for env, ticket, expected in cases:
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                self.assertEqual(review.ticket_url(project, ticket), expected)
            finally:
                for k, v in old.items():
                    os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


if __name__ == '__main__':
    unittest.main()
