"""The indicators of a product: their format, the measures computed from git,
and their edit from the CLI."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import edit  # noqa: E402
import indicators as ind  # noqa: E402
from test_graph import FILES  # noqa: E402
from test_journeys import run  # noqa: E402

PRODUCT = """---
id: product.p
title: P
indicators:
  - id: validated
    title: "Requirements validated"
    objective: 1
    measure: validated
    target: ">= 90"
  - id: orders
    title: "Orders a day"
    objective: 2
    measure: manual
    unit: "orders"
    target: ">= 50"
---
# P

## Vision

Vision.

## Objectives

- A product owner agrees on every requirement.
- Clients order online.
"""


def good(**over):
    item = {'id': 'validated', 'title': 'Requirements validated', 'objective': 1,
            'measure': 'validated', 'target': '>= 90'}
    item.update(over)
    return item


class TestFormat(unittest.TestCase):

    def test_target(self):
        self.assertEqual(ind.parse_target('>= 90'), ('>=', 90.0))
        self.assertEqual(ind.parse_target('<=3'), ('<=', 3.0))
        self.assertEqual(ind.parse_target(' > 2.5 % '), ('>', 2.5))
        for bad in ('90', 'about 90', '>= ', '=> 3', None):
            with self.assertRaises(ValueError):
                ind.parse_target(bad)

    def test_met(self):
        self.assertTrue(ind.met(90, '>= 90'))
        self.assertFalse(ind.met(89.9, '>= 90'))
        self.assertTrue(ind.met(0, '<= 0'))
        self.assertFalse(ind.met(1, '< 1'))
        self.assertIsNone(ind.met(None, '>= 90'))

    def test_check(self):
        self.assertEqual(ind.check([], 2), [])
        self.assertEqual(ind.check([good(), good(id='orders', measure='manual', objective=2)], 2), [])
        errors = ind.check([good(id='Bad id'), good(title=''), good(measure='speed'), good(objective=3),
                            good(objective=True), good(target='lots'), good(colour='red')], 2)
        text = '\n'.join(errors)
        for part in ('lowercase', 'a title says', "measure 'speed'", 'objective 3', 'objective True',
                     "target 'lots'", 'unknown key colour'):
            self.assertIn(part, text)
        self.assertIn('two indicators', '\n'.join(ind.check([good(), good()], 1)))
        self.assertTrue(ind.check({'id': 'x'}, 1))

    def test_a_count_over_nothing_is_not_measured(self):
        for kind in ('validated', 'to_review', 'proposed', 'suspect'):
            self.assertIsNone(ind.measure(kind, [], []), kind)
        self.assertIsNone(ind.measure('journeys_passed', [{'status': 'confirmed'}], []))
        self.assertEqual(ind.measure('suspect', [{'status': 'confirmed'}], []), 0.0, 'a real zero stays zero')

    def test_unmeasured(self):
        self.assertEqual(ind.unmeasured([good()], 3), [2, 3])
        self.assertEqual(ind.unmeasured([], 0), [])

    def test_yaml_round_trip(self):
        items = [good(), good(id='orders', title='Orders: a day', measure='manual', unit='orders', objective=2)]
        text = '---\n' + '\n'.join(ind.to_yaml(items)) + '\n---\n'
        import spec_lib as sl
        self.assertEqual(sl.load_yaml(text.strip('-\n')), {'indicators': items})
        self.assertEqual(ind.to_yaml([]), ['indicators: []'])


class TestGraphAndEdit(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        files = dict(FILES)
        files['openspec/product.md'] = PRODUCT
        for path, text in files.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)
        subprocess.run(['git', '-C', self.repo, 'init', '-q', '-b', 'main'], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self):
        with open(os.path.join(self.repo, 'openspec/product.md'), encoding='utf-8') as fh:
            return fh.read()

    def graph(self):
        code, out = run(['graph', '--repo', self.repo])
        if code:
            return code, out, None
        with open(os.path.join(self.repo, 'openspec/graph.json'), encoding='utf-8') as fh:
            graph = json.load(fh)
        return code, out, next(n for n in graph['nodes'] if n['id'] == 'product.p')

    def test_measured_from_git(self):
        code, out, product = self.graph()
        self.assertEqual(code, 0, out)
        validated, orders = product['indicators']
        self.assertEqual((validated['value'], validated['met'], validated['unit'], validated['computed_by']),
                         (0.0, False, '%', 'git'))
        self.assertIn('product.p: Requirements validated is 0%, target >= 90', out)
        self.assertEqual((orders['computed_by'], orders['unit']), ('manual', 'orders'))
        self.assertNotIn('value', orders)
        self.assertNotIn('measured by no indicator', out)
        code, out = run(['validate', 'product.p', 'm.integrity.001', '--status', 'validated', '--by', 'Ann',
                         '--repo', self.repo])
        self.assertEqual(code, 0, out)
        code, out, product = self.graph()
        self.assertEqual((product['indicators'][0]['value'], product['indicators'][0]['met']), (100.0, True))
        self.assertNotIn('Requirements validated is', out)

    def test_bad_indicator_is_an_error(self):
        with open(os.path.join(self.repo, 'openspec/product.md'), 'w', encoding='utf-8') as fh:
            fh.write(PRODUCT.replace('objective: 2', 'objective: 5'))
        code, out, _p = self.graph()
        self.assertEqual(code, 1)
        self.assertIn('orders: objective 5 is not the number of one of the 2 objectives', out)

    def test_unmeasured_objective_warns(self):
        with open(os.path.join(self.repo, 'openspec/product.md'), 'w', encoding='utf-8') as fh:
            fh.write(PRODUCT.replace('- Clients order online.', '- Clients order online.\n- Orders ship fast.'))
        code, out, _p = self.graph()
        self.assertEqual(code, 0, out)
        self.assertIn('product.p: objective 3 measured by no indicator', out)

    def test_edit_from_the_cli(self):
        items = [good(target='>= 80'), good(id='review', title='Reviews waiting', measure='to_review',
                                            objective=1, target='<= 0')]
        code, out = run(['edit', 'product', 'product.p', '--indicators-json', json.dumps(items),
                         '--repo', self.repo])
        self.assertEqual(code, 0, out)
        text = self.read()
        self.assertIn('    target: ">= 80"\n  - id: review\n', text)
        self.assertNotIn('Orders a day', text)
        self.assertTrue(text.endswith('- Clients order online.\n'))
        code, out, product = self.graph()
        self.assertEqual(code, 0, out)
        self.assertIn('objective 2 measured by no indicator', out)
        # refused, nothing written: a bad indicator, or objectives that leave one without its objective
        before = text
        self.assertEqual(run(['edit', 'product', 'product.p', '--indicators-json', '[{"id": "x"}]',
                              '--repo', self.repo])[0], 1)
        self.assertEqual(run(['edit', 'product', 'product.p', '--indicators-json', 'nope', '--repo', self.repo])[0], 1)
        code, out = run(['edit', 'product', 'product.p', '--indicators-json', json.dumps([good(objective=2)]),
                         '--objectives', 'Only one.', '--repo', self.repo])
        self.assertEqual(code, 1, out)
        with open(os.path.join(self.repo, 'openspec/product.md'), 'w', encoding='utf-8') as fh:
            fh.write(PRODUCT)
        code, out = run(['edit', 'product', 'product.p', '--objectives', 'Only one.', '--repo', self.repo])
        self.assertEqual(code, 1, out)
        self.assertIn('would no longer match the objectives', out)
        self.assertEqual(self.read(), PRODUCT)
        self.assertNotEqual(before, PRODUCT)

    def test_journeys_serve_objectives(self):
        path = os.path.join(self.repo, 'openspec/journeys/order.md')
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.replace('role: role.client\n', 'role: role.client\nproduct: product.p\n'))
        code, out = run(['edit', 'journey', 'journey.order', '--objectives', '2', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        with open(path, encoding='utf-8') as fh:
            self.assertIn('objectives: [2]', fh.read())
        code, out, _p = self.graph()
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.repo, 'openspec/graph.json'), encoding='utf-8') as fh:
            journey = next(n for n in json.load(fh)['nodes'] if n['id'] == 'journey.order')
        self.assertEqual(journey['objectives'], [2])
        # no objective 3; objectives that would leave the journey without its objective
        code, out = run(['edit', 'journey', 'journey.order', '--objectives', '3', '--repo', self.repo])
        self.assertEqual(code, 1, out)
        self.assertIn('product.p has no objective 3', out)
        code, out = run(['edit', 'product', 'product.p', '--indicators-json', json.dumps([good()]),
                         '--objectives', 'Only one.', '--repo', self.repo])
        self.assertEqual(code, 1, out)
        self.assertIn('journey.order would serve an objective the product no longer has', out)
        # by hand: the graph refuses it
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.replace('objectives: [2]', 'objectives: [5]'))
        code, out, _p = self.graph()
        self.assertEqual(code, 1)
        self.assertIn('objectives [5]: numbers of the 2 objectives of product.p', out)

    def test_set_front_matter_block_added(self):
        text = '---\nid: product.p\ntitle: P\n---\n# P\n'
        out = edit.set_front_matter(text, 'indicators', None, block=ind.to_yaml([good()]))
        self.assertIn('title: P\nindicators:\n  - id: validated\n', out)
        self.assertTrue(out.endswith('---\n# P\n'))


if __name__ == '__main__':
    unittest.main()
