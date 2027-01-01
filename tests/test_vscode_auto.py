"""The automatic mode of the Builds view (editors/vscode/src/builds.ts) and the settings of the agent:
BuildsTree run under node with a fake of VS Code (tests/vscode_ts.py), diloom a shell script answering
`agent status`, `agent queue` and `agent run` from files and logging the runs it is asked for."""
import json
import os
import stat
import tempfile
import unittest

import vscode_ts

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.join(HERE, '..', 'editors', 'vscode', 'package.json')

DILOOM = r'''#!/bin/sh
case "$1 $2" in
  "agent status") answer=$(cat "%(root)s/status.json"); [ -f "%(root)s/slow" ] && sleep 1; echo "$answer";;
  "agent queue") cat "%(root)s/queue.json";;
  "agent run") { for a in "$@"; do printf '<%%s>' "$a"; done; echo; } >> "%(root)s/runs"
               [ -f "%(root)s/slow" ] && sleep 1
               echo '{"ok": false, "error": "stopped for the test"}';;
esac
'''

# `intervals` logs the delays of setInterval, `cleared` its clearInterval
SETUP = '''
const intervals = [], cleared = [];
const realSet = globalThis.setInterval, realClear = globalThis.clearInterval;
globalThis.setInterval = (f, ms) => { intervals.push(ms); return realSet(f, 3600_000); };
globalThis.clearInterval = t => { if (t !== undefined) { cleared.push(true); } return realClear(t); };
const tick = (ms = 300) => new Promise(r => setTimeout(r, ms));
// until the runs started are over (the tree forgets a run when its process closes), 10 s at most
const settle = async () => { for (let i = 0; i < 100 && tree.active.size; i++) { await tick(100); } };
const done = v => process.stdout.write(JSON.stringify(v ?? null), () => process.exit(0));
const model = new views.Model();
model.setProjects([new projects.Project(%(shop)s, %(shop)s)]);
const tree = new builds.BuildsTree(model, (p, args) => ({ command: %(diloom)s,
  args: [...args, '--repo', p.codeRoot, '--spec-root', p.specRoot] }));
'''


def ticket(ref, **extra):
    return dict({'ref': ref, 'title': 'Ticket ' + ref, 'url': '', 'requirements': [], 'product': ''}, **extra)


def run(ref, state):
    return {'ref': ref, 'title': 'Ticket ' + ref, 'state': state, 'files': [], 'commits': []}


class WithDiloom(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.shop = os.path.join(self.root, 'shop')
        os.makedirs(self.shop)
        self.diloom = os.path.join(self.root, 'diloom')
        with open(self.diloom, 'w', encoding='utf-8') as fh:
            fh.write(DILOOM % {'root': self.root})
        os.chmod(self.diloom, os.stat(self.diloom).st_mode | stat.S_IEXEC)

    def tearDown(self):
        self.tmp.cleanup()

    def given(self, runs=(), tickets=()):
        for name, value in (('status.json', {'runs': list(runs)}), ('queue.json', {'tickets': list(tickets)})):
            with open(os.path.join(self.root, name), 'w', encoding='utf-8') as fh:
                json.dump(value, fh)
        if os.path.exists(os.path.join(self.root, 'runs')):
            os.remove(os.path.join(self.root, 'runs'))

    def runs(self):
        try:
            with open(os.path.join(self.root, 'runs'), encoding='utf-8') as fh:
                return [line.strip()[1:-1].split('><') for line in fh]
        except FileNotFoundError:
            return []

    def node(self, body, config=None):
        values = {'shop': json.dumps(self.shop), 'diloom': json.dumps(self.diloom)}
        return vscode_ts.run(SETUP % values + body, state={'config': config or {}},
                             imports=[('projects', 'projects'), ('views', 'views'), ('builds', 'builds')])

    def built(self, config=None):
        """The refs the automatic mode builds in one check."""
        self.node('await tree.tick(); await settle(); done();', config)
        return [r[2] for r in self.runs()]


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheAutomaticMode(WithDiloom):

    def test_the_next_ticket_is_taken(self):
        """vscode.builds.005"""
        on = {'diloom.agent.auto': True}
        self.given(tickets=[ticket('7'), ticket('9')])
        self.assertEqual(self.built(), [])                 # off: nothing
        self.given(tickets=[ticket('7'), ticket('9')])
        self.assertEqual(self.built(on), ['7'])            # the oldest waiting
        self.given(runs=[run('7', 'ready')], tickets=[ticket('7'), ticket('9')])
        self.assertEqual(self.built(on), ['9'])            # one with a run already is skipped
        self.given(runs=[run('7', 'submitted')], tickets=[ticket('7'), ticket('9')])
        self.assertEqual(self.built(on), ['7'])            # unless its run was submitted (changes asked)
        self.given(runs=[run('7', 'question')], tickets=[ticket('7', resume=True, why='answer'), ticket('9')])
        self.assertEqual(self.built(on), ['7'])            # a question answered: resumed
        self.given(runs=[run('3', 'running')], tickets=[ticket('7')])
        self.assertEqual(self.built(on), [])               # a run in progress: wait
        self.given(tickets=[])
        self.assertEqual(self.built(on), [])

        # one run at a time in this window: a check while it builds does nothing
        self.given(tickets=[ticket('7'), ticket('9')])
        open(os.path.join(self.root, 'slow'), 'w').close()
        self.node('await tree.tick(); await tree.tick(); await settle(); done();', on)
        self.assertEqual([r[2] for r in self.runs()], ['7'])

        # checked at the interval set (at least a minute), again when the settings change
        out = self.node('''
const first = [...intervals];
vscodeState.config['diloom.agent.interval'] = 0;
vscodeFire.config(['diloom.agent']);
vscodeFire.config(['diloom.path']);
done({ first, all: intervals, cleared: cleared.length });
''', dict(on, **{'diloom.agent.interval': 7}))
        self.assertEqual(out, {'first': [7 * 60_000], 'all': [7 * 60_000, 60_000], 'cleared': 1})
        self.assertEqual(self.node('done(intervals);'), [])  # off: no check

        # turned on from the view: a ticket looked for at once
        self.given(tickets=[ticket('7')])
        os.remove(os.path.join(self.root, 'slow'))
        out = self.node('await tree.setAuto(true); await settle(); done(vscodeLog.updates);')
        self.assertEqual(out, [['diloom.agent.auto', True, 1]])
        self.assertEqual([r[2] for r in self.runs()], ['7'])

    def test_the_agent_is_set_in_the_editor(self):
        """vscode.builds.006"""
        settings = json.load(open(PACKAGE, encoding='utf-8'))['contributes']['configuration']['properties']
        self.assertEqual({k: settings[k]['default'] for k in settings if k.startswith('diloom.agent.')},
                         {'diloom.agent.command': '', 'diloom.agent.minutes': 30, 'diloom.agent.auto': False,
                          'diloom.agent.interval': 5})
        self.given(tickets=[ticket('7')])
        self.node("await tree.build({ kind: 'ticket', project: model.projects[0], ticket: %s }); await settle(); done();"
                  % json.dumps(ticket('7')))
        self.assertEqual(self.runs(), [['agent', 'run', '7', '--json', '--minutes', '30',
                                        '--repo', self.shop, '--spec-root', self.shop]])
        self.given(tickets=[ticket('7')])
        out = self.node("await tree.build({ kind: 'ticket', project: model.projects[0], ticket: %s }); await settle(); "
                        "done(vscodeLog.messages);" % json.dumps(ticket('7')),
                        {'diloom.agent.command': '  my-agent --fast  ', 'diloom.agent.minutes': 12})
        self.assertEqual(self.runs(), [['agent', 'run', '7', '--json', '--minutes', '12', '--command', 'my-agent --fast',
                                        '--repo', self.shop, '--spec-root', self.shop]])
        self.assertIn('diloom: #7 was not built: stopped for the test.', out)


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheViewRefreshed(WithDiloom):
    """vscode.builds.001"""

    LINES = """
const fs = process.getBuiltinModule('fs');
const states = async () => { const top = await tree.getChildren(); const runs = top.find(i => i.group === 'runs');
  return runs ? (await tree.getChildren(runs)).map(i => i.run.state) : []; };
let redrawn = 0; tree.onDidChangeTreeData(() => { redrawn++; });
const becomes = state => fs.writeFileSync(%(status)s, JSON.stringify({ runs: [{ ref: '7', title: 'T', state, files: [], commits: [] }] }));
"""

    def view(self, body):
        self.given(runs=[run('7', 'running')])
        open(os.path.join(self.root, 'slow'), 'w').close()       # diloom answers in one second
        return self.node(self.LINES % {'status': json.dumps(os.path.join(self.root, 'status.json'))} + body)

    def test_an_answer_asked_before_the_end(self):
        # the run ends while the view reads it running: that answer comes last and is not kept
        seen = self.view("const before = states(); await tick(400); becomes('ready'); const redraw = tree.refresh();"
                         "await before; await redraw; done(await states());")
        self.assertEqual(seen, ['ready'])

    def test_a_line_stays_there_to_be_clicked(self):
        # VS Code forgets the lines as soon as it is told to redraw: told once the new ones are read
        seen = self.view("await states(); becomes('ready'); const redraw = tree.refresh(); await tick(300);"
                         "const during = redrawn; await redraw; const t = Date.now(); const got = await states();"
                         "done({ during, after: redrawn, got, quick: Date.now() - t < 500 });")
        self.assertEqual(seen, {'during': 0, 'after': 1, 'got': ['ready'], 'quick': True})

    def test_a_view_never_opened(self):
        # told at once, and nothing read for nobody
        seen = self.view("tree.refresh(); done({ redrawn, read: tree.cache.size });")
        self.assertEqual(seen, {'redrawn': 1, 'read': 0})


if __name__ == '__main__':
    unittest.main()
