"""A unit shared by several products, business validation per product, and the
commits and history of `diloom validate` / `diloom history` (pure git)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import gitops  # noqa: E402
import spec_lib as sl  # noqa: E402
from test_graph import FILES  # noqa: E402
from test_journeys import run  # noqa: E402

PRODUCT = '---\nid: product.%s\ntype: product\ntitle: %s\nmodules: [m]\n---\n# %s\n\n## Vision\n\nV.\n'


def git(root, *args):
    return subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True,
                          check=True).stdout


class SharedUnitTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        files = dict(FILES)
        del files['openspec/product.md']
        files['openspec/specs/m/integrity/spec.md'] = files['openspec/specs/m/integrity/spec.md'].replace(
            'product: product.p\n', '')
        files['openspec/products/shop.md'] = PRODUCT % ('shop', 'Shop', 'Shop')
        files['openspec/products/backoffice.md'] = PRODUCT % ('backoffice', 'Back office', 'Back office')
        files['openspec/journeys/order.md'] = files['openspec/journeys/order.md'].replace(
            'role: role.client\n', 'role: role.client\nproduct: product.shop\n')
        for path, text in files.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)

    def tearDown(self):
        self.tmp.cleanup()

    def graph(self):
        sl.configure(self.repo)
        return build_graph.build(self.repo)

    def test_a_shared_unit_serves_both_products(self):
        graph, g = self.graph()
        self.assertEqual(g.errors, [])
        owners = sorted(e['from'] for e in graph['edges'] if e['type'] == 'has_capability')
        self.assertEqual(owners, ['product.backoffice', 'product.shop'])
        code, out = run(['journeys', 'list', '--json', '--repo', self.repo])
        data = {p['id']: p for p in json.loads(out)['products']}
        self.assertEqual(data['product.shop']['met'], 1)        # met by the shop's journey
        self.assertEqual(data['product.backoffice']['met'], 0)  # not by another product's

    def test_validation_is_per_product(self):
        code, out = run(['validate', 'shop', 'm.integrity.001', '--by', 'Marie', '--note', 'ok',
                         '--repo', self.repo])
        self.assertEqual(code, 0, out)
        graph, g = self.graph()
        self.assertEqual(g.errors, [])
        req = next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')
        self.assertEqual(req['validation'], {'product.shop': 'validated'})
        edge = next(e for e in graph['edges'] if e['type'] == 'validates')
        self.assertEqual((edge['from'], edge['by'], edge['note']), ('product.shop', 'Marie', 'ok'))
        code, out = run(['validate', 'backoffice', '--json', '--repo', self.repo])
        self.assertIsNone(json.loads(out)[0]['status'])

    def test_a_validation_on_a_former_wording_is_to_review(self):
        """The fingerprint of what was validated: reworded since, or its scenario
        changed, the validation no longer holds (seen on a real project)."""
        self.assertEqual(run(['validate', 'shop', 'm.integrity.001', '--by', 'Marie', '--repo', self.repo])[0], 0)
        self.assertEqual(run(['validate', 'backoffice', 'm.integrity.001', '--status', 'rejected', '--by', 'Paul',
                              '--note', 'no', '--repo', self.repo])[0], 0)
        with open(os.path.join(self.repo, 'openspec/validations/shop.yml')) as fh:
            self.assertRegex(fh.read(), r'wording: "[0-9a-f]{12}"')
        graph, g = self.graph()
        req = next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')
        self.assertEqual(req['validation'], {'product.shop': 'validated', 'product.backoffice': 'rejected'})
        self.assertFalse(any(e.get('reworded') for e in graph['edges'] if e['type'] == 'validates'))
        # a scenario reworded: both no longer hold
        path = os.path.join(self.repo, 'openspec/specs/m/integrity/spec.md')
        with open(path) as fh:
            text = fh.read()
        scenario = next(l[len('#### Scenario: '):] for l in text.split('\n') if l.startswith('#### Scenario: '))
        self.assertEqual(run(['edit', 'requirement', 'm.integrity.001', '--scenario', scenario,
                              '--then', 'something else', '--repo', self.repo])[0], 0)
        graph, g = self.graph()
        req = next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')
        self.assertEqual(req['validation'], {'product.shop': 'to_review', 'product.backoffice': 'to_review'})
        edges = {e['from']: e for e in graph['edges'] if e['type'] == 'validates'}
        self.assertEqual((edges['product.shop']['status'], edges['product.shop']['reworded']), ('validated', True))
        self.assertTrue(any('m.integrity.001: validated for product.shop' in w and 'reworded since' in w
                            for w in g.warnings), g.warnings)
        code, out = run(['validate', 'shop', '--repo', self.repo])
        self.assertIn('validated (reworded since)', out)
        self.assertIn('0/1 validated', out)
        # validated again on the new wording: it holds
        self.assertEqual(run(['validate', 'shop', 'm.integrity.001', '--by', 'Marie', '--repo', self.repo])[0], 0)
        graph, g = self.graph()
        req = next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')
        self.assertEqual(req['validation']['product.shop'], 'validated')
        # an entry written before the fingerprint is taken as it is
        with open(os.path.join(self.repo, 'openspec/validations/shop.yml'), 'w') as fh:
            fh.write('- requirement: m.integrity.001\n  status: validated\n')
        graph, g = self.graph()
        req = next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')
        self.assertEqual(req['validation']['product.shop'], 'validated')

    def test_validation_of_a_foreign_requirement_is_an_error(self):
        os.makedirs(os.path.join(self.repo, 'openspec/validations'))
        with open(os.path.join(self.repo, 'openspec/validations/shop.yml'), 'w') as fh:
            fh.write('- requirement: m.integrity.009\n  status: validated\n'
                     '- requirement: m.integrity.001\n  status: maybe\n')
        _graph, g = self.graph()
        self.assertTrue(any('m.integrity.009 is not a requirement of product.shop' in e for e in g.errors), g.errors)
        self.assertTrue(any("status 'maybe'" in e for e in g.errors), g.errors)
        self.assertEqual(run(['validate', 'shop', 'm.integrity.009', '--by', 'x', '--repo', self.repo])[0], 1)

    def test_commit_author_trailers_and_history(self):
        git(self.repo, 'init', '-q')
        git(self.repo, 'config', 'user.name', 'Dev')
        git(self.repo, 'config', 'user.email', 'dev@x.org')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-qm', 'initial')
        os.environ['DILOOM_COMMITTER_NAME'] = 'diloom app'
        try:
            code, out = run(['validate', 'shop', 'm.integrity.001', '--commit',
                             '--author', 'Marie Dupont <marie@x.org>', '--repo', self.repo])
        finally:
            del os.environ['DILOOM_COMMITTER_NAME']
        self.assertEqual(code, 0, out)
        self.assertIn('committed', out)
        log = git(self.repo, 'log', '-1', '--format=%an|%ae|%cn|%(trailers:key=Diloom-Requirement,valueonly)')
        self.assertEqual(log.strip(), 'Marie Dupont|marie@x.org|diloom app|m.integrity.001')
        self.assertEqual(git(self.repo, 'status', '--porcelain'), '')
        # history: the trailer names it, and the commit that wrote its lines touches it
        code, out = run(['history', 'm.integrity.001', '--json', '--repo', self.repo])
        commits = json.loads(out)['commits']
        self.assertEqual([c['author'] for c in commits], ['Marie Dupont', 'Dev'])
        # with --diff: what each commit changed in the element, before and after
        code, out = run(['history', 'm.integrity.001', '--json', '--diff', '--repo', self.repo])
        validated, created = json.loads(out)['commits']
        self.assertEqual(validated['changes'][0]['file'], 'openspec/validations/shop.yml')
        self.assertEqual(validated['changes'][0]['before'], '')
        self.assertIn('status: validated', validated['changes'][0]['after'])
        self.assertTrue(created['changes'][0]['after'].startswith('### Requirement:'))
        self.assertIn('`m.integrity.001`', created['changes'][0]['after'])
        # a role is a block of roles.yml
        path, lines = gitops.locate(sl.configure(self.repo), 'role.client')
        self.assertTrue(path.endswith('roles.yml'))
        self.assertEqual(lines, (1, 2))
        self.assertEqual(run(['history', 'role.ghost', '--repo', self.repo])[0], 1)

    def test_commit_outside_git_says_so(self):
        self.assertIn('not a git repository', gitops.commit(self.repo, [], 's'))
        self.assertEqual(gitops.parse_author('A B <a@b.c>'), ('A B', 'a@b.c'))
        with self.assertRaises(ValueError):
            gitops.parse_author('nobody')


if __name__ == '__main__':
    unittest.main()
