"""The Journeys view of the VS Code extension (editors/vscode/src/journeys.ts), run under node with a
fake of VS Code (tests/vscode_ts.py); `diloom journeys list --json` is played by a shell script."""
import json
import os
import tempfile
import unittest

import vscode_ts

INVENTORY = {'products': [{'id': 'product.shop', 'title': 'Shop', 'path': '/s/openspec/products/shop.md',
                           'requirements': 4, 'met': 1, 'journeys': [
                               {'id': 'journey.buy', 'title': 'Buy', 'role': 'role.client', 'product': 'product.shop',
                                'status': None, 'goal': 'I buy', 'path': '/s/openspec/journeys/buy.md',
                                'requirements': ['shop.orders.001'], 'steps': [
                                    {'text': 'Pick a mug', 'requirements': ['shop.orders.001', 'shop.orders.002'], 'line': 9},
                                    {'text': 'Pay', 'requirements': [], 'line': 11}]}]}],
             'orphans': [], 'roles': [], 'problems': []}

SETUP = '''
const model = new views.Model();
model.setProjects(%(roots)s.map(s => new projects.Project(s, s)));
const runner = (p, args) => %(runner)s;
const tree = new journeys.JourneysTree(model, runner);
const names = items => items.map(i => i.kind === 'message' ? i.text : i.kind === 'product' ? (i.product?.title ?? null)
  : i.kind === 'journey' ? i.journey.id : i.kind === 'step' ? i.n : i.project.name);
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheJourneysView(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.shop = os.path.join(self.root, 'shop')
        os.makedirs(self.shop)
        self.counter = os.path.join(self.root, 'runs')
        self.data = os.path.join(self.root, 'journeys.json')
        with open(self.data, 'w', encoding='utf-8') as fh:
            json.dump(INVENTORY, fh)

    def tearDown(self):
        self.tmp.cleanup()

    def shell(self, script):
        return '({command: "/bin/sh", args: ["-c", %s]})' % json.dumps(script)

    def runs(self):
        if not os.path.exists(self.counter):
            return []
        with open(self.counter, encoding='utf-8') as fh:
            return fh.read().split('\n')[:-1]

    def play(self, body, roots=None, runner=None):
        runner = runner or self.shell('echo "$PWD $*" >> %s; sleep 0.2; cat %s' % (self.counter, self.data))
        return vscode_ts.run(SETUP % {'roots': json.dumps(roots or [self.shop]), 'runner': runner} + body,
                             imports=[('projects', 'projects'), ('views', 'views'), ('journeys', 'journeys')])

    def test_the_inventory_loaded_once_and_cached(self):
        """vscode.journeys.001"""
        got = self.play('''
const [a, b] = await Promise.all([tree.getChildren(), tree.getChildren()]);
const inv = await tree.ensure(model.projects[0]);
out([names(a), names(b), inv.products[0].id]);''')
        self.assertEqual(got, [['Shop'], ['Shop'], 'product.shop'])
        self.assertEqual(len(self.runs()), 1, 'one run for every caller')
        self.assertTrue(self.runs()[0].startswith(self.shop), 'in the code root')
        script = vscode_ts.run('''
const model = new views.Model(); model.setProjects([new projects.Project("/s", "/s")]);
let asked; const tree = new journeys.JourneysTree(model, (p, args) => { asked = args; return undefined; });
await tree.getChildren(); out([asked, tree.inventory(model.projects[0]) ?? null]);''',
                               imports=[('projects', 'projects'), ('views', 'views'), ('journeys', 'journeys')])
        self.assertEqual(script, [['journeys', 'list', '--json'], None], 'no inventory while the cache holds an error')

    def test_what_fails_is_said_in_the_view(self):
        """vscode.journeys.002"""
        none = self.play('out(names(await tree.getChildren()));', runner='undefined')
        self.assertEqual(none, ['diloom is not installed: see how'])
        failed = self.play('out(names(await tree.getChildren()));',
                           runner=self.shell('echo "no journeys folder" >&2; exit 1'))
        self.assertEqual(failed, ['The journeys could not be read: no journeys folder'])
        garbled = self.play('out(names(await tree.getChildren()));', runner=self.shell('echo oops'))
        self.assertTrue(garbled[0].endswith('an answer this extension does not understand. Is it up to date?'), garbled)

    def test_a_refresh_runs_the_cli_again(self):
        """vscode.journeys.003"""
        self.play('await tree.getChildren(); tree.refresh(); await tree.getChildren(); model.reload(); '
                  'await tree.getChildren(); out(0);')
        self.assertEqual(len(self.runs()), 3)

    def test_the_root_and_the_levels_below(self):
        """vscode.journeys.004"""
        other = os.path.join(self.root, 'other')
        os.makedirs(other)
        got = self.play('''
const top = await tree.getChildren();
const products = await tree.getChildren(top[0]);
const js = await tree.getChildren(products[0]);
const steps = await tree.getChildren(js[0]);
const item = tree.getTreeItem(top[0]);
out([names(top), [item.iconPath.id, item.collapsibleState], names(products), names(js), names(steps)]);''',
                        roots=[self.shop, other])
        self.assertEqual(got, [['shop', 'other'], ['folder-library', 2], ['Shop'], ['journey.buy'], [1, 2]])

    def test_a_step_shows_what_it_cites(self):
        """vscode.journeys.008"""
        got = self.play('''
const [product] = await tree.getChildren();
const [journey] = await tree.getChildren(product);
const items = (await tree.getChildren(journey)).map(s => tree.getTreeItem(s));
out(items.map(t => [t.label, t.description, t.tooltip, t.command.arguments]));''')
        self.assertEqual(got, [
            ['1. Pick a mug', '2 requirements', 'shop.orders.001\nshop.orders.002', ['/s/openspec/journeys/buy.md', 9]],
            ['2. Pay', 'no requirement', 'This step cites no requirement.', ['/s/openspec/journeys/buy.md', 11]]])


if __name__ == '__main__':
    unittest.main()
