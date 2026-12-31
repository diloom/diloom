"""`diloom journeys`: list by product, new, draft with a strict check of the
model's answer; and the journey help of the language server."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
os.environ.setdefault('SPEC_LLM_USAGE_LOG', os.devnull)   # delegated requests log their size
import cli  # noqa: E402
import lsp  # noqa: E402


def put(root, rel, text=''):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def run(argv, env=None):
    out = io.StringIO()
    old = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main(argv)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return code, out.getvalue()


def spec(module, cap, n):
    reqs = ''.join(
        '### Requirement: Rule %d\n`%s.%s.%03d` · **assumed** · rules\n\nThe system SHALL do %d.\n\n'
        '- Code: `models/x.py::X.m%d`\n- Tests: none\n- Roles: `role.user`\n\n'
        '#### Scenario: it works\n- **WHEN** asked\n- **THEN** done\n\n' % (i, module, cap, i, i, i)
        for i in range(1, n + 1))
    return ('---\nid: cap.%s.%s\ntype: capability\nmodule: %s\ntitle: %s\ndescription: d\nstatus: draft\n'
            'scope:\n  in: []\n  out: []\n---\n# %s\n\n## Purpose\n\np\n\n## Requirements\n\n%s'
            % (module, cap, module, cap.title(), cap.title(), reqs))


ANSWER = """journeys:
  - id: journey.book-a-lot
    title: Book a lot
    role: role.user
    goal: The lot is reserved.
    steps:
      - text: Open the reservation.
        requirements: [resa.files.001]
      - text: Confirm it.
        requirements: [resa.files.002]
"""


class TestJourneys(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.root = self.tmp.name
        for m in ('resa', 'shop'):
            put(r, '%s/__manifest__.py' % m, "{'name': %r}" % m)
            put(r, '%s/models/x.py' % m, 'class X:\n' + ''.join(
                '    def m%d(self):\n        return %d\n' % (i, i) for i in range(1, 4)))
        put(r, 'openspec/roles.yml', '- id: role.user\n  title: User\n  description: d\n')
        put(r, 'openspec/products/resa.md',
            '---\nid: product.resa\ntype: product\ntitle: Reservations\nmodules: [resa]\n---\n# R\n\n## Vision\n\nv\n')
        put(r, 'openspec/products/shop.md',
            '---\nid: product.shop\ntype: product\ntitle: Shop\nmodules: [shop]\n---\n# S\n\n## Vision\n\nv\n')
        put(r, 'openspec/specs/resa/files/spec.md', spec('resa', 'files', 3))
        put(r, 'openspec/specs/shop/cart/spec.md', spec('shop', 'cart', 2))
        put(r, 'openspec/journeys/buy.md',
            '---\nid: journey.buy\ntype: journey\ntitle: Buy\nrole: role.user\nstatus: draft\ngoal: g\n'
            'capabilities: [cap.shop.cart]\nsteps:\n- text: Pay.\n  requirements: [shop.cart.001]\n---\n# Buy\n')

    def tearDown(self):
        self.tmp.cleanup()

    def listing(self):
        code, out = run(['journeys', 'list', '--json', '--repo', self.root])
        self.assertEqual(code, 0, out)
        return {p['id']: p for p in json.loads(out)['products']}

    def test_list_by_product_with_requirements_met(self):
        data = self.listing()
        self.assertEqual([j['id'] for j in data['product.shop']['journeys']], ['journey.buy'])
        self.assertEqual((data['product.shop']['met'], data['product.shop']['requirements']), (1, 2))
        self.assertEqual((data['product.resa']['met'], data['product.resa']['requirements']), (0, 3))
        self.assertEqual(data['product.shop']['journeys'][0]['steps'][0]['line'], 10)

    def test_technical_requirements_are_left_out(self):
        """A requirement a journey-free role concerns (roles.yml `journeys: false`),
        next to its user roles, counts neither as met nor as missing, and is not
        offered to the draft."""
        put(self.root, 'openspec/roles.yml', '- id: role.user\n  title: User\n  description: d\n'
            '- id: role.system\n  title: System\n  description: crons\n  journeys: false\n')
        path = os.path.join(self.root, 'openspec/specs/resa/files/spec.md')
        text = spec('resa', 'files', 3).replace(
            'The system SHALL do 3.\n\n- Code: `models/x.py::X.m3`\n- Tests: none\n- Roles: `role.user`',
            'The system SHALL do 3.\n\n- Code: `models/x.py::X.m3`\n- Tests: none\n- Roles: `role.user`, `role.system`')
        put(self.root, 'openspec/specs/resa/files/spec.md', text)
        resa = self.listing()['product.resa']
        self.assertEqual((resa['met'], resa['requirements'], resa['technical']), (0, 2, 1))
        code, out = run(['graph', '--repo', self.root])
        self.assertNotIn('resa.files.003: met by no journey', out)
        self.assertIn('resa.files.002: met by no journey', out)
        graph = json.load(open(os.path.join(self.root, 'openspec/graph.json'), encoding='utf-8'))
        nodes = {n['id']: n for n in graph['nodes']}
        self.assertTrue(nodes['resa.files.003'].get('technical'))
        self.assertFalse(nodes['resa.files.002'].get('technical'))
        code, out = run(['journeys', 'draft', 'resa', '--delegate', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertIn('2 requirements', out)
        ctx = open(os.path.join(self.root, '.diloom', 'journeys', 'product.resa.context.json'), encoding='utf-8').read()
        self.assertNotIn('resa.files.003', ctx)
        self.assertNotIn('role.system', ctx)

    def test_new_journey_needs_a_known_role(self):
        code, out = run(['journeys', 'new', 'resa', 'user', 'Check a file', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec/journeys/check-a-file.md')))
        self.assertEqual(len(self.listing()['product.resa']['journeys']), 1)
        with self.assertRaises(SystemExit):
            run(['journeys', 'new', 'resa', 'role.ghost', 'Other', '--repo', self.root])

    def draft(self, answer):
        put(self.root, 'answer.yml', answer)
        return run(['journeys', 'draft', 'resa', '--run', '--repo', self.root],
                   env={'SPEC_LLM_PROVIDER': 'cmd',
                        'SPEC_LLM_CMD': 'cat %s' % os.path.join(self.root, 'answer.yml')})

    def test_draft_writes_valid_journeys(self):
        code, out = self.draft(ANSWER)
        self.assertEqual(code, 0, out)
        text = open(os.path.join(self.root, 'openspec/journeys/book-a-lot.md'), encoding='utf-8').read()
        self.assertIn('product: product.resa', text)
        self.assertIn('- cap.resa.files', text)
        self.assertEqual(self.listing()['product.resa']['met'], 2)

    def test_draft_refuses_invented_or_foreign_ids_and_writes_nothing(self):
        for bad, why in ((ANSWER.replace('resa.files.002', 'resa.files.009'), 'resa.files.009'),
                         (ANSWER.replace('resa.files.002', 'shop.cart.002'), 'shop.cart.002'),
                         (ANSWER.replace('role: role.user', 'role: role.boss'), 'role.boss'),
                         (ANSWER.replace('journey.book-a-lot', 'journey.buy'), 'exists already')):
            code, out = self.draft(bad)
            self.assertEqual(code, 1, out)
            self.assertIn(why, out)
            self.assertFalse(os.path.exists(os.path.join(self.root, 'openspec/journeys/book-a-lot.md')))

    def test_a_mis_copied_id_is_repaired(self):
        code, out = self.draft(ANSWER.replace('resa.files.002', 'resa_files.002'))
        self.assertEqual(code, 0, out)
        self.assertIn('resa_files.002 read as resa.files.002', out)
        text = open(os.path.join(self.root, 'openspec/journeys/book-a-lot.md'), encoding='utf-8').read()
        self.assertIn('requirements: [resa.files.002]', text)

    def test_one_bad_journey_does_not_cost_the_others_and_can_be_fixed(self):
        bad = ANSWER.replace('journey.book-a-lot', 'journey.cancel-a-lot').replace(
            'Book a lot', 'Cancel a lot').replace('resa.files.002', 'resa.files.009')
        both = ANSWER + bad.split('journeys:\n', 1)[1]
        code, out = self.draft(both)
        self.assertEqual(code, 0, out)                 # the good one is written: the graph can follow
        self.assertIn('REFUSED journey.cancel-a-lot: resa.files.009', out)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec/journeys/book-a-lot.md')))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'openspec/journeys/cancel-a-lot.md')))
        kept = os.path.join(self.root, '.diloom/answers/journeys-resa/resa.yml')
        with open(kept, encoding='utf-8') as fh:       # the run's answer is kept: fix it by hand
            fixed = fh.read().replace('resa.files.009', 'resa.files.003')
        put(self.root, os.path.relpath(kept, self.root), fixed)
        code, out = run(['journeys', 'draft', 'resa', '--collect', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec/journeys/cancel-a-lot.md')))
        self.assertIn('journey.book-a-lot exists already, kept as is', out)
        self.assertEqual(run(['next', '--repo', self.root])[1].strip(), 'nothing delegated is waiting')

    def test_new_roles_are_added_to_roles_yml(self):
        code, out = self.draft('new_roles:\n  - id: role.boss\n    title: Boss\n    description: d\n'
                               + ANSWER.replace('role: role.user', 'role: role.boss'))
        self.assertEqual(code, 0, out)
        self.assertIn('role.boss', open(os.path.join(self.root, 'openspec/roles.yml'), encoding='utf-8').read())

    def test_delegate_then_collect(self):
        code, out = run(['journeys', 'draft', 'resa', '--delegate', '--repo', self.root])
        self.assertEqual(code, 0, out)
        answer = os.path.join(self.root, '.diloom/answers/journeys-resa/resa.yml')
        self.assertIn('then: diloom journeys draft product.resa --collect', out)
        put(self.root, os.path.relpath(answer, self.root), '```yaml\n' + ANSWER + '```\n')
        code, out = run(['journeys', 'draft', 'resa', '--collect', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec/journeys/book-a-lot.md')))


class TestJourneyLanguageHelp(unittest.TestCase):
    TEXT = ('---\nid: journey.x\ntitle: X\nrole: role.nobody\ncapabilities:\n- cap.a.b\n- cap.zz\n'
            'steps:\n- text: Do it.\n  requirements: [a.b.001, a.b.999]\n---\n# X\n')

    def test_unknown_ids_are_reported_where_they_are(self):
        found = lsp.journey_problems(self.TEXT, {'a.b.001': {}}, {'cap.a.b': {}}, {'role.user': {}})
        self.assertEqual([(n, msg.split()[0]) for n, _a, _b, msg in found],
                         [(3, 'role.nobody'), (6, 'cap.zz'), (9, 'a.b.999')])

    def test_completion_follows_the_key(self):
        reqs, caps, roles = {'a.b.001': {}}, {'cap.a.b': {}}, {'role.user': {}}
        self.assertEqual(lsp.journey_completions(self.TEXT, 3, reqs, caps, roles), ('role', ['role.user']))
        self.assertEqual(lsp.journey_completions(self.TEXT, 5, reqs, caps, roles)[0], 'capability')
        self.assertEqual(lsp.journey_completions(self.TEXT, 9, reqs, caps, roles)[0], 'requirement')
        self.assertEqual(lsp.journey_completions(self.TEXT, 8, reqs, caps, roles), ('', []))


if __name__ == '__main__':
    unittest.main()
