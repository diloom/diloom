"""The requirement sheet of the VS Code extension (editors/vscode/src/panel.ts): its history, its
renders, the tabs of an artifact's requirements, the notice of uncommitted changes and the safety of
its HTML, run under node with a fake of VS Code and of its webview panel (tests/vscode_ts.py)."""
import json
import os
import re
import tempfile
import unittest

import vscode_ts


def req(rid, title, status='confirmed', **extra):
    return dict({'id': rid, 'type': 'requirement', 'module': 'sales', 'title': title, 'status': status,
                 'capability': 'cap.sales.orders'}, **extra)


GRAPH = {'nodes': [
    {'id': 'cap.sales.orders', 'type': 'capability', 'module': 'sales', 'title': 'Orders'},
    req('sales.orders.001', 'Total', statement='The system SHALL sum `total` over **2** lines.'),
    req('sales.orders.002', 'Refund', 'contradictory'),
    req('sales.orders.003', 'Cancel', 'assumed', suspect=['cancels twice']),
    req('sales.orders.004', 'Discount', 'proposed'),
    req('sales.orders.005', 'Elsewhere'),
    req('sales.orders.006', '<img src=x onerror="alert(1)"> & co',
        statement='Shows <b>raw</b> & `a<b>` with **"bold"**.'),
    {'id': 'artifact:src/orders.py::total', 'type': 'artifact', 'path': 'src/orders.py', 'lines': [5, 9],
     'symbol': 'total', 'kind': 'function'},
    {'id': 'artifact:tests/test_orders.py::test_total', 'type': 'artifact', 'path': 'tests/test_orders.py',
     'lines': [1, 3], 'symbol': 'test_total', 'kind': 'test'}]
    + [req('sales.history.%03d' % i, 'History %d' % i) for i in range(1, 61)],
    'edges': [
        {'from': 'artifact:src/orders.py::total', 'to': 'sales.orders.%03d' % i, 'type': 'implements'}
        for i in (1, 2, 3, 4)] + [
        {'from': 'artifact:tests/test_orders.py::test_total', 'to': 'sales.orders.001', 'type': 'verifies'}]}

# `changed` answers the paths with uncommitted changes after `delays` (ms, one per call, then 0),
# or fails when `CHANGED` is null.
SETUP = '''
const tick = (ms = 10) => new Promise(r => setTimeout(r, ms));
const SPEC = %(spec)s;
const CHANGED = %(changed)s;
const delays = %(delays)s;
const model = new views.Model();
const project = new projects.Project(SPEC, SPEC);
model.setProjects([project]);
const hooks = {
  rebuild: () => 'diloom graph',
  changed: async () => {
    await tick(delays.shift() ?? 0);
    if (CHANGED === null) { throw new Error('no git'); }
    return new Set(CHANGED);
  },
};
const sheet = new panel.RequirementPanel(model, hooks);
const view = () => vscodeLog.panels[0];
const html = () => view().webview.html;
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheRequirementSheet(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.spec = os.path.realpath(self.tmp.name)
        os.makedirs(os.path.join(self.spec, 'openspec'))
        self.write(GRAPH)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, graph):
        with open(os.path.join(self.spec, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            json.dump(graph, fh)

    def run_sheet(self, body, changed=(), delays=()):
        values = {'spec': json.dumps(self.spec), 'changed': json.dumps(None if changed is None else list(changed)),
                  'delays': json.dumps(list(delays))}
        return vscode_ts.run(SETUP % values + body,
                             imports=[('projects', 'projects'), ('views', 'views'), ('panel', 'panel')])

    def test_the_history_and_back(self):
        """vscode.panel.002"""
        out = self.run_sheet('''
const seen = [];
sheet.show(SPEC, 'sales.orders.001'); await tick();
seen.push([view().title, html().includes('<button data-back')]);
sheet.show(SPEC, 'sales.orders.001'); await tick();
seen.push([view().title, html().includes('<button data-back')]);
sheet.show(SPEC, 'sales.orders.002'); await tick();
seen.push([view().title, html().includes('<button data-back')]);
view().send({ type: 'back' }); await tick();
seen.push([view().title, html().includes('<button data-back')]);
for (let i = 1; i <= 60; i++) { sheet.show(SPEC, 'sales.history.' + String(i).padStart(3, '0')); }
await tick();
for (let i = 0; i < 80; i++) { view().send({ type: 'back' }); }
await tick(30);
seen.push([view().title, html().includes('<button data-back')]);
out({ seen, panels: vscodeLog.panels.length });
''')
        self.assertEqual(out['seen'], [
            ['sales.orders.001', False],
            ['sales.orders.001', False],       # the same requirement again is no new entry
            ['sales.orders.002', True],
            ['sales.orders.001', False],
            ['sales.history.011', False]])     # 50 entries kept: the 10 oldest are gone
        self.assertEqual(out['panels'], 1)

    def test_renders_follow_the_model_and_only_the_latest_is_kept(self):
        """vscode.panel.003"""
        changed = dict(GRAPH, nodes=[dict(n, title='Grand total') if n['id'] == 'sales.orders.001' else n
                                     for n in GRAPH['nodes']])
        gone = dict(GRAPH, nodes=[n for n in GRAPH['nodes'] if n['id'] != 'sales.orders.001'])
        out = self.run_sheet('''
const seen = {};
sheet.show(SPEC, 'sales.orders.001');
sheet.show(SPEC, 'sales.orders.002');
await tick(120);
seen.latest = [view().title, html().includes('Refund'), html().includes('<h1>Total</h1>')];
view().send({ type: 'back' }); await tick();
const fs = await import('fs');
fs.writeFileSync(SPEC + '/openspec/graph.json', JSON.stringify(%(changed)s));
model.reload(); await tick();
seen.reloaded = html().includes('<h1>Grand total</h1>');
fs.writeFileSync(SPEC + '/openspec/graph.json', JSON.stringify(%(gone)s));
model.reload(); await tick();
seen.gone = html();
fs.unlinkSync(SPEC + '/openspec/graph.json');
model.reload(); await tick();
seen.unreadable = html();
fs.writeFileSync(SPEC + '/openspec/graph.json', JSON.stringify(%(gone)s));
model.reload();
sheet.show('/elsewhere', 'sales.orders.001'); await tick();
seen.unknown = html();
out(seen);
''' % {'changed': json.dumps(changed), 'gone': json.dumps(gone)}, delays=[60, 0])
        # the first render, slower, would show sales.orders.001 over the second
        self.assertEqual(out['latest'], ['sales.orders.002', True, False])
        self.assertTrue(out['reloaded'])
        self.assertIn('Requirement <code>sales.orders.001</code> is not in the graph any more.', out['gone'])
        self.assertIn('No requirement written yet for ', out['unreadable'])
        self.assertIn('extract a unit in the Specs view.', out['unreadable'])
        self.assertIn('<p>No graph loaded.</p>', out['unknown'])

    def test_the_tabs_of_an_artifact_and_its_context(self):
        """vscode.panel.006"""
        out = self.run_sheet('''
const seen = {};
sheet.show(SPEC, 'sales.orders.001', 'artifact:src/orders.py::total'); await tick();
seen.first = html();
view().send({ type: 'req', id: 'sales.orders.003' }); await tick();
seen.sibling = html();
view().send({ type: 'req', id: 'sales.orders.005' }); await tick();
seen.outside = html();
sheet.show(SPEC, 'sales.orders.005'); await tick();
out(seen);
''')
        first = out['first']
        self.assertIn('total implements 4 requirements', first)
        tabs = re.findall(r'<a class="tab( on)?" data-req="([^"]+)"><span class="dot (\w+)">', first)
        self.assertEqual(tabs, [(' on', 'sales.orders.001', 'green'), ('', 'sales.orders.002', 'red'),
                                ('', 'sales.orders.003', 'yellow'), ('', 'sales.orders.004', 'grey')])
        self.assertIn('<a class="tab on" data-req="sales.orders.003">', out['sibling'])
        self.assertIn('total implements 4 requirements', out['sibling'])
        self.assertIn('<h1>Elsewhere</h1>', out['outside'])
        self.assertNotIn('implements 4 requirements', out['outside'])

    def test_uncommitted_changes_and_the_drift_check(self):
        """vscode.panel.010"""
        out = self.run_sheet('''
sheet.show(SPEC, 'sales.orders.001'); await tick();
const shown = html();
view().send({ type: 'drift' });
out({ shown, commands: vscodeLog.commands.map(c => [c[0], c[1]?.specRoot]) });
''', changed=['src/orders.py', 'tests/test_orders.py', 'README.md'])
        self.assertIn('2 linked files have uncommitted changes: <code>src/orders.py</code>, '
                      '<code>tests/test_orders.py</code>', out['shown'])
        self.assertEqual(out['shown'].count('<span class="badge modified">modified</span>'), 2)
        self.assertIn('<button data-drift', out['shown'])
        self.assertIn(['diloom.driftStaged', self.spec], out['commands'])

        one = self.run_sheet("sheet.show(SPEC, 'sales.orders.001'); await tick(); out(html());",
                             changed=['src/orders.py'])
        self.assertIn('1 linked file has uncommitted changes: <code>src/orders.py</code>', one)
        failed = self.run_sheet("sheet.show(SPEC, 'sales.orders.001'); await tick(); out(html());", changed=None)
        self.assertIn('<h1>Total</h1>', failed)   # a failure to read the changes is no change
        self.assertNotIn('uncommitted', failed)
        self.assertNotIn('modified</span>', failed)

    def test_the_html_is_escaped_and_the_page_locked(self):
        """vscode.panel.011"""
        page = self.run_sheet("sheet.show(SPEC, 'sales.orders.006'); await tick(); out(html());")
        self.assertIn('<h1>&lt;img src=x onerror=&quot;alert(1)&quot;&gt; &amp; co</h1>', page)
        self.assertNotIn('<img', page)
        self.assertIn('Shows &lt;b&gt;raw&lt;/b&gt; &amp; <code>a&lt;b&gt;</code> with <b>&quot;bold&quot;</b>.',
                      page)
        total = self.run_sheet("sheet.show(SPEC, 'sales.orders.001'); await tick(); out(html());")
        self.assertIn('sum <code>total</code> over <b>2</b> lines.', total)
        csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', page).group(1)
        nonce = re.search(r"script-src 'nonce-([^']+)';", csp).group(1)
        self.assertTrue(csp.startswith("default-src 'none'; style-src vscode-webview: 'unsafe-inline';"))
        self.assertEqual(re.findall(r'(?i)<script[^>]*>', page), ['<script nonce="%s">' % nonce])
        self.assertIn('vscode.postMessage', page)
        again = self.run_sheet("sheet.show(SPEC, 'sales.orders.006'); await tick(); out(html());")
        self.assertNotIn(nonce, again)   # a nonce per render


if __name__ == '__main__':
    unittest.main()
