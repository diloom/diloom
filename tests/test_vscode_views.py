"""The views of the VS Code extension (editors/vscode/src/views.ts): which project owns a file,
what the views list and say, run under node with a fake of VS Code (tests/vscode_ts.py)."""
import json
import os
import tempfile
import unittest

import vscode_ts

GRAPH = {'nodes': [
    {'id': 'product.p', 'type': 'product', 'modules': ['sales']},
    {'id': 'cap.sales.orders', 'type': 'capability', 'module': 'sales', 'title': 'Orders'},
    {'id': 'cap.stock.moves', 'type': 'capability', 'module': 'stock', 'title': 'Moves'},
    {'id': 'sales.orders.001', 'type': 'requirement', 'module': 'sales', 'title': 'Total', 'status': 'confirmed'},
    {'id': 'sales.orders.002', 'type': 'requirement', 'module': 'sales', 'title': 'Refund', 'status': 'assumed',
     'suspect': ['refunds twice']},
    {'id': 'sales.orders.003', 'type': 'requirement', 'module': 'sales', 'title': 'Cancel', 'status': 'contradictory',
     'suspect': ['x']},
    {'id': 'stock.moves.001', 'type': 'requirement', 'module': 'stock', 'title': 'Move', 'status': 'proposed'},
    {'id': 'artifact:src/orders.py::total', 'type': 'artifact', 'path': 'src/orders.py', 'lines': [5, 9],
     'symbol': 'total', 'kind': 'function'},
    {'id': 'artifact:tests/test_orders.py::test_total', 'type': 'artifact', 'path': 'tests/test_orders.py',
     'lines': [1, 3], 'symbol': 'test_total', 'kind': 'test'}],
    'edges': [
        {'from': 'cap.sales.orders', 'to': 'sales.orders.001', 'type': 'contains'},
        {'from': 'cap.sales.orders', 'to': 'sales.orders.002', 'type': 'contains'},
        {'from': 'cap.sales.orders', 'to': 'sales.orders.003', 'type': 'contains'},
        {'from': 'cap.stock.moves', 'to': 'stock.moves.001', 'type': 'contains'},
        {'from': 'artifact:src/orders.py::total', 'to': 'sales.orders.001', 'type': 'implements'},
        {'from': 'artifact:tests/test_orders.py::test_total', 'to': 'sales.orders.001', 'type': 'verifies'}]}

SETUP = '''
const mk = (spec, code) => new projects.Project(spec, code);
const model = new views.Model();
const roots = %(roots)s;
model.setProjects(roots.map(([s, c]) => mk(s, c)));
const label = t => [t.label, t.description ?? null];
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheViewsOfTheExtension(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.shop = os.path.join(self.root, 'shop')
        os.makedirs(os.path.join(self.shop, 'openspec'))
        with open(os.path.join(self.shop, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            json.dump(GRAPH, fh)

    def tearDown(self):
        self.tmp.cleanup()

    def run_views(self, body, roots):
        return vscode_ts.run(SETUP % {'roots': json.dumps(roots)} + body,
                             imports=[('projects', 'projects'), ('views', 'views')])

    def test_a_file_belongs_to_the_deepest_project(self):
        """vscode.views.002"""
        inner = os.path.join(self.shop, 'addons', 'pay')
        os.makedirs(os.path.join(inner, 'openspec'))
        roots = [[self.shop, self.shop], [inner, inner], [os.path.join(self.root, 'specs'), os.path.join(self.root, 'other')]]
        files = [os.path.join(inner, 'models', 'a.py'), os.path.join(self.shop, 'src', 'a.py'),
                 os.path.join(self.root, 'specs', 'openspec', 'x.md'), os.path.join(self.root, 'else.py')]
        got = self.run_views('out(%s.map(f => model.projectOf(f)?.specRoot ?? null).concat([model.projectOf(undefined) ?? null]));'
                             % json.dumps(files), roots)
        self.assertEqual(got, [inner, self.shop, os.path.join(self.root, 'specs'), None, None])

    def test_the_workspace_error(self):
        """vscode.views.003"""
        none = self.run_views('out(model.error ?? null);', [])
        self.assertEqual(none, 'No specs here yet: set them up in the Specs view.')
        broken = [[os.path.join(self.root, 'a'), os.path.join(self.root, 'a')],
                  [os.path.join(self.root, 'b'), os.path.join(self.root, 'b')]]
        both = self.run_views('out(model.error ?? null);', broken)
        self.assertEqual(len(both.split('\n')), 2, 'every project failed: their errors joined')
        self.assertTrue(both.startswith('No requirement written yet for a: '))
        self.assertIsNone(self.run_views('out(model.error ?? null);', broken + [[self.shop, self.shop]]),
                          'one project loaded: no error')

    def test_the_specs_view(self):
        """vscode.views.004"""
        got = self.run_views('''
const tree = new views.SpecTree(model);
const mods = tree.getChildren();
const caps = tree.getChildren(mods[0]);
const reqs = tree.getChildren(caps[0]);
const groups = tree.getChildren(reqs[0]);
const code = tree.getChildren(groups[0]);
out({mods: mods.map(m => m.module), caps: caps.map(c => c.node.id), reqs: reqs.map(r => r.node.id),
     groups: groups.map(g => g.label), code: code.map(a => a.node.id), leaf: tree.getChildren(reqs[1]).length});''',
                             [[self.shop, self.shop]])
        self.assertEqual(got['mods'], ['sales', 'stock'], 'one project: its modules at the root')
        self.assertEqual(got['caps'], ['cap.sales.orders'])
        self.assertEqual(got['reqs'], ['sales.orders.001', 'sales.orders.002', 'sales.orders.003'])
        self.assertEqual(got['groups'], ['Code', 'Tests'])
        self.assertEqual(got['code'], ['artifact:src/orders.py::total'])
        self.assertEqual(got['leaf'], 0, 'no code nor test: nothing below')

    def test_the_suspects_view(self):
        """vscode.views.005"""
        other = os.path.join(self.root, 'other')
        os.makedirs(os.path.join(other, 'openspec'))
        with open(os.path.join(other, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            json.dump(GRAPH, fh)
        got = self.run_views('''
const tree = new views.SuspectTree(model);
const projs = tree.getChildren();
const mods = tree.getChildren(projs[0]);
const reqs = tree.getChildren(mods[0]);
out({projs: projs.map(p => label(tree.getTreeItem(p))), mods: mods.map(m => label(tree.getTreeItem(m))),
     reqs: reqs.map(r => r.node.id)});''', [[self.shop, self.shop], [other, other]])
        self.assertEqual(got['projs'], [['shop', '2 to review'], ['other', '2 to review']])
        self.assertEqual(got['mods'], [['sales', '2 to review']], 'only modules holding a suspect')
        self.assertEqual(got['reqs'], ['sales.orders.002', 'sales.orders.003'])

    def test_this_file_view_says_why_it_is_empty(self):
        """vscode.views.007"""
        src = os.path.join(self.shop, 'src')
        got = self.run_views('''
const tree = new views.FileTree(model);
const say = f => { tree.setFile(f); return tree.message() ?? null; };
out([say(undefined), say(%s), say(%s), say(%s)]);''' % (
            json.dumps(os.path.join(self.root, 'else.py')), json.dumps(os.path.join(src, 'other.py')),
            json.dumps(os.path.join(src, 'orders.py'))), [[self.shop, self.shop]])
        self.assertEqual(got, ['Open a code file.', 'No specs describe this file: it is outside the code they were written for.',
                               'No requirement of shop is about this file.', None])
        missing = os.path.join(self.root, 'bare')
        got = self.run_views('const tree = new views.FileTree(model); tree.setFile(%s); out(tree.message());'
                             % json.dumps(os.path.join(missing, 'a.py')),
                             [[missing, missing], [self.shop, self.shop]])
        self.assertTrue(got.startswith('No requirement written yet for bare'), got)

    def test_the_status_bar_speaks_when_it_has_something_to_say(self):
        """vscode.views.010: nothing in a workspace without specs, nor on a file no requirement is linked to."""
        say = '''
const bar = new views.StatusBar(model);
const said = f => { bar.update(f); const i = vscodeLog.bars[0]; return i.visible ? i.text : null; };
out(%s.map(said));'''
        code = os.path.join(self.shop, 'src', 'orders.py')
        self.assertEqual(self.run_views(say % json.dumps([code]), []), [None])
        self.assertEqual(self.run_views(say % json.dumps([code, os.path.join(self.shop, 'README.md')]),
                                        [[self.shop, self.shop]]), ['$(checklist) 1 requirement', None])
        bare = os.path.join(self.root, 'bare')
        self.assertEqual(self.run_views(say % json.dumps([code]), [[bare, bare]]), [None], 'just set up: no alarm')
        os.makedirs(os.path.join(bare, 'openspec'), exist_ok=True)
        with open(os.path.join(bare, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            fh.write('{')
        self.assertEqual(self.run_views(say % json.dumps([code]), [[bare, bare]]), ['$(warning) diloom'])

    def test_the_views_and_their_buttons(self):
        """vscode.views.011: Changes first and without condition; three buttons a view at most; every
        command of a menu declared, with an icon where it is a button."""
        with open(os.path.join(vscode_ts.SRC, '..', 'package.json'), encoding='utf-8') as fh:
            c = json.load(fh)['contributes']
        shown = c['views']['diloom']
        self.assertEqual([v['id'] for v in shown if 'when' not in v], ['diloom.changes', 'diloom.units'])
        self.assertEqual(shown[0]['id'], 'diloom.changes')
        commands = {k['command']: k for k in c['commands']}
        self.assertEqual({k['category'] for k in c['commands']}, {'diloom'})
        self.assertFalse([k for k in commands.values() if k['title'].startswith('diloom')])
        for rows in c['menus'].values():
            for row in rows:
                self.assertIn(row['command'], commands)
        buttons = {}
        for row in c['menus']['view/title']:
            if row['group'].startswith('navigation'):
                view = row['when'].split(' ')[2]
                self.assertIn(view, [v['id'] for v in shown])
                self.assertIn('icon', commands[row['command']])
                buttons.setdefault(view, set()).add(row['group'])
        self.assertLessEqual(max(map(len, buttons.values())), 3)
        titles = [commands[k]['title'] for k in commands if not any(
            r['command'] == k and r.get('when') == 'false' for r in c['menus']['commandPalette'])]
        self.assertEqual(len(titles), len(set(titles)), 'two commands of the palette with the same words')

    def test_items_show_counts_icons_and_tooltips(self):
        """vscode.views.008"""
        got = self.run_views('''
const tree = new views.SpecTree(model);
const mods = tree.getChildren();
const caps = tree.getChildren(mods[0]);
const reqs = tree.getChildren(caps[0]).concat(tree.getChildren(tree.getChildren(mods[1])[0]));
const icon = t => [t.iconPath.id, t.iconPath.color?.id ?? null];
out({mod: label(tree.getTreeItem(mods[0])), cap: label(tree.getTreeItem(caps[0])),
     req: label(tree.getTreeItem(reqs[0])), icons: reqs.map(r => icon(tree.getTreeItem(r))), tip: tree.getTreeItem(reqs[0]).tooltip.value});''',
                             [[self.shop, self.shop]])
        self.assertEqual(got['mod'], ['sales', '3 requirements · 2 to review'])
        self.assertEqual(got['cap'], ['Orders', '3 requirements · 2 to review'])
        self.assertEqual(got['req'], ['Total', 'sales.orders.001'], 'the title first: a narrow side bar cuts the end')
        self.assertEqual(got['icons'], [['pass', 'charts.green'], ['warning', 'charts.yellow'],
                                        ['error', 'charts.red'], ['lightbulb', None]],
                         'confirmed green, suspect yellow, contradictory red before suspect, proposed a bulb')
        self.assertIn('**Total** — `sales.orders.001`', got['tip'])
        self.assertIn('*confirmed* · 1 code · 1 tests', got['tip'])


if __name__ == '__main__':
    unittest.main()
