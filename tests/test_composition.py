"""A product assembled from modules of several repositories (compositions,
submodules pinned by git), with its variants: what does not apply, and the
values of the modules' parameters."""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import composition as cp  # noqa: E402
import extract_specs  # noqa: E402
import spec_lib as sl  # noqa: E402
from test_graph import FILES  # noqa: E402
from test_journeys import run  # noqa: E402

LIB = {
    'n/__manifest__.py': "{'name': 'n', 'depends': []}",
    'n/models/x.py': textwrap.dedent('''\
        from odoo import models

        DEFAULTS = {'group': 'Admins'}


        class X(models.Model):
            _name = 'x.x'

            def run(self):
                pass

            def expire(self):
                pass
        '''),
    'openspec/specs/n/_parameters.yml': textwrap.dedent('''\
        - id: n.admin_group
          title: Group of the administrators
          type: text
          default: Admins
          code: models/x.py::DEFAULTS
        - id: n.max_days
          type: number
          default: 30
          code: models/x.py::DEFAULTS
        '''),
    'openspec/specs/n/feat/spec.md': textwrap.dedent('''\
        ---
        id: cap.n.feat
        module: n
        title: Feature
        ---
        # Feature

        ## Requirements

        ### Requirement: Run
        `n.feat.001` · **confirmed** · rules

        The system SHALL let {admin_group} run it.

        - Code: `models/x.py::X.run`
        - Parameters: `n.admin_group`

        #### Scenario: run
        - **WHEN** asked
        - **THEN** done

        ### Requirement: Expire
        `n.feat.002` · **assumed** · rules

        The system SHALL expire after {max_days} days.

        - Code: `models/x.py::X.expire`
        - Parameters: `n.max_days`

        #### Scenario: expire
        - **WHEN** time passes
        - **THEN** expired
        '''),
}

COMPOSITION = textwrap.dedent('''\
    modules:
      - module: m
      - module: n
        from: libs/lib
    %s
      - module: base
        external: true
    parameters:
      n.admin_group: Office-Admin
    ''')


def git(root, *args):
    return subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True,
                          check=True).stdout


class CompositionTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        files = dict(FILES)
        files.update({'libs/lib/' + k: v for k, v in LIB.items()})
        files['openspec/composition.yml'] = COMPOSITION % ''
        for path, text in files.items():
            self.write(path, text)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def graph(self):
        sl.configure(self.repo)
        graph, g = build_graph.build(self.repo)
        return graph, g, {n['id']: n for n in graph['nodes']}

    def test_modules_of_another_repository_join_the_graph(self):
        graph, g, nodes = self.graph()
        self.assertEqual(g.errors, [])
        self.assertEqual(nodes['cap.n.feat']['origin'], 'libs/lib')
        owners = sorted(e['to'] for e in graph['edges']
                        if e['type'] == 'has_capability' and e['from'] == 'product.p')
        self.assertEqual(owners, ['cap.m.integrity', 'cap.n.feat'])
        anchors = [e['from'] for e in graph['edges'] if e['type'] == 'implements' and e['to'] == 'n.feat.001']
        self.assertEqual(anchors, ['artifact:libs/lib/n/models/x.py::X.run'])
        self.assertEqual(nodes['source:libs/lib']['type'], 'source')
        code, out = run(['composition', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        self.assertIn('libs/lib', out)
        self.assertIn('external', out)

    def test_parameters_are_filled_per_product(self):
        graph, g, nodes = self.graph()
        self.assertEqual(g.errors, [])
        self.assertEqual(nodes['n.admin_group']['type'], 'parameter')
        sets = [(e['from'], e['to'], e['value']) for e in graph['edges'] if e['type'] == 'sets']
        self.assertEqual(sets, [('product.p', 'n.admin_group', 'Office-Admin')])
        self.assertIn('**Office-Admin**', nodes['n.feat.001']['statement_filled'])
        self.assertIn('**30**', nodes['n.feat.002']['statement_filled'])   # the default
        self.assertIn('{admin_group}', nodes['n.feat.001']['statement'])   # the spec keeps it

    def test_wrong_or_unknown_parameter_values_are_errors(self):
        self.write('openspec/composition.yml', (COMPOSITION % '').replace(
            'n.admin_group: Office-Admin', 'n.max_days: "ten"\n  n.nothing: 1'))
        _graph, g, _nodes = self.graph()
        self.assertTrue(any('n.max_days' in e and 'number' in e for e in g.errors), g.errors)
        self.assertTrue(any('n.nothing is declared by no module' in e for e in g.errors), g.errors)

    def test_not_applicable_requirement(self):
        self.write('openspec/composition.yml', COMPOSITION % textwrap.indent(textwrap.dedent('''\
            not_applicable:
              - id: n.feat.002
                reason: Credits never expire here.'''), '    '))
        graph, g, nodes = self.graph()
        self.assertEqual(g.errors, [])
        self.assertEqual(nodes['n.feat.002']['not_applicable'], {'product.p': 'Credits never expire here.'})
        self.assertIn(('product.p', 'n.feat.002'),
                      [(e['from'], e['to']) for e in graph['edges'] if e['type'] == 'excludes'])
        # a journey of the product meeting it is an error
        self.write('openspec/journeys/order.md', FILES['openspec/journeys/order.md'].replace(
            'role: role.client\n', 'role: role.client\nproduct: product.p\n').replace(
            'requirements: [m.integrity.001]', 'requirements: [m.integrity.001, n.feat.002]'))
        _graph, g, _nodes = self.graph()
        self.assertTrue(any('n.feat.002, not applicable in product.p' in e for e in g.errors), g.errors)

    def test_not_applicable_capability_leaves_the_product(self):
        self.write('openspec/composition.yml', COMPOSITION % textwrap.indent(textwrap.dedent('''\
            not_applicable:
              - id: cap.n.feat'''), '    '))
        graph, g, nodes = self.graph()
        self.assertTrue(any('cap.n.feat without a reason' in e for e in g.errors), g.errors)
        self.assertNotIn(('product.p', 'cap.n.feat'),
                         [(e['from'], e['to']) for e in graph['edges'] if e['type'] == 'has_capability'])
        self.assertIn('product.p', nodes['n.feat.001']['not_applicable'])

    def test_not_applicable_of_another_module_or_unknown(self):
        self.write('openspec/composition.yml', COMPOSITION % textwrap.indent(textwrap.dedent('''\
            not_applicable:
              - id: m.integrity.001
                reason: x
              - id: n.feat.404
                reason: x'''), '    '))
        _graph, g, _nodes = self.graph()
        self.assertTrue(any('m.integrity.001 is not of module n' in e for e in g.errors), g.errors)
        self.assertTrue(any('n.feat.404 is no capability or requirement' in e for e in g.errors), g.errors)

    def test_missing_source_is_reported(self):
        self.write('openspec/composition.yml', (COMPOSITION % '').replace('libs/lib', 'libs/gone'))
        _graph, g, _nodes = self.graph()
        self.assertTrue(any('libs/gone' in e for e in g.errors + g.warnings), (g.errors, g.warnings))
        code, out = run(['composition', '--repo', self.repo])
        self.assertIn('missing', out)

    def test_submodule_pin(self):
        git(self.repo, 'init', '-q')
        git(self.repo, 'config', 'user.name', 'T')
        git(self.repo, 'config', 'user.email', 't@x.fr')
        sha = 'a' * 40
        git(self.repo, 'update-index', '--add', '--cacheinfo', '160000,%s,libs/lib' % sha)
        git(self.repo, 'commit', '-q', '-m', 'pin')
        self.write('.gitmodules', '[submodule "lib"]\n\tpath = libs/lib\n\turl = https://example.org/lib.git\n')
        self.assertEqual(cp.pin(self.repo, 'libs/lib'), {'commit': sha, 'url': 'https://example.org/lib.git'})
        self.assertEqual(cp.pin(self.repo, 'openspec'), {})
        code, out = run(['composition', '--json', '--repo', self.repo])
        self.assertEqual(json.loads(out)['sources']['libs/lib']['pin']['commit'], sha)

    def test_check_spec_reads_the_parameters(self):
        path = os.path.join(self.repo, 'libs/lib/openspec/specs/n/feat/spec.md')
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.replace('- Parameters: `n.max_days`\n', '').replace(
                '- Parameters: `n.admin_group`', '- Parameters: `n.admin_group`, `n.unknown`'))
        root = os.path.join(self.repo, 'libs/lib')
        with cp.using(sl.Project(root, root)) as project:
            project.profile = 'odoo'
            idx = extract_specs.anchor_index(root, [path])
            _reqs, errors, _warnings = extract_specs.check_spec(root, path, idx)
        self.assertTrue(any('n.unknown' in e for e in errors), errors)
        self.assertTrue(any('{max_days}' in e for e in errors), errors)


    def test_invalid_status_is_an_error_not_a_crash(self):
        path = 'openspec/specs/m/integrity/spec.md'
        self.write(path, FILES[path].replace('**confirmed**', '**great**'))
        graph, g, nodes = self.graph()
        self.assertTrue(any('m.integrity.001 status **great** is not one of confirmed' in e for e in g.errors), g.errors)
        self.assertIsNone(graph['index']['requirements']['m.integrity.001']['status'])

    def test_a_moved_unit_leaves_the_product_its_spec_still_names(self):
        # the spec says `product: product.p` (older form); a product now lists m
        os.remove(os.path.join(self.repo, 'openspec/composition.yml'))
        self.write('openspec/products/lite.md',
                   '---\nid: product.lite\ntype: product\ntitle: Lite\nmodules: [m]\n---\n# Lite\n')
        graph, g, _nodes = self.graph()
        owners = sorted(e['from'] for e in graph['edges']
                        if e['type'] == 'has_capability' and e['to'] == 'cap.m.integrity')
        self.assertEqual(owners, ['product.lite'])


    def test_a_journey_played_by_a_scenario(self):
        path = 'openspec/journeys/order.md'
        self.write(path, FILES[path].replace('role: role.client\n',
                                             'role: role.client\nplayed_by: e2e/order.js\n'))
        _graph, g, _nodes = self.graph()
        self.assertTrue(any('played_by e2e/order.js: no such file' in e for e in g.errors), g.errors)
        self.write('e2e/order.js', '// plays journey.order\n')
        self.write('openspec/journeys/_played.json', json.dumps({'journey.order': {
            'script': 'e2e/order.js', 'result': 'failed', 'step': 1, 'error': 'no sheet'}}))
        _graph, g, nodes = self.graph()
        self.assertEqual(nodes['journey.order']['played']['result'], 'failed')
        self.assertTrue(any('failed when played at step 1: no sheet' in w for w in g.warnings), g.warnings)


if __name__ == '__main__':
    unittest.main()
