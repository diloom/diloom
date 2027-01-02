"""The activation of the VS Code extension (editors/vscode/src/extension.ts): the diloom command it
finds, its language servers, the projects it watches, the setup and linking of specs, the project of a
command, the terminals and quiet runs, the product map and the badge of staged changes. activate() runs
under node with a fake of VS Code and of its language client (tests/vscode_ts.py); diloom is a shell
script that logs its calls, git a real repository."""
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
import urllib.parse

import vscode_ts

DILOOM = r'''#!/bin/sh
# written at once: two commands may run together
line=$(for a in "$@"; do printf '<%%s>' "$a"; done)
printf '%%s\n' "$line" >> "%(root)s/calls"
spec=; prev=
for a in "$@"; do [ "$prev" = --spec-root ] && spec="$a"; prev="$a"; done
case "$1" in
  init) case " $* " in *" --dry-run "*) [ -f "%(root)s/look.json" ] || { echo "unrecognized arguments: --dry-run" >&2; exit 2; }
          cat "%(root)s/look.json"; exit 2;; esac
        [ -f "%(root)s/init-fails" ] && { echo "Traceback" >&2; echo "PermissionError: no right to write here." >&2; exit 2; }
        mkdir -p "$spec/openspec" && echo 'profile: fastapi' > "$spec/openspec/config.yaml"; echo initialised;;
  lsp) [ "$2" = --check ] && [ -f "%(root)s/bare" ] && {
         echo "diloom lsp: the packages of the editor features are missing (pygls)" >&2; exit 3; }; true;;
  graph) [ -f "%(root)s/written.json" ] && cp "%(root)s/written.json" "$spec/openspec/graph.json"
         [ -f "%(root)s/graph-fails" ] && { echo "ERROR edge concerns a.001 -> role.x: unknown to role.x"; exit 1; }; true;;
  drift) mkdir -p "$PWD/.diloom"; echo report >> "$PWD/.diloom/drift-staged-report.md"
         [ -f "%(root)s/to-judge" ] && echo "1 request(s) written"; true;;
  next) echo '[{"step": "drift-staged", "pending": [{"request": "r/1.md", "answer": "a/1.json"}]}]';;
  diff) cat "%(root)s/diff.json";;
  estimate) cat "%(root)s/estimate.json";;
  product) if [ "$3" = Broken ]; then echo "first line" >&2; echo "the last error line" >&2; exit 3; fi
           echo "written $spec/openspec/products/fleet.md";;
esac
'''

ACTIVATE = '''
const vscode = await import('vscode');
const fs = await import('fs');
const context = { subscriptions: [], globalStorageUri: vscode.Uri.file(process.env.HOME + '/.storage'), extension: { id: 'diloom.diloom', packageJSON: { version: '0.1.1' } }, workspaceState: { m: new Map(), get(k) { return this.m.get(k); },
  update(k, v) { this.m.set(k, v); return Promise.resolve(); } } };
ext.SHARED.length = 0;      // a diloom or a uv of this machine is none of the tests' business
await ext.activate(context);
const tick = (ms = 30) => new Promise(r => setTimeout(r, ms));
const until = async f => { for (let i = 0; i < 400 && !f(); i++) { await tick(25); } };
// the language servers start once `diloom lsp --check` answered
const servers = n => until(() => (L.clients ?? []).length >= n);
const done = v => process.stdout.write(JSON.stringify(v ?? null), () => process.exit(0));
const L = vscodeLog;
const P = (spec, code) => new projects.Project(spec, code ?? spec);
const terms = () => L.terminals.map(t => ({ name: t.name, cwd: t.cwd, shellPath: t.shellPath, shellArgs: t.shellArgs, shown: t.shown }));
'''

LANGUAGES = ['python', 'php', 'typescript', 'typescriptreact', 'javascript', 'javascriptreact', 'xml']


def graph(*reqs):
    """A graph of requirements `reqs` ((id, [path::symbol, ...]), ...)."""
    nodes, edges, seen = [], [], set()
    for rid, symbols in reqs:
        nodes.append({'id': rid, 'type': 'requirement', 'module': 'shop', 'title': rid, 'status': 'confirmed'})
        for s in symbols:
            aid = 'artifact:' + s
            if aid not in seen:
                seen.add(aid)
                path, symbol = s.split('::')
                nodes.append({'id': aid, 'type': 'artifact', 'path': path, 'symbol': symbol, 'kind': 'function',
                              'lines': [1, 2]})
            edges.append({'from': aid, 'to': rid, 'type': 'implements'})
    return {'nodes': nodes, 'edges': edges}


class Activated(unittest.TestCase):
    """A home, a diloom played by a script and a project with specs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.bin = self.dir('bin')
        self.home = self.dir('home')
        self.diloom = self.script(os.path.join(self.bin, 'diloom'))
        self.shop = self.specs('shop')

    def tearDown(self):
        for _ in range(50):         # a command the editor left running still writes its line in `calls`
            try:
                return self.tmp.cleanup()
            except OSError:
                time.sleep(.1)
        self.tmp.cleanup()

    def dir(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def script(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(DILOOM % {'root': self.root})
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path

    def specs(self, *parts, code_root=None, g=None):
        path = self.dir(*parts)
        os.makedirs(os.path.join(path, 'openspec'), exist_ok=True)
        with open(os.path.join(path, 'openspec', 'config.yaml'), 'w', encoding='utf-8') as fh:
            fh.write('profile: fastapi\n' + ('code_root: %s\n' % code_root if code_root else ''))
        with open(os.path.join(path, 'openspec', 'graph.json'), 'w', encoding='utf-8') as fh:
            json.dump(g or graph(), fh)
        return path

    def activate(self, body, state=None, env=None):
        st = {'folders': [self.shop]}
        st.update(state or {})
        e = {'HOME': self.home, 'PATH': self.bin + ':/usr/bin:/bin'}
        e.update(env or {})
        return vscode_ts.run(ACTIVATE + body, state=st, imports=[('ext', 'extension'), ('projects', 'projects')],
                             env=e, cwd=self.home)

    def calls(self):
        try:
            with open(os.path.join(self.root, 'calls'), encoding='utf-8') as fh:
                return [re.findall(r'<(.*?)>', line) for line in fh]
        except FileNotFoundError:
            return []

    SERVERS = "await servers(1); done(L.clients.map(c => [c.serverOptions.command, c.serverOptions.args]));"


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheActivationOfTheExtension(Activated):

    def test_the_command_is_resolved(self):
        """vscode.extension.001"""
        lsp = ['lsp', '--repo', self.shop, '--spec-root', self.shop]
        self.assertEqual(self.activate(self.SERVERS), [[self.diloom, lsp]])
        self.assertEqual(self.activate(self.SERVERS, {'config': {'diloom.path': ' diloom --verbose -q '}}),
                         [[self.diloom, ['--verbose', '-q'] + lsp]])
        spaced = self.script(os.path.join(self.root, 'my tools', 'diloom x'))
        self.assertEqual(self.activate(self.SERVERS, {'config': {'diloom.path': spaced}}), [[spaced, lsp]])
        local = self.script(os.path.join(self.home, '.local', 'bin', 'diloom'))
        self.assertEqual(self.activate(self.SERVERS, env={'PATH': '/usr/bin:/bin'}), [[local, lsp]])
        # a folder named diloom where the editor runs, or in PATH, is no command
        os.makedirs(os.path.join(self.home, 'diloom'))
        os.makedirs(os.path.join(self.root, 'early', 'diloom'))
        self.assertEqual(self.activate(self.SERVERS, env={'PATH': os.path.join(self.root, 'early') + ':' + self.bin}),
                         [[self.diloom, lsp]])
        missing = self.activate('await tick(400); done([(L.clients ?? []).length, L.messages]);', {'config': {'diloom.path': '/nowhere/diloom'}})
        self.assertEqual(missing[0], 0)
        self.assertTrue(any('not at /nowhere/diloom, where the setting diloom.path says' in m for m in missing[1]), missing[1])
        # specs kept apart: --repo is the code, --spec-root the specs
        code = self.dir('depot')
        specs = self.specs('_specs', 'depot')
        self.assertEqual(self.activate(self.SERVERS, {'folders': [code], 'config': {'diloom.projects': {code: specs}}}),
                         [[self.diloom, ['lsp', '--repo', code, '--spec-root', specs]]])

    def test_one_language_server_per_project(self):
        """vscode.extension.002"""
        depot = self.specs('depot')
        out = self.activate('''
await servers(2);
const first = L.clients.map(c => ({ name: c.name, cwd: c.serverOptions.options.cwd, started: c.started,
  selector: c.clientOptions.documentSelector }));
await vscode.commands.executeCommand('diloom.restart'); await servers(4);
const restarted = [L.clients.slice(0, 2), L.clients.slice(2)].flatMap(two => two.sort((a, b) => a.name < b.name ? -1 : 1)).map(c => [c.name, c.started, c.stopped]);
await ext.deactivate();
done({ first, restarted, after: L.clients.map(c => c.stopped) });
''', {'folders': [self.shop, depot]})
        self.assertEqual([(c['name'], c['cwd'], c['started']) for c in sorted(out['first'], key=lambda c: c['name'])],
                         [('diloom (depot)', depot, True), ('diloom (shop)', self.shop, True)])
        shop = next(c for c in out['first'] if c['name'] == 'diloom (shop)')['selector']
        self.assertEqual(shop[:len(LANGUAGES)], [{'scheme': 'file', 'language': lang, 'pattern': self.shop + '/**'}
                                                 for lang in LANGUAGES])
        self.assertEqual(shop[len(LANGUAGES):], [
            {'scheme': 'file', 'pattern': self.shop + '/openspec/specs/**/spec.md'},
            {'scheme': 'file', 'pattern': self.shop + '/openspec/journeys/*.md'}])
        self.assertEqual(out['restarted'], [['diloom (depot)', True, True], ['diloom (shop)', True, True],
                                            ['diloom (depot)', True, False], ['diloom (shop)', True, False]])
        self.assertEqual(out['after'], [True] * 4)

        missing = self.activate('''
await vscode.commands.executeCommand('diloom.restart');
done(L.messages.filter(m => m.includes('is not at nope-xyz')));
''', {'folders': [self.shop, depot], 'config': {'diloom.path': 'nope-xyz'}})
        self.assertEqual(len(missing), 1)   # once per session
        self.assertIn('uv tool install --python ">=3.10" "diloom[lsp]"', missing[0])

        failed = self.activate('await until(() => L.messages.length); done(L.messages);', {'lspFails': True})
        self.assertTrue(any(m.startswith('diloom: hovers and links are off in shop: its language server did not start') for m in failed), failed)
        open(os.path.join(self.root, 'bare'), 'w').close()
        bare = self.activate("await until(() => L.messages.length); await vscode.commands.executeCommand('diloom.restart'); await tick(800); "
                             "done([(L.clients ?? []).length, L.messages]);", {'folders': [self.shop, depot]})
        self.assertEqual((bare[0], len(bare[1])), (0, 1), 'its packages missing: said once, no server started')
        self.assertIn('Everything else works.', bare[1][0])

    def test_projects_are_found_again_and_watched(self):
        """vscode.extension.003"""
        g = os.path.join(self.shop, 'openspec', 'graph.json')
        out = self.activate('''
const seen = {};
await servers(1);
seen.context = L.commands.filter(c => c[0] === 'setContext' && !c[1].startsWith('diloom.done.'));
seen.done = Object.fromEntries(L.commands.filter(c => c[0] === 'setContext' && c[1].startsWith('diloom.done.')).map(c => c.slice(1)));
seen.watched = L.watchers.map(w => [w.base, w.pattern]);
await vscode.commands.executeCommand('diloom.findRequirement');
fs.writeFileSync(%(g)s, JSON.stringify(%(graph)s));
L.watchers[0].fire('change');
await servers(2);
await vscode.commands.executeCommand('diloom.findRequirement');
seen.found = L.dialogs.filter(d => d[0] === 'quickPick').map(d => d[2]);
seen.restarted = L.clients.map(c => c.stopped);
L.watchers[0].fire('delete');
await tick(1200);
seen.deleted = L.clients.length;
const journeys = L.views['diloom.journeys'].provider;
const listed = () => fs.readFileSync(%(calls)s, 'utf8').split('\\n').filter(l => l.startsWith('<journeys>')).length;
await journeys.getChildren(); await journeys.getChildren();
seen.lists = [listed()];
L.watchers[1].fire('change'); await journeys.getChildren();
L.watchers[2].fire('create'); await journeys.getChildren();
seen.lists.push(listed());
vscodeFire.config(['diloom.agent']); await tick();
seen.unrelated = L.watchers.length;
vscodeFire.config(['diloom.projects']); await tick();
seen.settings = [L.watchers.length, L.watchers.slice(0, 4).every(w => w.disposed)];
vscodeFire.folders(); await tick();
seen.folders = L.watchers.length;
done(seen);
''' % {'g': json.dumps(g), 'graph': json.dumps(graph(('shop.a.001', []))),
       'calls': json.dumps(os.path.join(self.root, 'calls'))})
        self.assertEqual(out['context'], [['setContext', 'diloom.hasRequirements', False], ['setContext', 'diloom.hasSuspects', False],
                                          ['setContext', 'diloom.hasProject', True]])
        self.assertEqual(out['done'], {'diloom.done.command': True, 'diloom.done.changes': False, 'diloom.done.project': True,
                                       'diloom.done.requirements': False})
        openspec = os.path.join(self.shop, 'openspec')
        self.assertEqual(out['watched'], [[openspec, 'graph.json'],
                                          [openspec, '{config.yaml,config.yml,products/*.md}'],
                                          [os.path.join(openspec, 'journeys'), '*.md'],
                                          [os.path.join(self.shop, '.diloom'), 'drift-staged-report.md'],
                                          ['', '**/{*.py,*.php,*.ts,*.tsx,*.js,*.jsx,*.mjs,*.cjs,*.mts,*.cts,*.xml,*.csv,.coverage,.diloom-accepted.yml}']])   # the Changes view
        self.assertEqual(out['found'], [[], ['$(pass) shop.a.001']])   # the model reloaded
        self.assertEqual(out['restarted'], [True, False])                # and its server restarted
        self.assertEqual(out['deleted'], 2)                              # a deleted graph: no restart
        self.assertEqual(out['lists'], [1, 3])                           # each change lists them again
        self.assertEqual(out['unrelated'], 5)
        self.assertEqual(out['settings'], [9, True])
        self.assertEqual(out['folders'], 13)

        none = self.activate("done(L.commands.filter(c => !c[1].startsWith('diloom.done.')));", {'folders': [self.dir('empty')]})
        self.assertEqual(none, [['setContext', 'diloom.hasRequirements', False], ['setContext', 'diloom.hasSuspects', False],
                                ['setContext', 'diloom.hasProject', False]])

    def look(self, units=(), below=(), profile='fastapi'):
        """What `diloom init --dry-run --json` answers."""
        with open(os.path.join(self.root, 'look.json'), 'w', encoding='utf-8') as fh:
            json.dump({'profile': profile, 'label': 'Python web application' if profile else '', 'units': list(units),
                       'below': [{'path': p, 'profile': 'nextjs', 'label': 'Next.js', 'units': u} for p, u in below]}, fh)

    def estimate(self, *units):
        with open(os.path.join(self.root, 'estimate.json'), 'w', encoding='utf-8') as fh:
            json.dump({'units': [dict({'unit': name, 'files': 3, 'lines': 1234, 'symbols': 10, 'tests': 1, 'agent': 45_200,
                                       'requirements': 0, 'split': False, 'no_tests': False}, **extra) for name, extra in units],
                       'products': []}, fh)

    def written(self, *reqs):
        """The graph `diloom graph` writes from now on."""
        with open(os.path.join(self.root, 'written.json'), 'w', encoding='utf-8') as fh:
            json.dump(graph(*reqs), fh)

    SET_UP = "await vscode.commands.executeCommand('diloom.setup'); await tick(); done(L);"

    def test_setting_up_specs(self):
        """vscode.extension.004"""
        code = self.dir('garage')
        apart = os.path.join(self.home, 'specs', 'garage')
        self.look(units=['app', 'fleet'])
        self.estimate(('app', {'symbols': 3}), ('fleet', {'symbols': 40}), ('repairs', {'symbols': 12, 'lines': 300}))
        out = self.activate(self.SET_UP, {'folders': [code], 'answers': ['separate folder', '~/specs/garage', 'Change the Units']})
        self.assertEqual(out['dialogs'][0], ['quickPick', 'Where should the specs be kept?',
                                             ['$(repo) With the code', '$(folder) In a separate folder']])
        self.assertEqual(out['dialogs'][1], ['inputBox', 'Folder of the specs, created if missing',
                                             os.path.join(self.root, '_specs', 'garage')])
        self.assertIn(['init', '--repo', code, '--spec-root', apart, '--ci', 'none'], self.calls())
        self.assertIn('$ %s init --repo %s --spec-root %s --ci none\n' % (self.diloom, code, apart), out['output'])
        self.assertIn(['diloom.projects', {code: apart}, 1], out['updates'])
        self.assertIn(['diloom.units.focus'], out['commands'])
        self.assertEqual(out['messages'][-1], 'diloom: garage is ready, with 3 units to describe. Start with repairs (300 lines): '
                                              'a model writes its requirements, then you check them.')
        self.assertEqual(out['dialogs'][-1][2], ['Extract repairs', 'Change the Units'])
        self.assertEqual(out['shown'], [os.path.join(apart, 'openspec', 'config.yaml')])

        os.remove(os.path.join(self.root, 'calls'))
        self.estimate()
        inside = self.activate(self.SET_UP, {'folders': [code], 'answers': ['With the code']})
        self.assertIn(['init', '--repo', code, '--spec-root', code, '--ci', 'none'], self.calls())
        self.assertEqual(inside['updates'], [])
        self.assertTrue(os.path.isfile(os.path.join(code, 'openspec', 'config.yaml')))
        self.assertIn('found no unit to describe', inside['messages'][-1])
        self.assertEqual(inside['dialogs'][-1][2], ['Name the Units'])

        # specs already there: used as they are, unless they describe another folder
        inits = lambda: [c for c in self.calls() if c[0] == 'init' and '--dry-run' not in c]      # noqa: E731
        os.remove(os.path.join(self.root, 'calls'))
        answers = ['separate folder', apart]
        held = self.activate(self.SET_UP, {'folders': [code], 'answers': answers + [None]})
        self.assertIn('There are already specs in garage.', held['messages'])
        self.assertEqual((inits(), held['updates']), ([], []))
        used = self.activate(self.SET_UP, {'folders': [code], 'answers': answers + ['Use Them']})
        self.assertEqual((inits(), used['updates'][0][1]), ([], {code: apart}))
        with open(os.path.join(apart, 'openspec', 'config.yaml'), 'w', encoding='utf-8') as fh:
            fh.write('code_root: /elsewhere\n')
        other = self.activate(self.SET_UP, {'folders': [code], 'answers': answers + ['Use Them', None]})
        self.assertIn('These specs describe another folder: elsewhere.', other['messages'])
        self.assertEqual(other['updates'], [])

    def test_what_is_found_before_anything_is_written(self):
        """vscode.extension.015"""
        code = self.dir('garage')
        self.dir('garage', 'web', 'front')
        self.estimate()
        inits = lambda: [c for c in self.calls() if c[0] == 'init' and '--dry-run' not in c]      # noqa: E731
        # several applications: one is chosen, its specs go with it
        self.look(profile=None, below=[('back', ['app']), ('web/front', ['orders', 'socle'])])
        out = self.activate(self.SET_UP, {'folders': [code], 'answers': ['web/front', 'With the code']})
        self.assertEqual(out['dialogs'][0], ['quickPick', 'Which one to describe first? The others can follow.', ['back', 'web/front']])
        front = os.path.join(code, 'web', 'front')
        self.assertEqual(inits(), [['init', '--repo', front, '--spec-root', front, '--ci', 'none']])
        again = self.activate(self.SET_UP, {'folders': [code], 'found': [os.path.join(front, 'openspec', 'config.yaml')]})
        self.assertEqual(again['dialogs'][0][2], ['back'], 'the one set up is no longer offered')
        # nothing to describe: said, nothing asked nor written
        self.look(profile=None)
        none = self.activate(self.SET_UP, {'folders': [code]})
        self.assertIn('diloom: found no code to describe in garage.', none['messages'][-1])
        self.assertEqual((none['dialogs'], len(inits())), ([], 1))
        # a diloom too old to look: set up as before
        os.remove(os.path.join(self.root, 'look.json'))
        self.activate(self.SET_UP, {'folders': [code], 'answers': ['With the code']})
        self.assertEqual(len(inits()), 2)

    def test_a_setup_that_fails_says_why(self):
        """vscode.extension.004"""
        code = self.dir('bare')
        self.look(units=['app'])
        open(os.path.join(self.root, 'init-fails'), 'w').close()
        failed = self.activate(self.SET_UP, {'folders': [code], 'answers': ['separate folder', '~/specs/bare', 'Show Details']})
        self.assertIn('diloom: the specs of bare were not set up: no right to write here.', failed['messages'])
        self.assertIn('PermissionError: no right to write here.\n', ''.join(failed['output']))
        self.assertIn('<shown>', failed['output'])
        self.assertEqual((failed['updates'], os.path.exists(os.path.join(self.home, 'specs'))), ([], False), 'nothing left behind')
        self.assertIn(['vscode.openFolder'], self.activate(self.SET_UP, {'folders': [], 'answers': ['Open Folder']})['commands'])

    def test_the_command_is_missing(self):
        """vscode.extension.016"""
        code = self.dir('bare')
        self.look(units=['app'])
        self.estimate()
        away = {'folders': [code], 'config': {'diloom.path': '/nowhere/diloom'}}
        guide = self.activate(self.SET_UP, dict(away, answers=['How to Install']))
        self.assertIn('Install it with `uv tool install --python ">=3.10" "diloom[lsp]"`: it is then found by itself.', guide['messages'][0])
        self.assertIn(['workbench.action.openWalkthrough', 'diloom.diloom#first-steps', False], guide['commands'])
        self.assertIn(['setContext', 'diloom.done.command', False], guide['commands'])
        chosen = self.activate(self.SET_UP, dict(away, answers=['Choose the File…', self.diloom, 'With the code']))
        self.assertEqual(chosen['updates'][0], ['diloom.path', self.diloom, 1])
        self.assertTrue(os.path.isfile(os.path.join(code, 'openspec', 'config.yaml')), 'the setup goes on')
        late = os.path.join(self.root, 'late', 'diloom')
        self.dir('late')
        found = self.activate('fs.copyFileSync(%s, %s); await tick(3400); done(L.messages);' % (json.dumps(self.diloom), json.dumps(late)),
                              {'folders': [code], 'config': {'diloom.path': late}})
        self.assertIn('diloom: the command is found: the views now read your code.', found)

    def tool(self, name, script):
        path = os.path.join(self.dir('tools'), name)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('#!/bin/sh\n' + script)
        os.chmod(path, 0o755)
        return path

    def test_installed_from_the_editor(self):
        """vscode.extension.020: with uv, once agreed; the views then read the code"""
        code = self.dir('bare')
        local = os.path.join(self.home, '.local', 'bin')
        self.tool('uv', 'pwd >> %s/where; echo "$@" >> %s/uv-calls\n[ -f %s/offline ] && { echo "error: Failed to fetch: simple/diloom" >&2;'
                        ' echo "  Caused by: refused (os error 61)" >&2; exit 2; }\nmkdir -p %s && cp %s %s/diloom\n'
                  % (self.root, self.root, self.root, local, self.diloom, local))
        away = {'folders': [code], 'extensions': []}
        env = {'PATH': os.path.join(self.root, 'tools') + ':/usr/bin:/bin'}
        go = "await vscode.commands.executeCommand('diloom.install'); done({ messages: L.messages, dialogs: L.dialogs, commands: L.commands, output: L.output, clipboard: L.clipboard });"

        def asked():
            path = os.path.join(self.root, 'uv-calls')
            if not os.path.exists(path):
                return []
            with open(path, encoding='utf-8') as fh:
                return fh.read().splitlines()
        refused = self.activate(go, away, env)
        self.assertEqual(asked(), [], 'nothing runs before the user agrees')
        question = refused['dialogs'][0]
        self.assertEqual((question[1], question[2]), ('Install the diloom command?', ['Install']))
        self.assertIn('tool install --python ">=3.10" "diloom[lsp]"', question[3], 'as typed in a terminal')
        open(os.path.join(self.root, 'offline'), 'w').close()
        failed = self.activate(go, dict(away, answers=['Install', 'Copy the Command']), env)
        self.assertEqual(failed['messages'][-1], 'diloom: its command was not installed: Failed to fetch: simple/diloom.')
        self.assertIn('Caused by: refused', ''.join(failed['output']))
        self.assertEqual(failed['clipboard'], ['uv tool install --python ">=3.10" "diloom[lsp]"'])
        os.remove(os.path.join(self.root, 'offline'))
        done = self.activate(go, dict(away, answers=['Install']), env)
        self.assertEqual(asked()[-1], 'tool install --python >=3.10 diloom[lsp]')
        self.assertEqual(done['messages'][1:], ['diloom: its command is installed: the views now read your code.'])
        self.assertIn(['setContext', 'diloom.done.command', True], done['commands'])
        with open(os.path.join(self.root, 'where'), encoding='utf-8') as fh:
            self.assertEqual(set(fh.read().split()), {self.home}, 'never from the open folder')
        again = self.activate(go, away, env)
        self.assertIn('diloom: its command is already installed: ~/.local/bin/diloom.', again['messages'][0])
        self.assertEqual(len(asked()), 2)

    def test_the_way_to_install(self):
        """vscode.extension.020: pipx without uv, then a Python recent enough, in a folder of the extension"""
        own = os.path.join(self.root, 'own')
        pipx = self.tool('pipx', '[ "$1" = environment ] && echo %s || { mkdir -p %s && cp %s %s/diloom; }\n'
                         % ((os.path.join(self.root, 'px'),) * 2 + (self.diloom, os.path.join(self.root, 'px'))))
        old = self.tool('python3', 'exit 1\n')
        new = self.tool('python3.12', 'case "$1$2" in -mvenv) mkdir -p "$4/bin"; cp "$0" "$4/bin/python";; '
                        '-mpip) echo "$@" >> %s/pip; [ -f %s/offline ] && { echo "ERROR: No matching distribution" >&2; exit 1; }; '
                        'cp %s "$(dirname "$0")/diloom";; esac\n' % (self.root, self.root, self.diloom))

        def install(tools, answers=('Install',), body='install'):
            return vscode_ts.run('''
const vscode = await import('vscode');
const have = %s; const own = %s;
const output = vscode.window.createOutputChannel('diloom');
const file = await i.install(n => have[n] ?? [], own, () => false, output);
out({ file: file ?? null, messages: vscodeLog.messages, dialogs: vscodeLog.dialogs, opened: vscodeLog.opened });
''' % (json.dumps(tools), json.dumps(own)), state={'answers': list(answers)}, imports=[('i', 'install')], cwd=self.home)
        self.assertEqual(install({'pipx': [pipx]})['file'], os.path.join(self.root, 'px', 'diloom'),
                         'put where the extension does not look: its file is given')
        # a pipx on a Python too old is given a recent one of the computer, else uv is offered
        stuck = self.tool('pipx-old', '[ "$3" = PIPX_DEFAULT_PYTHON ] && { echo %s; exit; }\nexec %s "$@"\n' % (old, pipx))
        given = install({'pipx': [stuck], 'python3': [old], 'python3.12': [new]})
        self.assertIn(f'pipx-old install --python {new} "diloom[lsp]"', given['dialogs'][0][3])
        self.assertEqual(given['file'], os.path.join(self.root, 'px', 'diloom'))
        self.assertEqual(install({'pipx': [stuck], 'python3': [old]}, ['Get uv'])['opened'],
                         ['https://docs.astral.sh/uv/getting-started/installation/'])
        none = install({'python3': [old]}, ['Get uv'])
        self.assertIn('needs uv, pipx, or Python 3.10 or later, and none was found', none['messages'][0])
        self.assertEqual((none['file'], none['opened']), (None, ['https://docs.astral.sh/uv/getting-started/installation/']))
        open(os.path.join(self.root, 'offline'), 'w').close()
        pythons = {'python3': [old], 'python3.12': [new]}
        failed = install(pythons)
        self.assertEqual(failed['messages'][-1], 'diloom: its command was not installed: No matching distribution.')
        self.assertFalse(os.path.exists(own), 'nothing left behind')
        os.remove(os.path.join(self.root, 'offline'))
        self.assertIn('a terminal does not find it', install(pythons)['dialogs'][0][3])
        self.assertTrue(os.path.isfile(os.path.join(own, 'bin', 'diloom')))
        open(os.path.join(self.root, 'offline'), 'w').close()
        install(pythons)
        self.assertTrue(os.path.isfile(os.path.join(own, 'bin', 'diloom')), 'an update that fails keeps what works')
        # and the extension finds it there
        shutil.copytree(own, os.path.join(self.home, '.storage', 'command'))
        found = self.activate(self.SERVERS, env={'PATH': '/usr/bin:/bin'})
        self.assertEqual(found[0][0], os.path.join(self.home, '.storage', 'command', 'bin', 'diloom'))

    def test_the_first_steps_are_complete(self):
        """vscode.extension.016: every page, command and context the guide names exists"""
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'editors', 'vscode')
        with open(os.path.join(root, 'package.json'), encoding='utf-8') as fh:
            contributes = json.load(fh)['contributes']
        with open(os.path.join(root, 'src', 'extension.ts'), encoding='utf-8') as fh:
            source = fh.read()
        [guide] = contributes['walkthroughs']
        self.assertEqual([st['id'] for st in guide['steps']], ['command', 'changes', 'setup', 'extract', 'read'])
        declared = {c['command'] for c in contributes['commands']}
        for step in guide['steps']:
            self.assertTrue(os.path.isfile(os.path.join(root, step['media']['markdown'])), step['id'])
            for command in re.findall(r'\(command:(diloom\.[\w.]+)', step['description']):
                self.assertTrue(command in declared or command.endswith('.focus'), command)
            for event in step['completionEvents']:
                kind, name = event.split(':')
                if kind == 'onContext':
                    self.assertIn("'%s'" % name, source)

    def test_what_was_done_before_the_guide_is_ticked(self):
        """vscode.extension.016: VS Code ticks a step when its context becomes true after the guide is loaded"""
        [before, after] = self.activate('''
await servers(1); await tick();
const from = L.commands.length;
await vscode.commands.executeCommand('diloom.firstSteps');
const all = L.commands.slice(from);
const at = all.findIndex(c => c[0] === 'workbench.action.openWalkthrough');
const said = some => Object.fromEntries(some.filter(c => c[0] === 'setContext').map(c => c.slice(1)));
done([said(all.slice(0, at)), said(all.slice(at))]);''')
        self.assertEqual(set(before.values()), {False})
        self.assertEqual(after, {'diloom.done.command': True, 'diloom.done.changes': False, 'diloom.done.project': True,
                                 'diloom.done.requirements': False})

    def test_git_says_what_it_opens_and_commits(self):
        """vscode.changes.004: a repository started, then its first commit, are read without a click"""
        with open(self.diloom, 'w', encoding='utf-8') as fh:
            fh.write('#!/bin/sh\n[ "$1" = diff ] && { echo x >> %s/diffs; echo "fatal: $(cat %s/state)" >&2; exit 2; }\n' % (self.root, self.root))
        state = os.path.join(self.root, 'state')
        with open(state, 'w', encoding='utf-8') as fh:
            fh.write('not a git repository')
        out = self.activate('''
const view = L.views['diloom.changes'].provider;
const first = async () => (await view.getChildren())[0].text;
const said = [await first()];
fs.writeFileSync(%(s)s, 'Needed a single revision');
const moved = vscodeFire.repository({ name: 'main' });
await tick(1300); said.push(await first());
fs.writeFileSync(%(s)s, 'boom');
moved({ name: 'main', commit: 'abc' });
await tick(1300); said.push(await first());
done(said);''' % {'s': json.dumps(state)}, {'extensions': ['vscode.git']})
        self.assertEqual(out, ['This folder is not in a git repository', 'This repository has no commit yet', 'The comparison failed'])

    def test_the_help(self):
        """vscode.extension.019"""
        body = ("await vscode.commands.executeCommand('diloom.openDocs'); "
                "await vscode.commands.executeCommand('diloom.reportProblem'); done(L.opened);")
        with open(self.diloom, 'w', encoding='utf-8') as fh:
            fh.write('#!/bin/sh\necho "diloom 0.1.0"\n')
        docs, issue = self.activate(body)
        self.assertEqual(docs, 'https://diloom.dev/docs/')
        page, _, query = issue.partition('?')
        self.assertEqual(page, 'https://github.com/diloom/diloom/issues/new')
        report = urllib.parse.parse_qs(query)['body'][0]
        for line in ('- extension: 0.1.1', '- diloom command: 0.1.0', '- editor: Cursor 1.99.0'):
            self.assertIn(line, report)
        self.assertNotIn(self.root, report, 'nothing of the project')
        self.assertFalse(set('#&') & set(report))
        self.assertIn('- diloom command: not found', urllib.parse.unquote(
            self.activate(body, {'config': {'diloom.path': '/nowhere/diloom'}})[1]))
        lost = self.activate(self.SET_UP, {'folders': [self.dir('empty')], 'config': {'diloom.path': '/nowhere/diloom'},
                                           'answers': ['Troubleshooting']})
        self.assertEqual(lost['opened'], ['https://diloom.dev/docs/troubleshooting/#diloom-command-not-found'])
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
        with open(os.path.join(root, 'docs', 'troubleshooting.md'), encoding='utf-8') as fh:
            self.assertIn('### `diloom: command not found`\n', fh.read(), 'the heading the link leads to')
        with open(os.path.join(root, 'editors', 'vscode', 'package.json'), encoding='utf-8') as fh:
            menu = json.load(fh)['contributes']['menus']['view/title']
        self.assertEqual([m['command'] for m in menu if m['when'] == r'view =~ /^diloom\./'],
                         ['diloom.firstSteps', 'diloom.openDocs', 'diloom.reportProblem'])

    def test_linking_a_specs_folder(self):
        """vscode.extension.005"""
        code = self.dir('garage')
        specs = self.specs('_specs', 'garage', code_root='../../garage')
        body = "await vscode.commands.executeCommand('diloom.linkSpecs'); await tick(); if (L.updates.length) { await servers(1); } done(L);"
        out = self.activate(body, {'folders': [code], 'answers': [os.path.join(specs, 'openspec')]})
        self.assertEqual(out['dialogs'][0][:2], ['openDialog', 'Specs of garage: the folder that holds openspec/'])
        self.assertEqual(out['updates'], [['diloom.projects', {code: specs}, 1]])
        self.assertIn('diloom: garage now shows the specs of %s.' % specs, out['messages'])
        self.assertEqual([c['serverOptions']['args'][-3:] for c in out['clients']], [[code, '--spec-root', specs]])

        empty = self.dir('nothing')
        refused = self.activate(body, {'folders': [code], 'answers': [empty, 'Choose Another', specs]})
        self.assertIn('diloom: there are no specs in nothing. Choose the folder that holds openspec/, with its config.yaml.', refused['messages'])
        self.assertEqual(refused['updates'], [['diloom.projects', {code: specs}, 1]], 'another one chosen')

        other = self.specs('_specs', 'other', code_root='/elsewhere')
        asked = self.activate(body, {'folders': [code], 'answers': [other, None]})
        self.assertIn('These specs describe another folder: elsewhere.', asked['messages'])
        self.assertEqual(asked['updates'], [])
        anyway = self.activate(body, {'folders': [code], 'answers': [other, 'Use Them Anyway']})
        self.assertEqual(anyway['updates'], [['diloom.projects', {code: other}, 1]])

    def test_the_project_of_a_command(self):
        """vscode.extension.006"""
        depot = self.specs('depot')
        both = {'folders': [self.shop, depot]}
        cwd = "done(L.terminals.map(t => t.cwd).concat(L.dialogs.map(d => d[1])));"
        given = self.activate("await vscode.commands.executeCommand('diloom.rebuild', P(%s)); " % json.dumps(depot)
                              + cwd, both)
        self.assertEqual(given, [depot])
        active = self.activate("await vscode.commands.executeCommand('diloom.rebuild'); " + cwd,
                               dict(both, active=os.path.join(depot, 'src', 'x.py')))
        self.assertEqual(active, [depot])
        asked = self.activate("await vscode.commands.executeCommand('diloom.rebuild'); " + cwd,
                              dict(both, answers=['depot'], exits=[0]))
        self.assertEqual(asked, [depot, 'Which project?'])
        dismissed = self.activate("await vscode.commands.executeCommand('diloom.rebuild'); " + cwd, both)
        self.assertEqual(dismissed, ['Which project?'])
        alone = self.activate("await vscode.commands.executeCommand('diloom.rebuild'); " + cwd, {'exits': [0]})
        self.assertEqual(alone, [self.shop])

    def test_commands_run_in_a_terminal_or_quietly(self):
        """vscode.extension.007"""
        shop = self.specs('my shop')
        out = self.activate('''
for (const c of ['diloom.rebuild', 'diloom.buildSite', 'diloom.next', 'diloom.precommit']) {
  await vscode.commands.executeCommand(c);
}
await tick();
done({ terms: terms(), messages: L.messages, quote: [ext.quoteArg('plain/path-1.0', false), ext.quoteArg("it's mine", false),
  ext.quoteArg('$(rm -rf /)', false), ext.quoteArg('a b', true), ext.quoteArg('50%', true), ext.quoteArg('say "x"', true)] });
''', {'folders': [shop], 'exits': [0, 0, 0, 3]})
        self.assertEqual(out['messages'], ['diloom: the site of my shop is built.',
                                           'diloom: The pre-commit check stopped on an error. The terminal below says why.'])
        tail = " --repo '%s' --spec-root '%s'" % (shop, shop)
        self.assertEqual(out['terms'], [
            {'name': 'diloom graph (my shop)', 'cwd': shop, 'shellPath': '/bin/sh',
             'shellArgs': ['-c', self.diloom + ' graph' + tail], 'shown': True},
            {'name': 'diloom site (my shop)', 'cwd': shop, 'shellPath': '/bin/sh',
             'shellArgs': ['-c', self.diloom + ' graph' + tail + ' && ' + self.diloom
                           + ' render --site public --no-llm' + tail], 'shown': True},
            {'name': 'diloom next (my shop)', 'cwd': shop, 'shellPath': '/bin/sh',
             'shellArgs': ['-c', self.diloom + ' next' + tail], 'shown': True},
            {'name': 'diloom precommit (my shop)', 'cwd': shop, 'shellPath': '/bin/sh',
             'shellArgs': ['-c', self.diloom + ' precommit' + tail], 'shown': True}])
        self.assertEqual(out['quote'], ['plain/path-1.0', "'it'\\''s mine'", "'$(rm -rf /)'",
                                        '"a b"', '"50"^%""', '"say ""x"""'])
        line = out['terms'][1]['shellArgs'][1]
        self.assertEqual(subprocess.run(['/bin/sh', '-c', line], cwd=shop, env={'PATH': '/usr/bin:/bin'}).returncode, 0)
        calls = self.calls()        # what the editor started before may still be writing here: no place is certain
        self.assertIn(['graph', '--repo', shop, '--spec-root', shop], calls)
        self.assertIn(['render', '--site', 'public', '--no-llm', '--repo', shop, '--spec-root', shop], calls)

        quiet = self.activate('''
await vscode.commands.executeCommand('diloom.newProduct');
await vscode.commands.executeCommand('diloom.newProduct');
done({ messages: L.messages, shown: L.shown, terminals: L.terminals.length });
''', {'answers': ['Broken', 'Fleet']})
        self.assertIn('diloom: the product was not created: the last error line.', quiet['messages'])
        self.assertEqual(quiet['shown'], [os.path.join(self.shop, 'openspec', 'products', 'fleet.md')])
        self.assertEqual(quiet['terminals'], 0)
        self.assertEqual(self.calls()[-1], ['product', 'new', 'Fleet', '--repo', self.shop, '--spec-root', self.shop])

    EXTRACT = """
await vscode.commands.executeCommand('diloom.extractUnit'); await tick();
await until(() => !L.terminals.length || L.messages.length > 1 || L.clipboard.length); await tick();
await until(() => L.panels.every(p => /shop\\.a\\.\\d+/.test(p.webview.html)));      // the sheet is written after its panel opens
done({ dialogs: L.dialogs, terms: L.terminals.map(t => [t.name, t.shellArgs[1], t.env ?? null]),
  clipboard: L.clipboard, messages: L.messages, panels: L.panels.map(p => /shop\\.a\\.\\d+/.exec(p.webview.html)?.[0] ?? p.title), commands: L.commands.map(c => c[0]) });
"""

    def test_extracting_a_unit(self):
        """vscode.extension.008"""
        self.script(os.path.join(self.bin, 'claude'))
        self.estimate(('sales', {}), ('stock', {'split': True, 'symbols': 400}), ('done', {'requirements': 5}))
        now = self.activate(self.EXTRACT, {'answers': ['sales', 'Extract with Claude Code']})
        self.assertEqual(now['dialogs'][0], ['quickPick', 'Unit to extract', ['sales']])   # no requirement, not too big
        self.assertEqual(now['dialogs'][1][:3], ['message', 'Write the requirements of sales?',
                                                ['Extract with Claude Code', 'Ask My Assistant']])
        self.assertIn('(3 files, 1234 lines, about 45k tokens)', now['dialogs'][1][3])
        self.assertIn('This code is sent to the provider of the model.', now['dialogs'][1][3])
        tail = ' --repo %s --spec-root %s' % (self.shop, self.shop)
        self.assertEqual(now['terms'], [['diloom extract sales (shop)', self.diloom + ' bundle sales --run' + tail,
                                         {'SPEC_LLM_PROVIDER': 'claude-code'}]])

        later = self.activate(self.EXTRACT, {'answers': ['sales', 'Ask My Assistant'], 'exits': [0]})
        self.assertEqual(later['terms'], [['diloom extract sales (shop)', self.diloom + ' bundle sales --delegate' + tail, None]])
        self.assertEqual(later['clipboard'], [
            'Answer the pending diloom requests (run `%s next%s`), then run `%s bundle sales --collect%s` until nothing is pending, '
            'then `%s graph%s`.' % (self.diloom, tail, self.diloom, tail, self.diloom, tail)])
        self.assertEqual(self.activate(self.EXTRACT, {'answers': ['sales', None]})['terms'], [])
        os.remove(os.path.join(self.bin, 'claude'))
        without = self.activate(self.EXTRACT, {'answers': ['sales', None]})
        if not any(os.path.exists(os.path.join(d, 'claude')) for d in ('/opt/homebrew/bin', '/usr/local/bin')):
            self.assertEqual(without['dialogs'][1][2], ['Ask My Assistant'], 'Claude Code is offered where it is installed')

        clicked = """
await vscode.commands.executeCommand('diloom.extractUnit', { kind: 'unit', project: P(%s), info: %s }); await tick();
done({ terms: L.terminals.map(t => [t.name, t.shellArgs[1]]), messages: L.messages, shown: L.shown });
""" % (json.dumps(self.shop), json.dumps({'unit': 'stock', 'files': 9, 'lines': 9000, 'symbols': 400, 'split': True}))
        split = self.activate(clicked, {'answers': ['Split It', 'Check the Parts'], 'exits': [0]})
        self.assertTrue(split['messages'][0].startswith('diloom: stock is too big to be read at once (400 symbols). diloom can split it'))
        self.assertEqual(split['terms'], [['diloom split (shop)', self.diloom + ' split stock --write' + tail]])
        config = os.path.join(self.shop, 'openspec', 'config.yaml')
        self.assertEqual((split['messages'][1], split['shown']), ('diloom: stock is split: its parts are in the Specs view.', [config]))
        with open(config, 'w', encoding='utf-8') as fh:
            fh.write('profile: laravel\n')
        by_hand = self.activate(clicked)
        self.assertEqual(by_hand['messages'], ['diloom: stock is too big to be read at once (400 symbols). '
                                               'Split it into smaller units in this file, then extract them.'])
        self.assertEqual((by_hand['terms'], by_hand['shown']), ([], [config]))

        self.estimate(('done', {'requirements': 5}), ('stock', {'split': True}))
        self.assertEqual(self.activate(self.EXTRACT)['messages'],
                         ['diloom: every unit already has requirements, or is too big and has to be split first (see the Specs view).'])

    def test_the_end_of_an_extraction(self):
        """vscode.extension.017"""
        self.script(os.path.join(self.bin, 'claude'))
        self.estimate(('shop', {}))
        self.written(('shop.a.001', ['src/a.py::f']), ('shop.a.002', ['src/a.py::g']))
        ran = ['shop', 'Extract with Claude Code']
        done = self.activate(self.EXTRACT, {'answers': ran + ['Read Them'], 'exits': [0]})
        self.assertEqual(done['messages'][1:], ['diloom: 2 requirements written for shop. Check that they say what the code should do.'])
        self.assertEqual(done['panels'], ['shop.a.001'])
        self.written()
        self.assertEqual(self.activate(self.EXTRACT, {'answers': ran, 'exits': [0]})['messages'][1:],
                         ['diloom: no requirement was written for shop: the terminal below says what was read.'])
        stopped = self.activate(self.EXTRACT, {'answers': ran + ['Extract Again', None], 'exits': [2]})
        self.assertEqual(stopped['messages'][1:], ['diloom: the extraction of shop stopped before its end: the terminal below says why. '
                                                   'What was written is kept.', 'Write the requirements of shop?'])
        open(os.path.join(self.root, 'graph-fails'), 'w').close()
        refused = self.activate(self.EXTRACT, {'answers': ran + ['Ask My Assistant'], 'exits': [0]})
        self.assertEqual(refused['messages'][1], 'diloom: the requirements of shop are written, but cannot be shown before they are '
                                                 'corrected: edge concerns a.001 -> role.x: unknown to role.x.')
        self.assertIn('Correct each line that starts with ERROR in the specs, not in the code', refused['clipboard'][0])

    def test_a_product_map_opens_in_the_site(self):
        """vscode.extension.010"""
        site = os.path.join(self.shop, 'public', 'index.html')
        body = '''
await vscode.commands.executeCommand('diloom.openProductMap', { kind: 'product', project: P(%(shop)s),
  product: { id: 'product.fleet & co' } });
await vscode.commands.executeCommand('diloom.openSite');
const hop = L.opened[0]?.startsWith('file://') && L.opened[0].endsWith('.html') && !L.opened[0].endsWith('index.html')
  ? fs.readFileSync(L.opened[0].slice(7), 'utf8') : null;
done({ opened: L.opened, hop, messages: L.messages, terms: terms().map(t => t.name) });
''' % {'shop': json.dumps(self.shop)}
        missing = self.activate(body, {'answers': ['Build the Site', None, None], 'exits': [0]})
        self.assertEqual(missing['opened'], [])
        self.assertEqual(missing['messages'], ['diloom: shop has no site yet. Building it calls no model; it also writes the pages of docs/.',
                                               'diloom: the site of shop is built.',
                                               'diloom: shop has no site yet. Building it calls no model; it also writes the pages of docs/.'])
        self.assertEqual(missing['terms'], ['diloom site (shop)'])   # built once, dismissed once
        os.makedirs(os.path.dirname(site))
        open(site, 'w').close()
        out = self.activate(body)
        self.assertEqual(out['opened'][1], 'file://' + site)
        self.assertIn('url=file://%s#/graph?product=product.fleet%%20%%26%%20co' % site, out['hop'])
        self.assertTrue(out['hop'].startswith('<!doctype html><meta http-equiv="refresh"'))
        self.assertEqual(out['terms'], [])

    def test_the_badge_counts_staged_requirements(self):
        """vscode.extension.014"""
        shop = self.specs('garage', g=graph(('shop.a.001', ['src/a.py::f']), ('shop.a.002', ['src/a.py::g']),
                                           ('shop.a.003', ['src/b.py::h']), ('shop.a.004', [])))
        git = lambda *args: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=shop,
                                           check=True, capture_output=True)
        os.makedirs(os.path.join(shop, 'src'))
        for name in ('a.py', 'b.py'):
            with open(os.path.join(shop, 'src', name), 'w') as fh:
                fh.write('x = 1\n')
        git('init', '-q')
        git('add', '.')
        git('commit', '-qm', 'start')
        badge = '''
const badge = () => { const b = L.views['diloom.currentFile'].badge; return b ? [b.value, b.tooltip] : null; };
const seen = [];
await tick(1500); seen.push(badge());
'''
        clean = self.activate(badge + 'done(seen);', {'folders': [shop]})
        self.assertEqual(clean, [None])
        with open(os.path.join(shop, 'src', 'a.py'), 'a') as fh:
            fh.write('y = 2\n')
        with open(os.path.join(shop, 'src', 'b.py'), 'a') as fh:
            fh.write('y = 2\n')
        git('add', 'src/a.py')
        out = self.activate(badge + '''
await vscode.commands.executeCommand('diloom.driftStaged', P(%(shop)s));
await tick(1500); seen.push(badge());
(await import('child_process')).execFileSync('git', ['add', 'src/b.py'], { cwd: %(shop)s });
L.watchers[0].fire('change');
await tick(2500); seen.push(badge());
done(seen);
''' % {'shop': json.dumps(shop)}, {'folders': [shop]})
        tip = 'Staged changes touch the code of %d requirements, not checked yet: run Check staged changes against the specs'
        self.assertEqual(out, [[2, tip % 2], None, [3, tip % 3]])

        # vscode.extension.013: handed to the assistant, checked once its verdicts are collected
        with open(os.path.join(self.root, 'to-judge'), 'w'):
            pass
        out = self.activate(badge + '''
await vscode.commands.executeCommand('diloom.driftStaged', P(%(shop)s));
await tick(1500); seen.push(badge());
fs.appendFileSync(%(shop)s + '/.diloom/drift-staged-report.md', 'verdicts');
L.watchers.find(w => w.pattern === 'drift-staged-report.md' && !w.disposed).fire('change');
await tick(2000); seen.push(badge(), L.messages.filter(m => m.includes('judged')), L.clipboard.join().includes('r/1.md'),
  L.commands.filter(c => c[0] === 'markdown.showPreview').length);
done(seen);
''' % {'shop': json.dumps(shop)}, {'folders': [shop], 'answers': ['Open the Report'], 'config': {'diloom.assistant': 'clipboard'}})
        self.assertEqual(out[:3], [[3, tip % 3], [3, 'Staged changes touch the code of 3 requirements, being judged by your assistant'], None])
        self.assertEqual(out[3:], [['diloom: your assistant has judged the staged changes of garage.'], True, 1])


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheTestsOfMyChanges(Activated):
    """The button of the Changes view that runs the tests of the work in progress."""

    def click(self, run, config=None, answers=()):
        with open(os.path.join(self.root, 'diff.json'), 'w', encoding='utf-8') as fh:
            json.dump({'base': 'abc', 'top': self.shop, 'headline': '', 'note': '', 'sections': [], 'run': run}, fh)
        return self.activate('''
await L.views['diloom.changes'].provider.getChildren();
await vscode.commands.executeCommand('diloom.changes.runTests');
done({ terms: L.terminals.map(t => [t.cwd, t.shown, t.sent]), clip: L.clipboard, messages: L.messages,
  opened: L.commands.filter(c => c[0] === 'workbench.action.openSettings'),
  button: L.commands.filter(c => c[1] === 'diloom.hasTestsToRun').map(c => c[2]).pop() });''',
                             state={'config': config or {}, 'answers': list(answers)})

    def test_run_or_copied(self):
        """vscode.changes.008"""
        found = self.click({'tests': 'tests/test_a.py', 'command': 'python -m pytest tests/test_a.py'})
        self.assertEqual((found['terms'], found['button']), ([[self.shop, True, ['python -m pytest tests/test_a.py']]], True))
        tags = {'tests': '/shop:T.test_a', 'command': ''}
        copied = self.click(tags, answers=['Set the Command'])
        self.assertEqual((copied['terms'], copied['clip']), ([], ['/shop:T.test_a']))
        self.assertEqual(copied['opened'], [['workbench.action.openSettings', 'diloom.testCommand']])
        own = self.click(tags, config={'diloom.testCommand': 'odoo-bin --test-tags {tests}'})
        self.assertEqual(own['terms'][0][2], ['odoo-bin --test-tags /shop:T.test_a'])
        none = self.click({'tests': '', 'command': ''})
        self.assertEqual((none['terms'], none['button']), ([], False))
        self.assertIn('no test was found', none['messages'][-1])


if __name__ == '__main__':
    unittest.main()
