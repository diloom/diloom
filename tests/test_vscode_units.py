"""The Units view of the VS Code extension (editors/vscode/src/units.ts): the estimate it runs,
caches and orders, run under node with a fake of VS Code (tests/vscode_ts.py); `diloom estimate`
is played by a shell script counting its runs."""
import json
import os
import tempfile
import unittest

import vscode_ts

ESTIMATE = {'units': [
    {'unit': 'small', 'requirements': 0, 'symbols': 10, 'files': 1, 'lines': 100, 'tests': 0, 'agent': 900},
    {'unit': 'done', 'requirements': 3, 'symbols': 5, 'files': 1, 'lines': 50, 'tests': 1, 'agent': 500},
    {'unit': 'big', 'requirements': 0, 'symbols': 900, 'files': 9, 'lines': 9000, 'tests': 2, 'agent': 90000},
    {'unit': 'done-big', 'requirements': 2, 'symbols': 50, 'files': 2, 'lines': 500, 'tests': 1, 'agent': 5000}],
    'products': []}

SETUP = '''
const mk = s => new projects.Project(s, s);
const model = new views.Model();
model.setProjects(%(roots)s.map(mk));
const runner = (p, args) => %(runner)s;
const tree = new units.UnitsTree(model, runner);
const names = items => items.map(i => i.kind === 'unit' ? i.info.unit : i.kind === 'message' ? i.text : i.project.name);
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheUnitsView(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.shop = os.path.join(self.root, 'shop')
        os.makedirs(self.shop)
        self.counter = os.path.join(self.root, 'runs')
        self.data = os.path.join(self.root, 'estimate.json')
        with open(self.data, 'w', encoding='utf-8') as fh:
            json.dump(ESTIMATE, fh)

    def tearDown(self):
        self.tmp.cleanup()

    def shell(self, script):
        return '({command: "/bin/sh", args: ["-c", %s]})' % json.dumps(script)

    def estimate(self, delay=0.2):
        return self.shell('echo "$PWD" >> %s; sleep %s; cat %s' % (self.counter, delay, self.data))

    def runs(self):
        if not os.path.exists(self.counter):
            return []
        with open(self.counter, encoding='utf-8') as fh:
            return fh.read().split()

    def play(self, body, roots=None, runner=None):
        return vscode_ts.run(SETUP % {'roots': json.dumps(roots or [self.shop]), 'runner': runner or self.estimate()}
                             + body, imports=[('projects', 'projects'), ('views', 'views'), ('units', 'units')])

    def test_one_estimate_cached_and_shared(self):
        """vscode.units.001"""
        got = self.play('''
const [a, b] = await Promise.all([tree.getChildren(), tree.getChildren()]);
await tree.ensure(model.projects[0]);
out([names(a), names(b), tree.units(model.projects[0]).length, tree.products(model.projects[0])]);''')
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[2:], [4, []])
        self.assertEqual(self.runs(), [self.shop], 'one run, in the code root, for both callers and ensure')
        again = self.play('''
const first = tree.ensure(model.projects[0]); setTimeout(() => tree.refresh(), 50); await first;
out(tree.units(model.projects[0]).length);''')
        self.assertEqual(again, 4, 'refreshed while they were read: read again')

    def test_what_to_do_when_nothing_is_written(self):
        """vscode.units.011"""
        body = '''
const said = [];
await new units.UnitsTree(model, runner, m => said.push(m ?? null)).getChildren();
out(said);'''
        self.assertEqual(self.play(body), [None])
        with open(self.data, 'w', encoding='utf-8') as fh:
            json.dump({'units': [dict(u, requirements=0) for u in ESTIMATE['units']], 'products': []}, fh)
        self.assertEqual(self.play(body), ['Nothing is written yet. Extract a unit: a model reads its code and writes its '
                                           'requirements, then you check them.'])

    def test_what_fails_is_said_in_the_view(self):
        """vscode.units.002"""
        none = self.play('out(names(await tree.getChildren()));', runner='undefined')
        self.assertEqual(none, ['diloom is not installed: see how'])
        failed = self.play('out(names(await tree.getChildren()).concat([tree.units(model.projects[0]).length]));',
                           runner=self.shell('echo first >&2; echo "no config here" >&2; exit 2'))
        self.assertEqual(failed, ['The units could not be read: no config here', 0])
        garbled = self.play('out(names(await tree.getChildren()));', runner=self.shell('echo not json'))
        self.assertTrue(garbled[0].startswith('The units could not be read: '), garbled)
        with open(self.data, 'w', encoding='utf-8') as fh:
            json.dump({'units': [], 'products': []}, fh)
        empty = self.play('const got = await tree.getChildren(); out([names(got), got[0].tooltip]);')
        self.assertEqual(empty, [['No unit yet: name the folders to describe'],
                                 'Click to open openspec/config.yaml and add them under `units:`.'])

    def test_a_refresh_runs_the_estimate_again(self):
        """vscode.units.003"""
        got = self.play('''
let fired = 0; tree.onDidChangeTreeData(() => fired++);
await tree.getChildren();
tree.refresh();
await tree.getChildren();
model.reload();
await tree.getChildren();
out(fired);''')
        self.assertEqual(len(self.runs()), 3, 'a refresh and a change of the model each clear the cache')
        self.assertEqual(got, 2)

    def test_units_extracted_first_then_by_size(self):
        """vscode.units.004"""
        got = self.play('out(names(await tree.getChildren()));')
        self.assertEqual(got, ['done-big', 'done', 'big', 'small'])

    def test_the_root_depends_on_the_number_of_projects(self):
        """vscode.units.005"""
        other = os.path.join(self.root, 'other')
        os.makedirs(other)
        got = self.play('''
const top = await tree.getChildren();
const item = tree.getTreeItem(top[1]);
out([top.map(i => i.kind), names(top), item.description, item.collapsibleState, names(await tree.getChildren(top[1]))]);''',
                        roots=[self.shop, other])
        self.assertEqual(got[:4], [['project', 'project'], ['shop', 'other'], other, 2])
        self.assertEqual(got[4], ['done-big', 'done', 'big', 'small'], 'its units below a project')

    def test_a_unit_opens_on_its_specs(self):
        """vscode.units.010: its capabilities and requirements below it; specs no unit names, last;
        the specs still readable when the units are not."""
        os.makedirs(os.path.join(self.shop, 'openspec'))
        nodes, edges = [], []
        for unit in ('done', 'apart'):
            nodes += [{'id': 'cap.%s.a' % unit, 'type': 'capability', 'module': unit, 'title': 'A'},
                      {'id': unit + '.a.001', 'type': 'requirement', 'module': unit, 'title': 'Rule', 'suspect': ['x']}]
            edges.append({'from': 'cap.%s.a' % unit, 'to': unit + '.a.001', 'type': 'contains'})
        with open(os.path.join(self.shop, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            json.dump({'nodes': nodes, 'edges': edges}, fh)
        body = '''
const top = await tree.getChildren();
const done = top.find(i => i.kind === 'unit' && i.info.unit === 'done');
const caps = done ? await tree.getChildren(done) : [];
const reqs = caps.length ? await tree.getChildren(caps[0]) : [];
const line = i => { const t = tree.getTreeItem(i); return [t.label, t.description ?? null, t.collapsibleState ?? 0]; };
out([top.map(line), caps.map(line), reqs.map(line)]);'''
        top, caps, reqs = self.play(body)
        self.assertEqual(top, [['done-big', '2 requirements', 0], ['done', '3 requirements · 1 to review', 1],
                               ['big', 'to extract · ~90k tokens', 0], ['small', 'to extract · ~900 tokens', 0],
                               ['apart', '1 requirement · 1 to review', 1]])
        self.assertEqual((caps[0][0], reqs[0][:2]), ('A', ['Rule', 'done.a.001']))
        self.assertEqual([t[0] for t in self.play(body, runner='undefined')[0]],
                         ['diloom is not installed: see how', 'apart', 'done'])

    def test_the_size_of_a_unit(self):
        """vscode.units.008: what an extraction from the editor takes; an older diloom gives another figure."""
        unit = {'requirements': 0, 'files': 1, 'lines': 40, 'tests': 0, 'agent': 101000, 'no_tests': True}
        with open(self.data, 'w', encoding='utf-8') as fh:
            json.dump({'units': [dict(unit, unit='now', symbols=20, bundle=10000), dict(unit, unit='old', symbols=8),
                                 dict(unit, unit='huge', symbols=3000, split=True, bundle=1127500)], 'products': []}, fh)
        got = {t[0]: t[1:] for t in self.play('''
out((await tree.getChildren()).map(i => { const t = tree.getTreeItem(i); return [t.label, t.description, t.tooltip.value]; }));''')}
        self.assertEqual([got[u][0] for u in ('now', 'old', 'huge')],
                         ['to extract · ~10k tokens', 'to extract · ~101k tokens', 'to split, then extract'])
        self.assertIn('1 file, 40 lines, 20 symbols, 0 tests', got['now'][1])
        self.assertIn('An extraction takes about 10k tokens.', got['now'][1])
        self.assertIn('rather than "confirmed"', got['now'][1])
        self.assertIn('split it into parts first', got['huge'][1])

    def test_sizes_in_compact_notation(self):
        """vscode.units.009"""
        got = vscode_ts.run('out([0, 999, 1000, 1499, 1500, 999499, 999500, 999999, 1000000, 2345678].map(units.kilo));',
                            imports=[('units', 'units')])
        self.assertEqual(got, ['0', '999', '1k', '1k', '2k', '999k', '1.0M', '1.0M', '1.0M', '2.3M'])


if __name__ == '__main__':
    unittest.main()
