"""The model of graph.json the VS Code extension reads (editors/vscode/src/graph.ts), driven
with node: graph.ts imports only fs and path."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
GRAPH_TS = os.path.join(ROOT, 'editors', 'vscode', 'src', 'graph.ts')
NODE = shutil.which('node')

GRAPH = {
    'nodes': [
        {'id': 'product.p', 'type': 'product', 'modules': ['sales', 'ghost']},
        {'id': 'cap.zeta.b', 'type': 'capability', 'module': 'zeta'},
        {'id': 'cap.sales.b', 'type': 'capability', 'module': 'sales'},
        {'id': 'cap.sales.a', 'type': 'capability', 'module': 'sales'},
        {'id': 'cap.loose', 'type': 'capability'},
        {'id': 'sales.a.10', 'type': 'requirement', 'source': 'openspec/specs/sales/a/spec.md:40', 'suspect': ['wrong']},
        {'id': 'sales.a.9', 'type': 'requirement', 'source': 'openspec/specs/sales/a/spec.md:20', 'suspect': []},
        {'id': 'sales.a.2', 'type': 'requirement', 'source': 'openspec/specs/sales/a/spec.md', 'suspect': True},
        {'id': 'sales.a.2#1', 'type': 'scenario'},
        {'id': 'role.clerk', 'type': 'role'},
        {'id': 'journey.sell', 'type': 'journey'},
        {'id': 'artifact:src/a.py::late', 'type': 'artifact', 'path': 'src/a.py', 'lines': [30, 40]},
        {'id': 'artifact:src/a.py::early', 'type': 'artifact', 'path': 'src/a.py', 'lines': [3, 9]},
        {'id': 'artifact:src/a.py::alone', 'type': 'artifact', 'path': 'src/a.py'},
        {'id': 'artifact:tests/test_a.py::test_a', 'type': 'artifact', 'path': 'tests/test_a.py', 'lines': [1, 4]},
        {'id': 'nowhere', 'type': 'role'},
    ],
    'edges': [
        {'from': 'cap.sales.a', 'to': 'sales.a.10', 'type': 'contains'},
        {'from': 'cap.sales.a', 'to': 'sales.a.9', 'type': 'contains'},
        {'from': 'cap.sales.a', 'to': 'sales.a.2', 'type': 'contains'},
        {'from': 'cap.sales.a', 'to': 'sales.a.2', 'type': 'contains'},
        {'from': 'artifact:src/a.py::early', 'to': 'sales.a.2', 'type': 'implements'},
        {'from': 'artifact:src/a.py::late', 'to': 'sales.a.2', 'type': 'implements'},
        {'from': 'artifact:src/a.py::late', 'to': 'sales.a.9', 'type': 'implements'},
        {'from': 'artifact:tests/test_a.py::test_a', 'to': 'sales.a.2', 'type': 'verifies'},
        {'from': 'sales.a.2', 'to': 'sales.a.2#1', 'type': 'has_scenario'},
        {'from': 'sales.a.2', 'to': 'role.clerk', 'type': 'concerns'},
        {'from': 'journey.sell', 'to': 'role.clerk', 'type': 'performed_by'},
        {'from': 'journey.sell', 'to': 'sales.a.2', 'type': 'encounters', 'step': 2},
        {'from': 'cap.sales.a', 'to': 'sales.a.404', 'type': 'contains'},
        {'from': 'ghost', 'to': 'sales.a.9', 'type': 'implements'},
    ],
}

PROBE = r'''
import * as m from %(ts)s;
const g = new m.Graph(%(file)s, %(root)s);
const ids = list => (list ?? []).map(n => n.id);
const loc = n => { const l = g.location(n); return l ? [l.file, l.line] : null; };
const byMap = map => Object.fromEntries([...map.entries()].map(([k, v]) => [k, ids(v)]));
console.log(JSON.stringify({
  nodes: g.nodes.size, products: ids(g.products), capsByModule: byMap(g.capsByModule),
  reqsByCap: byMap(g.reqsByCap), codeByReq: byMap(g.codeByReq), testsByReq: byMap(g.testsByReq),
  reqsByArtifact: byMap(g.reqsByArtifact), artifactsByPath: byMap(g.artifactsByPath),
  scenariosByReq: byMap(g.scenariosByReq), rolesByReq: byMap(g.rolesByReq),
  journeysByReq: Object.fromEntries([...g.journeysByReq.entries()].map(([k, v]) => [k, v.map(s => [s.journey.id, s.step])])),
  roleOfJourney: Object.fromEntries([...g.roleOfJourney.entries()].map(([k, v]) => [k, v.id])),
  requirements: ids(g.requirements), suspects: ids(g.suspects), modules: g.modules(),
  locations: Object.fromEntries(['artifact:src/a.py::early', 'artifact:src/a.py::alone', 'sales.a.10', 'sales.a.2', 'role.clerk']
    .map(id => [id, loc(g.nodes.get(id))])),
  isSuspect: [m.isSuspect({ suspect: ['x'] }), m.isSuspect({ suspect: [] }), m.isSuspect({ suspect: true }),
              m.isSuspect({ suspect: false }), m.isSuspect({})],
}));
'''


@unittest.skipUnless(NODE, 'node is not installed')
class TheGraphTheExtensionReads(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'graph.json')
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(GRAPH, fh)
            cls.root = '/project'
            script = PROBE % {'ts': json.dumps('file://' + os.path.abspath(GRAPH_TS)),
                              'file': json.dumps(path), 'root': json.dumps(cls.root)}
            # graph.ts has parameter properties: transformed, not only stripped
            out = subprocess.run([NODE, '--experimental-transform-types', '--no-warnings', '--input-type=module',
                                  '-e', script], capture_output=True, text=True, check=True)
        cls.g = json.loads(out.stdout)

    def test_nodes_indexed_by_type(self):
        """vscode.graph.001"""
        g = self.g
        self.assertEqual(g['nodes'], len(GRAPH['nodes']))
        self.assertEqual(g['products'], ['product.p'])
        self.assertEqual(g['capsByModule']['(none)'], ['cap.loose'], 'a capability without module')
        self.assertEqual(sorted(g['artifactsByPath']), ['src/a.py', 'tests/test_a.py'])
        self.assertEqual(sorted(g['requirements']), ['sales.a.10', 'sales.a.2', 'sales.a.9'])
        self.assertEqual(sorted(g['suspects']), ['sales.a.10', 'sales.a.2'])

    def test_traceability_edges_indexed(self):
        """vscode.graph.002"""
        g = self.g
        self.assertEqual(sorted(g['reqsByCap']['cap.sales.a']), ['sales.a.10', 'sales.a.2', 'sales.a.9'],
                         'a repeated edge counted once, an edge to an unknown node ignored')
        self.assertEqual(sorted(g['codeByReq']['sales.a.2']), ['artifact:src/a.py::early', 'artifact:src/a.py::late'])
        self.assertEqual(g['testsByReq']['sales.a.2'], ['artifact:tests/test_a.py::test_a'])
        self.assertEqual(sorted(g['reqsByArtifact']['artifact:src/a.py::late']), ['sales.a.2', 'sales.a.9'])
        self.assertEqual(g['reqsByArtifact']['artifact:tests/test_a.py::test_a'], ['sales.a.2'])
        self.assertEqual(g['scenariosByReq']['sales.a.2'], ['sales.a.2#1'])
        self.assertEqual(g['rolesByReq']['sales.a.2'], ['role.clerk'])
        self.assertEqual(g['roleOfJourney'], {'journey.sell': 'role.clerk'})
        self.assertEqual(g['journeysByReq']['sales.a.2'], [['journey.sell', 2]])
        self.assertEqual(g['codeByReq']['sales.a.9'], ['artifact:src/a.py::late'], 'the edge from an unknown node ignored')

    def test_stable_ordering(self):
        """vscode.graph.003"""
        g = self.g
        self.assertEqual(g['capsByModule']['sales'], ['cap.sales.a', 'cap.sales.b'])
        self.assertEqual(g['reqsByCap']['cap.sales.a'], ['sales.a.2', 'sales.a.9', 'sales.a.10'], 'numeric order')
        self.assertEqual(g['requirements'], ['sales.a.2', 'sales.a.9', 'sales.a.10'])
        self.assertEqual(g['suspects'], ['sales.a.2', 'sales.a.10'])
        self.assertEqual(g['artifactsByPath']['src/a.py'],
                         ['artifact:src/a.py::alone', 'artifact:src/a.py::early', 'artifact:src/a.py::late'],
                         'by first line, an artifact without lines first')

    def test_module_ordering(self):
        """vscode.graph.004"""
        self.assertEqual(self.g['modules'], ['sales', '(none)', 'zeta'],
                         'declared by a product first, then the others; a declared module without capability left out')

    def test_node_locations(self):
        """vscode.graph.005"""
        loc = self.g['locations']
        self.assertEqual(loc['artifact:src/a.py::early'], ['/project/src/a.py', 3])
        self.assertEqual(loc['artifact:src/a.py::alone'], ['/project/src/a.py', 1])
        self.assertEqual(loc['sales.a.10'], ['/project/openspec/specs/sales/a/spec.md', 40])
        self.assertEqual(loc['sales.a.2'], ['/project/openspec/specs/sales/a/spec.md', 1])
        self.assertIsNone(loc['role.clerk'], 'no source, no location')

    def test_suspect_detection(self):
        """vscode.graph.008"""
        self.assertEqual(self.g['isSuspect'], [True, False, True, False, False])


if __name__ == '__main__':
    unittest.main()
