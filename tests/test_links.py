"""The specs of OpenSpec linked to the code, their files left as they are (cap.connectors.links)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'diloom'))
import build_graph  # noqa: E402
import cli  # noqa: E402
import edit  # noqa: E402
import init_project  # noqa: E402
import link_search  # noqa: E402
import links  # noqa: E402
import spec_lib as sl  # noqa: E402

OPENSPEC = os.environ.get('DILOOM_OPENSPEC') or os.path.join(HERE, 'openspec', 'node_modules', '.bin', 'openspec')

MAIN = '''from fastapi import FastAPI

app = FastAPI()
ORDERS = {}


@app.get("/orders")
def list_orders():
    return list(ORDERS.values())


@app.post("/orders/{order_id}/cancel")
def cancel_order(order_id: int):
    order = ORDERS[order_id]
    if order["status"] == "shipped":
        raise ValueError("A shipped order cannot be cancelled")
    order["status"] = "cancelled"
    return order
'''
TESTS = '''def test_the_orders_are_listed():
    assert list_orders() == []


def test_a_shipped_order_is_not_cancelled():
    assert cancel_order(2)
'''
CONFIG = 'schema: spec-driven\nprofile: fastapi\ntests: [tests/]\nunits:\n  shop: [main.py, tests]\n'
ORDER_LIST = '''### Requirement: Order list
The system SHALL list the orders.

#### Scenario: Two orders
- **WHEN** a customer lists the orders
- **THEN** both are shown
'''
CANCEL = '''### Requirement: Order cancellation
The system SHALL let a customer cancel an order
until it ships.

#### Scenario: Shipped order
- **GIVEN** a shipped order
- **WHEN** its customer cancels it
- **THEN** the cancellation is refused
'''
REASON = CANCEL.replace('until it ships.', 'until it ships, giving a reason.')
KEPT = '''### Requirement: Reason kept
The system SHALL show the reason of a cancelled order.

#### Scenario: Reason shown
- **WHEN** a customer lists the orders
- **THEN** the reason is shown
'''
SPEC = '# orders Specification\n\n## Purpose\nOrders of a customer.\n\n## Requirements\n\n' + ORDER_LIST + '\n' + CANCEL
CANCELLED = 'tests/test_orders.py::test_a_shipped_order_is_not_cancelled'


class Case(unittest.TestCase):

    def setUp(self):
        self.addCleanup(setattr, sl, 'PROJECT', sl.PROJECT)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.realpath(self.tmp.name)
        self.write('main.py', MAIN)
        self.write('tests/test_orders.py', TESTS)
        self.write('openspec/config.yaml', CONFIG)
        self.write('openspec/roles.yml', '- id: role.customer\n  title: Customer\n  description: Buys.\n')
        self.write('openspec/products/shop.md', '---\nid: product.shop\ntype: product\ntitle: Shop\nstatus: draft\n'
                                                'modules: [shop]\n---\n# Shop\n\n## Vision\n\nSells.\n\n## Objectives\n\n- Sell\n')

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def read(self, rel):
        with open(os.path.join(self.root, rel), encoding='utf-8') as fh:
            return fh.read()

    def run_cli(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main(list(argv) + ['--repo', self.root])
        self.assertEqual(got, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def graph(self):
        sl.configure(self.root)
        return build_graph.build(self.root)

    def linked(self):
        """The two requirements of SPEC, linked to their code."""
        self.write('openspec/specs/orders/spec.md', SPEC)
        self.run_cli('link', 'shop.orders.001', '--code', 'main.py::list_orders', '--tests',
                     'tests/test_orders.py::test_the_orders_are_listed')
        self.run_cli('link', 'shop.orders.002', '--code', 'main.py::cancel_order', '--tests', CANCELLED)

    def waiting(self):
        sl.configure(self.root)
        return {i['id']: i['why'] for i in links.state(sl.PROJECT) if i['why']}


class TestLinks(Case):

    def test_a_spec_linked_and_its_file_untouched(self):
        """connectors.links.001"""
        self.write('openspec/specs/orders/spec.md', SPEC)
        _graph, g = self.graph()
        self.assertEqual(g.errors, [])
        self.assertIn('a spec of OpenSpec not linked to the code: diloom link', '\n'.join(g.warnings))
        said = self.run_cli('link')
        self.assertIn('new       shop.orders.001  Order list', said)
        self.linked()
        self.assertEqual(self.read('openspec/specs/orders/spec.md'), SPEC, 'not one byte')
        graph, g = self.graph()
        self.assertEqual(g.errors, [])
        nodes = {n['id']: n for n in graph['nodes']}
        self.assertEqual(nodes['cap.shop.orders']['title'], 'Orders')
        self.assertEqual(nodes['cap.shop.orders']['description'], 'Orders of a customer.')
        req = nodes['shop.orders.002']
        self.assertEqual((req['status'], req['proof_level']), ('confirmed', 'tested'))
        self.assertEqual(req['statement'], 'The system SHALL let a customer cancel an order until it ships.')
        self.assertIn('- Code: `main.py::cancel_order`', req['text'])
        lines = SPEC.split('\n')
        self.assertEqual(lines[int(req['source'].rsplit(':', 1)[1]) - 1], '### Requirement: Order cancellation')
        self.assertIn('2 requirements, 0 errors, 0 warnings', self.run_cli('check'))

    def test_the_whole_text_and_back(self):
        """connectors.links.001: `divide` undoes `complete`, whatever the spacing of the file."""
        self.linked()
        kept = links.entry(os.path.join(self.root, 'openspec/specs/orders/spec.md'))
        kept = dict(kept, retired=['shop.orders.007'])
        kept['requirements']['shop.orders.001']['more'] = ['- Roles: `role.customer`']
        for text in (SPEC, SPEC.replace('### Requirement: Order cancellation\n', '### Requirement: Order cancellation\n\n'),
                     SPEC.replace('\n\n####', '\n####'), SPEC.rstrip('\n'), SPEC + '\n## Notes\n- Code: none here\n'):
            whole = links.complete(text, kept)
            self.assertIn('`shop.orders.002` · **confirmed**', whole)
            self.assertEqual(links.divide(whole, kept), (text, kept))

    def test_a_link_to_nothing_refused(self):
        """connectors.links.001"""
        self.write('openspec/specs/orders/spec.md', SPEC)
        said = self.run_cli('link', 'shop.orders.001', '--code', 'main.py::orders', code=2)
        self.assertIn('not found in the code: main.py::orders', said)
        self.assertIn('no such requirement', self.run_cli('link', 'shop.orders.009', '--code', 'main.py::list_orders', code=2))
        self.assertEqual(self.waiting(), {'shop.orders.001': 'unlinked', 'shop.orders.002': 'unlinked'})

    def test_the_unit_asked_for_when_there_are_several(self):
        """connectors.links.001"""
        self.write('openspec/config.yaml', CONFIG + '  other: [other.py]\n')
        self.write('openspec/specs/orders/spec.md', SPEC)
        self.assertIn('which unit does it describe', self.run_cli('link', code=2))
        self.assertIn('2 requirements', self.run_cli('link', '--unit', 'shop'))
        self.assertEqual(sl.spec_module(os.path.join(self.root, 'openspec/specs/orders/spec.md')), 'shop')

    def test_a_requirement_reworded_keeps_its_links(self):
        """connectors.links.002: nothing is run after the archive."""
        self.linked()
        self.write('openspec/specs/orders/spec.md', SPEC.replace(CANCEL, REASON + '\n' + KEPT))
        graph, g = self.graph()
        self.assertEqual(g.errors, [])
        req = next(n for n in graph['nodes'] if n['id'] == 'shop.orders.002')
        self.assertIn('giving a reason', req['statement'])
        self.assertEqual(req['links'], 'reworded')
        self.assertIn('shop.orders.002', graph['index']['code']['main.py::cancel_order'])
        said = '\n'.join(g.warnings)
        self.assertIn('shop.orders.002 reworded since it was linked: check its code and tests', said)
        self.assertIn('"Reason kept" is not linked to the code: diloom link', said)
        self.assertIn('new       shop.orders.003  Reason kept', self.run_cli('link'))
        self.assertEqual(self.waiting(), {'shop.orders.002': 'reworded', 'shop.orders.003': 'unlinked'})
        self.assertIn('1 accepted: shop.orders.002', self.run_cli('link', '--accept'))
        self.assertEqual(self.waiting(), {'shop.orders.003': 'unlinked'})

    def test_renamed_and_removed(self):
        """connectors.links.003"""
        self.linked()
        self.write('openspec/specs/orders/spec.md', SPEC.replace(CANCEL, KEPT).replace('Order list', 'Orders of a customer'))
        said = self.run_cli('link')
        self.assertIn('renamed   shop.orders.001  Order list -> Orders of a customer', said)
        self.assertIn('removed   shop.orders.002  Order cancellation', said)
        self.assertIn('new       shop.orders.003  Reason kept', said)
        self.assertEqual(self.waiting(), {'shop.orders.003': 'unlinked'}, 'the rule renamed says the same')
        # an id removed is never given again, by a person either
        self.write('openspec/specs/orders/spec.md', SPEC.replace(CANCEL, '').replace('Order list', 'Orders of a customer'))
        self.run_cli('link')
        _path, rid = edit.new_requirement(sl.configure(self.root), 'cap.shop.orders', title='Order export',
                                          statement='The system SHALL export the orders.')
        self.assertEqual(rid, 'shop.orders.004')
        self.assertNotIn('shop.orders', self.read('openspec/specs/orders/spec.md'))
        self.assertIn('### Requirement: Order export\nThe system SHALL export',
                      self.read('openspec/specs/orders/spec.md').replace('\n\nThe', '\nThe'))

    def test_an_edit_goes_where_it_belongs(self):
        """connectors.links.004"""
        self.linked()
        project = sl.configure(self.root)
        edit.edit_requirement(project, 'shop.orders.002', roles=['role.customer'], feature='Cancellation')
        self.assertEqual(self.read('openspec/specs/orders/spec.md'), SPEC)
        req = {r['id']: r for r in sl.parse_spec(os.path.join(self.root, 'openspec/specs/orders/spec.md'))}['shop.orders.002']
        self.assertEqual((req['roles'], req['feature'], req['code']), (['role.customer'], 'Cancellation', ['main.py::cancel_order']))
        edit.edit_requirement(project, 'shop.orders.002', scenario='Shipped order', then='it is refused')
        self.assertEqual(self.read('openspec/specs/orders/spec.md'),
                         SPEC.replace('the cancellation is refused', 'it is refused'))
        self.assertEqual(self.waiting(), {'shop.orders.002': 'reworded'})

    def test_an_amendment_openspec_can_merge(self):
        """connectors.links.004: what `diloom drift` proposes names the folder of the spec and holds no id."""
        import spec_drift
        self.linked()
        graph, _g = self.graph()
        whole = '### Requirement: Order cancellation\n`shop.orders.002` · **confirmed**\n\nThe system SHALL cancel.\n\n' \
                '- Code: `main.py::cancel_order`\n\n#### Scenario: Any\n- **WHEN** asked\n- **THEN** done\n'
        spec_drift.write_amendments(
            self.root, 'drift-x', 'x', [{'id': 'shop.orders.002', 'nature': 'evolution', 'markdown': whole, 'justification': 'j'}],
            [{'module': 'shop', 'symbol': 's', 'justification': 'n', 'markdown': whole.replace('orders.002', 'orders.NEW')
              .replace('Order cancellation', 'Other')}], 'openspec/changes', graph['index'])
        delta = self.read('openspec/changes/drift-x/specs/orders/spec.md')
        self.assertIn('## MODIFIED Requirements\n\n### Requirement: Order cancellation\n\nThe system SHALL cancel.\n\n#### Scen', delta)
        self.assertIn('## ADDED Requirements\n\n### Requirement: Other', delta)
        self.assertNotIn('shop.orders', delta)
        _graph, g = self.graph()
        self.assertEqual({e['to'] for e in g.edges if e['type'] == 'amends'}, {'shop.orders.002'}, 'found by its title')


class GitCase(Case):
    """The shop before its change, in git."""
    CANCEL_CODE = MAIN[MAIN.index('@app.post'):]
    CANCEL_TEST = TESTS[TESTS.index('def test_a_shipped'):]

    def setUp(self):
        super().setUp()
        self.write('main.py', MAIN.replace(self.CANCEL_CODE, '').rstrip('\n') + '\n')
        self.write('tests/test_orders.py', TESTS.replace(self.CANCEL_TEST, '').rstrip('\n') + '\n')
        self.git('init', '-q')
        self.commit('The shop')

    def git(self, *argv):
        subprocess.run(['git', '-C', self.root, '-c', 'user.name=T', '-c', 'user.email=t@localhost', *argv],
                       check=True, capture_output=True)

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-qm', message)

    def archived(self, name='add-orders', delta='## ADDED Requirements\n\n' + ORDER_LIST + '\n' + CANCEL, spec=SPEC):
        self.write('openspec/changes/archive/2026-12-31-%s/specs/orders/spec.md' % name, delta)
        self.write('openspec/specs/orders/spec.md', spec)

    def cancelling(self):
        self.write('main.py', MAIN)
        self.write('tests/test_orders.py', TESTS)

    def found(self):
        return {r['id']: r.get('candidates') for r in json.loads(self.run_cli('link', '--json'))['requirements']}

    def answer(self, given):
        self.run_cli('link', '--delegate')
        self.write('.diloom/answers/link/links.json', json.dumps({'links': given}))
        return self.run_cli('link', '--collect')


class TestCandidates(GitCase):

    def check_cancel(self, why):
        req = self.found()['shop.orders.002']
        self.assertEqual(req['change'], '2026-12-31-add-orders', why)
        self.assertEqual(sorted(req['written']), ['main.py::cancel_order', CANCELLED], why)
        self.assertEqual((req['code'][0], req['tests'][0]), ('main.py::cancel_order', CANCELLED), why)

    def test_what_the_change_wrote(self):
        """connectors.links.005: whichever way the change was committed."""
        self.cancelling()
        self.archived()
        self.check_cancel('nothing committed yet')
        self.commit('Cancellation')
        self.check_cancel('one commit')
        self.write('main.py', MAIN + '\n\ndef cancel_everything():\n    ORDERS.clear()\n')
        self.commit('Another matter')
        self.check_cancel('work since then')

    def test_a_change_in_several_commits(self):
        """connectors.links.005: proposed, applied, archived; in a folder of a larger repository too."""
        self.write('openspec/changes/add-orders/proposal.md', '# Orders\n')
        self.commit('Proposed')
        self.cancelling()
        self.commit('Applied')
        os.remove(os.path.join(self.root, 'openspec/changes/add-orders/proposal.md'))
        self.archived()
        self.commit('Archived')
        self.check_cancel('three commits')
        top = os.path.join(self.root, 'back')
        os.mkdir(top)
        for name in ('main.py', 'tests', 'openspec'):
            self.git('mv', '-k', name, 'back/')
        self.git('commit', '-qm', 'In a folder')
        self.root = top
        self.assertEqual(self.found()['shop.orders.002']['code'][0], 'main.py::cancel_order')

    def test_a_file_not_added_yet(self):
        """connectors.links.005"""
        self.write('openspec/config.yaml', CONFIG.replace('[main.py,', '[main.py, refunds.py,'))
        self.write('refunds.py', 'def refund(order):\n    order["refunded"] = True\n')
        self.archived()
        self.assertIn('refunds.py::refund', self.found()['shop.orders.002']['written'])

    def test_tests_no_unit_holds(self):
        """connectors.links.005: the first tests of a project come with the change, after diloom init."""
        self.write('openspec/config.yaml', CONFIG.replace(', tests]', ']'))
        self.commit('No tests yet')
        self.cancelling()
        self.archived()
        said = self.run_cli('link')
        self.assertIn('in no unit, so never proposed: tests/test_orders.py\n', said)
        self.assertIn('in no unit, so never proposed', self.run_cli('link', '--delegate'), 'the assistant is told too')
        self.write('openspec/config.yaml', CONFIG)
        said = self.run_cli('link')
        self.assertNotIn('in no unit', said)
        self.assertIn(CANCELLED, said)

    def test_a_rule_the_code_already_held(self):
        """connectors.links.005: the change describes the list of orders, its function was there before."""
        self.cancelling()
        self.archived()
        self.commit('Cancellation')
        req = self.found()['shop.orders.001']
        self.assertEqual((req['code'][0], req['tests'][0]),
                         ('main.py::list_orders', 'tests/test_orders.py::test_the_orders_are_listed'))
        said = self.run_cli('link')
        self.assertIn('could be (the change 2026-12-31-add-orders, then the closest words):', said)

    def test_without_a_change_nor_git(self):
        """connectors.links.005"""
        self.cancelling()
        self.write('openspec/specs/orders/spec.md', SPEC)
        for git in (True, False):
            if not git:
                os.rename(os.path.join(self.root, '.git'), os.path.join(self.root, 'git-away'))
                self.archived()
            req = self.found()['shop.orders.002']
            self.assertIsNone(req['change'])
            self.assertEqual((req['code'][0], req['tests'][0]), ('main.py::cancel_order', CANCELLED))
        self.write('openspec/specs/orders/spec.md', SPEC.replace(CANCEL, '### Requirement: Weather\nThe sky SHALL stay blue.\n'))
        self.assertIn('nothing in the code looks like it', self.run_cli('link'))

    def test_the_unit_the_change_wrote_in(self):
        """connectors.links.005: two units, and only one written by the change."""
        self.write('openspec/config.yaml', CONFIG + '  other: [other.py]\n')
        self.write('other.py', 'def cancel_order():\n    return 1\n')
        self.commit('Another unit')
        self.cancelling()
        self.archived()
        self.commit('Cancellation')
        self.assertIn('new       shop.orders.002', self.run_cli('link'))

    def test_what_a_reworded_requirement_brought(self):
        """connectors.links.005"""
        self.write('openspec/specs/orders/spec.md', SPEC)
        self.write('main.py', MAIN)
        self.commit('As it was')
        self.run_cli('link', 'shop.orders.002', '--code', 'main.py::cancel_order')
        self.write('main.py', MAIN + '\n\ndef keep_reason(order, reason):\n    order["reason"] = reason\n')
        self.archived('give-a-reason', '## MODIFIED Requirements\n\n' + REASON, SPEC.replace(CANCEL, REASON))
        said = self.run_cli('link')
        self.assertIn('the change 2026-12-31-give-a-reason also wrote: main.py::keep_reason', said)


class TestProposed(GitCase):

    def setUp(self):
        super().setUp()
        self.cancelling()
        self.archived()
        self.commit('Cancellation')

    def test_chosen_by_the_assistant_accepted_by_a_person(self):
        """connectors.links.006"""
        self.run_cli('link', '--delegate')
        asked = self.read('.diloom/requests/link/links.md')
        self.assertIn('until it ships', asked)
        self.assertIn('raise ValueError("A shipped order cannot be cancelled")', asked, 'the code is in the request')
        said = self.answer({'shop.orders.002': {'code': ['main.py::cancel_order', 'main.py::invented'], 'tests': [CANCELLED]},
                            'shop.orders.001': {'code': ['tests/test_orders.py::nothing']}, 'shop.orders.009': {'code': ['x']}})
        self.assertIn('1 of 2 requirements linked, to accept', said)
        self.assertEqual(self.waiting(), {'shop.orders.001': 'unlinked', 'shop.orders.002': 'proposed'})
        self.assertFalse(os.path.exists(os.path.join(self.root, '.diloom/answers/link/links.json')))
        graph, g = self.graph()
        self.assertEqual(g.errors, [])
        node = {n['id']: n for n in graph['nodes']}['shop.orders.002']
        self.assertEqual((node['status'], node['links']), ('assumed', 'proposed'), 'a proposal confirms nothing')
        self.assertNotIn('invented', self.read('openspec/diloom-links.yml'))
        self.assertIn('1 accepted: shop.orders.002', self.run_cli('link', '--accept', 'shop.orders.002'))
        graph, _g = self.graph()
        self.assertEqual({n['id']: n for n in graph['nodes']}['shop.orders.002']['status'], 'confirmed')
        self.assertEqual(self.read('openspec/specs/orders/spec.md'), SPEC)

    def test_an_answer_refused(self):
        """connectors.links.006"""
        self.assertIn('no answer yet', self.run_cli('link', '--collect', code=1))
        self.run_cli('link', '--delegate')
        for text in ('{"tests": {}}', 'not json'):
            self.write('.diloom/answers/link/links.json', text)
            self.assertIn('refused', self.run_cli('link', '--collect', code=1))
        self.assertEqual(set(self.waiting().values()), {'unlinked'})
        self.write('.diloom/answers/link/links.json', '{"links": {}}')
        self.assertIn('0 of 2', self.run_cli('link', '--collect'))

    def test_chosen_by_a_model(self):
        """connectors.links.006"""
        given = {'links': {'shop.orders.001': {'code': ['main.py::list_orders'], 'tests': []}}}
        with mock.patch.object(sl, 'ask_json', return_value=given) as asked:
            self.assertIn('1 of 1 requirement linked', self.run_cli('link', 'shop.orders.001', '--run'))
        self.assertNotIn('shop.orders.002', asked.call_args[0][1], 'only the one named')
        self.assertEqual(self.waiting(), {'shop.orders.001': 'proposed', 'shop.orders.002': 'unlinked'})
        with mock.patch.object(sl, 'ask_json', side_effect=sl.LLMUnavailable('no model')):
            self.assertIn('nothing proposed: no model', self.run_cli('link', '--run', code=1))

    def test_a_change_written_later_replaces_a_proposal(self):
        """connectors.links.006: a requirement confirmed, then reworded, waits again."""
        self.run_cli('link', 'shop.orders.002', '--code', 'main.py::cancel_order', '--tests', CANCELLED)
        self.write('openspec/specs/orders/spec.md', SPEC.replace(CANCEL, REASON))
        self.answer({'shop.orders.002': {'code': ['main.py::cancel_order'], 'tests': []}})
        self.assertEqual(self.waiting()['shop.orders.002'], 'proposed')


@unittest.skipUnless(os.path.exists(OPENSPEC), 'OpenSpec missing: npm ci in tests/openspec')
class TestWithOpenSpec(Case):
    """The road of a project on OpenSpec, played with its own command."""

    def openspec(self, *argv):
        env = dict(os.environ, HOME=self.root, OPENSPEC_TELEMETRY='0', DO_NOT_TRACK='1', CI='true')
        done = subprocess.run([OPENSPEC, *argv], cwd=self.root, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def change(self, name, delta):
        base = 'openspec/changes/%s/' % name
        self.write(base + 'proposal.md', '# %s\n\n## Why\nCustomers ask for it every week, by mail and by phone.\n\n'
                                         '## What Changes\n- Orders\n' % name)
        self.write(base + 'tasks.md', '## 1. Do\n- [x] 1.1 Done\n')
        self.write(base + 'specs/orders/spec.md', delta)
        self.openspec('validate', name, '--strict')
        self.openspec('archive', name, '-y')

    def test_two_changes_archived(self):
        """connectors.links.002, connectors.links.003: the second change rewords a rule already linked."""
        self.change('add-orders', '## ADDED Requirements\n\n' + ORDER_LIST + '\n' + CANCEL)
        self.run_cli('link')
        self.run_cli('link', 'shop.orders.001', '--code', 'main.py::list_orders')
        self.run_cli('link', 'shop.orders.002', '--code', 'main.py::cancel_order', '--tests', CANCELLED)
        self.assertEqual(self.waiting(), {})
        self.change('cancel-with-reason',
                    '## RENAMED Requirements\n\n- FROM: `### Requirement: Order list`\n- TO: `### Requirement: Orders of a customer`\n\n'
                    '## MODIFIED Requirements\n\n' + REASON + '\n## ADDED Requirements\n\n' + KEPT)
        graph, g = self.graph()
        self.assertEqual(g.errors, [])
        self.assertIn('shop.orders.002', graph['index']['code']['main.py::cancel_order'], 'still watched, nothing run')
        said = self.run_cli('link')
        self.assertIn('renamed   shop.orders.001  Order list -> Orders of a customer', said)
        self.assertEqual(self.waiting(), {'shop.orders.002': 'reworded', 'shop.orders.003': 'unlinked'})
        self.openspec('validate', '--all')
        self.assertNotIn('shop.orders', self.read('openspec/specs/orders/spec.md'))

    def test_the_assistant_told_to_link_after_an_archive(self):
        """connectors.links.007: OpenSpec itself hands it the guidance diloom init wrote."""
        self.write('requirements.txt', 'fastapi\n')
        self.write('openspec/config.yaml', 'schema: spec-driven\n')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(init_project.main(['--repo', self.root, '--ci', 'none', '--tools', 'none']), 0)
        self.write('openspec/changes/add-orders/proposal.md', '# Orders\n\n## Why\nAsked.\n\n## What Changes\n- Orders\n')
        self.write('openspec/changes/add-orders/specs/orders/spec.md', '## ADDED Requirements\n\n' + ORDER_LIST)
        told = json.loads(self.openspec('instructions', 'archive', '--change', 'add-orders', '--json'))
        self.assertIn(init_project.ARCHIVE_GUIDANCE, json.dumps(told, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
