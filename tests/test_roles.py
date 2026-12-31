"""`diloom roles describe`: the roles marked TODO described by a model, from the
code that names them; only their title and description lines are rewritten."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
os.environ.setdefault('SPEC_LLM_USAGE_LOG', os.devnull)
import roles  # noqa: E402
from test_journeys import put, run  # noqa: E402

ROLES = """# Roles: user profiles, mapped to groups / permissions / positions.
# TODO: keep the real ones, give them a title and a description.
- id: role.visitor
  title: Visitor
  description: Person calling the public routes without a session.
  access: "none"
  grants: []
- id: role.reader
  title: reader
  description: TODO (asked for 2 times in the code)
  access: "role reader"
  grants: [reader]
- id: role.boss
  title: TODO
  description: TODO
  access: "role boss"
  grants: [boss]
- id: role.system
  title: System
  description: Command line runs (no journey).
  access: "server"
  journeys: false
"""

CODE = """ROLES = {"reader": 1, "boss": 2}
LABELS = {"reader": "Lecture", "boss": "Direction"}

def list_files(user=Depends(require("reader"))):
    pass
"""

ANSWER = """roles:
  - id: role.reader
    title: Lecture
    description: Reads the files.
  - id: role.boss
    title: Direction
    description: "Everything Lecture does, plus: managing accounts."
"""


class RolesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        put(self.root, 'openspec/config.yaml', 'profile: fastapi\nlanguage: English\nunits:\n  app: [app/]\n')
        put(self.root, 'openspec/roles.yml', ROLES)
        put(self.root, 'openspec/products/app.md',
            '---\nid: product.app\ntype: product\ntitle: "App"\nmodules: [app]\n---\n# App\n\n'
            '## Vision\n\nFiles for a team.\n\nTODO: check.\n')
        put(self.root, 'app/api.py', CODE)

    def tearDown(self):
        self.tmp.cleanup()

    def roles_yml(self):
        with open(os.path.join(self.root, 'openspec/roles.yml'), encoding='utf-8') as fh:
            return fh.read()

    def describe(self, answer, *extra):
        put(self.root, 'answer.yml', answer)
        return run(['roles', 'describe', '--run', '--repo', self.root, *extra],
                   env={'SPEC_LLM_PROVIDER': 'cmd',
                        'SPEC_LLM_CMD': 'cat %s' % os.path.join(self.root, 'answer.yml')})

    def test_request_quotes_the_code_of_the_todo_roles_only(self):
        code, out = run(['roles', 'describe', '--delegate', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertIn('2 role(s) to describe (role.reader, role.boss)', out)
        with open(os.path.join(self.root, '.diloom/roles/context.json'), encoding='utf-8') as fh:
            ctx = json.load(fh)
        reader = next(r for r in ctx['roles'] if r['id'] == 'role.reader')
        self.assertTrue(any('"Lecture"' in s['code'] for s in reader['code']))
        self.assertEqual(ctx['products'][0]['vision'], 'Files for a team.')
        self.assertNotIn('role.system', [r['id'] for r in ctx['roles']])

    def test_describe_rewrites_title_and_description_only(self):
        code, out = self.describe(ANSWER)
        self.assertEqual(code, 0, out)
        text = self.roles_yml()
        self.assertIn('- id: role.reader\n  title: "Lecture"\n  description: "Reads the files."\n'
                      '  access: "role reader"\n  grants: [reader]', text)
        self.assertIn('title: "Direction"', text)
        self.assertIn('title: Visitor', text)            # not asked for: untouched
        self.assertNotIn('TODO', text)                   # header TODO dropped once all are done
        self.assertEqual([r['id'] for r in roles.load(roles.sl.configure(self.root))],
                         ['role.visitor', 'role.reader', 'role.boss', 'role.system'])

    def test_unknown_or_empty_roles_are_refused_and_the_rest_written(self):
        bad = ANSWER.replace('role.boss', 'role.ghost')
        code, out = self.describe(bad)
        self.assertEqual(code, 0, out)
        self.assertIn('REFUSED role.ghost: not a role of the request', out)
        text = self.roles_yml()
        self.assertIn('title: "Lecture"', text)
        self.assertIn('# TODO: keep the real ones', text)    # role.boss still TODO
        code, out = self.describe('roles: []\n')
        self.assertEqual(code, 1)
        self.assertIn('nothing written', out)

    def test_nothing_to_describe(self):
        self.describe(ANSWER)
        code, out = run(['roles', 'describe', '--delegate', '--repo', self.root])
        self.assertEqual(code, 0)
        self.assertIn('no role marked TODO', out)

    def test_rewrite_inserts_missing_lines_in_order(self):
        text = roles.rewrite('- id: role.x\n  access: "a"\n',
                             [{'id': 'role.x', 'title': 'X', 'description': 'D'}])
        self.assertEqual(text, '- id: role.x\n  title: "X"\n  description: "D"\n  access: "a"\n')


if __name__ == '__main__':
    unittest.main()
