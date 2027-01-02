"""What `diloom drift` reads beyond the function that changed: callers, class bodies, moved routes, files of no unit."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom')
sys.path.insert(0, TOOL)
import drift_reach  # noqa: E402
import spec_drift  # noqa: E402
import spec_lib as sl  # noqa: E402

try:
    import tree_sitter_php  # noqa: F401
    PHP = True
except ImportError:
    PHP = False

SPEC = '''---
id: cap.main.orders
type: capability
module: main
title: Orders
---
# Orders

## Requirements

### Requirement: A rule
`main.orders.001` · **assumed** · Orders

The system SHALL keep the rule.

- Code: %s

#### Scenario: Kept
- **GIVEN** an order
- **WHEN** it is asked for
- **THEN** the rule holds
'''
VIEWS = '''from helpers import allowed
from forms import OrderForm


class Base:
    def queryset(self):
        return []


class OrderView(Base):
    ordering = ["-date"]
    form = OrderForm

    def get(self, order):
        """Show an order."""
        if not allowed(order):
            raise PermissionError
        return order

    def post(self, order):
        return order
'''
HELPERS = '''"""Help."""
LIMITS = {}


def allowed(order):
    return not order.shipped


def unrelated(order):
    return order
'''
FORMS = '''class OrderForm:
    fields = ["name"]


class Store:
    def find(self, key):
        return key


store = Store()
'''
SHOP = '''from forms import store


def buy(key):
    return store.find(key)
'''


class Repository(unittest.TestCase):

    files = {'views.py': VIEWS, 'lib/helpers.py': HELPERS, 'forms.py': FORMS, 'shop.py': SHOP}
    profile, units = 'django', '[views.py, shop.py, routes/]'

    def start(self, anchor):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, sl, 'PROJECT', sl.PROJECT)
        # neither the pipeline nor the hook that runs this test says where the repository is
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('GIT_', 'SPEC_', 'GITHUB_', 'GITLAB_', 'GITEA_', 'BITBUCKET_', 'CI_'))}
        patch = mock.patch.dict(os.environ, dict(env, SPEC_LLM_USAGE_LOG=os.devnull), clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.root = os.path.realpath(tmp.name)
        for path, text in dict(self.files, **{
                'openspec/config.yaml': 'profile: %s\ntests: [tests/]\nunits:\n  main: %s\n' % (self.profile, self.units),
                'openspec/roles.yml': '- id: role.visitor\n  title: Visitor\n',
                'openspec/products/shop.md': '---\nid: product.shop\ntype: product\ntitle: Shop\nmodules: [main]\n---\n# Shop\n',
                'openspec/specs/main/orders/spec.md': SPEC % ', '.join('`%s`' % a for a in anchor.split(', '))}).items():
            self.write(path, text)
        self.git('init', '-q')
        built = subprocess.run([sys.executable, os.path.join(TOOL, 'cli.py'), 'graph', '--repo', self.root, '--quiet'],
                               capture_output=True, text=True)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec', 'graph.json')), built.stdout + built.stderr)
        self.git('add', '-A')
        self.git('commit', '-qm', 'start')

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false',
                        '-c', 'core.autocrlf=false', '-C', self.root, *args], check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)

    def drift(self, path, old, new, verdict='drift', chosen=(), *more):
        """(the results as JSON, the report, what the judge was asked) for one change."""
        text = self.files[path]
        self.assertIn(old, text)
        self.write(path, text.replace(old, new))
        self.git('add', '-A')
        asked, self.choosing = [], []

        def answer(system, user, **_how):
            if system == spec_drift.SYSTEM_PICK:
                self.choosing.append(user)
                if chosen is None:
                    raise sl.LLMUnavailable('the model is away')
                return {'rules': list(chosen)}
            asked.append((system, user))
            if verdict is None:
                raise json.JSONDecodeError("Expecting ',' delimiter", '{', 1)
            return {'verdicts': [{'id': 'main.orders.001', 'verdict': verdict, 'nature': 'violation',
                                  'justification': 'said by the test', 'lines': []}]}

        out = {k: os.path.join(self.root, '.diloom', k) for k in ('r.md', 'r.json')}
        os.makedirs(os.path.dirname(out['r.md']), exist_ok=True)
        env = {'SPEC_LLM_PROVIDER': 'api', 'SPEC_LLM_API_KEY': 'x'}
        with mock.patch.dict(os.environ, env), mock.patch.object(sl, 'ask_json', answer), \
                contextlib.redirect_stdout(io.StringIO()):
            self.code = spec_drift.main(['--repo', self.root, '--staged', '--report', out['r.md'], '--json', out['r.json'], *more])
        with open(out['r.json'], encoding='utf-8') as fh:
            data = json.load(fh)
        with open(out['r.md'], encoding='utf-8') as fh:
            return data, fh.read(), asked

    def reached(self, data):
        return {r['id']: r.get('through') for r in data['requirements']}


class TestCallers(Repository):

    def test_a_helper_of_another_file_reaches_the_rule_of_its_caller(self):
        self.start('views.py::OrderView.get')
        data, report, asked = self.drift('lib/helpers.py', 'not order.shipped', 'True')
        self.assertEqual(self.reached(data), {'main.orders.001': ['lib/helpers.py::allowed', 'views.py::OrderView.get']})
        self.assertEqual(self.code, 1)
        self.assertIn('`allowed` changed', report)
        system, user = asked[0]
        self.assertIn('goes through it', system)
        self.assertIn('raise PermissionError', user)        # the code the requirement cites
        self.assertIn('-    return not order.shipped', user)

    def test_a_rule_that_holds_is_counted_not_listed(self):
        self.start('views.py::OrderView.get')
        _data, report, _asked = self.drift('lib/helpers.py', 'not order.shipped', 'order.shipped is False', 'compliant')
        self.assertEqual(self.code, 0)
        self.assertIn('1 requirement(s) written on code that goes through this change: 1 still hold(s).', report)
        self.assertNotIn('| Requirement |', report)

    def test_a_rule_that_is_not_settled_is_named(self):
        self.start('views.py::OrderView.get')
        _data, report, _asked = self.drift('lib/helpers.py', 'not order.shipped', 'True', 'uncertain')
        self.assertEqual(self.code, 0)
        self.assertIn('1 not settled (`main.orders.001`)', report)

    def test_an_answer_that_cannot_be_read_is_asked_again_then_left_unsettled(self):
        self.start('views.py::OrderView.get')
        data, _report, asked = self.drift('lib/helpers.py', 'not order.shipped', 'True', None)
        self.assertEqual(len(asked), 2)
        self.assertEqual([r['verdict'] for r in data['requirements']], ['uncertain'])

    def test_a_function_nobody_calls_reaches_nothing_and_its_file_is_said(self):
        self.start('views.py::OrderView.get')
        data, report, asked = self.drift('lib/helpers.py', 'def unrelated(order):\n    return order', 'def unrelated(order):\n    return None')
        self.assertEqual(self.reached(data), {})
        self.assertEqual(asked, [])
        self.assertIn('Changed files no requirement is reached from (1)', report)
        self.assertIn('`lib/helpers.py`', report)

    def test_the_single_instance_of_a_class_is_followed(self):
        self.start('shop.py::buy')
        data, _report, _asked = self.drift('forms.py', 'return key', 'return None')
        self.assertEqual(self.reached(data), {'main.orders.001': ['forms.py::Store.find', 'shop.py::buy']})

    def test_a_class_held_by_the_body_of_another_reaches_its_functions(self):
        self.start('views.py::OrderView.post')
        data, _report, _asked = self.drift('forms.py', '["name"]', '[]')
        self.assertEqual(self.reached(data), {'main.orders.001': ['forms.py::OrderForm', 'views.py::OrderView', 'views.py::OrderView.post']})

    def test_a_method_that_replaces_the_one_of_its_parent(self):
        self.start('views.py::Base.queryset')
        data, _report, _asked = self.drift('views.py', '    def post(', '    def queryset(self):\n        return None\n\n    def post(')
        self.assertEqual(self.reached(data), {'main.orders.001': ['views.py::OrderView.queryset', 'views.py::Base.queryset']})

    def test_the_nearest_are_read_first_and_the_others_counted(self):
        self.start('views.py::OrderView.get')
        with mock.patch.object(drift_reach, 'MAX_REACHED', 0):
            data, report, _asked = self.drift('lib/helpers.py', 'not order.shipped', 'True')
        self.assertEqual(self.reached(data), {})
        self.assertIn('1 more not read', report)


class TestRulesNoCallLeadsTo(Repository):
    """`lib/helpers.py::unrelated` is called by nothing: only the model can link it to the rule of `OrderView.get`."""

    change = 'lib/helpers.py', 'def unrelated(order):\n    return order', 'def unrelated(order):\n    return None'
    link = {'id': 'main.orders.001', 'how': 'the order is read from the session'}

    def setUp(self):
        self.start('views.py::OrderView.get')

    def test_a_rule_the_model_names_is_judged_with_the_code_it_cites(self):
        data, report, asked = self.drift(*self.change, 'drift', [self.link])
        self.assertIn('- main.orders.001: A rule. The system SHALL keep the rule.', self.choosing[0])
        self.assertIn('+    return None', self.choosing[0])
        system, user = asked[0]
        self.assertEqual(system, spec_drift.SYSTEM_PICKED)
        self.assertIn('Possible link, to check: the order is read from the session', user)
        self.assertIn('raise PermissionError', user)
        self.assertEqual(data['requirements'][0]['link'], 'the order is read from the session')
        self.assertIn('no call leads to it: said by the test', report)
        self.assertEqual(self.code, 1)

    def test_a_link_that_does_not_hold_is_one_line(self):
        _data, report, _asked = self.drift(*self.change, 'compliant', [self.link])
        self.assertEqual(self.code, 0)
        self.assertIn('1 requirement(s) that no call leads to, read because the model saw a possible link: 1 still hold(s).', report)
        self.assertNotIn('| Requirement |', report)

    def test_unknown_rules_are_left_out_and_the_others_counted(self):
        named = [{'id': 'main.orders.999', 'how': 'x'}, 'main.orders.001', self.link, self.link]
        data, _report, _asked = self.drift(*self.change, 'compliant', named)
        self.assertEqual([r['id'] for r in data['requirements']], ['main.orders.001'])
        with mock.patch.object(spec_drift, 'MAX_PICKED', 0):
            self.assertEqual(self.drift(*self.change, 'compliant', named)[0]['requirements'], [])

    def test_a_rule_already_read_is_not_asked_about(self):
        self.drift('lib/helpers.py', 'not order.shipped', 'True')
        self.assertEqual(self.choosing, [])

    def test_the_same_change_asks_nothing_again(self):
        cache = '--cache', os.path.join(self.root, '.diloom', 'cache.json')
        self.drift(*self.change, 'compliant', [self.link], *cache)
        data, _report, asked = self.drift(*self.change, 'compliant', [self.link], *cache)
        self.assertEqual((self.choosing, asked, data['calls']), ([], [], 0))
        self.assertEqual([r['verdict'] for r in data['requirements']], ['compliant'])

    def test_a_model_that_does_not_answer_is_said(self):
        data, report, _asked = self.drift(*self.change, 'drift', None)
        self.assertEqual((data['requirements'], self.code), ([], 0))
        self.assertIn('The other requirements were not searched for a link: the model is away.', report)

    def test_too_many_rules_are_given_by_their_title(self):
        with mock.patch.object(spec_drift, 'MAX_RULES_TEXT', 10):
            self.drift(*self.change)
        self.assertIn('- main.orders.001: A rule\n', self.choosing[0] + '\n')

    def test_a_coding_assistant_names_and_judges_in_one_answer(self):
        path, old, new = self.change
        self.write(path, HELPERS.replace(old, new))
        self.git('add', '-A')
        report = os.path.join(self.root, '.diloom', 'r.md')
        run = lambda *args: subprocess.run([sys.executable, os.path.join(TOOL, 'cli.py'), 'drift', '--staged', '--repo', self.root,  # noqa: E731
                                            '--report', report, *args], capture_output=True, text=True, env=dict(os.environ, SPEC_LLM_PROVIDER='none'))
        said = run('--delegate')
        self.assertIn('1 request(s) written', said.stdout, said.stderr)
        base = os.path.join(self.root, '.diloom')
        with open(os.path.join(base, 'requests', 'drift-staged', 'pick.md'), encoding='utf-8') as fh:
            self.assertIn('open the code that applies it', fh.read())
        self.write('.diloom/answers/drift-staged/pick.json', json.dumps({'rules': [dict(
            self.link, verdict='drift', nature='violation', justification='the order is gone', lines=[])]}))
        done = run('--collect')
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('no call leads to it: the order is gone', done.stdout)


class TestWhatTheJudgeReads(Repository):

    def test_the_other_parts_of_the_same_change(self):
        self.start('views.py::OrderView.post')
        _data, _report, asked = self.drift('views.py', '    def post(self, order):\n        return order',
                                           '    def post(self, order):\n        return order if LIMIT else None\n\n\nLIMIT = 15')
        self.assertIn('## Also in this change: `views.py::LIMIT`', asked[0][1])
        self.assertIn('LIMIT = 15', asked[0][1].split('## Also in this change')[1])

    def test_the_class_a_class_is_written_on(self):
        self.files = dict(self.files, **{'views.py': VIEWS.replace('class Base:\n', 'class Base:\n    rows = 10\n\n')})
        self.start('views.py::OrderView')
        _data, _report, asked = self.drift('views.py', '["-date"]', '["date"]')
        self.assertIn('rows = 10', asked[0][1].split('## Not changed, for reading: `views.py::Base`')[1])


class TestClasses(Repository):

    def test_an_attribute_of_a_class_reaches_the_rules_of_its_functions(self):
        self.start('views.py::OrderView.get')
        data, _report, asked = self.drift('views.py', '["-date"]', '["date"]')
        self.assertEqual(self.reached(data), {'main.orders.001': ['views.py::OrderView', 'views.py::OrderView.get']})
        self.assertIn('ordering = ["date"]', asked[0][1])

    def test_a_rule_written_on_a_class_is_read_again_when_a_member_changes(self):
        self.start('views.py::OrderView')
        for old, new in (('raise PermissionError', 'return None'), ('["-date"]', '["date"]')):
            data, _report, _asked = self.drift('views.py', old, new)
            self.assertEqual(self.reached(data), {'main.orders.001': None}, new)        # written on it: no way to say

    def test_comments_docstrings_imports_and_layout_change_nothing(self):
        self.start('views.py::OrderView')
        for old, new in (('"""Show an order."""', '"""Show one order."""'), ('    ordering', '    # the last first\n    ordering'),
                         ('["-date"]', '[\n        "-date"\n    ]'), ('from forms', 'import os\nfrom forms')):
            data, _report, asked = self.drift('views.py', old, new)
            self.assertEqual((self.reached(data), asked), ({}, []), new)


ROUTES = '''<?php
use App\\Http\\Controllers\\AdminController;

Route::get('admin/orders', [AdminController::class, 'orders'])->name('orders');
'''
ROUTE = "Route::get('admin/orders', [AdminController::class, 'orders'])->name('orders');"


@unittest.skipUnless(PHP, 'the parser of PHP is not installed')
class TestMovedRoutes(Repository):

    files = {'routes/web.php': ROUTES}
    profile = 'laravel'

    def group(self, prefix):
        return "Route::prefix('%s')->group(function () {\n    %s\n});" % (prefix, ROUTE.replace('admin/', ''))

    def test_a_route_moved_into_a_group_of_its_prefix_is_the_same_route(self):
        self.start('routes/web.php::GET admin/orders (orders)')
        data, _report, asked = self.drift('routes/web.php', ROUTE, self.group('admin'), 'compliant')
        self.assertEqual(self.reached(data), {'main.orders.001': None})
        self.assertEqual(data['lost_anchors'], [])
        self.assertEqual(self.code, 0)
        self.assertIn('it answers at `GET /admin/orders`', asked[0][1])

    def test_moved_under_another_prefix_it_is_gone(self):
        self.start('routes/web.php::GET admin/orders (orders)')
        data, _report, _asked = self.drift('routes/web.php', ROUTE, self.group('staff'))
        self.assertEqual(data['lost_anchors'], ['routes/web.php::GET admin/orders (orders)'])


if __name__ == '__main__':
    unittest.main()
