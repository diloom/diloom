"""diloom import openspec: OpenSpec specs taken in (cap.connectors.imports)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import cli  # noqa: E402
import spec_lib as sl  # noqa: E402
from test_graph import FILES  # noqa: E402

LOGIN = textwrap.dedent('''\
    # Login Specification

    ## Purpose
    Users sign in with their email
    and a password.

    ## Requirements

    ### Requirement: Sign in
    The system SHALL let a user sign in with a valid email and password.

    #### Scenario: Valid credentials
    - **WHEN** a user submits a valid email and password
    - **THEN** the user is signed in
    - **AND** sees the dashboard

    #### Scenario: Wrong password
    - **WHEN** a user submits a wrong password
    - **THEN** an error is shown
    - **But** the account is not locked

    ### Requirement: Lock after failures
    `m.login.004` · **assumed** · security

    The system SHALL lock an account after five failed attempts.

    #### Scenario: Fifth failure
    - **GIVEN** four failed attempts
    - **WHEN** a fifth one fails
    - **THEN** the account is locked

    ### Requirement: Remember me
    The system MAY keep a user signed in for 30 days.
    ''')

ORDERS = textwrap.dedent('''\
    # Orders Specification

    ## Purpose
    Customers place orders.

    ## Requirements

    ### Requirement: Place an order
    The system SHALL record an order with its lines.

    #### Scenario: An order placed
    - WHEN a customer confirms the cart
    - THEN an order is recorded
    ''')

DELTA = textwrap.dedent('''\
    ## ADDED Requirements

    ### Requirement: Refund an order
    The system SHALL refund a paid order.

    #### Scenario: Refund
    - **WHEN** a refund is asked
    - **THEN** the order is refunded
    ''')


class ImportOpenSpecTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, 'repo')
        self.other = os.path.join(self.tmp.name, 'other')
        for path, text in FILES.items():
            self.write(path, text)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text, root=None):
        full = os.path.join(root or self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def read(self, path):
        with open(os.path.join(self.repo, path), encoding='utf-8') as fh:
            return fh.read()

    def run_import(self, source, *flags):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli.main(['import', 'openspec', source, '--unit', 'm', '--repo', self.repo,
                             '--json'] + list(flags))
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())

    def graph(self):
        with contextlib.redirect_stdout(io.StringIO()):
            code = build_graph.main(['--repo', self.repo])
        sl.configure(self.repo)
        return code, sl.load_graph(self.repo)

    def openspec_project(self, root=None):
        root = root or self.other
        self.write('openspec/specs/login/spec.md', LOGIN, root)
        self.write('openspec/specs/orders/spec.md', ORDERS, root)
        return root

    def test_the_specs_of_a_project_taken_in(self):
        """connectors.imports.001: each spec a capability of the unit, ids given, text kept."""
        result = self.run_import(self.openspec_project(), '--write')
        self.assertEqual([c['capability'] for c in result['capabilities']],
                         ['cap.m.login', 'cap.m.orders'])
        self.assertEqual({c['state'] for c in result['capabilities']}, {'written'})
        login = self.read('openspec/specs/m/login/spec.md')
        reqs = sl.parse_spec(os.path.join(self.repo, 'openspec/specs/m/login/spec.md'))
        # the id written in the source is kept, the others take the free numbers
        self.assertEqual([(r['id'], r['status']) for r in reqs],
                         [('m.login.001', 'proposed'), ('m.login.004', 'proposed'),
                          ('m.login.002', 'proposed')])
        self.assertEqual([len(r['scenarios']) for r in reqs], [2, 1, 0])
        self.assertIn('cap.m.login', login.split('---')[1])
        self.assertIn('title: "Login"', login)
        self.assertIn('description: "Users sign in with their email and a password."', login)
        self.assertIn('The system SHALL let a user sign in with a valid email and password.', login)
        self.assertIn('- **AND** the account is not locked', login)
        self.assertNotIn('**assumed**', login)
        self.assertEqual(result['capabilities'][0]['without_scenario'], 1)
        orders = self.read('openspec/specs/m/orders/spec.md')
        self.assertIn('- **WHEN** a customer confirms the cart', orders)
        code, graph = self.graph()
        self.assertEqual(code, 0)
        status = {n['id']: n.get('status') for n in graph['nodes']}
        for rid in ('m.login.001', 'm.login.002', 'm.login.004', 'm.orders.001'):
            self.assertEqual(status[rid], 'proposed')

    def test_a_first_look(self):
        """connectors.imports.002: shown, nothing written; an existing capability kept."""
        self.write('openspec/specs/m/login/spec.md', 'mine\n')
        result = self.run_import(self.openspec_project())
        states = {c['capability']: c['state'] for c in result['capabilities']}
        self.assertEqual(states, {'cap.m.login': 'kept, exists', 'cap.m.orders': 'to write'})
        self.assertEqual(self.read('openspec/specs/m/login/spec.md'), 'mine\n')
        self.assertFalse(os.path.exists(os.path.join(self.repo, 'openspec/specs/m/orders')))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(['import', 'openspec', self.other, '--unit', 'm', '--repo', self.repo])
        self.assertIn('nothing written: add --write', out.getvalue())
        result = self.run_import(self.other, '--write', '--force')
        self.assertEqual(result['capabilities'][0]['state'], 'overwritten')
        self.assertIn('m.login.001', self.read('openspec/specs/m/login/spec.md'))

    def test_a_spec_already_in_diloom_layout(self):
        """connectors.imports.002: a diloom spec and a file without requirement left out."""
        self.write('specs/login/spec.md', LOGIN, self.other)
        self.write('specs/integrity/spec.md',
                   self.read('openspec/specs/m/integrity/spec.md'), self.other)
        self.write('specs/notes/spec.md', '# Notes\n\nNothing yet.\n', self.other)
        result = self.run_import(os.path.join(self.other, 'specs'))
        self.assertEqual([c['capability'] for c in result['capabilities']], ['cap.m.login'])
        reasons = {os.path.basename(os.path.dirname(i['source'])): i['reason']
                   for i in result['left_out']}
        self.assertEqual(reasons, {'integrity': "already in diloom's layout",
                                   'notes': 'no requirement in it'})

    def test_specs_moved_in_place(self):
        """connectors.imports.003: the originals removed, the graph builds again."""
        self.openspec_project(self.repo)
        code, _graph = self.graph()
        self.assertEqual(code, 0, 'neither imported nor linked: said, not refused')
        result = self.run_import(self.repo, '--write', '--move')
        self.assertEqual({c['state'] for c in result['capabilities']},
                         {'written, original removed'})
        self.assertIn("already in diloom's layout", [i['reason'] for i in result['left_out']])
        self.assertFalse(os.path.exists(os.path.join(self.repo, 'openspec/specs/login')))
        self.assertFalse(os.path.exists(os.path.join(self.repo, 'openspec/specs/orders')))
        self.assertTrue(os.path.exists(os.path.join(self.repo, 'openspec/specs/m/login/spec.md')))
        code, _graph = self.graph()
        self.assertEqual(code, 0)

    def test_an_original_kept_when_not_written(self):
        """connectors.imports.003: an original whose capability was kept is not removed."""
        self.openspec_project()
        self.write('openspec/specs/m/login/spec.md', 'mine\n')
        result = self.run_import(self.other, '--write', '--move')
        states = {c['capability']: c['state'] for c in result['capabilities']}
        self.assertEqual(states['cap.m.login'], 'kept, exists')
        self.assertTrue(os.path.exists(os.path.join(self.other, 'openspec/specs/login/spec.md')))
        self.assertFalse(os.path.exists(os.path.join(self.other, 'openspec/specs/orders')))

    def test_a_change_still_open(self):
        """connectors.imports.003: open changes named, their deltas not imported."""
        self.openspec_project()
        self.write('openspec/changes/add-refunds/proposal.md', '# Refunds\n', self.other)
        self.write('openspec/changes/add-refunds/specs/orders/spec.md', DELTA, self.other)
        self.write('openspec/changes/archive/2026-01-01-old/proposal.md', '# Old\n', self.other)
        result = self.run_import(self.other)
        self.assertEqual(result['changes'], ['add-refunds'])
        self.assertEqual([c['source'] for c in result['capabilities']],
                         [os.path.join(self.other, 'openspec/specs', c, 'spec.md')
                          for c in ('login', 'orders')])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(['import', 'openspec', self.other, '--unit', 'm', '--repo', self.repo])
        self.assertIn('change add-refunds still open: not imported; archive it first', out.getvalue())

    def test_a_wrong_unit_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(['import', 'openspec', self.repo, '--unit', 'Shop-1', '--repo', self.repo])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(['import', 'openspec', self.repo, '--unit', 'm', '--move', '--repo', self.repo])


if __name__ == '__main__':
    unittest.main()
