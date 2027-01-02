"""diloom diff: a change read in behaviours (cap.review.behaviour)."""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
import warnings
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import accepted  # noqa: E402
import behaviour  # noqa: E402
import cli  # noqa: E402

TREE_SITTER = importlib.util.find_spec('tree_sitter') is not None

MAIN = '''\
from fastapi import FastAPI, Depends
from .routers import orders, users
from .deps import get_admin_user
app = FastAPI()
app.include_router(orders.router, prefix="/api/orders")
app.include_router(users.router, prefix="/api", dependencies=[Depends(get_admin_user)])
'''
DEPS = '''\
from typing import Annotated
from fastapi import Depends
def get_db(): ...
def get_session(): ...
def get_current_user(): ...
def get_admin_user(): ...
CurrentUser = Annotated[dict, Depends(get_current_user)]
'''
ORDERS = '''\
from fastapi import APIRouter, Depends
from ..deps import CurrentUser, get_admin_user, get_db
router = APIRouter()

@router.get("/")
def list_orders(user: CurrentUser, db=Depends(get_db)):
    return []

@router.delete("/{id}")
def delete_order(id: int, user=Depends(get_admin_user), db=Depends(get_db)):
    return db.delete(id)
'''
USERS = '''\
from fastapi import APIRouter
router = APIRouter(prefix="/users")

@router.get("/{id}")
def read_user(id: int):
    return id
'''
FILES = {'pyproject.toml': '[project]\ndependencies = ["fastapi"]\n', 'app/__init__.py': '', 'app/main.py': MAIN,
         'app/deps.py': DEPS, 'app/routers/__init__.py': '', 'app/routers/orders.py': ORDERS,
         'app/routers/users.py': USERS}


class Repo(unittest.TestCase):
    """A repository whose commits the tests compare."""

    files = FILES

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = self.tmp.name
        env = {k: v for k, v in os.environ.items() if not k.startswith(('GIT_', 'GITHUB_', 'CI_', 'SPEC_DRIFT'))}
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.git('init', '-q', '-b', 'main')
        self.commit(self.files)

    def git(self, *args):
        subprocess.run(['git', '-C', self.repo, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                        '-c', 'commit.gpgsign=false'] + list(args), check=True, capture_output=True)

    def write(self, files):
        for path, text in files.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(textwrap.dedent(text))

    def read(self, path):
        with open(os.path.join(self.repo, path), encoding='utf-8') as fh:
            return fh.read()

    def commit(self, files):
        self.write(files)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'change')

    def diff(self, base='HEAD~1', head='HEAD'):
        return behaviour.compare(self.repo, base, head)

    def said(self, kind, result=None):
        return ['%s %s' % (r['verb'], r['path']) for r in (result or self.diff())['routes'][kind]]

    def run_cli(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(['diff', '--repo', self.repo] + list(argv))
        return code, out.getvalue(), err.getvalue()


class BehaviourDiffTest(Repo):

    def test_a_guard_replaced(self):
        """review.behaviour.001"""
        self.commit({'app/routers/orders.py': ORDERS.replace('user=Depends(get_admin_user)', 'user: CurrentUser')})
        result = self.diff()
        self.assertEqual(self.said('changed', result), ['DELETE /api/orders/{id}'])
        row = result['routes']['changed'][0]
        self.assertEqual((row['before'], row['after']), (['get_admin_user'], ['get_current_user']))
        self.assertEqual((row['file'], row['line']), ('app/routers/orders.py', 10))
        self.assertIn('get_admin_user → get_current_user', behaviour.text(result))

    def test_opened_closed_added_gone_moved(self):
        """review.behaviour.001: the five other ways a route changes."""
        self.commit({'app/routers/orders.py': ORDERS.replace('user: CurrentUser, ', '')
                     + '\n@router.post("/")\ndef create_order(user: CurrentUser): ...\n'
                     '\n@router.post("/import")\ndef import_orders(): ...\n',
                     'app/routers/users.py': USERS.replace('"/{id}"', '"/{id}/card"')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), ['GET /api/orders'])
        self.assertEqual(self.said('added', result), ['POST /api/orders/import', 'POST /api/orders'])
        self.assertEqual(self.said('moved', result), ['GET /api/users/{id}/card'])
        self.assertEqual(result['routes']['moved'][0]['was'], '/api/users/{id}')
        back = self.diff('HEAD', 'HEAD~1')
        self.assertEqual(self.said('closed', back), ['GET /api/orders'])
        self.assertEqual(self.said('removed', back), ['POST /api/orders', 'POST /api/orders/import'])

    def test_lines_change_behaviours_do_not(self):
        """review.behaviour.001"""
        head, first, second = ORDERS.partition('@router.get')[0], *ORDERS[ORDERS.index('@router.get'):].split('\n\n')
        self.commit({'app/routers/orders.py': head + second.replace('db', 'base').replace('get_base', 'get_db')
                     + '\n\n' + first + '\n'})
        result = self.diff()
        self.assertEqual(behaviour.total(result), 0)
        self.assertIn('No route, guard, response or declared rule changes (1 file changed, 3 routes read).',
                      behaviour.text(result))

    def test_a_database_session_replaced(self):
        """review.behaviour.002"""
        self.commit({'app/routers/orders.py': ORDERS.replace('get_db', 'get_session')})
        self.assertEqual(behaviour.total(self.diff()), 0)

    def test_no_guard_found_is_said_only_beside_guards(self):
        """review.behaviour.002: a file showing no guard gets no remark; checks inside a handler are named."""
        self.commit({'app/public.py': 'from .main import app\n@app.get("/ping")\ndef ping(): ...\n',
                     'app/routers/orders.py': ORDERS + '\n@router.get("/feed")\ndef feed(token: str):\n'
                     '    if not check_token_access(token):\n        raise HTTPException(403)\n'})
        rows = {r['path']: r for r in self.diff()['routes']['added']}
        self.assertFalse(rows['/ping']['no_guard_found'])
        self.assertTrue(rows['/api/orders/feed']['no_guard_found'])
        self.assertTrue(rows['/api/orders/feed']['checks_inside'])
        text = behaviour.text(self.diff())
        self.assertIn('no guard found (its code checks too)', text)
        self.assertIn(behaviour.NOTE, text)

    def test_a_guard_on_the_router(self):
        """review.behaviour.003: include, router, alias of another file, class and path prefixes."""
        self.commit({'app/things.py': '''\
            from fastapi import APIRouter, Depends
            from .main import app
            from .deps import get_current_user
            class Base:
                user: dict = Depends(get_current_user)
            things = APIRouter(prefix="/things")
            class Things(Base):
                @things.get("")
                def all(self): ...
            app.include_router(things)
            '''})
        added = self.diff()['routes']['added']
        self.assertEqual([(r['path'], r['guards']) for r in added], [('/things', ['get_current_user'])])
        self.commit({'app/main.py': MAIN.replace(', dependencies=[Depends(get_admin_user)]', '')})
        self.assertEqual(self.said('opened'), ['GET /api/users/{id}'])

    def test_a_file_moved_and_an_application_mounted(self):
        """review.behaviour.001, 003: handlers moved to another file are neither gone nor new."""
        self.git('mv', 'app/routers/orders.py', 'app/orders.py')
        self.commit({'app/orders.py': ORDERS.replace('..deps', '.deps'),
                     'app/main.py': MAIN.replace('orders, users', 'users\nfrom . import orders')})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'app/sub.py': 'from fastapi import FastAPI\nsub = FastAPI()\n@sub.get("/ps")\ndef ps(): ...\n',
                     'app/main.py': self.read('app/main.py') + 'from .sub import sub\napp.mount("/ollama", sub)\n'})
        self.assertEqual(self.said('added'), ['GET /ollama/ps'])

    def test_a_guard_behind_a_dependency(self):
        """review.behaviour.003: `get_order` is no guard, what it depends on is; an import alias changes nothing."""
        self.commit({'app/routers/orders.py': ORDERS.replace(
            '@router.get("/")\ndef list_orders(user: CurrentUser, ',
            'def get_order(user: CurrentUser): ...\n\n@router.get("/")\ndef list_orders(order=Depends(get_order), ')
            .replace('Depends(get_admin_user)', 'Depends(deps.get_admin_user)')})
        self.assertEqual(behaviour.total(self.diff()), 0)

    def test_a_guard_renamed_everywhere_is_one_line(self):
        """review.behaviour.001: the routes one change touches are told together."""
        many = ORDERS + ''.join('\n@router.get("/r%d")\ndef r%d(user: CurrentUser): ...\n' % (i, i) for i in range(6))
        self.commit({'app/routers/orders.py': many})
        self.commit({'app/deps.py': DEPS.replace('get_current_user', 'require_member')})
        text = behaviour.text(self.diff())
        self.assertIn('  7 routes   get_current_user → require_member', text)
        self.assertIn('| 7 routes, such as `GET /api/orders` |', behaviour.markdown(self.diff()))
        self.assertEqual(self.run_cli('HEAD~1..HEAD', '--all')[1].count('get_current_user → require_member'), 7)

    def test_flask_resources(self):
        """review.behaviour.003: class views by decorator or add_resource, guards of the class they extend."""
        self.commit({'app/res.py': '''\
            from flask_restx import Namespace, Resource
            ns = Namespace("x")
            class Base(Resource):
                method_decorators = [login_required]
            @ns.route("/cards", "/cards/all")
            class Cards(Base):
                def get(self): ...
                @admin_required
                def post(self): ...
            class Open(Resource):
                def get(self): ...
            api.add_org_resource(Open, "/open", endpoint="open")
            '''})
        rows = {(r['verb'], r['path']): r['guards'] for r in self.diff()['routes']['added']}
        self.assertEqual(rows, {('GET', '/cards'): ['login_required'], ('GET', '/cards/all'): ['login_required'],
                                ('POST', '/cards'): ['admin_required', 'login_required'],
                                ('POST', '/cards/all'): ['admin_required', 'login_required'], ('GET', '/open'): []})

    def test_an_application_beside_its_requirements(self):
        """review.behaviour.003: requirements/requirements.txt describes the folder above it."""
        os.remove(os.path.join(self.repo, 'pyproject.toml'))
        self.commit({'requirements/requirements.txt': 'fastapi\n'})
        result = self.diff()
        self.assertEqual([a['folder'] for a in result['applications']], ['.'])
        self.assertGreater(result['routes_read'], 0)

    def test_a_service_is_not_a_guard(self):
        """review.behaviour.003: what gives a manager or a store asks nothing of the caller."""
        self.commit({'app/routers/users.py': USERS.replace('id: int', 'id: int, m=Depends(get_user_manager), s=Depends(auth.get_token_store)')})
        self.commit({'app/routers/users.py': USERS})
        self.assertEqual(self.said('opened', self.diff()) + self.said('changed', self.diff()), [])

    def test_routes_registered_by_a_function_of_the_project(self):
        """review.behaviour.014: a router whose paths go through the project's own function is named."""
        self.commit({'app/cards.py': 'from flask import Blueprint\nfrom .tools import register_view\n'
                                     'bp = Blueprint("cards", __name__)\n'
                                     'register_view(bp, routes=["/cards"], view_func=cards)\n'})
        self.assertEqual(self.diff()['unread'], ['app/cards.py'])

    def test_flask_url_rules(self):
        """review.behaviour.003: add_url_rule with a function, a class view and a request class of the project's own."""
        self.commit({'app/views.py': '''\
            from flask.views import MethodView
            class Cards(MethodView):
                decorators = [login_required]
                def get(self): ...
                def post(self): ...
            class RHProtected: ...
            class RHCard(ListMixin, RHProtected): ...
            def ping(): ...
            ''', 'app/rules.py': '''\
            from flask import Blueprint
            from .views import Cards, RHCard, ping
            bp = Blueprint("x", __name__, url_prefix="/x")
            bp.add_url_rule("/cards", view_func=Cards.as_view("cards"), methods=["GET"])
            bp.add_url_rule("/card", "card", RHCard, methods=("GET", "POST"))
            bp.add_url_rule("/ping", "ping", ping)
            bp.add_url_rule("/admin", "admin", admin_required(ping))
            bp.add_url_rule("/built", endpoint="ping", build_only=True)
            '''})
        rows = {(r['verb'], r['path']): r['guards'] for r in self.diff()['routes']['added']}
        self.assertEqual(rows, {('GET', '/x/cards'): ['login_required'], ('GET', '/x/card'): ['RHProtected'],
                                ('POST', '/x/card'): ['RHProtected'], ('GET', '/x/ping'): [],
                                ('GET', '/x/admin'): ['admin_required']})
        self.commit({'app/views.py': self.read('app/views.py').replace('ListMixin, RHProtected', 'ListMixin')})
        self.assertEqual(self.said('opened', self.diff()), ['GET /x/card', 'POST /x/card'])

    def test_flask_appbuilder(self):
        """review.behaviour.003: the path of the class, the guards of the method."""
        self.commit({'app/charts.py': '''\
            class ChartApi(ModelRestApi):
                resource_name = "chart"
                @expose("/<pk>", methods=("PUT",))
                @protect()
                @safe
                def put(self, pk): ...
            class Health(BaseView):
                route_base = "/health"
                @expose("/")
                def index(self): ...
            '''})
        rows = {(r['verb'], r['path']): r['guards'] for r in self.diff()['routes']['added']}
        self.assertEqual(rows, {('PUT', '/api/v1/chart/<pk>'): ['protect()'], ('GET', '/health'): []})

    def test_a_guard_replaced_by_something_unknown(self):
        """review.behaviour.002: neither a guard that went nor one that is there: a question."""
        view = 'from flask import Blueprint\nbp = Blueprint("a", __name__)\n@bp.route("/pay")\n%s\ndef pay(): ...\n'
        self.commit({'app/pay.py': view % '@login_required'})
        self.commit({'app/pay.py': view % '@console.admission()'})
        got = self.diff()
        self.assertEqual(got['routes']['opened'], [])
        self.assertIn('login_required → admission (is it a guard?)', behaviour.text(got))
        self.commit({'app/pay.py': view % '@ns.response(403, "Permission denied")\n@item_docs(description="needs a role")\n@cache.cached(60)'})
        self.assertEqual(self.diff('HEAD~2')['routes']['opened'][0]['before'], ['login_required'])

    def test_two_services_with_the_same_path(self):
        """review.behaviour.002: a second application serving /health opens nothing in the first."""
        mock = 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/health")\n%s\n'
        self.commit({'app/main.py': FILES['app/main.py'] + '\n@app.get("/health")\ndef health(user: CurrentUser): ...\n'})
        self.commit({'a_mock/server.py': mock % 'def health(): ...', 'z_mock/server.py': mock % 'def health(): ...'})
        self.assertEqual(self.diff()['routes']['opened'], [])

    def test_a_router_written_other_ways(self):
        """review.behaviour.003: annotated, and included by a function of the project."""
        self.commit({'app/lens.py': 'from fastapi import APIRouter\nlens: Final = APIRouter(prefix="/lens")\n'
                     '@lens.get("/ui")\ndef ui(): ...\n',
                     'app/main.py': FILES['app/main.py'] + '\nfrom .lens import lens\ninclude_router(app, lens, 3)\n'})
        self.assertEqual([r['path'] for r in self.diff()['routes']['added']], ['/lens/ui'])

    def test_a_server_written_again_elsewhere(self):
        """review.behaviour.002: routes that stop being readable are not simply said gone."""
        self.commit({p: '' for p in FILES if p.endswith('.py')})
        self.assertIn('No route can be read any more', behaviour.headline(self.diff()))

    def test_routes_that_cannot_be_read_are_said(self):
        """review.behaviour.002: no route read is never shown as no change."""
        self.commit({p: '' for p in FILES if p.endswith('.py')})
        self.commit({'app/main.py': 'app = make_app()\n'})
        self.assertIn('No route could be read in this FastAPI/Flask application', behaviour.text(self.diff()))

    def test_flask_decorators(self):
        """review.behaviour.003"""
        view = '@bp.route("/pay", methods=["POST"])\n@login_required\ndef pay(): ...\n'
        self.commit({'app/shop.py': 'from flask import Blueprint\nbp = Blueprint("shop", __name__, url_prefix="/shop")\n'
                     + view})
        self.assertEqual([(r['verb'], r['path'], r['guards']) for r in self.diff()['routes']['added']],
                         [('POST', '/shop/pay', ['login_required'])])

    def test_before_a_commit(self):
        """review.behaviour.005: a file not added counts, the repository is untouched."""
        self.git('checkout', '-q', '-b', 'work')
        self.commit({'app/routers/users.py': USERS + '\n@router.put("/{id}")\ndef save(id: int): ...\n'})
        self.write({'app/new.py': 'from .main import app\n@app.get("/new")\ndef new(): ...\n'})
        before = subprocess.run(['git', '-C', self.repo, 'status', '--porcelain'], capture_output=True).stdout
        code, out, _err = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn('/new', out)
        self.assertIn('/api/users/{id}', out)
        after = subprocess.run(['git', '-C', self.repo, 'status', '--porcelain'], capture_output=True).stdout
        self.assertEqual(before, after)

    def test_a_check_that_fails(self):
        """review.behaviour.006"""
        self.commit({'app/routers/orders.py': ORDERS.replace('user=Depends(get_admin_user), ', '')})
        self.assertEqual(self.run_cli('HEAD~1..HEAD')[0], 0)
        self.assertEqual(self.run_cli('HEAD~1..HEAD', '--fail-on-opened')[0], 1)
        data = json.loads(self.run_cli('HEAD~1..HEAD', '--json')[1])
        self.assertEqual(data['routes']['opened'][0]['path'], '/api/orders/{id}')

    def test_a_framework_named_first_in_the_requirements(self):
        """review.behaviour.001: `fastapi` on the first line of requirements.txt is found."""
        import init_project
        with tempfile.TemporaryDirectory() as top:
            for text, found in (('fastapi==0.115\nuvicorn\n', 'fastapi'), ('uvicorn\nflask\n', 'fastapi'),
                                ('my-fastapi-tools\n', None)):
                with open(os.path.join(top, 'requirements.txt'), 'w', encoding='utf-8') as fh:
                    fh.write(text)
                self.assertEqual(init_project.detect_profile(top), found, text)

    def test_the_same_words_for_a_view(self):
        """review.behaviour.013: the sections of the text, in its order, told with its words."""
        self.commit({'app/routers/orders.py': ORDERS.replace('user=Depends(get_admin_user), ', '')
                     + '\n@router.post("/import")\ndef import_orders(): ...\n'})
        data = json.loads(self.run_cli('HEAD~1..HEAD', '--json')[1])
        self.assertEqual(os.path.realpath(data['top']), os.path.realpath(self.repo))
        self.assertIn('1 route lost every guard', data['headline'])
        self.assertIn('a question, not a verdict', data['note'])
        self.assertEqual([(s['kind'], s['title'], s['tone'], s['count']) for s in data['sections']],
                         [('opened', 'Lost every guard', 'alert', 1), ('added', 'New routes', '', 1)])
        entry = data['sections'][0]['entries'][0]
        self.assertEqual((entry['label'], entry['detail'], entry['file'], entry['gone'], entry['routes']),
                         ('DELETE /api/orders/{id}', 'get_admin_user → no guard', 'app/routers/orders.py', False, []))
        back = json.loads(self.run_cli('HEAD..HEAD~1', '--json')[1])
        gone = next(s for s in back['sections'] if s['kind'] == 'removed')
        self.assertTrue(gone['entries'][0]['gone'], 'the file of a route gone is the one of the base')

    def test_routes_grouped_for_a_view(self):
        """review.behaviour.013: the routes one same change touches are one entry holding them."""
        many = ''.join('\n@router.get("/r%d")\ndef r%d(user: CurrentUser): ...\n' % (i, i) for i in range(6))
        self.commit({'app/routers/orders.py': ORDERS + many})
        self.commit({'app/routers/orders.py': ORDERS + many.replace('user: CurrentUser', '')})
        entry = json.loads(self.run_cli('HEAD~1..HEAD', '--json')[1])['sections'][0]['entries'][0]
        self.assertEqual((entry['label'], len(entry['routes'])), ('6 routes', 6))
        self.assertEqual(entry['routes'][0]['label'], 'GET /api/orders/r0')

    def test_the_comment_on_the_change_request(self):
        """review.behaviour.006: posted under its marker; a refusal to post does not fail the check."""
        self.commit({'app/routers/orders.py': ORDERS.replace('user=Depends(get_admin_user), ', '')})
        import forge
        host = mock.Mock()
        host.post_report.return_value = 'comment posted on #4'
        with mock.patch.object(forge, 'detect', return_value=host):
            code, _out, err = self.run_cli('HEAD~1..HEAD', '--comment')
            self.assertEqual((code, 'comment posted on #4' in err), (0, True))
            report, marker = host.post_report.call_args[0]
            self.assertTrue(report.startswith(marker))
            self.assertIn('Lost every guard', report)
            host.post_report.side_effect = OSError('403')
            code, _out, err = self.run_cli('HEAD~1..HEAD', '--comment')
            self.assertEqual((code, 'comment not posted (403)' in err), (0, True))

    def test_text_of_the_code_is_never_markup(self):
        """review.behaviour.006"""
        self.commit({'app/bad.py': 'from .main import app\n@app.get("/x`|<img src=y>[a](b)\\n# z")\ndef bad(): ...\n'})
        line = next(x for x in self.run_cli('HEAD~1..HEAD', '--markdown')[1].split('\n') if '<img' in x)
        self.assertIn('``GET /x`\\|<img src=y>[a](b) # z``', line)

    def test_what_cannot_be_compared_is_said(self):
        """review.behaviour.005: no crash on an unknown revision, an option in its place, another language."""
        for rev in ('nowhere', 'HEAD..nowhere'):
            code, _out, err = self.run_cli(rev)
            self.assertEqual(code, 2)
            self.assertIn('diloom diff:', err)
        self.commit({'app/broken.py': 'def (:\n', 'notes.txt': 'x'})
        self.assertEqual(behaviour.total(self.diff()), 0)


class BehaviourUnsureTest(Repo):
    """review.behaviour.015: a guard that goes is said lost when nothing suggests another reading."""

    GUARDED = 'def delete_order(id: int, user=Depends(get_admin_user), db=Depends(get_db)):\n    return db.delete(id)\n'

    def why(self, after, more=None):
        self.commit(dict({'app/routers/orders.py': ORDERS.replace(self.GUARDED, after)}, **more or {}))
        routes = self.diff()['routes']
        self.assertEqual(routes['opened'], [])
        self.assertEqual([r['path'] for r in routes['unsure']], ['/api/orders/{id}'])
        return routes['unsure'][0]['why']

    def test_a_shared_dependency_is_followed(self):
        """review.behaviour.003: `AdminDep = Depends(get_admin_user)`, then `user=AdminDep`, is the same guard."""
        self.commit({'app/deps.py': DEPS + 'AdminDep = Depends(get_admin_user)\n',
                     'app/routers/orders.py': ORDERS.replace('CurrentUser, get', 'AdminDep, CurrentUser, get')
                     .replace('Depends(get_admin_user)', 'AdminDep')})
        self.assertEqual(self.diff()['routes']['opened'] + self.diff()['routes']['changed'], [])

    def test_a_shared_dependency_named_through_its_module(self):
        """review.behaviour.003: `deps.AdminDep` is the `AdminDep` of deps.py."""
        self.commit({'app/deps.py': DEPS + 'AdminDep = Annotated[User, Depends(get_admin_user)]\n',
                     'app/routers/orders.py': 'from .. import deps\n' + ORDERS.replace('user=Depends(get_admin_user)', 'user: deps.AdminDep')})
        self.assertEqual(self.diff()['routes']['opened'] + self.diff()['routes']['unsure'] + self.diff()['routes']['changed'], [])

    def test_what_flask_asks_for_before_every_route(self):
        """review.behaviour.003: a guard moved from a route to the `before_request` of its blueprint still holds."""
        cards = 'from flask import Blueprint\nbp = Blueprint("cards", __name__)\n@bp.route("/cards")\n%sdef cards(): ...\n'
        self.commit({'app/cards.py': cards % '@login_required\n'})
        self.commit({'app/cards.py': cards % '', 'app/hooks.py': 'from .cards import bp\n@bp.before_request\n'
                                                                 '@login_required\ndef first(): ...\n'})
        self.assertEqual(self.diff()['routes']['opened'] + self.diff()['routes']['changed'], [])

    FACTORY = ('from flask import Flask\nfrom . import cards\ndef create_app():\n    app = Flask(__name__)\n%s'
               '    app.register_blueprint(cards.bp)\n    return app\n')

    def test_what_flask_asks_for_inside_the_factory(self):
        """review.behaviour.003: the hook of `create_app()` sends to the login page whoever is not signed in."""
        cards = 'from flask import Blueprint\nbp = Blueprint("cards", __name__)\n@bp.route("/cards")\n%sdef cards(): ...\n'
        hook = ('    @app.before_request\n    def first():\n        if request.endpoint in OPEN:\n            return None\n'
                '        if g.user is None:\n            return redirect(url_for("auth.login"))\n')
        self.commit({'app/main.py': self.FACTORY % '', 'app/cards.py': cards % '@login_required\n'})
        self.commit({'app/main.py': self.FACTORY % hook, 'app/cards.py': cards % ''})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], [r['unknown'] for r in routes['changed']]), ([], [['first (before_request)']]))
        # one that refuses nobody, as the one that only reads who calls, guards nothing
        self.commit({'app/main.py': self.FACTORY % '    @app.before_request\n    def first():\n        g.user = find()\n'})
        self.assertEqual([r['path'] for r in self.diff('HEAD~2')['routes']['opened']], ['/cards'])

    def test_what_a_blueprint_asks_for_before_the_whole_application(self):
        """review.behaviour.003: `before_app_request` stands before the routes of the other blueprints too."""
        cards = 'from flask import Blueprint\nbp = Blueprint("cards", __name__)\n@bp.route("/cards")\n%sdef cards(): ...\n'
        auth = ('from flask import Blueprint\nbp = Blueprint("auth", __name__)\n@bp.before_app_request\n'
                'def signed_in():\n    if not g.user:\n        abort(401)\n')
        main = (self.FACTORY % '').replace('import cards', 'import auth, cards').replace(
            '    return app', '    app.register_blueprint(auth.bp)\n    return app')
        self.commit({'app/main.py': main, 'app/cards.py': cards % '@login_required\n'})
        self.commit({'app/auth.py': auth, 'app/cards.py': cards % ''})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], [r['after'] for r in routes['changed']]), ([], [['signed_in']]))

    def test_routers_included_in_a_loop(self):
        """review.behaviour.003: the routers of a tuple, or of a list with a name, have the prefix and the guard given in the loop."""
        api = 'from fastapi import APIRouter\nrouter = APIRouter()\n@router.get("/%s")\ndef read(): ...\n'
        main = ('from fastapi import FastAPI, Depends\nfrom . import a, b\nfrom .deps import get_admin_user\napp = FastAPI()\n%s'
                'for one in %s:\n    app.include_router(one.router, prefix="/api"%s)\n')
        self.commit({'app/a.py': api % 'a', 'app/b.py': api % 'b',
                     'app/main.py': main % ('', '(a, b)', ', dependencies=[Depends(get_admin_user)]')})
        self.commit({'app/main.py': main % ('EVERY = [a, b]\n', 'EVERY', '')})
        routes = self.diff()['routes']
        self.assertEqual([(r['path'], r['before']) for r in routes['opened']], [('/api/a', ['get_admin_user']), ('/api/b', ['get_admin_user'])])

    def test_a_next_guard_in_a_function_of_the_same_file(self):
        """review.behaviour.003: GET calls read(), which asks for the session, then returns its answer."""
        before = 'export async function GET(req: Request) {\n  await requireAccess(req);\n  return ok(req);\n}\n'
        after = ('async function read(req: Request): Promise<Response> {\n%s  return ok(req);\n}\n'
                 'export async function GET(req: Request) {\n  return noStore(await read(req));\n}\n')
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts': before})
        self.commit({'web/app/api/pay/route.ts': after % '  await requireAccess(req);\n'})
        routes = self.diff()['routes']
        self.assertEqual(routes['opened'] + routes['unsure'] + routes['changed'], [])
        self.commit({'web/app/api/pay/route.ts': after % ''})
        routes = self.diff()['routes']
        self.assertEqual([(r['before'], r['after']) for r in routes['opened']], [(['requireAccess'], [])])

    def test_a_next_function_named_after_who_calls(self):
        route = 'export async function GET(req: Request) {\n  const t = await %s(req);\n  return ok(t);\n}\n'
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts': route % 'getToken'})
        self.commit({'web/app/api/pay/route.ts': route % 'readTokenOfRequest'})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], [r['why'] for r in routes['unsure']]), ([], ['is readTokenOfRequest a guard?']))

    def test_a_next_handler_that_calls_something_new(self):
        """The guard was code among the code: another function of the project may do it now."""
        route = 'import x from "y";\nexport async function GET(req: Request) {\n  %s\n  return ok(req);\n}\n'
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts': route % 'await auth();'})
        self.commit({'web/app/api/pay/route.ts': route % 'return handlePay(req);'})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], [r['why'] for r in routes['unsure']]),
                         ([], ['does handlePay check, which it now calls?']))

    def test_a_laravel_route_moved_to_another_file(self):
        """Where the file is loaded may give it a middleware diloom does not see."""
        self.commit({'composer.json': '{"require": {"laravel/framework": "^12"}}',
                     'shop/routes/web.php': "<?php\nRoute::middleware('auth')->post('/pay', [P::class, 'pay']);\n"})
        self.commit({'shop/routes/web.php': '<?php\n', 'bank/routes/panel.php': "<?php\nRoute::post('/pay', [P::class, 'pay']);\n"})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']],
                         ['it moved to bank/routes/panel.php, which may be loaded behind one'])

    def test_laravel_routes_in_the_list_of_a_group(self):
        """review.behaviour.003: `->group(fn () => [Route::get(...), ...])` holds its routes, and guards them"""
        text = "<?php\nRoute::%sgroup(fn () => [\n    Route::get('/admin', [A::class, 'index'])->name('admin'),\n    Route::patch('/admin/tax', [A::class, 'tax']),\n]);\n"
        self.commit({'composer.json': '{"require": {"laravel/framework": "^12"}}', 'artisan': '', 'routes/web.php': text % "middleware(['auth'])->"})
        self.commit({'routes/web.php': text % "prefix('')->"})
        self.assertEqual([(r['verb'], r['path'], r['before']) for r in self.diff()['routes']['opened']],
                         [('GET', '/admin', ['auth']), ('PATCH', '/admin/tax', ['auth'])])

    def test_a_guard_called_first_in_the_code(self):
        """review.behaviour.021: `require_operation(caller, ...)`, whose refusal is made by a function of its own"""
        rights = ('from fastapi import HTTPException\ndef _denied(what):\n    return HTTPException(403, what)\n'
                  'def require_operation(caller, what):\n    if not caller.may(what):\n        raise _denied(what)\n')
        route = ('from fastapi import APIRouter, Depends\nfrom ..rights import require_operation\nfrom ..deps import get_admin_user\nrouter = APIRouter()\n'
                 '@router.post("/clean"%s)\nasync def clean(ctx):\n    """Clean."""\n    caller = await load(ctx)\n%s    return sweep(ctx)\n')
        self.commit({'app/rights.py': rights, 'app/routers/orders.py': route % (', dependencies=[Depends(get_admin_user)]', '')})
        self.commit({'app/routers/orders.py': route % ('', '    require_operation(caller, "clean")\n')})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], routes['unsure'], [(r['before'], r['after']) for r in routes['changed']]),
                         ([], [], [(['get_admin_user'], ['require_operation'])]))
        self.commit({'app/routers/orders.py': route % ('', '')})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], [r['why'] for r in routes['unsure']]),
                         ([], ['require_operation was called in its code: does what it now calls ask?']))
        self.commit({'app/routers/orders.py': route % (', dependencies=[Depends(get_admin_user)]', '')})
        self.commit({'app/routers/orders.py': route % ('', '    if not ctx:\n        return None\n    require_operation(caller, "clean")\n')})
        self.assertEqual(self.diff()['routes']['changed'], [])        # not always reached

    def test_a_session_that_is_authenticated_is_a_guard(self):
        """review.behaviour.021: unlike the session of a database"""
        self.commit({'app/routers/orders.py': ORDERS.replace('get_admin_user', 'get_current_authenticated_session')})
        routes = self.diff()['routes']
        self.assertEqual(routes['opened'] + routes['unsure'], [])
        self.commit({'app/routers/orders.py': ORDERS.replace('get_admin_user', 'get_current_session_db')})
        self.assertEqual([r['after'] for r in self.diff()['routes']['opened']], [[]])

    def test_a_next_guard_in_a_function_of_another_file(self):
        """review.behaviour.021: read where the import names it, when it turns someone away"""
        route = 'import { %s } from "%s";\nexport async function GET(req: Request) {\n  const who = await %s(req);\n  return ok(who);\n}\n'
        lib = ('export async function who(req: Request) {\n  const s = await getSession();\n%s  return s;\n}\n')
        refuses = '  if (!s) return deny(401, "Not authenticated");\n'
        files = {'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts': route % ('getSession', '@/lib/session', 'getSession')}
        self.commit(files)
        self.commit({'web/app/api/pay/route.ts': route % ('who as authorize', '@/lib/who', 'authorize'), 'web/lib/who.ts': lib % refuses})
        routes = self.diff()['routes']
        self.assertEqual(routes['opened'] + routes['unsure'] + routes['changed'], [])
        self.commit({'web/lib/who.ts': lib % ''})           # it only reads who calls now
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], [r['why'] for r in routes['unsure']]), ([], ['getSession was called in its code: does what it now calls ask?']))
        self.commit({'web/app/api/pay/route.ts': route % ('load', '@/lib/who', 'load')})
        self.commit({'web/lib/who.ts': 'export async function load(r) {\n  const t = await getToken();\n  const a = await fetch(API, t);\n'
                                       '  if (a.status === 401) return again();\n  return a;\n}\n'})       # its own token, for another service
        self.assertEqual(sum(self.diff()['routes'][k] != [] for k in ('opened', 'unsure', 'changed', 'closed')), 0)
        self.commit({'web/app/api/pay/route.ts': files['web/app/api/pay/route.ts']})
        self.commit({'web/app/api/pay/route.ts': route % ('getAuthed', './authed', 'getAuthed'),
                     'web/app/api/pay/authed.ts': 'export async function getAuthed() {\n  if (!store.valid) throw new Error("Not authenticated");\n  return store;\n}\n'})
        routes = self.diff()['routes']
        self.assertEqual((routes['unsure'], [(r['before'], r['after']) for r in routes['changed']]), ([], [(['getSession'], ['getAuthed'])]))
        self.commit({'web/app/api/pay/route.ts': files['web/app/api/pay/route.ts']})
        self.commit({'web/app/api/pay/route.ts': route % ('mayPay', 'some-package', 'mayPay')})
        self.assertEqual(len(self.diff()['routes']['unsure']), 1)        # a package is not read

    def test_a_guard_that_lets_a_visitor_in(self):
        """review.behaviour.022: signing in becomes optional: the route is open, though something still looks at who calls"""
        deps = ('from fastapi import HTTPException, Depends\nfrom fastapi.security import APIKeyHeader\napi_key_header = APIKeyHeader(name="k", auto_error=False)\n'
                'def get_admin_user(t):\n    raise HTTPException(401)\ndef get_optional_user(t):\n    return None\n'
                'def get_current_user(t) -> User | None:\n    return find(t)\ndef principal(key=Depends(api_key_header)):\n    return key\n')
        for name in ('get_optional_user', 'get_current_user', 'principal'):
            self.commit({'app/deps.py': deps, 'app/routers/orders.py': ORDERS})
            self.commit({'app/routers/orders.py': ORDERS.replace('get_admin_user', name)})
            result = self.diff()
            opened = result['routes']['opened']
            self.assertEqual([(r['before'], r['after']) for r in opened], [(['get_admin_user'], ['api_key_header' if name == 'principal' else name])], name)
            self.assertIn('which lets in a visitor it does not know', behaviour.text(result))
        self.commit({'app/routers/orders.py': ORDERS.replace('get_admin_user', 'get_optional_user')})
        self.commit({'app/routers/orders.py': ORDERS.replace('get_admin_user', 'get_current_user')})
        routes = self.diff()['routes']
        self.assertEqual((routes['opened'], len(routes['changed'])), ([], 1))       # anyone came in already

    def test_a_name_that_says_nothing_of_who_calls(self):
        """review.behaviour.023: `require_registry` that answers 503, a throttle, `concurrent_`; a 404 may hide what belongs to another"""
        deps = ('from fastapi import HTTPException\ndef require_registry(r):\n    raise HTTPException(status_code=503)\n'
                'def require_trainer(r):\n    raise HTTPException(status_code=403)\ndef require_own_node(r):\n    raise HTTPException(404)\n'
                'def get_concurrent_case(r):\n    return r\n')
        self.commit({'app/deps.py': deps})
        for name, seen in (('require_registry', []), ('get_concurrent_case', []), ('require_trainer', [['get_admin_user', 'require_trainer']]),
                           ('require_own_node', [['get_admin_user', 'require_own_node']])):
            self.commit({'app/routers/orders.py': ORDERS + '# %s\n' % name})
            self.commit({'app/routers/orders.py': 'from ..deps import %s\n' % name + ORDERS.replace(
                'Depends(get_admin_user)', 'Depends(get_admin_user), more=Depends(%s)' % name)})
            self.assertEqual([r['after'] for r in self.diff()['routes']['changed']], seen, name)

    def test_what_runs_before_every_route(self):
        """review.behaviour.024: a middleware of the project that turns someone away is named, and nothing is said unguarded"""
        main = ('from fastapi import FastAPI\nfrom .gate import TokenGate\nfrom .routers import orders\napp = FastAPI()\n%sapp.include_router(orders.router)\n')
        gate = 'class TokenGate:\n    async def dispatch(self, request, call_next):\n        return Response(status_code=%s)\n'
        more = ORDERS + '\n@router.get("/news")\ndef news():\n    return 1\n'
        for status, unguarded in ((401, False), (429, True)):
            self.commit({'app/main.py': main % 'app.add_middleware(TokenGate)\n', 'app/gate.py': gate % status, 'app/routers/orders.py': ORDERS})
            self.commit({'app/routers/orders.py': more})
            result = self.diff()
            self.assertEqual([r['no_guard_found'] for r in result['routes']['added']], [unguarded])
            self.assertEqual('TokenGate runs before every route' in behaviour.text(result), not unguarded)

    def test_a_laravel_middleware_in_a_comment(self):
        """review.behaviour.023: what is commented out guards nothing"""
        text = "<?php\nRoute::middleware([\n    'auth',\n%s])->get('/pay', [P::class, 'pay']);\n"
        self.commit({'composer.json': '{"require": {"laravel/framework": "^12"}}', 'artisan': '', 'routes/web.php': text % "    // 'verify.signature',\n"})
        self.commit({'routes/web.php': text % ''})
        self.assertEqual(behaviour.total(self.diff()), 0)

    def test_a_next_value_is_no_guard(self):
        """review.behaviour.023: a field of the request, a setting of the session"""
        route = 'export async function POST(req: Request) {\n  const s = await getSession();\n%s  return ok(req);\n}\n'
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts': route % ''})
        self.commit({'web/app/api/pay/route.ts': route % '  requireStringField(req, "x");\n  getSessionModelId(s);\n  verifyCode(s);\n'})
        self.assertEqual(self.diff()['routes']['changed'], [])
        self.commit({'web/app/api/pay/route.ts': route % '  requireAdmin(s);\n'})
        self.assertEqual([r['after'] for r in self.diff()['routes']['changed']], [['getSession', 'requireAdmin']])

    def test_a_next_check_that_is_not_about_who_calls(self):
        """review.behaviour.021: `ensureTable()` gone opens nothing"""
        route = 'export async function GET(req: Request) {\n  await %s();\n  return ok(req);\n}\n'
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts': route % 'ensureTable',
                     'web/app/api/buy/route.ts': route % 'checkWebhook'})
        self.commit({'web/app/api/pay/route.ts': route % 'load', 'web/app/api/buy/route.ts': route % 'load'})
        routes = self.diff()['routes']
        self.assertEqual([r['path'] for r in routes['opened'] + routes['unsure']], ['/api/buy'])

    def test_dependencies_of_the_project_own_class(self):
        """review.behaviour.003: `dependencies=[PreAuthDependency()]` on a router of the project's own class."""
        self.commit({'app/routers/orders.py': ORDERS.replace('router = APIRouter()', 'router = APIRouterPro(dependencies=[PreAuthDependency()])')})
        rows = {r['path']: r['after'] for r in self.diff()['routes']['changed']}
        self.assertEqual(rows['/api/orders'], ['PreAuthDependency', 'get_current_user'])
        self.commit({'app/routers/orders.py': ORDERS.replace('user=Depends(get_admin_user)', 'user: Annotated[User, AdminUserDependency()]')})
        rows = {r['path']: r['after'] for r in self.diff()['routes']['changed']}
        self.assertEqual(rows['/api/orders/{id}'], ['AdminUserDependency'])

    def test_a_next_route_made_by_the_project(self):
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/pay/route.ts':
                     'export const GET = async (req: Request) => {\n  await verifyAdmin(req);\n  return ok(req);\n};\n'})
        self.commit({'web/app/api/pay/route.ts': 'export const GET = route.get({ auth: "user", handler: async () => ok() });\n'})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']], ['does route.get check, which it now calls?'])

    def test_a_dependency_that_cannot_be_followed(self):
        self.assertEqual(self.why('def delete_order(id: int, user=AdminDep):\n    return db.delete(id)\n'),
                         'is AdminDep a guard?')

    def test_a_handler_that_checks_or_hands_over(self):
        self.assertEqual(self.why('def delete_order(id: int):\n    raise HTTPException(403)\n'), 'its own code checks')
        self.commit({'app/routers/orders.py': ORDERS})
        self.assertEqual(self.why('def delete_order(id: int):\n    return gate(id)\n\ndef gate(id):\n'
                                  '    if not id: raise HTTPException(403)\n'), 'gate, which it calls, checks')

    def test_a_guard_given_by_a_function_or_a_constant(self):
        """review.behaviour.003: `Depends(rate_limit("x"))`, whose function asks for the user, and `dependencies=PROTECTED`."""
        limit = ('from app.deps import get_admin_user\nfrom fastapi import Depends\nPROTECTED = [Depends(get_admin_user)]\n'
                 'def rate_limit(name):\n    async def asked(user=Depends(get_admin_user)):\n        return user\n    return asked\n')
        self.commit({'app/limits.py': limit, 'app/routers/orders.py':
                     'from app.limits import PROTECTED, rate_limit\n' + ORDERS.replace('Depends(get_admin_user)', 'Depends(rate_limit("x"))')})
        self.assertEqual(self.diff()['routes']['opened'] + self.diff()['routes']['unsure'] + self.diff()['routes']['changed'], [])
        self.commit({'app/routers/orders.py': 'from app.limits import PROTECTED\n' + ORDERS.replace(
            'router = APIRouter()', 'router = APIRouter(dependencies=PROTECTED)').replace(', user=Depends(get_admin_user)', '')})
        self.assertEqual(self.diff()['routes']['opened'] + self.diff()['routes']['unsure'], [])
        rows = {r['path']: r['after'] for r in self.diff()['routes']['changed']}
        self.assertEqual(rows, {'/api/orders': ['get_admin_user', 'get_current_user']})

    def test_a_handler_that_asks_to_sign_in(self):
        for code in ('    answer = _require_login()\n    if answer:\n        return answer\n',
                     '    if "user" not in session:\n        return redirect("/login")\n'):
            self.commit({'app/routers/orders.py': ORDERS + '# %d\n' % len(code)})
            self.assertEqual(self.why('def delete_order(id: int):\n%s    return db.delete(id)\n' % code), 'its own code checks')

    def test_a_route_that_says_it_is_gone(self):
        """By a status, or through a function of the project that does nothing else."""
        for code in ('    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="x")\n',
                     '    _gone()\n\ndef _gone():\n    """No more."""\n    raise HTTPException(410)\n'):
            self.commit({'app/routers/orders.py': ORDERS + '# %d\n' % len(code)})
            self.assertEqual(self.why('def delete_order(id: int):\n' + code), 'it now only refuses or sends elsewhere')

    def test_a_next_handler_named_by_a_constant(self):
        """review.behaviour.003: `export const GET = retired`, whose function asks for the role."""
        web = {'web/package.json': '{"dependencies": {"next": "15"}}'}
        asks = 'async function %s(req: Request) {\n  const a = await requireRole(req);\n  return ok(a);\n}\n\n'
        self.commit(dict(web, **{'web/app/api/pay/route.ts': 'export ' + asks % 'GET'}))
        self.commit({'web/app/api/pay/route.ts': asks % 'retired' + 'export const GET = retired\nexport const PUT = other\n'})
        routes = self.diff()['routes']
        self.assertEqual(routes['opened'] + routes['unsure'] + routes['changed'], [])
        self.commit({'web/app/api/pay/route.ts': 'import { retired } from "@/lib/x";\nexport const GET = retired;\n'})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']], ['does retired check, which it now calls?'])
        self.commit({'web/app/api/pay/route.ts': 'export ' + asks % 'GET'})
        self.commit({'web/app/api/pay/route.ts': 'export const GET = handler<void, { id: string }>({\n  asks: true,\n  run: async ({ id }) => {\n    return ok(id);\n  },\n});\n'})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']], ['does handler check, which it now calls?'])

    def test_a_next_route_that_only_redirects(self):
        """Whatever the test before it; as soon as one answer gives something, the door is open."""
        route = ('export async function GET(req: Request) {\n%s  if (!req.url) {\n    return NextResponse.redirect(new URL("/error", base));\n  }\n'
                 '  return %s;\n}\n')
        web = {'web/package.json': '{"dependencies": {"next": "15"}}'}
        for last, kind in (('NextResponse.redirect(new URL("/invite", base))', 'unsure'), ('NextResponse.json(all)', 'opened')):
            self.commit(dict(web, **{'web/app/api/pay/route.ts': route % ('  await auth();\n', last)}))
            self.commit({'web/app/api/pay/route.ts': route % ('', last)})
            self.assertEqual([r['path'] for r in self.diff()['routes'][kind]], ['/api/pay'])

    def test_a_handler_that_authenticates_itself(self):
        self.assertEqual(self.why('def delete_order(id: int):\n    if not _authenticate_key(id):\n        return None\n'
                                  '    return db.delete(id)\n'), 'its own code checks')

    def test_a_route_that_only_sends_elsewhere(self):
        """Nothing is left to guard; as soon as it does something first, the door is open."""
        self.assertEqual(self.why('def delete_order(id: int):\n    """Moved."""\n    return RedirectResponse("/orders")\n'),
                         'it now only refuses or sends elsewhere')
        self.commit({'app/routers/orders.py': ORDERS})
        self.commit({'app/routers/orders.py': ORDERS.replace(self.GUARDED, 'def delete_order(id: int):\n    db.delete(id)\n'
                                                             '    return RedirectResponse("/orders")\n')})
        self.assertEqual(self.said('opened'), ['DELETE /api/orders/{id}'])

    def test_a_next_route_that_is_gone(self):
        route = 'export async function GET(req: Request) {\n  %s\n}\n'
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}',
                     'web/app/api/pay/route.ts': route % 'await auth();\n  return ok(req);'})
        self.commit({'web/app/api/pay/route.ts': route % 'return NextResponse.json({ error: "gone" }, { status: 410 });'})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']], ['it now only refuses or sends elsewhere'])

    def test_a_comment_is_no_guard(self):
        """review.behaviour.003: what a Next.js comment names is not called; an address in a string is no comment."""
        route = 'export async function GET(req: Request) {\n  %s\n  return ok(req);\n}\n'
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/a/route.ts': route % '// cookie-auth (browser)',
                     'web/app/api/b/route.ts': route % 'log("https://x"); await auth();'})
        self.assertEqual({r['path']: r['guards'] for r in self.diff()['routes']['added']}, {'/api/a': [], '/api/b': ['auth']})

    def test_a_guard_called_by_hand(self):
        self.assertEqual(self.why('def delete_order(id: int):\n    get_admin_user(id)\n    return db.delete(id)\n'),
                         'its own code now calls get_admin_user')

    def test_a_guard_that_does_not_say_who_calls(self):
        """A trap for robots, a table that must exist: neither says that a door opened."""
        for name in ('check_honeypot', 'require_table'):
            self.commit({'app/routers/orders.py': ORDERS.replace('get_admin_user', name)})
            self.assertEqual(self.why('def delete_order(id: int):\n    return db.delete(id)\n'), 'did it say who may call?')

    def test_a_route_one_calls_before_signing_in(self):
        login = '\n@router.post("/login")\ndef login(%s): ...\n'
        self.commit({'app/routers/orders.py': ORDERS + login % 'user=Depends(get_admin_user)'})
        self.commit({'app/routers/orders.py': ORDERS + login % ''})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']],
                         ['a route one calls before signing in?'])

    def test_a_webhook_that_checks_nothing_any_more(self):
        """review.behaviour.015: a machine calls it, and its guard is gone with nothing in its place: anyone can send."""
        hook = '\n@router.post("/webhook/notify")\ndef notify(%s):\n    %s\n'
        self.commit({'app/routers/orders.py': ORDERS + hook % ('user=Depends(get_admin_user)', 'send()')})
        self.commit({'app/routers/orders.py': ORDERS + hook % ('', 'send()')})
        self.assertEqual([r['path'] for r in self.diff()['routes']['opened']], ['/api/orders/webhook/notify'])
        self.commit({'app/routers/orders.py': ORDERS + hook % ('', 'verify_signature(body)')})
        self.assertEqual([r['why'] for r in self.diff('HEAD~2')['routes']['unsure']], ['its own code checks'])

    def test_the_same_guard_gone_from_many_routes(self):
        """Five at once are one question, shown on one line, and do not fail a check."""
        many = ''.join('\n@router.get("/r%d")\ndef r%d(user%s): ...\n' % (i, i, '%s') for i in range(5))
        self.commit({'app/routers/orders.py': ORDERS + many.replace('%s', '=Depends(get_admin_user)')})
        self.commit({'app/routers/orders.py': ORDERS + many.replace('%s', '')})
        result = self.diff()
        self.assertEqual((len(result['routes']['opened']), len(result['routes']['unsure'])), (0, 5))
        self.assertIn('5 routes to check: the guard diloom knew is gone', behaviour.headline(result))
        section = next(s for s in behaviour.sections(result) if s['kind'] == 'unsure')
        self.assertEqual((section['title'], section['tone'], [e['label'] for e in section['entries']]),
                         ('Guard gone, to check', 'warn', ['5 routes']))
        self.assertIn('Guard gone, to check', behaviour.markdown(result))
        self.assertEqual(self.run_cli('HEAD~1..HEAD', '--fail-on-opened')[0], 0)

    def test_one_guard_shared_by_routes_guarded_differently(self):
        """The right each route asks for differs, the user they all ask for goes: one question again."""
        many = ''.join('\n@router.get("/r%d")\ndef r%d(a%s, b%s): ...\n' % (
            i, i, '=Depends(get_admin_user)', '=Depends(may_role_%d)' % i) for i in range(5))
        self.commit({'app/routers/orders.py': ORDERS + many})
        self.commit({'app/routers/orders.py': ORDERS + re.sub(r'=Depends\((?:get_admin_user|may_role_\d)\)', '', many)})
        routes = self.diff()['routes']
        self.assertEqual((len(routes['opened']), len(routes['unsure'])), (0, 5))


class NothingChanged(Repo):

    def test_nothing_else_is_said(self):
        """review.behaviour.019"""
        self.commit({p: '' for p in FILES if p.endswith('.py')})
        self.commit({'app/main.py': 'app = make_app()\n'})
        self.assertIn('No route could be read', behaviour.headline(self.diff()))
        self.assertEqual(behaviour.headline(self.diff('HEAD')), 'Nothing has changed yet.')


class BehaviourPartialCloneTest(Repo):

    def test_a_file_missing_from_a_partial_clone(self):
        """review.behaviour.014: a file git never fetched stops the comparison with a sentence, not a stack trace."""
        listed = b'100644 blob %s     BAD\tapp/main.py\0' % (b'a' * 40)
        with mock.patch.object(behaviour, 'git', return_value=listed), \
                self.assertRaisesRegex(behaviour.Unreadable, 'app/main.py at HEAD is missing from this partial clone'):
            behaviour.files_at(self.repo, 'HEAD')


class BehaviourAnswersTest(Repo):
    """What the routes of a FastAPI application answer."""

    SCHEMAS = """\
        from typing import Generic, List, Literal, Optional, TypeVar
        from pydantic import BaseModel, Field
        T = TypeVar("T")
        class Address(BaseModel):
            city: str
        class Base(BaseModel):
            id: int
        class User(Base):
            email: str
            role: Literal["admin", "member"]
            address: Address
            friends: List["User"] = []
            password: str = Field(exclude=True)
        class Page(BaseModel, Generic[T]):
            items: List[T]
            total: int
        """
    MAIN = """\
        from fastapi import FastAPI, HTTPException, status
        from . import schemas
        from .schemas import Page, User
        from .store import load
        app = FastAPI()
        @app.get("/users", response_model=Page[User])
        def users(): ...
        @app.get("/users/{id}")
        def user(id: int) -> User:
            return load(id)
        @app.get("/raw")
        def raw() -> dict: ...
        @app.post("/users", response_model=schemas.User, status_code=201)
        def create(): ...
        """
    STORE = """\
        from fastapi import HTTPException, status
        def load(id):
            raise HTTPException(status.HTTP_404_NOT_FOUND)
        """
    files = {'pyproject.toml': FILES['pyproject.toml'], 'app/__init__.py': '', 'app/main.py': MAIN,
             'app/schemas.py': SCHEMAS, 'app/store.py': STORE}

    def answers(self, kind='changed'):
        return [(r['what'], r['detail'], ['%s %s' % (x['verb'], x['path']) for x in r['routes']])
                for r in self.diff()['responses'][kind]]

    def change(self, path, *edits):
        text = self.read(path)
        for old, new in edits:
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.commit({path: text})

    def test_a_field_gone_wherever_the_model_is_answered(self):
        """review.behaviour.011: in a list, a page, a parent class; once, with its routes."""
        everywhere = ['GET /users', 'POST /users', 'GET /users/{id}']
        self.change('app/schemas.py', ('    id: int\n', '    uid: int\n'), ('email: str', 'email: Optional[str]'),
                    ('city: str', 'city: int'), ('"member"]', '"member", "guest"]'))
        self.assertEqual(self.answers(), [('Address.city', 'str → int', everywhere), ('User.email', 'may now be null', everywhere),
                                          ('User.id', 'gone', everywhere), ('User.role', 'may now be guest', everywhere)])
        self.assertEqual(self.answers('added'), [('User.uid', 'int', everywhere)])
        text = behaviour.text(self.diff())
        self.assertIn('3 routes answering differently, 1 addition to responses', text)
        self.assertIn('User.id: gone\n          GET /users, POST /users, GET /users/{id}', text)
        self.assertIn('| `Address.city`: `str` → `int` |', behaviour.markdown(self.diff()))

    def test_models_written_another_way(self):
        """review.behaviour.011: a name, a spelling or a file changes, the answer does not."""
        self.change('app/schemas.py', ('Address', 'Place'), ('List[T]', 'list[T]'), ('List["User"]', '"list[User]"'),
                    ('Literal["admin", "member"]', 'Role'), ('class Place', 'class Role(str, Enum):\n    A = "admin"\n'
                                                                           '    B = "member"\nclass Place'))
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'app/models/__init__.py': 'from .people import *\n', 'app/models/people.py': self.read('app/schemas.py'),
                     'app/schemas.py': 'from .models import Page, User\n'})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.change('app/models/people.py', ('exclude=True', 'min_length=8'))
        self.assertEqual([a[:2] for a in self.answers('added')], [('User.password', 'str')])

    def test_statuses(self):
        """review.behaviour.012: the success, an error written by the handler or by what it calls."""
        self.change('app/main.py', ('status_code=201', 'status_code=status.HTTP_202_ACCEPTED'),
                    ('def create(): ...', 'def create(response):\n    response.status_code = 500'))
        self.assertEqual(self.answers(), [('error', 'may now answer 500', ['POST /users']), ('success', '201 → 202', ['POST /users'])])
        self.change('app/main.py', ('    return load(id)', '    raise HTTPException(status_code=404)'))
        self.assertEqual(self.answers(), [])
        self.change('app/main.py', ('    raise HTTPException(status_code=404)', '    return None'))
        self.assertEqual(self.answers(), [('error', 'no longer answers 404', ['GET /users/{id}'])])

    def test_what_is_not_declared_is_not_said(self):
        """review.behaviour.012: a dict, a class of a library, an error a method may still raise."""
        self.change('app/main.py', ('    return load(id)', '    return store.load(id)'), ('-> dict', '-> Any'))
        self.assertEqual(self.answers(), [])
        self.change('app/schemas.py', ('class Base(BaseModel):\n    id: int\n', 'from library import Base\n'))
        self.assertEqual(self.answers(), [])
        self.change('app/main.py', ('response_model=schemas.User, ', ''))
        self.assertEqual(self.answers(), [('the response', 'its fields are no longer declared', ['POST /users'])])

    def test_many_fields_are_one_line(self):
        """review.behaviour.011"""
        fields = ''.join('    f%d: int\n' % i for i in range(7))
        self.change('app/schemas.py', ('    city: str\n', '    city: str\n' + fields))
        row, = self.diff()['responses']['added']
        self.assertEqual((row['what'], len(row['fields']), row['detail']),
                         ('Address', 7, '7 new fields: f0, f1, f2, f3, f4, ...'))
        self.change('app/schemas.py', (fields, ''))
        self.assertEqual([a[:2] for a in self.answers()], [('Address', '7 fields gone: f0, f1, f2, f3, f4, ...')])


class BehaviourDjangoTest(Repo):

    files = {'manage.py': '', 'requirements.txt': 'django\ndjangorestframework\n',
             'shop/settings.py': 'ROOT_URLCONF = "shop.urls"\nINSTALLED_APPS = []\n', 'shop/__init__.py': '',
             'shop/urls.py': 'from django.urls import path\nfrom .order_urls import urlpatterns as order_urls\n'
                             'urlpatterns = [*order_urls]\n',
             'shop/order_urls.py': 'from django.urls import path\nfrom .views import Orders\n'
                                   'urlpatterns = [path("orders/", Orders.as_view())]\n',
             'shop/views.py': 'class Orders(APIView):\n    permission_classes = [IsAdminUser]\n'
                              '    def get(self, request): ...\n',
             'shop/models.py': 'class Order(models.Model):\n    ref = models.CharField(unique=True)\n'}

    def test_a_django_view_opened_and_a_rule_dropped(self):
        """review.behaviour.001, 004: patterns imported from another module are followed."""
        self.commit({'shop/views.py': self.files['shop/views.py'].replace('IsAdminUser', 'AllowAny'),
                     'shop/models.py': self.files['shop/models.py'].replace('unique=True', '')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), ['GET /orders/'])
        self.assertEqual([r['text'] for r in result['rules']['removed']],
                         ['refuse two `Order` records with the same `ref`'])

    def test_modules_of_patterns_included_by_name(self):
        """review.behaviour.003: `from . import order_urls`, `include(order_urls)`, and groups added together."""
        self.commit({'shop/urls.py': 'from functools import reduce\nfrom operator import add\n'
                                     'from django.urls import include, path\nfrom shop import order_urls as orders\n'
                                     'groups = [[path("a/", include(orders))]]\n'
                                     'groups.append([path("b/", include((orders, "shop")))])\n'
                                     'urlpatterns = reduce(add, groups)\n'})
        self.commit({'shop/views.py': self.files['shop/views.py'].replace('IsAdminUser', 'AllowAny')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), ['GET /a/orders/'])
        self.assertEqual(result['unread'], [])

    VIEW = 'class %s(%s):\n%s    def get(self, request): ...\n'
    GUARD = '    @method_decorator(login_required)\n    def dispatch(self, *a, **k):\n        return super().dispatch(*a, **k)\n'

    def test_a_dispatch_guarded_in_the_class(self):
        """review.behaviour.003: `@method_decorator(login_required) def dispatch`, of the view or of its parent."""
        self.commit({'shop/views.py': self.VIEW % ('Orders', 'View', self.GUARD)})
        self.commit({'shop/views.py': self.VIEW % ('Base', 'View', self.GUARD) + self.VIEW % ('Orders', 'Base', '')})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'shop/views.py': self.VIEW % ('Orders', 'View', '')})
        self.assertEqual(self.said('opened'), ['GET /orders/'])

    def test_a_permission_that_only_looks_at_the_object(self):
        """review.behaviour.015: where there is no object, it stopped nobody."""
        perms = 'class IsOwner(permissions.BasePermission):\n    def has_object_permission(self, request, view, obj): ...\n'
        views = 'from .perms import IsOwner\n' + self.files['shop/views.py']
        self.commit({'shop/perms.py': perms, 'shop/views.py': views.replace('IsAdminUser', 'IsOwner')})
        self.commit({'shop/views.py': views.replace('IsAdminUser', 'AllowAny')})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']],
                         ['IsOwner only looked at the object, and there is none here'])

    def test_two_functions_of_one_name(self):
        """review.behaviour.021: `views = importlib.import_module(...)`, and an `export` of the same name in forms.py"""
        view = 'from django.contrib.auth.decorators import login_required\n%sdef export(request):\n    return 1\n'
        self.commit({'shop/urls.py': 'import importlib\nfrom django.urls import path\nviews = importlib.import_module("{}.views".format(NAME))\n'
                                     'urlpatterns = [path("export/", views.export)]\n', 'shop/views.py': view % '@login_required\n'})
        self.commit({'shop/forms.py': 'def export(request, rows):\n    return rows\n'})
        routes = self.diff()['routes']
        self.assertEqual(routes['opened'] + routes['unsure'], [])
        self.commit({'shop/views.py': view % ''})
        self.assertEqual([r['before'] for r in self.diff()['routes']['opened']], [['login_required']])

    def test_a_view_that_redirects_or_hands_over(self):
        """review.behaviour.015: a `RedirectView`, and a view that gives its request to what a call returns."""
        for view, why in (('class Orders(RedirectView):\n    url = "/new/"\n', 'it now only refuses or sends elsewhere'),
                          ('def orders(request):\n    """Kept."""\n    return get_service().orders(request)\n',
                           'it only hands the request to orders, which diloom does not follow'),
                          ('def orders(request):\n    return render(request, "orders.html")\n', '')):
            self.commit({'shop/views.py': self.files['shop/views.py'] + '# %d\n' % len(view), 'shop/order_urls.py': self.files['shop/order_urls.py']})
            name = 'Orders' if 'class' in view else 'orders'
            self.commit({'shop/views.py': view, 'shop/order_urls.py': 'from django.urls import path\nfrom .views import %s\n'
                         'urlpatterns = [path("orders/", %s)]\n' % (name, name + ('.as_view()' if 'class' in view else ''))})
            routes = self.diff()['routes']
            self.assertEqual([r['why'] for r in routes['unsure']] or [''], [why])
            self.assertEqual(len(routes['opened']), 0 if why else 1)

    def test_another_view_at_the_same_address(self):
        """review.behaviour.015: the guarded view went elsewhere, with its guard."""
        views = '@login_required\ndef home(request): ...\n\ndef choose(request): ...\n'
        urls = 'from django.urls import path\nfrom . import views\nurlpatterns = [%s]\n'
        self.commit({'shop/views.py': views, 'shop/order_urls.py': urls % 'path("", views.home)'})
        self.commit({'shop/order_urls.py': urls % 'path("", views.choose), path("mine/", views.home)'})
        self.assertEqual([r['why'] for r in self.diff()['routes']['unsure']],
                         ['choose answers here now; home is still guarded, at /mine/'])

    def test_a_permission_annotated_or_left_to_the_defaults(self):
        """review.behaviour.002: `permission_classes: ClassVar[list] = [X]`, then the defaults of conf/base.py: still guarded."""
        views = self.files['shop/views.py']
        self.commit({'shop/conf/base.py': 'REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["shop.api.IsStaff"]}\n'})
        self.commit({'shop/views.py': views.replace('permission_classes =', 'permission_classes: ClassVar[list] =')})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'shop/views.py': views.replace('    permission_classes = [IsAdminUser]\n', '')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), [])
        self.assertEqual([r['after'] for r in result['routes']['changed']], [['IsStaff']])

    def test_the_permissions_of_the_other_actions(self):
        """review.behaviour.002: the `else` of get_permissions guards the actions it does not name."""
        view = ('class Orders(ModelViewSet):\n%s    def list(self, request): ...\n    def destroy(self, request, pk): ...\n')
        self.commit({'shop/order_urls.py': 'router = DefaultRouter()\nfrom .views import Orders\n'
                                           'router.register("orders", Orders)\nurlpatterns = router.urls\n',
                     'shop/views.py': view % '    permission_classes = [IsAdminUser]\n'})
        self.commit({'shop/views.py': view % (
            '    def get_permissions(self):\n        if self.action in ["list"]:\n'
            '            permission_classes = [IsAdminUser | IsClerk]\n        else:\n'
            '            permission_classes = [IsAdminUser]\n        return [p() for p in permission_classes]\n')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), [])
        self.assertEqual(self.said('changed', result), ['GET /orders/'])

    def test_patterns_nothing_includes(self):
        """review.behaviour.014: the files of routes that are not reached are named, tests left out."""
        lone = 'from django.urls import path\nfrom .views import Orders\nurlpatterns = [path("x/", Orders.as_view())]\n'
        self.commit({'shop/plugin_urls.py': lone, 'shop/tests/urls.py': lone})
        result = self.diff()
        self.assertEqual(result['unread'], ['shop/plugin_urls.py'])
        self.assertIn('Not compared: the routes of 1 file, declared in a way diloom does not read or included by nothing it reads (shop/plugin_urls.py).',
                      behaviour.headline(result))

    def test_patterns_made_by_a_function(self):
        """review.behaviour.014: `urlpatterns = get_urls(views)` is reached and cannot be read: said too."""
        self.commit({'shop/order_urls.py': 'from . import views\nfrom .tools import get_urls\nurlpatterns = get_urls(views)\n'})
        self.assertEqual(self.diff()['unread'], ['shop/order_urls.py'])

    def test_the_warnings_of_the_code_read_are_not_shown(self):
        """review.behaviour.014: a wrong escape in the project is not diloom's to report."""
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter('always')
            self.commit({'shop/views.py': self.files['shop/views.py'] + 'X = "\\s"\n'})
            self.diff()
        self.assertEqual([str(w.message) for w in seen if w.category is SyntaxWarning], [])

    def test_permissions_added_to_the_defaults(self):
        """review.behaviour.002: DEFAULT_PERMISSION_CLASSES + [X] keeps the defaults; a project's own router is read."""
        self.commit({'shop/settings.py': self.files['shop/settings.py']
                     + 'REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["rest.IsAuthenticated"]}\n',
                     'shop/views.py': self.files['shop/views.py'].replace('[IsAdminUser]', 'None')
                     + 'class Cards(ModelViewSet): ...\n',
                     'shop/urls.py': 'from .order_urls import urlpatterns as order_urls\nfrom .views import Cards\n'
                                     'router = ShopRouter()\nrouter.register("cards", Cards)\n'
                                     'inner = [*order_urls, path("api/", include(router.urls))]\n'
                                     'urlpatterns = [path(settings.BASE_PATH, include((inner, "shop")))]\n'})
        self.commit({'shop/views.py': self.read('shop/views.py').replace(
            '= None', '= api_settings.DEFAULT_PERMISSION_CLASSES + [IsBuyer]')})
        result = self.diff()
        self.assertEqual([(r['path'], r['before'], r['after']) for r in result['routes']['closed']],
                         [('/{BASE_PATH}/orders/', [], ['IsAuthenticated', 'IsBuyer'])])
        self.assertGreater(result['routes_read'], 4)

    def test_a_login_moved_from_a_middleware_to_a_mixin(self):
        """review.behaviour.003: the guard mixins a project wrote are read through the classes a view extends."""
        settings = self.files['shop/settings.py'] + 'MIDDLEWARE = [%s]\n'
        views = 'class Base(%s): ...\nclass Home(Base):\n    def get(self, request): ...\n'
        self.commit({'shop/urls.py': 'from django.urls import path\nfrom .views import Home\n'
                                     'urlpatterns = [path("home/", Home.as_view())]\n',
                     'shop/settings.py': settings % '"django.contrib.auth.middleware.LoginRequiredMiddleware"',
                     'shop/views.py': views % 'View'})
        self.commit({'shop/settings.py': settings % '', 'shop/views.py': views % 'MaybeLoginRequiredMixin, View'})
        self.assertEqual([(r['path'], r['before'], r['after']) for r in self.diff()['routes']['changed']],
                         [('/home/', ['LoginRequiredMiddleware'], ['MaybeLoginRequiredMixin'])])

    def test_rights_moved_to_a_middleware_of_the_project(self):
        """review.behaviour.002: said beside the guard that went, not taken for one."""
        self.commit({'shop/settings.py': self.files['shop/settings.py']
                     + 'MIDDLEWARE_CLASSES = ["shop.rights.AuthorizationMiddleware"]\n',
                     'shop/views.py': self.files['shop/views.py'].replace('IsAdminUser', 'AllowAny')})
        result = self.diff()
        self.assertEqual(result['routes']['opened'], [])
        self.assertIn('IsAdminUser → AuthorizationMiddleware (is it a guard?)', behaviour.text(result))

    def test_patterns_of_other_modules_and_a_guard_named_for_a_verb(self):
        """review.behaviour.003: i18n_patterns, include(("module", "name")), a module's list; method_decorator(name="get")."""
        view = ('\n%s\nclass Sales(ListView): ...\nclass Page(TemplateView):\n'
                '    def dispatch(self, request): return HttpResponseForbidden() if request.user.is_staff else None\n')
        self.commit({'shop/urls.py': 'import shop.more\nfrom django.conf.urls.i18n import i18n_patterns\n'
                                     'urlpatterns = i18n_patterns(path("s/", include(("shop.sales_urls", "s"))),\n'
                                     '    path("m/", include(shop.more.more_urls)))\n',
                     'shop/sales_urls.py': 'from .views import Sales\nurlpatterns = [path("all/", Sales.as_view())]\n',
                     'shop/more.py': 'from .views import Page\nmore_urls = [path("page/", Page.as_view())]\n',
                     'shop/views.py': view % ''})
        self.commit({'shop/views.py': view % '@method_decorator(name="get", decorator=staff_member_required())'})
        result = self.diff()
        self.assertEqual(result['routes_read'], 2)
        self.assertEqual([(r['path'], r['after']) for r in result['routes']['closed']], [('/s/all/', ['staff_member_required'])])

    def test_a_dispatch_guarded_by_the_parent(self):
        """review.behaviour.003"""
        views = ('@method_decorator(login_required, name="dispatch")\nclass Keys(DetailView): ...\n'
                 'class Codes(%s):\n    def get(self, request): ...\n')
        self.commit({'shop/urls.py': 'from .views import Codes\nurlpatterns = [path("codes/", Codes.as_view())]\n',
                     'shop/views.py': views % 'Keys'})
        self.assertEqual([(r['path'], r['guards']) for r in self.diff()['routes']['added']], [('/codes/', ['login_required'])])

    def test_a_path_built_by_format_and_a_decorator_of_the_project(self):
        """review.behaviour.003: `r"^{}x/".format(prefix())`, and a guard the project wrote itself."""
        view = '\n@%s\ndef cards(request): ...\n'
        self.commit({'shop/urls.py': 'from django.urls import re_path\nfrom . import views\n'
                                     'urlpatterns = [re_path(r"^{}cards/$".format(prefix()), views.cards)]\n',
                     'shop/views.py': view % 'user_passes_test(lambda u: u.is_staff)'})
        self.commit({'shop/views.py': view % 'user_is_authorized("cards", "staff")'})
        result = self.diff()
        self.assertEqual([(r['path'], r['before'], r['after']) for r in result['routes']['changed']],
                         [('/cards/', ['user_passes_test'], ["user_is_authorized('cards', 'staff')"])])


class BehaviourOdooTest(Repo):

    files = {'sale_x/__manifest__.py': "{'name': 'x'}", 'sale_x/security/ir.model.access.csv':
             'id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink\n'
             'a,a,model_sale_x,base.group_user,1,0,0,0\n',
             'sale_x/controllers/main.py': 'class C(http.Controller):\n    @http.route("/x", auth="user")\n'
                                           '    def x(self): ...\n'}

    def test_odoo_rights_and_controllers(self):
        """review.behaviour.004"""
        self.commit({'sale_x/security/ir.model.access.csv':
                     self.files['sale_x/security/ir.model.access.csv'].replace('1,0,0,0', '1,1,0,1'),
                     'sale_x/controllers/main.py':
                     self.files['sale_x/controllers/main.py'].replace('auth="user"', 'auth="public"')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), ['ANY /x'])
        rule, = result['rules']['widened']
        self.assertIn('delete', rule['text'])
        self.assertNotIn('delete', rule['was'])
        self.assertEqual(result['rules']['changed'], [])
        back = self.diff('HEAD', 'HEAD~1')['rules']
        self.assertEqual((back['widened'], len(back['changed'])), ([], 1))

    def test_a_route_opened_by_an_extension(self):
        """review.behaviour.008: without a path, through a controller that routes nothing."""
        self.commit({'site_x/__manifest__.py': "{'name': 'site', 'depends': ['portal_x']}",
                     'portal_x/__manifest__.py': "{'name': 'portal', 'depends': ['sale_x']}",
                     'portal_x/controllers/main.py': 'from odoo.addons.sale_x.controllers.main import C\n'
                                                     'class P(C):\n    def help(self): ...\n',
                     'site_x/controllers/main.py': 'from odoo.addons.portal_x.controllers import main as portal\n'
                                                   'class S(portal.P):\n    @http.route()\n    def x(self): ...\n'})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'site_x/controllers/main.py': self.read('site_x/controllers/main.py').replace(
            'route()', "route(auth='public')")})
        result = self.diff()
        self.assertEqual(self.said('opened', result), ['ANY /x'])
        self.assertEqual(result['routes']['opened'][0]['file'], 'site_x/controllers/main.py')
        self.assertEqual(behaviour.total(dict(result, routes=dict(result['routes'], opened=[]))), 0)

    def test_an_extension_that_repeats_the_path(self):
        """review.behaviour.008: the path said again or no longer is one route all along."""
        again = ('from odoo.addons.sale_x.controllers.main import C\nclass S(C):\n    @http.route(%s)\n'
                 '    def x(self): ...\n')
        self.commit({'site_x/__manifest__.py': "{'name': 'site'}", 'site_x/controllers/main.py': again % '"/x", auth="user"'})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'site_x/controllers/main.py': again % ''})
        self.assertEqual(behaviour.total(self.diff()), 0)
        self.commit({'site_x/controllers/main.py': again % '["/x", "/y"]'})
        row, = self.diff()['routes']['added']
        self.assertEqual((row['path'], row['guards'], row['file']), ('/y', ['auth=user'], 'site_x/controllers/main.py'))

    def test_a_route_of_odoo_itself_opened(self):
        """review.behaviour.008: its path is not in the repository, its handler is."""
        self.commit({'sale_x/controllers/web.py': 'from odoo.addons.web.controllers.home import Home\n'
                     'class H(Home):\n    @http.route(auth="none")\n    def web_client(self): ...\n'
                     '    @http.route()\n    def index(self): ...\n'})
        row, = self.diff()['routes']['added']
        self.assertEqual((row['path'], row['no_guard_found']), ('(the route of Home.web_client)', True))

    def test_verbs_that_change(self):
        """review.behaviour.001: a route limited to GET that answers any verb is the same route."""
        main = self.files['sale_x/controllers/main.py']
        self.commit({'sale_x/controllers/main.py': main.replace('auth="user"', 'auth="user", methods=["GET", "POST"]')})
        self.assertEqual(self.said('moved'), ['GET /x', 'POST /x'])
        self.commit({'sale_x/controllers/main.py': main.replace('"user"', '"public"')})
        result = self.diff()
        self.assertEqual([self.said(k, result) for k in ('opened', 'added', 'removed')], [['ANY /x'], [], []])
        self.assertEqual(result['routes']['moved'][0]['was'], 'GET /x')

    ACL = 'id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink\n'
    RULE = ('<odoo><record id="own" model="ir.rule"><field name="model_id" ref="model_sale_x"/>'
            '<field name="domain_force">%s</field>'
            '<field name="groups" eval="[(4, ref(\'sale_x.clerk\'))]"/></record></odoo>')

    def rights(self, group='sale_x.clerk', rule="[('user_id', '=', user.id)]", model='sale.x', more=''):
        ref = 'model_' + model.replace('.', '_')
        self.commit({'sale_x/models/x.py': 'class X(models.Model):\n    _name = "%s"\n'
                                           '    state = fields.Selection([("a", "A")], required=True)\n' % model,
                     'sale_x/security/ir.model.access.csv': '%sa,a,%s,%s,1,0,0,0\n%s' % (self.ACL, ref, group, more),
                     'sale_x/security/rules.xml': (self.RULE % rule if rule else '<odoo/>').replace('model_sale_x', ref)})

    def test_more_people_let_in(self):
        """review.behaviour.009: a right given to every employee, a record rule dropped, a right for visitors."""
        self.rights()
        self.rights('base.group_user', None, more='p,p,product.model_product_x,base.group_public,1,0,0,0\n')
        result = self.diff()
        self.assertEqual([r['text'].replace('`', '') for r in result['rules']['widened']],
                         ['let members of base.group_public read product.x records',
                          'let members of base.group_user read sale.x records',
                          'no longer limit what members of sale_x.clerk may reach in sale.x records (read)'])
        self.assertIn('read only for sale_x.clerk', result['rules']['widened'][1]['was'])
        self.assertEqual([result['rules'][k] for k in ('added', 'removed', 'changed')], [[], [], []])
        text = behaviour.text(result)
        self.assertIn('3 access rights widened', text)
        self.assertIn('**⚠️ Access widened**', behaviour.markdown(result))
        self.assertEqual(self.diff('HEAD', 'HEAD~1')['rules']['widened'], [])

    def test_a_right_widened_on_purpose(self):
        """review.behaviour.020"""
        self.rights()
        self.rights('base.group_user', None)
        result = accepted.apply(self.diff(), [])
        kept, other = result['rules']['widened']
        self.assertEqual(accepted.accept(self.repo, result, [accepted.name('widened', kept)], 'read by everyone', 'Robin'),
                         ['let members of base.group_user read sale.x records'])
        result = accepted.apply(self.diff(), accepted.read(self.repo))
        self.assertEqual(result['rules']['widened'], [other])
        self.assertIn('1 access right widened', behaviour.headline(result))
        self.assertIn('read by everyone (Robin, ', behaviour.text(result))

    def test_a_condition_replaced_is_not_said_wider(self):
        """review.behaviour.009: another condition is shown, not judged; a new model has no wider right."""
        self.rights()
        self.rights(rule="[('team_id', '=', user.team_id)]")
        rules = self.diff()['rules']
        self.assertEqual((rules['widened'], len(rules['changed'])), ([], 1))
        self.rights(rule="[(1, '=', 1)]")
        self.assertEqual(len(self.diff()['rules']['widened']), 1)
        self.commit({'new_x/__manifest__.py': "{'name': 'n'}", 'new_x/models/n.py':
                     'class N(models.Model):\n    _name = "new.x"\n', 'new_x/security/ir.model.access.csv':
                     self.ACL + 'n,n,model_new_x,base.group_portal,1,0,0,0\n'})
        rules = self.diff()['rules']
        self.assertEqual((rules['widened'], len(rules['added'])), ([], 1))

    def test_a_model_renamed(self):
        """review.behaviour.010: one line, and what changed beside the name still told."""
        self.rights()
        self.rights(model='shop.x')
        result = self.diff()
        self.assertEqual(result['rules']['renamed'], [{'was': 'sale.x', 'text': 'shop.x'}])
        self.assertEqual(behaviour.total(result), 1)
        self.assertIn('sale.x → shop.x', behaviour.text(result))
        self.assertIn('1 model renamed', behaviour.text(result))
        self.rights('base.group_user', model='sale.x')
        rules = self.diff()['rules']
        self.assertEqual([r['text'] for r in rules['widened']], ['let members of `base.group_user` read `sale.x` records'])
        self.assertEqual(len(rules['renamed']), 1)


@unittest.skipUnless(TREE_SITTER, 'tree-sitter not installed')
class BehaviourLaravelNextTest(Repo):

    files = {'composer.json': '{"require": {"laravel/framework": "^12"}}',
             'routes/api.php': "<?php\nRoute::middleware('auth')->prefix('shop')->group(function () {\n"
                               "    Route::get('orders', [O::class, 'index']);\n"
                               "    Route::get('me', [O::class, 'me']);\n});\n",
             'app/Http/Requests/OrderRequest.php': "<?php\nclass OrderRequest extends FormRequest {\n"
                               "  public function rules(): array {\n"
                               "    return ['note' => 'required|string|max:200'];\n  }\n}\n",
             'web/package.json': '{"dependencies": {"next": "15"}}',
             'web/app/api/pay/route.ts': 'export async function POST(req: Request) {\n'
                                         '  const s = await auth();\n  return Response.json(s);\n}\n'}

    def test_a_validation_loosened_and_two_applications(self):
        """review.behaviour.001, 004: Laravel and Next.js in one repository."""
        self.commit({'routes/api.php': "<?php\nRoute::prefix('shop')->group(function () {\n"
                     "    Route::get('orders', [O::class, 'index']);\n});\n"
                     "Route::middleware('auth')->get('shop/me', [O::class, 'me']);\n",
                     'app/Http/Requests/OrderRequest.php':
                     self.files['app/Http/Requests/OrderRequest.php'].replace('|max:200', ''),
                     'web/app/api/pay/route.ts':
                     self.files['web/app/api/pay/route.ts'].replace('await auth()', '1')})
        result = self.diff()
        self.assertEqual(self.said('opened', result), ['GET /api/shop/orders', 'POST /api/pay'])
        self.assertEqual([(r['was'], r['text']) for r in result['rules']['changed']],
                         [('OrderRequest.note: required|string|max:200', 'OrderRequest.note: required|string')])

    def test_routes_of_the_router_given_to_a_group(self):
        """review.behaviour.003: `function (Router $router) { $router->get(...) }`."""
        self.commit({'routes/api.php': "<?php\nRoute::middleware('auth')->group(function (Router $router): void {\n"
                                       "    $router->get('/cards', [C::class, 'index']);\n});\n"})
        self.assertIn(('/api/cards', ['auth']), [(r['path'], r['guards']) for r in self.diff()['routes']['added']])

    def test_a_handler_exported_from_the_folder_beside(self):
        """review.behaviour.003: `../history/route` is the neighbour, not another file of that name."""
        beside = 'export async function GET() {\n  await requireUser();\n  return ok();\n}\n'
        self.commit({'web/app/api/goals/history/route.ts': beside, 'web/app/api/goals/list/route.ts': "export { GET } from '../history/route';\n",
                     'web/app/api/history/route.ts': 'export async function GET() {\n  return ok();\n}\n'})
        self.assertEqual({r['path']: r['guards'] for r in self.diff()['routes']['added']},
                         {'/api/goals/history': ['requireUser'], '/api/goals/list': ['requireUser'], '/api/history': []})

    def test_what_the_controller_does_when_the_route_asks_nothing(self):
        """review.behaviour.015: it checks, its constructor asks for a guard, or it only redirects."""
        ctrl = '<?php\nclass PayController extends Controller {\n%s    public function pay(Request $r)\n    {\n        %s\n    }\n}\n'
        route = "<?php\nuse App\\Http\\Controllers\\PayController;\nRoute::%sget('/pay', [PayController::class, 'pay']);\n"
        file = 'app/Http/Controllers/PayController.php'
        asked = "    public function __construct()\n    {\n        $this->middleware('auth');\n    }\n"
        for before_, body, why in (('', 'if (!auth()->check()) { return 1; } return $r;', 'its own code checks'),
                                   (asked, 'return $r;', 'its own code checks'),
                                   ('', "return redirect('/new');", 'it now only refuses or sends elsewhere'),
                                   ('', 'if (auth()->check()) { save(); } return $r;', ''),       # refuses nobody
                                   ('', 'return $r; // !auth()->check()', '')):
            self.commit({'routes/api.php': route % "middleware('auth')->", file: ctrl % ('', 'return $r;')})
            self.commit({'routes/api.php': route % '', file: ctrl % (before_, body)})
            routes = self.diff()['routes']
            self.assertEqual([r['why'] for r in routes['unsure']] or [''], [why])
            self.assertEqual(len(routes['opened']), 0 if why else 1)

    def test_a_text_joined_from_a_thousand_parts(self):
        """review.behaviour.005: code nested deeper than Python recurses is read all the same."""
        text = ' . '.join(["'x'"] * 3000)
        self.commit({'app/Http/Requests/OrderRequest.php': self.files['app/Http/Requests/OrderRequest.php'].replace(
            '  public function', '  public function long() { return %s; }\n  public function' % text).replace('|max:200', '')})
        self.assertEqual(len(self.diff()['rules']['changed']), 1)

    def test_a_resource_written_in_several_parts(self):
        """review.behaviour.003: the part left was already open; a part that was guarded still counts."""
        part = "Route::%sresource('users', U::class)->only([%s]);\n"
        guarded, public = part % ("middleware('auth')->", "'edit', 'update'"), part % ('', "'show'")
        self.commit({'routes/api.php': '<?php\n' + guarded + public})
        self.commit({'routes/api.php': '<?php\n' + public})
        self.assertEqual(self.said('opened'), [])
        self.commit({'routes/api.php': '<?php\n' + guarded + public})
        self.commit({'routes/api.php': '<?php\n' + part % ('', "'show', 'update'")})
        self.assertEqual(self.said('opened'), ['RESOURCE /api/users'])

    def test_next_handlers_made_by_a_call(self):
        """review.behaviour.003: `export const GET = withAuth(...)` and `export { GET, POST }` are routes."""
        self.commit({'web/package.json': '{"dependencies": {"next": "15"}}', 'web/app/api/a/route.ts': '',
                     'web/app/api/b/route.ts': ''})
        self.commit({'web/app/api/a/route.ts': 'export const GET = withApiAuth({\n  handler: async () => ok(),\n});\n'
                                               'export const maxDuration = 5;\n',
                     'web/app/api/b/route.ts': 'const h = make();\nexport { h as GET, h as POST };\n',
                     'web/app/api/c/route.ts': 'export { PUT } from "@/modules/cards/route";\n',
                     'web/modules/cards/route.ts': 'export const PUT = async () => { await checkAuth(); };\n'})
        rows = {(r['verb'], r['path']): r['guards'] for r in self.diff()['routes']['added']}
        self.assertEqual(rows, {('GET', '/api/a'): ['withApiAuth'], ('GET', '/api/b'): [], ('POST', '/api/b'): [],
                                ('PUT', '/api/c'): ['checkAuth']})

    def test_the_prefix_the_application_gives_its_api(self):
        """review.behaviour.003"""
        api = "<?php\nRoute::post('api/v1/login', 'L@x')->middleware('lookup:user');\n"
        self.commit({'routes/api.php': api, 'app/Providers/RouteServiceProvider.php':
                     "<?php\nclass P { function m() { Route::prefix('')->group(base_path('routes/api.php')); } }\n"})
        self.assertEqual([(r['path'], r['guards']) for r in self.diff()['routes']['added']], [('/api/v1/login', [])])

    def test_a_guard_given_where_the_file_is_loaded(self):
        """review.behaviour.003: moved from the group in the file to the provider that loads it."""
        group = "<?php\nRoute::group(['middleware' => ['auth', 'admin']], function () {\n    Route::get('/users', 'U@x');\n});\n"
        load = ("<?php\nclass P {\n    function map() {\n        Route::prefix('{company}')\n            ->middleware('admin')\n"
                "            ->group(base_path('routes/admin.php'));\n    }\n}\n")
        self.commit({'routes/admin.php': group, 'app/Providers/RouteServiceProvider.php': load.replace("'admin')", "'web')")})
        self.commit({'routes/admin.php': "<?php\nRoute::get('/users', 'U@x');\n",
                     'app/Providers/RouteServiceProvider.php': load})
        self.assertEqual([(r['path'], r['before'], r['after']) for r in self.diff()['routes']['changed']],
                         [('/{company}/users', ['admin', 'auth'], ['admin'])])
        self.commit({'app/Http/Kernel.php': "<?php\nclass Kernel {\n    protected $middlewareGroups = [\n        'admin' => [\n"
                     "            'web',\n            // 'nothing.auth',\n            'auth',\n            'permission:panel',\n"
                     "        ],\n    ];\n}\n"})
        self.assertEqual([r['after'] for r in self.diff()['routes']['changed']], [['auth', 'permission:panel']])

    def test_the_groups_of_laravel_11(self):
        """review.behaviour.003: bootstrap/app.php, and files loaded inside a group of a provider."""
        self.commit({'routes/api.php': "<?php\nRoute::get('/devices', 'D@x');\n", 'routes/more.php': "<?php\nRoute::get('/m', 'D@m');\n",
                     'bootstrap/app.php': "<?php\nreturn A::configure()->withMiddleware(function ($middleware) {\n"
                     "    $middleware->api([\n        Json::class, // before auth\n        'auth:token',\n    ]);\n});\n",
                     'app/Providers/RouteServiceProvider.php':
                     "<?php\nclass P { function boot() { $this->routes(function () {\n    Route::middleware(['api', TwoFactorAuth::class])"
                     "->prefix('x')->group(function () {\n        Route::prefix('/y')->group(base_path('routes/more.php'));\n    });\n"
                     "}); } }\n"})
        self.assertEqual(sorted((r['path'], r['guards']) for r in self.diff()['routes']['added']),
                         [('/api/devices', ['auth:token']), ('/x/y/m', ['TwoFactorAuth', 'auth:token'])])

    def test_routes_kept_by_a_package(self):
        """review.behaviour.003"""
        self.commit({'packages/Shop/src/Routes/admin.php': "<?php\nRoute::controller(C::class)->prefix('leads')"
                     "->middleware('auth')->group(function () {\n    Route::get('all', 'index');\n});\n"})
        self.assertEqual([(r['path'], r['guards']) for r in self.diff()['routes']['added']], [('/leads/all', ['auth'])])

    def test_a_group_written_as_an_array(self):
        """review.behaviour.003: the guards and the prefix of Route::group([...]) and of a route's own array."""
        old = ("<?php\nRoute::group(['prefix' => config('p.path', 'oauth')], function () {\n"
               "    Route::middleware(['web', 'auth'])->group(function () {\n"
               "        Route::get('/clients', ['uses' => 'C@all']);\n    });\n"
               "    Route::get('/authorize', ['uses' => 'A@x', 'middleware' => 'user-full-auth']);\n});\n")
        new = ("<?php\nRoute::group(\n    [\n        'prefix' => 'oauth',\n        // 'middleware' => ['x'],\n"
               "        'middleware' => ['user-full-auth'],\n    ],\n    function (): void {\n"
               "        Route::get('/clients', ['uses' => 'C@all']);\n"
               "        Route::get('/authorize', ['uses' => 'A@x']);\n    }\n);\n")
        self.commit({'routes/web.php': old})
        self.commit({'routes/web.php': new})
        result = self.diff()
        self.assertEqual([(r['path'], r['before'], r['after']) for r in result['routes']['changed']],
                         [('/oauth/clients', ['auth'], ['user-full-auth'])])
        self.assertEqual(behaviour.total(result), 1)


if __name__ == '__main__':
    unittest.main()
