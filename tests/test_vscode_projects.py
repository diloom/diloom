"""The spec projects the VS Code extension finds in the workspace (editors/vscode/src/projects.ts),
run under node with a fake of VS Code (tests/vscode_ts.py) on real folders."""
import json
import os
import tempfile
import unittest

import vscode_ts

DISCOVER = '''
const found = await projects.discoverProjects();
out({projects: found.map(p => [p.specRoot, p.codeRoot, p.name, p.graphFile]), updates: globalThis.vscodeLog?.updates ?? []});
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class TheProjectsOfTheWorkspace(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def write(self, rel, text=''):
        full = self.path(rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def discover(self, **state):
        return vscode_ts.run(DISCOVER, state, imports=[('projects', 'projects')])['projects']

    def test_the_spec_root_setting_wins(self):
        """vscode.projects.001"""
        self.write('specs/openspec/config.yaml', 'code_root: ../app\n')
        self.write('app/openspec/config.yaml', '')
        got = self.discover(folders=[self.path('app')], config={'diloom.specRoot': '../specs'})
        self.assertEqual(got, [[self.path('specs'), self.path('app'), 'app', self.path('specs', 'openspec', 'graph.json')]])
        self.write('specs/openspec/config.yaml', '')
        got = self.discover(folders=[self.path('app')], config={'diloom.specRoot': '../specs'})
        self.assertEqual(got[0][1], self.path('app'), 'no code_root: the first folder')

    def test_linked_spec_folders(self):
        """vscode.projects.002"""
        self.write('specs/app/openspec/config.yaml', '')
        os.makedirs(self.path('specs', 'empty'))
        self.write('code/b/openspec/graph.json', '{"nodes": [], "edges": []}')
        got = self.discover(folders=[self.path('code', 'a'), self.path('code', 'b'), self.path('code', 'c')],
                            config={'diloom.projects': {self.path('code', 'a'): self.path('specs', 'app'),
                                                        self.path('code', 'c'): self.path('specs', 'empty')}})
        self.assertEqual([p[0] for p in got], [self.path('specs', 'app'), self.path('code', 'b')],
                         'the linked project first; a link to a folder without specs is ignored')
        self.assertEqual(got[0][1], self.path('code', 'a'))
        updates = vscode_ts.run('await projects.linkSpecRoot("/code/app", "/specs/app"); out(globalThis.vscodeLog.updates);',
                                {'config': {'diloom.projects': {'/code/x': '/specs/x'}}}, imports=[('projects', 'projects')])
        self.assertEqual(updates, [['diloom.projects', {'/code/x': '/specs/x', '/code/app': '/specs/app'}, 1]],
                         'written to the global (user) settings')
        home = vscode_ts.run('out(projects.linkedSpecRoots())', {'config': {'diloom.projects': {'~/code': '~/specs'}}},
                             imports=[('projects', 'projects')])
        self.assertEqual(home, {os.path.expanduser('~/code'): os.path.expanduser('~/specs')})

    def test_workspace_folders_else_a_search(self):
        """vscode.projects.003"""
        self.write('one/openspec/config.yaml', '')
        os.makedirs(self.path('two', 'openspec'))        # an empty openspec/ is no spec root
        got = self.discover(folders=[self.path('one'), self.path('two')])
        self.assertEqual([p[0] for p in got], [self.path('one')])
        got = self.discover(folders=[self.path('two')],
                            found=[self.path('two', 'sub', 'openspec', 'config.yaml'),
                                   self.path('two', 'sub', 'openspec', 'graph.json'),
                                   self.path('two', 'a', 'openspec', 'config.yml')])
        self.assertEqual([p[0] for p in got], [self.path('two', 'a'), self.path('two', 'sub')],
                         'found by the search, once each, sorted')

    def test_the_code_root_from_the_config(self):
        """vscode.projects.004"""
        cases = {'code_root: ../app\n': self.path('app'),
                 'code_root: "../app"  # the code\n': self.path('app'),
                 'profile: odoo\n': None}
        for text, want in cases.items():
            self.write('specs/openspec/config.yaml', text)
            got = vscode_ts.run('out(projects.codeRootOf(%s) ?? null)' % json.dumps(self.path('specs')),
                                imports=[('projects', 'projects')])
            self.assertEqual(got, want, text)
        os.remove(self.path('specs', 'openspec', 'config.yaml'))
        self.write('specs/openspec/config.yml', 'code_root: ~/app\n')
        got = vscode_ts.run('out(projects.codeRootOf(%s))' % json.dumps(self.path('specs')), imports=[('projects', 'projects')])
        self.assertEqual(got, os.path.expanduser('~/app'), 'config.yml while it is the only one; ~ expanded')

    def test_the_name_and_graph_of_a_project(self):
        """vscode.projects.005"""
        got = vscode_ts.run('const p = new projects.Project("/specs/shop", "/work/shop"); out([p.name, p.graphFile]);',
                            imports=[('projects', 'projects')])
        self.assertEqual(got, ['shop', '/specs/shop/openspec/graph.json'])

    def test_a_graph_that_cannot_be_read(self):
        """vscode.projects.006"""
        self.write('shop/openspec/config.yaml', '')
        script = ('const p = new projects.Project(%s, %s); p.load(); const first = [p.graph === undefined, p.error];'
                  'fs.writeFileSync(p.graphFile, JSON.stringify({nodes: [], edges: []})); p.load();'
                  'out([first, p.graph !== undefined, p.error ?? null]);'
                  % (json.dumps(self.path('shop')), json.dumps(self.path('shop'))))
        first, loaded, error = vscode_ts.run('const fs = await import("node:fs");\n' + script,
                                             imports=[('projects', 'projects')])
        self.assertTrue(first[0])
        self.assertEqual(first[1], 'No requirement written yet for shop: extract a unit in the Specs view.')
        self.assertEqual((loaded, error), (True, None), 'loaded again, the error cleared')

        look = ('const p = new projects.Project(%s, %s); p.load(); out([p.fresh, p.error]);'
                % (json.dumps(self.path('shop')), json.dumps(self.path('shop'))))
        said = lambda: vscode_ts.run(look, imports=[('projects', 'projects')])                    # noqa: E731
        self.write('shop/openspec/graph.json', '{"nodes": [')
        fresh, error = said()
        self.assertFalse(fresh)
        self.assertRegex(error, r'^The specs of shop cannot be shown: .*/shop/openspec/graph\.json is not readable \(.+\)\. '
                                r'Run "diloom: Rebuild the graph"\.$')
        os.remove(self.path('shop', 'openspec', 'graph.json'))
        self.write('shop/openspec/specs/shop/orders/spec.md', '# Orders\n')
        self.assertEqual(said(), [False, 'The specs of shop cannot be shown: %s is missing. Run "diloom: Rebuild the graph".'
                                  % self.path('shop', 'openspec', 'graph.json')], 'specs written, the graph never built')

    def test_the_applications_of_a_folder(self):
        """vscode.projects.007: linked one by one, each a project of the folder opened"""
        for name in ('back', 'front'):
            self.write('specs/%s/openspec/config.yaml' % name, '')
        links = {self.path('code', name): self.path('specs', name) for name in ('front', 'back')}
        links[self.path('elsewhere')] = self.path('specs', 'back')
        self.write('code/inside/openspec/config.yaml', '')
        got = vscode_ts.run('out((await projects.discoverProjects()).map(p => [p.specRoot, p.codeRoot]));',
                            state={'folders': [self.path('code')], 'config': {'diloom.projects': links},
                                   'found': [self.path('code', 'inside', 'openspec', 'config.yaml')]}, imports=[('projects', 'projects')])
        self.assertEqual(got, [[self.path('specs', 'back'), self.path('code', 'back')],
                               [self.path('specs', 'front'), self.path('code', 'front')],
                               [self.path('code', 'inside')] * 2])


if __name__ == '__main__':
    unittest.main()
