"""Graph build and queries on a miniature repository (needs PyYAML)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
from graph_query import GraphView  # noqa: E402

FILES = {
    'm/__manifest__.py': "{'name': 'm', 'depends': []}",
    'm/models/o.py': textwrap.dedent('''\
        from odoo import api, models


        class Offer(models.Model):
            _name = 'x.offer'

            @api.constrains('qty')
            def _check_qty(self):
                pass
        '''),
    'm/tests/test_o.py': textwrap.dedent('''\
        class TestO:
            def test_neg(self):
                self.env['x.offer']._check_qty()
        '''),
    'openspec/product.md': '---\nid: product.p\ntitle: P\n---\n# P\n\n## Vision\n\nVision.\n',
    'openspec/roles.yml': '- id: role.client\n  title: Client\n',
    'openspec/specs/m/integrity/spec.md': textwrap.dedent('''\
        ---
        id: cap.m.integrity
        module: m
        product: product.p
        title: Constraints
        ---
        # Constraints

        ## Purpose

        Constraints.

        ## Requirements

        ### Requirement: Positive quantity
        `m.integrity.001` · **confirmed** · constraints

        The system SHALL refuse a negative quantity.

        - Code: `models/o.py::Offer._check_qty`
        - Tests: `tests/test_o.py::TestO.test_neg`
        - Roles: `role.client`

        #### Scenario: negative
        - **WHEN** qty = -1
        - **THEN** an error is raised
        '''),
    'openspec/journeys/order.md': textwrap.dedent('''\
        ---
        id: journey.order
        title: Order
        role: role.client
        capabilities: [cap.m.integrity]
        steps:
          - text: Enter the quantity.
            requirements: [m.integrity.001]
        ---
        # Order
        '''),
}


class TestGraph(unittest.TestCase):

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

    def write(self, path, text):
        with open(os.path.join(self.repo, path), 'w', encoding='utf-8') as fh:
            fh.write(text)

    def test_valid_graph_and_impact(self):
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        types = {n['id']: n['type'] for n in graph['nodes']}
        self.assertEqual(types['m.integrity.001'], 'requirement')
        self.assertEqual(types['m.integrity.001#1'], 'scenario')
        self.assertEqual(types['artifact:m/models/o.py::Offer._check_qty'], 'artifact')
        view = GraphView(graph)
        impact = view.impact(['m/models/o.py::Offer._check_qty'])
        self.assertEqual(list(impact['requirements']), ['m.integrity.001'])
        self.assertEqual(list(impact['journeys']), ['journey.order'])
        self.assertEqual(impact['roles'], ['role.client'])

    def _set_roles_line(self, line):
        path = 'openspec/specs/m/integrity/spec.md'
        text = open(os.path.join(self.repo, path), encoding='utf-8').read()
        self.write(path, text.replace('- Roles: `role.client`', line))

    def test_a_graph_committed_another_day_is_not_stale(self):
        """The date of the graph is that of the last commit on the specs, which the commit that holds it changes."""
        graph = os.path.join(self.tmp.name, 'openspec', 'graph.json')

        def check():
            with contextlib.redirect_stdout(io.StringIO()):
                return build_graph.main(['--repo', self.tmp.name, '--check', '--quiet'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_graph.main(['--repo', self.tmp.name, '--quiet']), 0)
        with open(graph, encoding='utf-8') as fh:
            data = json.load(fh)
        for change, code in (({'source_date': '2020-01-01'}, 0), ({'version': 'x'}, 1)):
            with open(graph, 'w', encoding='utf-8') as fh:
                fh.write(json.dumps(dict(data, **change), ensure_ascii=False, indent=1) + '\n')
            self.assertEqual(check(), code)

    def test_bare_role_ids_are_read(self):
        # `bundle --emit` wrote Roles lines without backticks before 0.7.1.
        self._set_roles_line('- Roles: role.client')
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        concerns = [e for e in graph['edges'] if e['type'] == 'concerns']
        self.assertEqual([(e['from'], e['to']) for e in concerns],
                         [('m.integrity.001', 'role.client')])

    def test_roles_line_without_id_is_a_warning(self):
        self._set_roles_line('- Roles: client, admin')
        graph, g = build_graph.build(self.repo)
        self.assertFalse([e for e in graph['edges'] if e['type'] == 'concerns'])
        self.assertTrue(any('names no role id' in w for w in g.warnings), g.warnings)

    def test_emitted_roles_are_quoted(self):
        import pipeline
        answer = {'title': 'C', 'requirements': [
            {'name': 'R', 'shall': 'do it', 'roles': ['client', 'role.ghost']}]}
        mapping = {'unit': 'm', 'cap': 'c', 'anchors': {}, 'product': 'product.p'}
        text = pipeline.emit_one(answer, mapping, {'role.client'})
        text = text[0] if isinstance(text, tuple) else text
        self.assertIn('- Roles: `role.client`', text)
        self.assertNotIn('role.ghost', text)

    def test_emitted_stated_line_names_a_code_anchor(self):
        import pipeline
        answer = {'title': 'C', 'requirements': [
            {'name': 'R', 'shall': 'do it', 'code': [1], 'stated': [1, 'qty < 0']},
            {'name': 'S', 'shall': 'do it', 'code': [1], 'stated': [2, 'qty < 0']},
            {'name': 'T', 'shall': 'do it', 'code': [1]}]}
        mapping = {'unit': 'm', 'cap': 'c', 'anchors': {'1': 'a.py::f', '2': 'a.py::g'}, 'product': 'product.p'}
        text = pipeline.emit_one(answer, mapping, set())[0]
        self.assertIn('- Code: `a.py::f`\n- Stated: `a.py::f` · `qty < 0`', text)
        self.assertEqual(text.count('- Stated:'), 1, 'a symbol not among its Code anchors is dropped')

    def test_unknown_link_target_is_an_error(self):
        path = 'openspec/journeys/order.md'
        text = open(os.path.join(self.repo, path), encoding='utf-8').read()
        self.write(path, text.replace('[m.integrity.001]', '[m.integrity.002]'))
        _graph, g = build_graph.build(self.repo)
        self.assertTrue(any('unknown to m.integrity.002' in e for e in g.errors), g.errors)

    def test_vanished_anchor_is_an_error_or_obsolete(self):
        self.write('m/models/o.py', 'from odoo import models\n')
        _graph, g = build_graph.build(self.repo)
        self.assertTrue(any('no longer resolve' in e for e in g.errors))
        graph, g = build_graph.build(self.repo, allow_obsolete=True)
        node = next(n for n in graph['nodes'] if n['id'] == 'm.integrity.001')
        self.assertEqual(node['conformance'], 'obsolete')

    def test_empty_capability_is_an_error(self):
        self.write('openspec/specs/m/integrity/spec.md',
                   '---\nid: cap.m.integrity\nmodule: m\n---\n# C\n\n## Purpose\n\n## Requirements\n')
        _graph, g = build_graph.build(self.repo)
        self.assertTrue(any('has no requirement' in e for e in g.errors))


if __name__ == '__main__':
    unittest.main()


class TestCheckFrontMatter(unittest.TestCase):

    def test_invalid_yaml_is_an_error(self):
        import extract_specs
        import spec_lib
        with tempfile.TemporaryDirectory() as repo:
            path = os.path.join(repo, 'openspec', 'specs', 'm', 'c', 'spec.md')
            os.makedirs(os.path.dirname(path))
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write('---\nid: cap.m.c\ndescription: a: b\n---\n# C\n\n## Purpose\n\n## Requirements\n')
            spec_lib.configure(repo)
            _reqs, errors, _warn = extract_specs.check_spec(repo, path, {})
        self.assertTrue(any('invalid YAML' in e for e in errors), errors)
