"""Proofs bound to the code and wording they checked (cap.review.proofs)."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import proofs  # noqa: E402
import spec_lib as sl  # noqa: E402

CODE = textwrap.dedent('''\
    from odoo import api, models


    class Offer(models.Model):
        _name = 'x.offer'

        @api.constrains('qty')
        def _check_qty(self):
            return self.qty >= 0

        @api.constrains('price')
        def _check_price(self):
            return self.price >= 0
    ''')

REQ = '''\
### Requirement: {title}
`m.integrity.{n}` · **{status}** · constraints

The system SHALL {shall}.

- Code: `models/o.py::Offer.{method}`
{tests}- Roles: `role.client`

#### Scenario: {title}
- **WHEN** a negative value is entered
- **THEN** an error is raised
'''

FILES = {
    'm/__manifest__.py': "{'name': 'm', 'depends': []}",
    'm/models/o.py': CODE,
    'm/tests/test_o.py': textwrap.dedent('''\
        class TestO:
            def test_neg(self):
                with self.assertRaises(Exception):
                    self.env['x.offer'].create({'qty': -1})

            def test_price(self):
                self.env['x.offer']._check_price()
        '''),
    'openspec/product.md': textwrap.dedent('''\
        ---
        id: product.p
        title: P
        indicators:
          - id: played
            title: "Journeys passed"
            objective: 1
            measure: journeys_passed
            target: ">= 100"
          - id: stale
            title: "Stale proofs"
            objective: 1
            measure: stale
            target: "= 0"
          - id: proved
            title: "Requirements proved"
            objective: 1
            measure: proved
            target: ">= 90"
        ---
        # P

        ## Vision

        Vision.

        ## Objectives

        - Orders are right.
        '''),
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

        ''') + REQ.format(title='Positive quantity', n='001', status='confirmed', shall='refuse a negative quantity',
                          method='_check_qty', tests='- Tests: `tests/test_o.py::TestO.test_neg`\n')
    + '\n' + REQ.format(title='Positive price', n='002', status='confirmed', shall='refuse a negative price',
                        method='_check_price', tests='- Tests: `tests/test_o.py::TestO.test_price`\n'),
    'openspec/journeys/order.md': textwrap.dedent('''\
        ---
        id: journey.order
        title: Order
        role: role.client
        product: product.p
        objectives: [1]
        played_by: e2e/order.js
        capabilities: [cap.m.integrity]
        steps:
          - text: Enter the quantity.
            requirements: [m.integrity.001]
        ---
        # Order
        '''),
    'e2e/order.js': '// plays journey.order\n',
}

JUNIT = textwrap.dedent('''\
    <testsuite>
    <testcase classname="m.tests.test_o.TestO" name="test_neg"/>
    <testcase classname="m.tests.test_o.TestO" name="test_price"><failure message="negative"/></testcase>
    </testsuite>
    ''')


class ProofsTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        for path, text in FILES.items():
            self.write(path, text)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def replace(self, path, old, new):
        full = os.path.join(self.repo, path)
        with open(full, encoding='utf-8') as fh:
            text = fh.read()
        self.assertIn(old, text)
        self.write(path, text.replace(old, new))

    def build(self):
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        return graph, g, {n['id']: n for n in graph['nodes']}

    def indicator(self, nodes, ind_id):
        return next(i for i in nodes['product.p']['indicators'] if i['id'] == ind_id)['value']

    def cli(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = proofs.main(['--repo', self.repo] + list(argv))
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def play(self, result='passed', prints=True):
        run = {'journey': 'journey.order', 'script': 'e2e/order.js', 'result': result,
               'step': 1, 'error': '', 'date': '2026-12-10T22:00:00Z'}
        if prints:
            run['code'] = json.loads(self.cli('print', 'journey.order', '--json'))['journey.order']
        self.write('openspec/journeys/_played.json', json.dumps({'journey.order': run}))

    def test_the_fingerprint_follows_the_code(self):
        _graph, g, _nodes = self.build()
        first = g.prints['m.integrity.001']
        self.assertRegex(first, r'^[0-9a-f]{12}$')
        self.assertNotEqual(first, g.prints['m.integrity.002'])
        self.replace('m/models/o.py', 'return self.qty >= 0', 'return  self.qty>=0 ')
        _graph, g, _nodes = self.build()
        self.assertEqual(g.prints['m.integrity.001'], first, 'spaces ignored')
        self.replace('m/models/o.py', 'return  self.qty>=0 ', 'return self.qty > 0')
        _graph, g, _nodes = self.build()
        self.assertNotEqual(g.prints['m.integrity.001'], first, 'the body changed')
        # an anchor that no longer resolves is counted as absent, not skipped
        sym = sl.Symbol(key='a::f', path='nowhere.py', name='f', kind='function', start=1, end=1)
        self.assertNotEqual(proofs.code_print(self.repo, [('a::f', None)]), proofs.code_print(self.repo, []))
        self.assertEqual(proofs.code_print(self.repo, [('a::f', sym)]),
                         proofs.code_print(self.repo, [('a::f', sym)]))

    def test_a_journey_played_on_other_code(self):
        self.play()
        _graph, g, nodes = self.build()
        self.assertEqual(nodes['journey.order']['played_on'], 'current')
        self.assertEqual(self.indicator(nodes, 'played'), 100.0)
        self.replace('m/models/o.py', 'return self.qty >= 0', 'return self.qty > 0')
        _graph, g, nodes = self.build()
        self.assertEqual(nodes['journey.order']['played_on'], 'other code')
        self.assertEqual(nodes['journey.order']['played_changed'], ['m.integrity.001'])
        self.assertTrue(any('journey.order: played on other code (passed on 2026-12-10): changed since: '
                            'm.integrity.001' in w for w in g.warnings), g.warnings)
        self.assertEqual(self.indicator(nodes, 'played'), 0.0)

    def test_a_journey_meeting_a_requirement_it_did_not_meet_then(self):
        self.play()
        self.replace('openspec/journeys/order.md', 'requirements: [m.integrity.001]',
                     'requirements: [m.integrity.001, m.integrity.002]')
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['journey.order']['played_changed'], ['m.integrity.002'])

    def test_a_run_without_fingerprints_is_read_as_it_is(self):
        self.play(prints=False)
        self.replace('m/models/o.py', 'return self.qty >= 0', 'return self.qty > 0')
        _graph, g, nodes = self.build()
        self.assertEqual(nodes['journey.order']['played_on'], 'unbound')
        self.assertEqual(self.indicator(nodes, 'played'), 100.0)
        self.assertFalse([w for w in g.warnings if 'other code' in w], g.warnings)

    def test_a_test_run_is_recorded(self):
        self.write('results.xml', JUNIT)
        out = self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        self.assertIn('2 requirements proved by the run (1 failed), 0 left', out)
        entries = {e['requirement']: e for e in proofs.load(sl.PROJECT)}
        _graph, g, nodes = self.build()
        self.assertEqual(entries['m.integrity.001']['result'], 'passed')
        self.assertEqual(entries['m.integrity.001']['tests'], ['m/tests/test_o.py::TestO.test_neg'])
        self.assertEqual(entries['m.integrity.001']['code'], g.prints['m.integrity.001'])
        self.assertEqual(entries['m.integrity.001']['wording'], g.wordings['m.integrity.001'])
        self.assertEqual(entries['m.integrity.001']['date'], date.today())
        self.assertEqual(entries['m.integrity.002']['result'], 'failed')
        self.assertEqual(nodes['m.integrity.001']['proof']['state'], 'current')
        self.assertTrue(any('m.integrity.002: its tests failed on' in w for w in g.warnings), g.warnings)
        self.assertEqual(self.indicator(nodes, 'stale'), 0.0)

    def test_a_requirement_some_tests_of_which_did_not_run_is_left(self):
        self.write('results.xml', JUNIT.replace('<testcase classname="m.tests.test_o.TestO" name="test_neg"/>\n', ''))
        out = self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        self.assertIn('1 requirements proved by the run (1 failed), 1 left', out)
        self.assertEqual([e['requirement'] for e in proofs.load(sl.PROJECT)], ['m.integrity.002'])

    def test_a_proof_goes_stale_when_the_code_changes(self):
        self.write('results.xml', JUNIT)
        self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        self.replace('m/models/o.py', 'return self.qty >= 0', 'return self.qty > 0')
        _graph, g, nodes = self.build()
        proof = nodes['m.integrity.001']['proof']
        self.assertEqual((proof['state'], proof['changed']), ('stale', ['code']))
        self.assertTrue(any(w.startswith('m.integrity.001: passed on %s, its code changed since'
                                         % date.today().isoformat()) for w in g.warnings), g.warnings)
        self.assertEqual(self.indicator(nodes, 'stale'), 1.0)
        self.assertIn('stale   passed', self.cli('list'))

    def test_a_proof_goes_stale_when_the_requirement_is_reworded(self):
        self.write('results.xml', JUNIT)
        self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        self.replace('openspec/specs/m/integrity/spec.md', 'refuse a negative quantity',
                     'refuse a quantity below zero')
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.001']['proof']['changed'], ['wording'])
        self.assertEqual(nodes['m.integrity.002']['proof']['state'], 'current')

    def test_an_entry_for_no_requirement_is_a_warning(self):
        self.write('openspec/proofs.yml', '- requirement: m.integrity.009\n  result: passed\n')
        _graph, g, _nodes = self.build()
        self.assertIn('openspec/proofs.yml: m.integrity.009 is no requirement (removed or renamed?)', g.warnings)

    def test_prove_records_the_linked_tests(self):
        self.replace('openspec/specs/m/integrity/spec.md',
                     '`m.integrity.001` · **confirmed**', '`m.integrity.001` · **assumed**')
        self.replace('openspec/specs/m/integrity/spec.md', '- Tests: `tests/test_o.py::TestO.test_neg`\n', '')
        self.write('answer.json', json.dumps({'tests': {'m.integrity.001': ['m/tests/test_o.py::TestO.test_neg']}}))
        import prove
        env = {'SPEC_LLM_PROVIDER': 'cmd', 'SPEC_LLM_CMD': 'cat %s' % os.path.join(self.repo, 'answer.json')}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()) as out:
            code = prove.main(['--repo', self.repo])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn('1 requirements proven in 1 capabilities', out.getvalue())
        entries = {e['requirement']: e for e in proofs.load(sl.PROJECT)}
        self.assertEqual(entries['m.integrity.001']['result'], 'linked')
        self.assertEqual(entries['m.integrity.001']['tests'], ['m/tests/test_o.py::TestO.test_neg'])
        _graph, g, nodes = self.build()
        self.assertEqual(entries['m.integrity.001']['code'], g.prints['m.integrity.001'])
        self.assertEqual(nodes['m.integrity.001']['proof']['state'], 'current')

    def untest(self, n='002'):
        test = {'001': 'test_neg', '002': 'test_price'}[n]
        self.replace('openspec/specs/m/integrity/spec.md', '- Tests: `tests/test_o.py::TestO.%s`\n' % test, '')

    def test_each_requirement_gets_the_level_of_its_strongest_proof(self):
        _graph, _g, nodes = self.build()
        self.assertEqual([nodes[r]['proof_level'] for r in ('m.integrity.001', 'm.integrity.002')],
                         ['tested', 'tested'], 'tests linked, no run recorded: read as they are')
        self.untest('002')
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.002']['proof_level'], 'anchored')
        self.replace('openspec/specs/m/integrity/spec.md', '- Code: `models/o.py::Offer._check_price`\n',
                     '- Code: `models/o.py::Offer._check_price`\n'
                     '- Stated: `models/o.py::Offer._check_price` · `self.price >= 0`\n')
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.002']['proof_level'], 'stated')
        self.write('results.xml', JUNIT)
        self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.001']['proof_level'], 'passed')
        self.play()
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.001']['proof_level'], 'played')
        self.replace('m/models/o.py', 'return self.qty >= 0', 'return self.qty > 0')
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.001']['proof_level'], 'anchored',
                         'the run and the journey were on other code')

    def test_a_failed_run_is_no_proof(self):
        self.write('results.xml', JUNIT)
        self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['m.integrity.002']['proof_level'], 'anchored')

    def test_the_requirements_under_a_level_are_listed(self):
        import graph_query
        self.untest('002')
        with contextlib.redirect_stdout(io.StringIO()):
            build_graph.main(['--repo', self.repo])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            graph_query.main(['--repo', self.repo, '--json', 'levels', '--below', 'tested'])
        got = json.loads(out.getvalue())
        self.assertEqual(got['levels'], {'none': 0, 'anchored': 1, 'stated': 0, 'tested': 1, 'passed': 0, 'played': 0})
        self.assertEqual([r['id'] for r in got['requirements']], ['m.integrity.002'])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            graph_query.main(['--repo', self.repo, 'levels', '--below', 'tested'])
        self.assertIn('anchored m.integrity.002  Positive price', out.getvalue())
        import mcp_server
        self.assertEqual(mcp_server.SpecReader(sl.PROJECT).requirement('m.integrity.001')['proof_level'],
                         'tested', 'an agent asking for a requirement gets its level')

    def test_a_product_measures_how_strongly_it_is_proved(self):
        self.untest('002')
        _graph, _g, nodes = self.build()
        self.assertEqual(nodes['product.p']['proof_levels'],
                         {'none': 0, 'anchored': 1, 'stated': 0, 'tested': 1, 'passed': 0, 'played': 0})
        self.assertEqual(self.indicator(nodes, 'proved'), 50.0)
        import indicators
        self.assertIsNone(indicators.measure('proved', [], []), 'no requirement: unmeasured')

    def test_how_a_requirement_is_proved_is_said_where_it_is_read(self):
        self.write('results.xml', JUNIT)
        self.cli('stamp', '--results', os.path.join(self.repo, 'results.xml'))
        self.replace('m/models/o.py', 'return self.qty >= 0', 'return self.qty > 0')
        graph, _g, nodes = self.build()
        day = date.today().isoformat()
        stale = 'code anchored, no test; the proof of %s no longer holds: its code changed' % day
        self.assertEqual(proofs.says(nodes['m.integrity.001']), stale)
        self.assertEqual(proofs.says(nodes['m.integrity.002']),
                         'code anchored, no test; its tests failed on %s' % day)
        self.assertEqual(proofs.counts(nodes['product.p']['proof_levels']), 'anchored 2')
        import docs_publish
        page = docs_publish.capability_page(graph, 'product.p', 'cap.m.integrity', 'abc')
        self.assertIn('proof: %s' % stale, page)
        self.assertIn('How its requirements are proved</h2><p>anchored 2</p>',
                      docs_publish.product_page(graph, 'product.p', 'abc'))
        import render_views
        from graph_query import GraphView
        view = GraphView(graph)
        view.forge = 'none'
        cap = '\n'.join(render_views.render_capability(view, view.nodes['cap.m.integrity']))
        self.assertIn('| Proof |', cap)
        self.assertIn('Proof: %s.' % stale, cap)
        import lsp
        with contextlib.redirect_stdout(io.StringIO()):
            build_graph.main(['--repo', self.repo])        # the editor reads graph.json
        index = lsp.SpecIndex(sl.PROJECT)
        self.assertIn('_proof: %s_' % stale, index.describe('m.integrity.001'))

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_extension_says_the_same(self):
        graph_ts = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'editors', 'vscode', 'src', 'graph.ts')
        nodes = [{'id': 'a', 'type': 'requirement', 'proof_level': 'passed',
                  'proof': {'result': 'passed', 'date': '2026-12-11', 'state': 'current', 'changed': []}},
                 {'id': 'b', 'type': 'requirement', 'proof_level': 'anchored',
                  'proof': {'result': 'passed', 'date': '2026-12-01', 'state': 'stale', 'changed': ['code', 'wording']}},
                 {'id': 'c', 'type': 'requirement', 'proof_level': 'anchored',
                  'proof': {'result': 'failed', 'date': '2026-12-02', 'state': 'current', 'changed': []}},
                 {'id': 'd', 'type': 'requirement', 'proof_level': 'tested'}]
        script = ('import * as g from %s;\nconst nodes = %s;\n'
                  'console.log(JSON.stringify(nodes.map(n => [g.proofSays(n), g.proofWeak(n)])));'
                  % (json.dumps('file://' + os.path.abspath(graph_ts)), json.dumps(nodes)))
        # graph.ts has parameter properties: transformed, not only stripped
        out = subprocess.run(['node', '--experimental-transform-types', '--no-warnings', '--input-type=module', '-e', script],
                             capture_output=True, text=True, check=True)
        got = json.loads(out.stdout)
        self.assertEqual(got, [[proofs.says(n), n['id'] in ('b', 'c')] for n in nodes],
                         'the extension words a proof as diloom does')


class NegativeCasesTest(unittest.TestCase):

    def test_the_requirements_without_a_negative_case(self):
        """review.proofs.011"""
        def req(rid, status='confirmed', cap='cap.shop.orders'):
            return {'id': rid, 'type': 'requirement', 'title': rid, 'status': status, 'capability': cap}

        def scenario(sid, title, *steps):
            return {'id': sid, 'type': 'scenario', 'title': title,
                    'steps': [{'keyword': k, 'text': s} for k, s in steps]}
        graph = {'nodes': [
            req('shop.orders.001'), req('shop.orders.002'), req('shop.orders.003'), req('shop.orders.004'),
            req('shop.orders.005', status='proposed'), req('shop.orders.006'), req('stock.moves.001', cap='cap.stock.moves'),
            scenario('shop.orders.001#1', 'Saved', ('GIVEN', 'a cart'), ('WHEN', 'the customer orders'),
                     ('THEN', 'the order is saved')),
            scenario('shop.orders.002#1', 'Saved', ('WHEN', 'the customer orders'), ('THEN', 'the order is saved')),
            scenario('shop.orders.002#2', 'An empty cart', ('GIVEN', 'a cart'), ('WHEN', 'the customer orders'),
                     ('THEN', 'the order is refused')),
            scenario('shop.orders.003#1', 'From scratch', ('GIVEN', 'no order yet'), ('AND', 'nothing in stock'),
                     ('WHEN', 'the customer orders'), ('THEN', 'the order is saved')),
            scenario('shop.orders.004#1', 'Twice', ('WHEN', 'the customer orders'), ('THEN', 'the order is saved'),
                     ('AND', 'no second order is made')),
            scenario('shop.orders.005#1', 'Saved', ('WHEN', 'the customer orders'), ('THEN', 'it is saved')),
            scenario('stock.moves.001#1', 'Moved', ('WHEN', 'goods move'), ('THEN', 'the stock follows'))],
            'edges': [{'from': sid.split('#')[0], 'to': sid, 'type': 'has_scenario'} for sid in (
                'shop.orders.001#1', 'shop.orders.002#1', 'shop.orders.002#2', 'shop.orders.003#1',
                'shop.orders.004#1', 'shop.orders.005#1', 'stock.moves.001#1')]}
        read, listed = proofs.without_negative(graph)
        # 006 has no scenario, 005 is proposed: neither is read; a GIVEN does not make a case negative
        self.assertEqual([n['id'] for n in read], ['shop.orders.001', 'shop.orders.002', 'shop.orders.003',
                                                   'shop.orders.004', 'stock.moves.001'])
        self.assertEqual([n['id'] for n, _ in listed], ['shop.orders.001', 'shop.orders.003', 'stock.moves.001'])
        self.assertEqual([n['id'] for n, _ in proofs.without_negative(graph, 'cap.stock.moves')[1]],
                         ['stock.moves.001'])
        self.assertTrue(proofs.negative({'title': 'A stale proof', 'steps': []}))

        import graph_query
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        os.makedirs(os.path.join(tmp, 'openspec'))
        with open(os.path.join(tmp, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(graph, index={'modules': []}), fh)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            graph_query.main(['--repo', tmp, '--json', 'cases', '--capability', 'cap.shop.orders'])
        got = json.loads(out.getvalue())
        self.assertEqual(got['read'], 4)
        self.assertEqual([(r['id'], r['scenarios']) for r in got['requirements']],
                         [('shop.orders.001', ['Saved']), ('shop.orders.003', ['From scratch'])])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            graph_query.main(['--repo', tmp, 'cases'])
        self.assertTrue(out.getvalue().startswith('3 of 5 requirements with scenarios describe no refusal'))
        self.assertIn('shop.orders.003  shop.orders.003  (From scratch)', out.getvalue())


if __name__ == '__main__':
    unittest.main()
