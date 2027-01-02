"""The Changes view of the VS Code extension (editors/vscode/src/changes.ts): what it runs, lists,
opens and says when there is nothing to compare, run under node with a fake of VS Code
(tests/vscode_ts.py); `diloom diff` is played by a shell script counting its runs."""
import json
import os
import subprocess
import tempfile
import unittest

import vscode_ts


def entry(label, **more):
    return dict({'label': label, 'detail': '', 'was': '', 'file': 'app/orders.py', 'line': 10, 'gone': False,
                 'routes': []}, **more)


ROUTES = [{'label': 'GET /a%d' % i, 'file': 'app/a.py', 'line': i + 1} for i in range(6)]
SECTIONS = [
    {'kind': 'opened', 'title': 'Lost every guard', 'tone': 'alert', 'count': 7, 'entries': [
        entry('DELETE /orders/{id}', detail='get_admin_user → no guard'),
        dict(entry('6 routes', detail='get_user → no guard'), routes=ROUTES)]},
    {'kind': 'rules-widened', 'title': 'Access widened', 'tone': 'alert', 'count': 1, 'entries': [
        entry('let everyone read orders', was='let managers read orders', line=1)]},
    {'kind': 'removed', 'title': 'Routes gone', 'tone': '', 'count': 1, 'entries': [entry('GET /old', gone=True)]}]

SETUP = '''
const vscode = await import('vscode');
const said = [];
let base;
const calls = [];
const runner = args => { calls.push(args); return %(runner)s; };
const tree = new changes.ChangesTree(runner, () => base, s => said.push(s));
const show = async item => { const t = tree.getTreeItem(item); return {label: t.label, description: t.description ?? null,
  icon: t.iconPath?.id, color: t.iconPath?.color?.id ?? null, state: t.collapsibleState, tooltip: t.tooltip ?? null,
  command: t.command ? [t.command.command, ...(t.command.arguments ?? []).map(a => a?.fsPath ? a.toString() : a)] : null,
  context: t.contextValue ?? null}; };
const tick = ms => new Promise(r => setTimeout(r, ms));
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheChangesView(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.shop = os.path.join(self.root, 'shop')
        os.makedirs(self.shop)
        self.counter = os.path.join(self.root, 'runs')
        self.data = os.path.join(self.root, 'diff.json')
        self.write(SECTIONS)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, sections, **more):
        with open(self.data, 'w', encoding='utf-8') as fh:
            json.dump(dict({'base': 'abc123', 'top': self.shop, 'headline': '2 files changed: 7 routes lost every guard.',
                            'note': 'a question, not a verdict', 'sections': sections}, **more), fh)

    def shell(self, script):
        return '({command: "/bin/sh", args: ["-c", %s]})' % json.dumps(script)

    def runs(self):
        with open(self.counter, encoding='utf-8') as fh:
            return len(fh.read().split())

    def play(self, body, folders=None, runner=None, answers=()):
        runner = runner or self.shell('echo x >> %s; sleep 0.1; cat %s' % (self.counter, self.data))
        return vscode_ts.run(SETUP % {'runner': runner} + body, imports=[('changes', 'changes')],
                             state={'folders': [self.shop] if folders is None else folders, 'answers': list(answers)})

    def test_no_configuration_nor_specs(self):
        """vscode.changes.001: only the folder is given; the version to compare with when one is chosen."""
        calls, said = self.play('''
await tree.getChildren(); base = 'main'; tree.refresh(); await tree.getChildren(); out([calls, said]);''')
        self.assertEqual(calls, [['diff', '--json', '--work', '--repo', self.shop],
                                 ['diff', 'main', '--json', '--work', '--repo', self.shop]])
        self.assertEqual([s['description'] for s in said], ['on this branch', 'since main'])

    def test_what_matters_is_open_and_first(self):
        """vscode.changes.002"""
        sections, entries, said = self.play('''
const top = await tree.getChildren();
out([await Promise.all(top.map(show)), await Promise.all((await tree.getChildren(top[0])).map(show)), said]);''')
        self.assertEqual([(s['label'], s['description'], s['color'], s['state']) for s in sections],
                         [('Lost every guard', '7', 'charts.red', 2), ('Access widened', '1', 'charts.red', 2),
                          ('Routes gone', '1', None, 1)])
        self.assertEqual(sections[0]['tooltip'], 'a question, not a verdict')
        self.assertEqual((entries[0]['label'], entries[0]['description']), ('DELETE /orders/{id}', 'get_admin_user → no guard'))
        self.assertEqual((entries[1]['label'], entries[1]['state']), ('6 routes', 1))
        self.assertEqual(said[-1]['message'], '2 files changed: 7 routes lost every guard.')
        self.assertEqual(said[-1]['badge'], {'value': 8, 'tooltip': '8 changes let more people in: see Changes'})
        self.write(SECTIONS[2:])
        self.assertNotIn('badge', self.play('await tree.getChildren(); out(said);')[-1], 'nothing opened: no badge')

    def test_a_line_opens_its_code(self):
        """vscode.changes.003"""
        got = self.play('''
const top = await tree.getChildren();
const [one, many] = await tree.getChildren(top[0]);
const routes = await tree.getChildren(many);
const [gone] = await tree.getChildren(top[2]);
await tree.diff(one); await tree.diff(top[0]);
const diffs = vscodeLog.commands.filter(c => c[0] === 'vscode.diff').map(c => [c[1].toString(), c[2].fsPath, c[3]]);
out({ items: await Promise.all([one, many, routes[2], gone].map(show)), diffs });''')
        one, many, route, gone = got['items']
        self.assertEqual(one['command'], ['diloom.openLocation', os.path.join(self.shop, 'app/orders.py'), 10])
        self.assertIsNone(many['command'], 'several routes: opened to be read')
        self.assertEqual((route['label'], route['command'][2]), ('GET /a2', 3))
        self.assertEqual((gone['command'][0], gone['context']), ('vscode.open', 'change-gone'))
        self.assertTrue(gone['command'][1].startswith('diloom-base:///app/orders.py?'), 'the file as it was')
        self.assertIn('sha=abc123', gone['command'][1])
        self.assertEqual(len(got['diffs']), 1)
        self.assertEqual(got['diffs'][0][1:], [os.path.join(self.shop, 'app/orders.py'), 'orders.py (before ↔ now)'])

    WORK = [
        {'kind': 'work-requirements', 'title': 'Requirements to keep true', 'tone': 'warn', 'count': 1, 'note': 'still true?', 'entries': [
            entry('Tax is doubled', detail='tax, old', file='../specs/openspec/specs/shop/spec.md', requirement='shop.price.001',
                  spec='/specs', routes=[{'label': 'tax', 'file': 'price.py', 'line': 4, 'gone': False},
                                         {'label': 'old', 'file': 'price.py', 'line': 9, 'gone': True}])]},
        {'kind': 'work-untested', 'title': 'No test found', 'tone': 'warn', 'count': 1, 'note': 'a question', 'entries': [entry('alone')]},
        {'kind': 'work-tested', 'title': 'Functions with tests', 'tone': '', 'count': 1, 'entries': [
            entry('tax', detail='2 tests', routes=[{'label': 'test_a', 'file': 'tests/test_a.py', 'line': 3},
                                                   {'label': 'test_b', 'file': 'tests/test_a.py', 'line': 8}])]}]

    def test_the_work_in_progress(self):
        """vscode.changes.007: the requirement opens its sheet, the function its code, both unfold"""
        self.write(self.WORK)
        got = self.play('''
const top = await tree.getChildren();
const [req] = await tree.getChildren(top[0]);
const [fn] = await tree.getChildren(top[2]);
out({ top: await Promise.all(top.map(show)), req: await show(req), touched: await Promise.all((await tree.getChildren(req)).map(show)),
  fn: await show(fn), tests: await Promise.all((await tree.getChildren(fn)).map(show)) });''')
        self.assertEqual([(s['label'], s['icon'], s['state'], s['tooltip']) for s in got['top']], [
            ('Requirements to keep true', 'checklist', 2, 'still true?'), ('No test found', 'question', 2, 'a question'),
            ('Functions with tests', 'pass', 1, None)])
        self.assertEqual(got['req']['command'], ['diloom.showRequirement', '/specs', 'shop.price.001'])
        self.assertEqual([t['command'][0] for t in got['touched']], ['diloom.openLocation', 'vscode.open'], 'the function gone as it was')
        self.assertEqual(got['fn']['command'], ['diloom.openLocation', os.path.join(self.shop, 'app/orders.py'), 10])
        self.assertEqual([t['command'][1:] for t in got['tests']], [[os.path.join(self.shop, 'tests/test_a.py'), n] for n in (3, 8)])

    def test_specs_kept_apart(self):
        """vscode.changes.007: the folder of the specs is given when it is not the one of the code"""
        calls = self.play('''
const apart = new changes.ChangesTree(runner, () => undefined, () => undefined, f => f === %s ? '/specs' : undefined);
await apart.getChildren(); out(calls);''' % json.dumps(self.shop))
        self.assertEqual(calls, [['diff', '--json', '--work', '--repo', self.shop, '--spec-root', '/specs']])

    def test_the_tests_to_run(self):
        """vscode.changes.008: the command diloom found, else the one of the settings"""
        self.write(self.WORK, run={'tests': '/shop:T.test_a', 'command': ''})
        got = self.play('''
const before = tree.toRun(); await tree.getChildren(); const [run] = tree.toRun();
out({ before, run, none: changes.testCommand(run, ''), set: changes.testCommand(run, 'odoo-bin --test-tags {tests} --stop'),
  odoo: changes.testCommand({ tests: '/shop:T.a,/shop:T.b,/site:U.c', command: '' }, 'odoo-bin -u {modules} --test-tags {tests}'),
  added: changes.testCommand(run, 'tools/test.sh'), found: changes.testCommand({ tests: 'a', command: 'pytest a' }, ' ') });''')
        self.assertEqual(got, {'before': [], 'run': {'top': self.shop, 'tests': '/shop:T.test_a', 'command': ''}, 'none': '',
                               'set': 'odoo-bin --test-tags /shop:T.test_a --stop', 'added': 'tools/test.sh /shop:T.test_a',
                               'odoo': 'odoo-bin -u shop,site --test-tags /shop:T.a,/shop:T.b,/site:U.c',
                               'found': 'pytest a'})

    def test_a_folder_opened_through_a_link(self):
        """vscode.changes.003: the file opens in the workspace, not by the path git resolved."""
        link = os.path.join(self.root, 'link')
        os.symlink(self.shop, link)
        inner = os.path.join(self.shop, 'back')
        os.makedirs(inner)
        got = self.play('out([changes.onDisk(%s, %s, "a.py"), changes.onDisk(%s, %s, "back/a.py"), changes.onDisk(%s, %s, "a.py")]);'
                        % tuple(map(json.dumps, (link, self.shop, inner, self.shop, inner, self.shop))))
        self.assertEqual(got, [os.path.join(link, 'a.py'), os.path.join(inner, 'a.py'), os.path.join(self.shop, 'a.py')])

    def test_compared_again_when_files_change(self):
        """vscode.changes.004: once the changes settle, one process at a time, whoever wrote the files."""
        fired = self.play('''
let fired = 0; tree.onDidChangeTreeData(() => { fired += 1; });
await Promise.all([tree.getChildren(), tree.getChildren()]);
tree.touched('/x/node_modules/a.js'); await tick(1200);
const ignored = fired;
tree.touched('/x/a.py'); tree.touched('/x/b.py'); await tick(1200);
out([ignored, fired]);''')
        self.assertEqual(fired, [0, 1])
        self.assertEqual(self.runs(), 1, 'a hidden view is told, and reads only when it is asked')
        os.remove(self.counter)
        self.play('const first = tree.getChildren(); tree.refresh(); await first; out(1);')
        self.assertEqual(self.runs(), 2, 'refreshed during a comparison: made again after it')

    def test_what_cannot_be_compared_is_said(self):
        """vscode.changes.005"""
        def first(**kw):
            return self.play('out(await show((await tree.getChildren())[0]));', **kw)
        fail = lambda text: self.shell('echo "%s" >&2; exit 2' % text)                            # noqa: E731
        missing = first(runner='undefined')
        self.assertEqual((missing['label'], missing['command']),
                         ('Install the diloom command', ['diloom.install']))
        self.assertEqual(first(runner=fail('diloom diff: fatal: not a git repository'))['label'],
                         'This folder is not in a git repository')
        single = fail('diloom diff: fatal: Needed a single revision')
        self.assertEqual(first(runner=single)['label'], 'This repository has no commit yet')
        gone = self.play("base = 'v9'; out(await show((await tree.getChildren())[0]));", runner=single)
        self.assertEqual(gone['command'], ['diloom.changes.base'])
        other = first(runner=fail('boom'))
        self.assertEqual((other['label'], other['tooltip']), ('The comparison failed', 'boom'))
        self.write(None)
        self.assertEqual(first()['label'], 'The diloom command is too old for this view')
        self.assertEqual(self.play('out(await tree.getChildren());', folders=[]), [])

    def test_compared_again_once_there_is_a_repository(self):
        """vscode.changes.004: what could not be compared is tried again; a comparison that worked is not"""
        told = '''let fired = 0; tree.onDidChangeTreeData(() => { fired += 1; });
await tree.getChildren(); tree.retry(); await tick(1200); out(fired);'''
        self.assertEqual(self.play(told, runner=self.shell('echo "fatal: not a git repository" >&2; exit 2')), 1)
        self.assertEqual(self.play(told), 0)

    def test_several_folders(self):
        """vscode.changes.002: one node per folder, saying its headline."""
        got = self.play('const top = await tree.getChildren(); out([await show(top[0]), top.length, said.at(-1)]);',
                        folders=[self.shop, self.root])
        self.assertEqual((got[0]['label'], got[0]['description'], got[1]),
                         ('shop', '2 files changed: 7 routes lost every guard.', 2))
        self.assertNotIn('message', got[2])

    def test_the_version_to_compare_with(self):
        """vscode.changes.006"""
        git = lambda *a: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=self.shop,   # noqa: E731
                                        check=True, capture_output=True)
        git('init', '-q', '-b', 'main')
        git('commit', '-q', '--allow-empty', '-m', 'start')
        pick = 'out([await changes.pickBase(vscode.workspace.workspaceFolders[0].uri.fsPath) ?? null, vscodeLog.dialogs[0][2]]);'
        start, offered = self.play(pick, answers=['start of this branch'])
        self.assertEqual((start, offered[2]), ('', 'main'))
        self.assertEqual(self.play(pick, answers=['last commit'])[0], 'HEAD')
        self.assertEqual(self.play(pick, answers=['Another version', ' v1.2 '])[0], 'v1.2')
        self.assertIsNone(self.play(pick)[0], 'dismissed: nothing changes')


    ROUTER = """router = APIRouter()


@router.get("/")
def list_orders():
    return []


@router.post(
    "/{id}/refund",
    status_code=201,
)
@audited
def refund_order(id: int):
    return {}


@router.get("/mine")
@router.get("/own")
def own_orders():
    return []
"""

    def lenses(self, sections, body, text=None, folders=None):
        """The lenses of app/orders.py: `lens(text)` gives [[line, title], ...] for what the editor holds."""
        os.makedirs(os.path.join(self.shop, 'app'), exist_ok=True)
        file = os.path.join(self.shop, 'app/orders.py')
        with open(file, 'w', encoding='utf-8') as fh:
            fh.write(text or self.ROUTER)
        self.write(sections)
        return self.play('''
const lenses = await import(%s);
const saved = %s; const file = %s;
let on = true; let fired = 0;
const provider = new lenses.ChangeLenses(tree, () => on);
provider.onDidChangeCodeLenses(() => { fired += 1; });
const all = (t = saved, f = file) => provider.provideCodeLenses({ uri: vscode.Uri.file(f), getText: () => t });
const lens = (t, f) => all(t, f).map(l => [l.range.start.line + 1, l.command.title]);
// until the comparison has ended, however slow the computer: the view is told last
const compared = async () => { lens(); for (let i = 0; i < 1200 && !said.length; i++) { await tick(25); } };
''' % (vscode_ts.module('lenses'), json.dumps(text or self.ROUTER), json.dumps(file)) + body, folders=folders)

    OPENED = [{'kind': 'opened', 'title': 'Lost every guard', 'tone': 'alert', 'count': 1, 'entries': [
        entry('POST /orders/{id}/refund', detail='get_admin_user → no guard', line=14)]}]

    def test_said_above_the_route(self):
        """vscode.changes.009: above its decorators, without the view being read, and one click from the diff"""
        got = self.lenses(self.OPENED + [
            {'kind': 'added', 'title': 'New routes', 'tone': '', 'count': 2, 'entries': [
                entry('GET /orders/mine', detail='get_user', line=20), entry('GET /orders/own', detail='get_user', line=20)]},
            {'kind': 'removed', 'title': 'Routes gone', 'tone': '', 'count': 1, 'entries': [entry('GET /old', gone=True, line=5)]},
            {'kind': 'responses-changed', 'title': 'Answers differently', 'tone': 'warn', 'count': 1, 'entries': [
                entry('Order.total: int → str', line=5, routes=[{'label': 'GET /orders', 'file': 'app/orders.py', 'line': 5}])]},
            {'kind': 'rules-added', 'title': 'New rules', 'tone': '', 'count': 1, 'entries': [entry('name: required', line=1)]},
            {'kind': 'work-untested', 'title': 'No test found', 'tone': 'warn', 'count': 1, 'entries': [entry('refund_order')]},
        ], '''
const before = lens(); await compared();
const found = all();
await tree.diff(found[0].command.arguments[0]);
const diff = vscodeLog.commands.find(c => c[0] === 'vscode.diff');
out({ before, lenses: lens(), fired, said: said.length, tooltip: found[0].command.tooltip, command: found[0].command.command,
  at: diff[4].selection.start.line + 1, other: lens(saved, file + 'x') });''')
        self.assertEqual(got['before'], [], 'nothing is waited for')
        self.assertEqual(got['lenses'], [
            [9, '$(unlock) Lost every guard: get_admin_user → no guard'],
            [18, '$(add) New route: get_user (2 routes)'],
            [4, '$(reply) Answers differently: Order.total: int → str']])
        self.assertEqual((got['fired'], got['said']), (1, 1), 'told once compared, the icon too')
        self.assertEqual(got['tooltip'].split('\n')[0], 'POST /orders/{id}/refund')
        self.assertEqual((got['command'], got['at']), ('diloom.changes.diff', 14))
        self.assertEqual(got['other'], [])
        self.assertEqual(self.runs(), 1)

    def test_the_line_follows_the_code_being_edited(self):
        """vscode.changes.010: never above another route"""
        title = '$(unlock) Lost every guard: get_admin_user → no guard'
        got = self.lenses(self.OPENED, '''
await compared();
const edited = saved.replace('def refund_order(id: int)', 'def refund_order(id: int, user=Depends(admin))');
out({ above: lens('import os\\n' + saved), below: lens(saved + 'x = 1\\n'), crlf: lens(saved.replaceAll('\\n', '\\r\\n')),
  edited: lens(edited), gone: lens(saved.slice(0, 40)), empty: lens(''),
  refreshing: (tree.refresh(), lens()) });''')
        self.assertEqual(got, {'above': [[10, title]], 'below': [[9, title]], 'crlf': [[9, title]],
                               'edited': [], 'gone': [], 'empty': [], 'refreshing': [[9, title]]})

    def test_nothing_said_in_the_code(self):
        """vscode.changes.009: turned off, outside the workspace or in a dependency, nothing is compared"""
        got = self.lenses(self.OPENED, '''
on = false; const off = lens(); on = true;
const outside = lens(saved, '/elsewhere/a.py'); const vendor = lens(saved, file.replace('app', 'node_modules'));
await tick(200); out([off, outside, vendor, calls.length]);''')
        self.assertEqual(got, [[], [], [], 0])

    def test_a_failed_comparison_says_nothing(self):
        """vscode.changes.009: nor is it started again by itself"""
        self.assertEqual(self.lenses(None, 'await compared(); const got = lens(); await tick(300); out([got, calls.length]);'), [[], 1])


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class AnAlertAnswered(TheChangesView):
    """vscode.changes.011, vscode.changes.012"""

    ALERTS = [
        {'kind': 'opened', 'title': 'Lost every guard', 'tone': 'alert', 'count': 7, 'entries': [
            entry('DELETE /orders/{id}', detail='get_admin_user → no guard', alert='aaa'),
            dict(entry('6 routes', detail='get_user → no guard'), routes=[dict(r, alert='r%d' % i) for i, r in enumerate(ROUTES)])]},
        {'kind': 'accepted', 'title': 'Accepted, with a reason', 'tone': '', 'count': 1, 'entries': [
            entry('GET /health', detail='probes (Robin, 2027-01-01)', was='login → no guard', accepted='ccc')]}]

    FIND = '''
const top = await tree.getChildren();
const [one, many] = await tree.getChildren(top[0]);
const [kept] = await tree.getChildren(top[1]);
const routes = await tree.getChildren(many);
'''

    def setUp(self):
        super().setUp()
        self.write(self.ALERTS)

    def test_what_each_line_offers(self):
        got = self.play(self.FIND + 'out(await Promise.all([one, many, routes[2], kept].map(show)));')
        self.assertEqual([g['context'] for g in got], ['change-alert', 'change-alerts', 'change-alert', 'change-accepted'])
        self.write(SECTIONS)            # a command that does not know how to accept yet
        got = self.play('const [one, many] = await tree.getChildren((await tree.getChildren())[0]); out(await Promise.all([one, many].map(show)));')
        self.assertEqual([g['context'] for g in got], ['change', None])

    def test_accepted_with_a_reason(self):
        calls, said = self.play(self.FIND + '''
base = 'main';
await tree.accept(one); await tree.accept(many); await tree.accept(routes[1]); await tree.withdraw(kept); await tree.getChildren();
out([calls.slice(1), vscodeLog.messages]);''', answers=[' a public page ', 'moved behind the gateway', 'x'])
        answer = ['diff', 'main', '--repo', self.shop]
        self.assertEqual([c for c in calls if '--json' not in c], [
            answer + ['--accept=aaa', '--reason=a public page'],
            answer + ['--accept=r%d' % i for i in range(6)] + ['--reason=moved behind the gateway'],
            answer + ['--accept=r1', '--reason=x'], answer + ['--withdraw=ccc']])
        self.assertIn('--json', calls[-1], 'compared again')
        self.assertIn('DELETE /orders/{id} is accepted. Commit .diloom-accepted.yml', json.dumps(said))

    def test_no_reason_or_refused(self):
        calls = self.play(self.FIND + 'await tree.accept(one); await tree.accept(top[0]); await tree.withdraw(one); out(calls);')
        self.assertEqual(len(calls), 1, 'no reason, or no alert: nothing is asked of diloom')
        refused = self.shell('if [ "$4" ]; then cat %s; else echo "diloom diff: .diloom-accepted.yml is a link" >&2; exit 2; fi' % self.data)
        said = self.play(self.FIND + 'globalThis.refuse = true; await tree.accept(one); out(vscodeLog.messages);', answers=['x'],
                         runner='(globalThis.refuse ? %s : %s)' % (refused, self.shell('cat %s' % self.data)))
        self.assertIn('your answer was not kept: .diloom-accepted.yml is a link.', json.dumps(said))

    def test_handed_to_the_assistant(self):
        one, many = self.play(self.FIND + '''
await tree.ask(one); await tree.ask(many); out(vscodeLog.clipboard);''')
        for want in ('- DELETE /orders/{id} (app/orders.py:10)', 'get_admin_user → no guard', '`git show abc123:app/orders.py`',
                     'show me the plan before editing', 'do not edit `.diloom-accepted.yml`'):
            self.assertIn(want, one)
        self.assertEqual(many.count('- GET /a'), 6)


for _name in [n for n in dir(TheChangesView) if n.startswith('test_')]:
    setattr(AnAlertAnswered, _name, None)           # they run where they are written

if __name__ == '__main__':
    unittest.main()
