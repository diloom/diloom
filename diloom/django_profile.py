"""Profile django: a Django back end, Django REST framework included, and the
JavaScript front end of the same repository (cap.profiles.django).

What the other profiles read one file at a time, a Django project spreads over
several: a route is a path of the URL configuration or a registration on a REST
router, its handler an action of a view set defined in another module (maybe
inherited from a mixin), its guards the permission classes of the view, those
its action overrides, or the defaults of the settings. The project is therefore
read once (`routes_table`, kept while its Python files are unchanged) and each
Python file parsed with that table (`parse_python`):

    route   one symbol per action of a view set (list, retrieve, create, update,
            partial_update, destroy and the @action extras), per handler of a view
            class and per function view: the method itself when the class defines
            it, else a symbol on the class line (an inherited action). Its info:
            verb, verbs, uri (the full path, parameters as {name}), resource, view,
            action, guards, public, model, serializer, permissions
    test    pytest functions and TestCase methods, with the URLs they request

Also here: detection, units, the rules models and serializers declare, the tests
linked to what they exercise, and the extraction requests cut by API resource.
"""
import ast
import collections
import hashlib
import json
import os
import re
import time

import spec_lib as sl
from spec_lib import Symbol

# Folders a unit never holds: migrations, static builds, third-party code, caches.
SKIP_DIRS = {'node_modules', '.next', 'dist', 'build', 'out', 'coverage', 'public', 'static', 'staticfiles',
             'migrations', '.venv', 'venv', 'env', 'site-packages', '__pycache__', '.git', 'media', 'vendor',
             '.tox', '.mypy_cache', '.pytest_cache'}
DEP_FILES = ('pyproject.toml', 'requirements.txt', 'requirements.in', 'setup.cfg', 'setup.py', 'Pipfile')
DJANGO_DEP = re.compile(r'(?<![\w.-])django(?:restframework)?(?![\w.-])')
FRONT_DEPS = ('next', 'react', 'vue', 'nuxt', '@angular/core', 'svelte', '@sveltejs/kit')
E2E_DEPS = ('@playwright/test', 'playwright', 'cypress')
# a Node service beside the back end (a collaboration or conversion server): a server
# framework among its dependencies, or a `start` script running node
SERVER_DEPS = ('express', 'fastify', 'koa', '@nestjs/core', '@hocuspocus/server', 'ws', 'socket.io',
               'y-websocket', '@y/hub', 'hono')
# load and performance tests: no functional unit
LOAD_TESTS = re.compile(r'^(?:load[-_]?tests?|loadtesting|perf(?:ormance)?[-_]?tests?|stress[-_]?tests?|'
                        r'benchmarks?|locust)$', re.I)
FRONT_EXT = ('.ts', '.tsx', '.js', '.jsx', '.vue', '.mjs')

ROUTERS = ('DefaultRouter', 'SimpleRouter', 'ExtendedSimpleRouter', 'ExtendedDefaultRouter')
NESTED_ROUTERS = ('NestedSimpleRouter', 'NestedDefaultRouter')
STANDARD = (('list', 'get', False), ('create', 'post', False), ('retrieve', 'get', True),
            ('update', 'put', True), ('partial_update', 'patch', True), ('destroy', 'delete', True))
MIXINS = {'ListModelMixin': {'list'}, 'CreateModelMixin': {'create'}, 'RetrieveModelMixin': {'retrieve'},
          'UpdateModelMixin': {'update', 'partial_update'}, 'DestroyModelMixin': {'destroy'},
          'ModelViewSet': {a for a, _v, _d in STANDARD}, 'ReadOnlyModelViewSet': {'list', 'retrieve'}}
VIEWSETS = ('ViewSet', 'GenericViewSet', 'ModelViewSet', 'ReadOnlyModelViewSet', 'ViewSetMixin')
HTTP = ('get', 'post', 'put', 'patch', 'delete', 'head', 'options')
# handlers the generic views bring when the class defines none
GENERIC_HANDLERS = {
    'ListAPIView': ['get'], 'CreateAPIView': ['post'], 'RetrieveAPIView': ['get'], 'DestroyAPIView': ['delete'],
    'UpdateAPIView': ['put', 'patch'], 'ListCreateAPIView': ['get', 'post'],
    'RetrieveUpdateAPIView': ['get', 'put', 'patch'], 'RetrieveDestroyAPIView': ['get', 'delete'],
    'RetrieveUpdateDestroyAPIView': ['get', 'put', 'patch', 'delete'],
    'TemplateView': ['get'], 'ListView': ['get'], 'DetailView': ['get'], 'RedirectView': ['get'],
    'FormView': ['get', 'post'], 'CreateView': ['get', 'post'], 'UpdateView': ['get', 'post'],
    'DeleteView': ['get', 'post'], 'LoginView': ['get', 'post'], 'LogoutView': ['post']}
# what only asks for a signed-in user (any other guard names a permission or a role)
SIGNED_IN = {'IsAuthenticated', 'IsAuthenticatedOrReadOnly', 'login_required', 'LoginRequiredMixin',
             'LoginRequiredMiddleware'}
GUARD_DECORATORS = ('login_required', 'permission_required', 'user_passes_test', 'staff_member_required',
                    'superuser_required')
GUARD_MIXINS = ('LoginRequiredMixin', 'PermissionRequiredMixin', 'UserPassesTestMixin')
SAFE = ('get', 'head', 'options')


def _read(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def _walk(root, depth=None):
    top = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith('.'))
        if depth is not None and dirpath.count(os.sep) - top >= depth:
            dirs[:] = []
        yield dirpath, dirs, files


def _snake(name):
    s = re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()
    return re.sub(r'[^a-z0-9_]', '_', s).strip('_')


def cap_key(name):
    """A request name usable in keys (`cap.<unit>.<cap>`, `<unit>.<cap>.001`): its
    former id in lower case, no separator inserted (DropButton -> dropbutton,
    AlertModal -> alertmodal), so the answers and specs written under it still
    match; a character no key allows becomes `_` (profiles.django.015)."""
    s = name.lower()
    if re.fullmatch(r'[a-z0-9_]+', s):
        return s                        # __init__, models: kept as they were
    return re.sub(r'[^a-z0-9_]+', '_', s).strip('_') or 'misc'


def cap_dir(project, unit, cap):
    """The folder of a capability's answer and spec: <cap>/, or the one written
    under the request's former id (DropButton/ for dropbutton), which keeps it
    and its history (profiles.django.015)."""
    path = project.openspec('specs', unit, cap)
    parent = os.path.dirname(path)
    if os.path.isdir(path) or not os.path.isdir(parent):
        return path
    for name in sorted(os.listdir(parent)):
        if name != cap and not name.startswith('_') and cap_key(name) == cap and any(
                os.path.exists(os.path.join(parent, name, f)) for f in ('spec.yml', 'spec.md')):
            return os.path.join(parent, name)
    return path


def former_answer(project, item):
    """A delegated answer not found under its request's id: the one written
    under the former id of that request (DropButton.yml for dropbutton), if any
    (profiles.django.015)."""
    import delegate
    folder = os.path.dirname(os.path.join(project.spec_root, item['answer']))
    ext = os.path.splitext(item['answer'])[1]
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        stem, e = os.path.splitext(name)
        if e == ext and stem != item['id'] and cap_key(stem) == item['id']:
            former = dict(item, answer=sl.relpath(os.path.join(folder, name), project.spec_root))
            if delegate.answered(project, former):
                return former
    return None


def written_caps(project, unit):
    """{capability key: files it cites} for the capabilities of a unit already
    written: a folder holding their answer or spec (under their key or a former
    id), or a delegated answer not collected yet. The files come from the spec's
    anchors and from the request map of the previous extraction
    (profiles.django.016)."""
    import delegate
    out = collections.defaultdict(set)
    folder = project.openspec('specs', unit)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.startswith('_'):
            continue
        for f in ('spec.yml', 'spec.md'):
            path = os.path.join(folder, name, f)
            if os.path.exists(path):
                with open(path, encoding='utf-8', errors='replace') as fh:
                    out[cap_key(name)].update(re.findall(r'`([^`\s:]+)::', fh.read()))
    answers = os.path.dirname(delegate.request_paths(project, 'extract-' + unit, 'x', 'yml')[1])
    for name in sorted(os.listdir(answers)) if os.path.isdir(answers) else []:
        stem, ext = os.path.splitext(name)
        if ext == '.yml' and os.path.getsize(os.path.join(answers, name)) > 0:
            out[cap_key(stem)]
    for cap in out:
        path = os.path.join(folder, '_bundle', cap + '.map.json')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                anchors = (json.load(fh) or {}).get('anchors') or {}
            out[cap].update(k.split('::')[0] for k in anchors.values())
    return dict(out)


def _last(text):
    return re.sub(r'\(.*$', '', text).rsplit('.', 1)[-1]


def skipped(rel):
    """True for a file no unit holds: migrations, settings, static builds and
    third-party code (profiles.django.002)."""
    parts = rel.replace(os.sep, '/').split('/')
    return (any(p in SKIP_DIRS for p in parts[:-1]) or parts[-1] == 'settings.py' or 'settings' in parts[:-1]
            or parts[-1].endswith(('.min.js', '.d.ts')))


def is_test(rel):
    """Test modules of the apps (tests/, test_*.py, tests.py) and the end-to-end
    tests of the front end (e2e/, *.spec.ts)."""
    p = '/' + rel.replace(os.sep, '/')
    base = p.rsplit('/', 1)[-1]
    return ('/tests/' in p or '/e2e/' in p or '/__tests__/' in p
            or bool(re.match(r'(?:test_\w*|\w+_tests?|tests)\.py$', base))
            or bool(re.search(r'\.(?:test|spec)\.(?:t|j)sx?$', base)))


# ---------------------------------------------------------------------------
# detection and units (init)
# ---------------------------------------------------------------------------

def detect(code_root):
    """True when the code holds a Django settings module or names Django among its
    dependencies (profiles.django.001)."""
    for dirpath, _dirs, files in _walk(code_root, depth=4):
        for name in files:
            path = os.path.join(dirpath, name)
            if name in DEP_FILES:
                if DJANGO_DEP.search(_read(path).lower()):
                    return True
            elif name == 'manage.py':
                if 'DJANGO_SETTINGS_MODULE' in _read(path):
                    return True
            elif name.endswith('.py') and (name == 'settings.py' or os.path.basename(dirpath) == 'settings'):
                text = _read(path)
                if 'INSTALLED_APPS' in text and 'django' in text:
                    return True
    return False


def _project_package(folder, files):
    """The package holding the settings (and the root URL configuration): not an app."""
    return 'settings.py' in files or os.path.isdir(os.path.join(folder, 'settings')) or \
        'wsgi.py' in files or 'asgi.py' in files


def _load_test(rel):
    return any(LOAD_TESTS.match(p) for p in rel.replace(os.sep, '/').split('/'))


def _apps(code_root):
    def find(marker):
        found = []
        for dirpath, dirs, files in _walk(code_root):
            if _load_test(sl.relpath(dirpath, code_root)):
                dirs[:] = []
                continue
            if marker in files and '__init__.py' in files and not _project_package(dirpath, files):
                found.append(sl.relpath(dirpath, code_root))
                dirs[:] = []            # an app's sub-packages are the app's
        return found
    return find('apps.py') or find('models.py')


def _front_roots(code_root):
    """(front-end applications, end-to-end test packages, Node services): folders whose
    package.json names a front-end framework, only a browser test runner, or a server
    framework (or a `start` script running node); load tests left out."""
    fronts, e2e, servers = [], [], []
    for dirpath, dirs, files in _walk(code_root):
        rel = sl.relpath(dirpath, code_root)
        if _load_test(rel):
            dirs[:] = []
            continue
        if 'package.json' not in files:
            continue
        try:
            data = json.loads(_read(os.path.join(dirpath, 'package.json')) or '{}')
        except ValueError:
            data = {}
        deps = {**(data.get('dependencies') or {}), **(data.get('devDependencies') or {})}
        start = str((data.get('scripts') or {}).get('start') or '')
        if any(d in deps for d in FRONT_DEPS):
            if rel == '.':
                if not os.path.isdir(os.path.join(code_root, 'src')):
                    continue
                rel = 'src'
            fronts.append(rel)
            dirs[:] = []
        elif any(d in deps for d in E2E_DEPS) and rel != '.':
            e2e.append(rel)
            dirs[:] = []
        elif rel != '.' and (any(d in (data.get('dependencies') or {}) for d in SERVER_DEPS)
                             or re.match(r'(?:node|ts-node|tsx)\b', start)):
            servers.append(rel)
            dirs[:] = []
    return fronts, e2e, servers


def propose_units(code_root):
    """One unit per Django app and one per front-end application (a Node service
    beside them, such as a collaboration server, counted as one), each holding its
    own tests; migrations, settings, static builds and third-party code are left out
    of every unit (`skipped`), load tests make none (profiles.django.002)."""
    units, sizes = collections.OrderedDict(), {}
    for rel in _apps(code_root):
        name = _snake(os.path.basename(rel))
        paths = [rel]
        for tests in ('tests', 'test'):         # tests kept apart from the app, per app
            other = '/'.join(x for x in (os.path.dirname(rel), tests, os.path.basename(rel)) if x)
            if os.path.isdir(os.path.join(code_root, other)):
                paths.append(other)
        units[name] = paths
        sizes[name] = sum(1 for p in paths for d, _ds, fs in _walk(os.path.join(code_root, p)) for f in fs
                          if f.endswith('.py') and not skipped(sl.relpath(os.path.join(d, f), code_root)))
    fronts, e2e, servers = _front_roots(code_root)
    names = []
    for rel in fronts + servers:
        name = _snake(os.path.basename(rel) if rel != 'src' else 'front') or 'front'
        if name in units:
            name += '_front' if rel in fronts else '_server'
        units[name] = [rel]
        if rel in fronts:
            names.append(name)
    for rel in e2e:                             # browser tests: those of the only front end
        if len(names) == 1:
            units[names[0]].append(rel)
        else:
            units[_snake(os.path.basename(rel))] = [rel]
    for name in units:
        if name not in sizes:
            sizes[name] = sum(1 for p in units[name] for d, _ds, fs in _walk(os.path.join(code_root, p))
                              for f in fs if f.endswith(FRONT_EXT))
    return units, sizes


def propose_roles(code_root):
    """(permissions the code asks for, staff asked): `permission_required("x")`,
    `has_perm("x")`, `permission_required = "x"`; IsAdminUser and staff checks."""
    found, staff = collections.Counter(), False
    for dirpath, _dirs, files in _walk(code_root):
        for f in files:
            rel = sl.relpath(os.path.join(dirpath, f), code_root)
            if not f.endswith('.py') or is_test(rel):
                continue
            text = _read(os.path.join(dirpath, f))
            found.update(re.findall(r'''(?:permission_required|has_perm)\s*[(=]\s*["']([\w.]+)["']''', text))
            staff = staff or bool(re.search(r'IsAdminUser|staff_member_required|is_staff', text))
    return found, staff


# ---------------------------------------------------------------------------
# the URL configuration, read once per project
# ---------------------------------------------------------------------------

def _regex_route(regex):
    """`^documents/(?P<id>[0-9a-z-]*)/$` -> `documents/{id}/`."""
    r = regex.lstrip('^').rstrip('$')
    out, i = '', 0
    while i < len(r):
        if r[i] == '(':
            depth, j = 1, i + 1
            while j < len(r) and depth:
                depth += {'(': 1, ')': -1}.get(r[j], 0)
                j += 1
            name = re.match(r'\(\?P<(\w+)>', r[i:j])
            out += '{%s}' % (name.group(1) if name else 'param')
            i = j
        elif r[i] == '\\' and i + 1 < len(r):
            out += r[i + 1]
            i += 2
        elif r[i] in '?*+':
            i += 1
        else:
            out += r[i]
            i += 1
    return out


def _path_route(route):
    """`documents/<uuid:pk>/` -> `documents/{pk}/`."""
    return re.sub(r'<(?:\w+:)?(\w+)>', r'{\1}', route)


class _Router:
    def __init__(self, trailing='/', parent=None, prefix='', lookup=''):
        self.trailing, self.items = trailing, []        # [(prefix, file, view)]
        self.parent, self.prefix, self.lookup = parent, prefix, lookup

    def base(self):
        """What a nested router (drf-nested-routers) puts before its prefixes."""
        if self.parent is None:
            return ''
        return '%s%s/{%s_pk}/' % (self.parent.base(), self.prefix.strip('/'), self.lookup or 'parent')


class _Pattern:
    def __init__(self, route, target, name=''):
        self.route, self.target, self.name = route, target, name        # target: dict(kind=view|patterns|router)


class _UrlConf:
    """A URL configuration module, evaluated: its names, routers and `urlpatterns`."""

    def __init__(self, code, rel, stack):
        self.code, self.rel, self.stack = code, rel, stack + (rel,)
        self.env = {}
        code.reached.add(rel)
        for node in code.trees[rel].body:
            self.statement(node)
        if not self.patterns():
            code.blank.add(rel)

    def patterns(self):
        value = self.env.get('urlpatterns')
        return value if isinstance(value, list) else []

    def statement(self, node):
        if isinstance(node, ast.Assign):
            value = self.value(node.value)
            for t in node.targets:
                if isinstance(t, ast.Name) and not (value is None and isinstance(self.env.get(t.id), list)):
                    self.env[t.id] = value          # a list reassigned from what cannot be read: kept
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            old, new = self.env.get(node.target.id), self.value(node.value)
            if isinstance(old, list) and isinstance(new, list):
                self.env[node.target.id] = old + new
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call, func = node.value, node.value.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                target = self.env.get(func.value.id)
                if isinstance(target, _Router) and func.attr == 'register' and len(call.args) >= 2:
                    prefix = self.string(call.args[0])
                    file, name = self.code.resolve(self.rel, ast.unparse(call.args[1]))
                    if prefix is not None and file:
                        target.items.append((_regex_route(prefix), file, name))
                elif isinstance(target, list) and func.attr in ('append', 'extend') and call.args:
                    value = self.value(call.args[0])
                    target += value if isinstance(value, list) else [value] if isinstance(value, _Pattern) else []
        elif isinstance(node, (ast.If, ast.Try, ast.With)):     # `if settings.DEBUG: urlpatterns += [...]`
            for sub in node.body + getattr(node, 'orelse', []):
                self.statement(sub)

    def imported(self, name):
        """A list of patterns written in another module (`from .issue import urlpatterns as issue_urls`)."""
        head, _, rest = name.partition('.')
        full = self.code.imports(self.rel).get(head) or ''
        full = '%s.%s' % (full, rest) if full and rest else full
        module, _, wanted = full.rpartition('.')
        if not module or 'url' not in full.lower():
            return None
        folder = '/'.join(self.rel.split('/')[:-1] + module.split('/'))
        file = self.code.module(module)
        for near in (folder + '.py', folder + '/__init__.py'):
            file = near if near in self.code.trees else file
        if not file or file in self.stack:
            return None
        value = _UrlConf(self.code, file, self.stack).env.get(wanted)
        return list(value) if isinstance(value, list) else None

    def string(self, node):
        value = self.value(node)
        return value if isinstance(value, str) else None

    def value(self, node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.JoinedStr):
            out = ''
            for part in node.values:
                if isinstance(part, ast.Constant):
                    out += str(part.value)
                elif isinstance(part, ast.FormattedValue):
                    out += self.filled(part.value)
            return out
        if isinstance(node, ast.Name):
            return self.env[node.id] if node.id in self.env else self.imported(node.id)
        if isinstance(node, ast.Attribute):
            if node.attr == 'urls' and isinstance(node.value, ast.Name) and \
                    isinstance(self.env.get(node.value.id), _Router):
                return [_Pattern('', {'kind': 'router', 'router': self.env[node.value.id]})]
            if isinstance(node.value, ast.Name) and node.value.id == 'settings':
                return self.code.settings['consts'].get(node.attr)
            return self.imported(ast.unparse(node))         # part.api.part_api_urls
        if isinstance(node, ast.Starred):
            return self.value(node.value)
        if isinstance(node, (ast.List, ast.Tuple)):
            if isinstance(node, ast.Tuple) and node.elts and isinstance(self.value(node.elts[0]), list) \
                    and not isinstance(node.elts[0], ast.Starred):
                return self.value(node.elts[0])           # include((patterns, "app_name"))
            items = []
            for elt in node.elts:
                v = self.value(elt)
                if isinstance(v, list):
                    items += [x for x in v if isinstance(x, _Pattern)]
                elif isinstance(v, _Pattern):
                    items.append(v)
            return items
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = self.value(node.left), self.value(node.right)
            if isinstance(left, list) or isinstance(right, list):
                # `urlpatterns + static(...)`: the patterns known, what a call adds unknown
                return (left if isinstance(left, list) else []) + (right if isinstance(right, list) else [])
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            return None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'format' \
                and isinstance(self.value(node.func.value), str):       # r"^{}api/".format(settings.PREFIX)
            text, args = self.value(node.func.value), iter(node.args)
            return re.sub(r'\{\}', lambda _m: next((self.filled(a) for a in args), ''), text)
        if isinstance(node, ast.Call):
            name = _last(ast.unparse(node.func))
            kwargs = {k.arg: k.value for k in node.keywords}
            if name in ROUTERS or name.endswith('Router') and name not in NESTED_ROUTERS:   # the project's own
                slash = kwargs.get('trailing_slash')
                return _Router('' if isinstance(slash, ast.Constant) and slash.value is False else '/')
            if name in NESTED_ROUTERS and len(node.args) >= 2:
                parent = self.value(node.args[0])
                lookup = kwargs.get('lookup')
                return _Router('/', parent if isinstance(parent, _Router) else None, self.string(node.args[1]) or '',
                               lookup.value if isinstance(lookup, ast.Constant) else '')
            if name in ('path', 're_path', 'url'):
                return self.pattern(node, regex=name != 'path')
            if name == 'include':
                target = self.include(node)
                return target['items'] if target else None
            if name == 'i18n_patterns':
                return self.value(ast.List(elts=node.args, ctx=ast.Load()))
            if name == 'format_suffix_patterns' and node.args:
                return self.value(node.args[0])
            if name in ('reduce', 'sum', 'list') and node.args:         # reduce(add, groups), sum(groups, [])
                value = self.value(node.args[1 if name == 'reduce' and len(node.args) > 1 else 0])
                return value if isinstance(value, list) else None
            if name == 'Value' and node.args:             # django-configurations: values.Value("v1.0")
                return self.value(node.args[0])
        return None

    def filled(self, node):
        """A piece of a path written by code: its value, `{NAME}` for a setting, nothing for a call."""
        val = self.value(node)
        return val if isinstance(val, str) else '' if isinstance(node, ast.Call) else '{%s}' % _last(ast.unparse(node))

    def pattern(self, node, regex):
        route = self.string(node.args[0]) if node.args else None
        if route is None and node.args and isinstance(node.args[0], ast.Attribute):
            route = '{%s}/' % node.args[0].attr         # settings.BASE_PATH, known at run time only
        view = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == 'view'), None)
        if route is None or view is None:
            return None
        target = self.target(view)
        if target is None:
            return None
        named = next((k.value for k in node.keywords if k.arg == 'name'), None)
        return _Pattern(_regex_route(route) if regex else _path_route(route), target, self.string(named) if named is not None else '')

    def include(self, node):
        arg = node.args[0] if node.args else None
        if isinstance(arg, ast.Tuple) and arg.elts and isinstance(arg.elts[0], ast.Constant):
            arg = arg.elts[0]                       # include(("shop.urls", "shop"))
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            file = self.code.module(arg.value)
            if file and file not in self.stack:
                return {'kind': 'patterns', 'items': _UrlConf(self.code, file, self.stack).patterns()}
            return None
        value = self.value(arg) if arg is not None else None
        if value is None:
            value = self.imported_module(arg.elts[0] if isinstance(arg, ast.Tuple) and arg.elts else arg)
        return {'kind': 'patterns', 'items': value} if isinstance(value, list) else None

    def imported_module(self, node):
        """The patterns of a module given itself: `from shop import urls as shop_urls`, `include(shop_urls)`."""
        if not isinstance(node, (ast.Name, ast.Attribute)):
            return None
        head, _, rest = ast.unparse(node).partition('.')
        full = self.code.imports(self.rel).get(head)
        if not full:
            return None
        file = self.code.module('%s.%s' % (full, rest) if rest else full)
        return _UrlConf(self.code, file, self.stack).patterns() if file and file not in self.stack else None

    def target(self, node, wrappers=()):
        if isinstance(node, ast.Call):
            name = _last(ast.unparse(node.func))
            if name == 'include':
                return self.include(node)
            if name == 'as_view' and isinstance(node.func, ast.Attribute):
                file, view = self.code.resolve(self.rel, ast.unparse(node.func.value))
                mapping = None
                if node.args and isinstance(node.args[0], ast.Dict):        # ViewSet.as_view({"get": "list"})
                    mapping = {k.value: v.value for k, v in zip(node.args[0].keys, node.args[0].values)
                               if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)}
                return {'kind': 'view', 'file': file, 'name': view, 'mapping': mapping,
                        'wrappers': list(wrappers)} if file else None
            if node.args:                               # login_required(View.as_view())
                return self.target(node.args[0], wrappers + (ast.unparse(node.func),))
            return None
        if isinstance(node, (ast.Name, ast.Attribute)):
            value = self.value(node)
            if isinstance(value, list):
                return {'kind': 'patterns', 'items': value}
            file, view = self.code.resolve(self.rel, ast.unparse(node))
            return {'kind': 'view', 'file': file, 'name': view, 'mapping': None,
                    'wrappers': list(wrappers)} if file else None
        return None


def _plain(tree):
    """The tree, `permission_classes: ClassVar[list] = [X]` read as `permission_classes = [X]`."""
    for node in [tree] + [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        node.body = [ast.copy_location(ast.Assign(targets=[s.target], value=s.value), s)
                     if isinstance(s, ast.AnnAssign) and s.value is not None else s for s in node.body]
    return tree


class _Code:
    """The Python files of a project, parsed once: modules, classes, functions, settings."""

    def __init__(self, root):
        self.root = root
        self.trees = {}
        self.reached = set()            # the modules of patterns followed from the root
        self.blank = set()              # those among them whose `urlpatterns` could not be read
        for dirpath, _dirs, files in _walk(root):
            for name in files:
                if name.endswith('.py'):
                    full = os.path.join(dirpath, name)
                    try:
                        self.trees[sl.relpath(full, root)] = _plain(sl.parse_module(_read(full)))
                    except (SyntaxError, ValueError):
                        pass
        self.classes, self.functions = collections.defaultdict(list), collections.defaultdict(list)
        for rel in sorted(self.trees):
            for node in self.trees[rel].body:
                if isinstance(node, ast.ClassDef):
                    self.classes[node.name].append(rel)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.functions[node.name].append(rel)
        self._imports = {}
        self.settings = self._settings()

    def unreached(self):
        """The modules that set `urlpatterns` and that nothing read includes, or whose list is made in a way
        that is not read: their routes are not known."""
        def left(rel):
            return rel not in self.reached or rel in self.blank and any(
                isinstance(n, ast.Call) and getattr(n.func, 'id', getattr(n.func, 'attr', '')) in ('path', 're_path', 'url')
                or isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                and any(getattr(t, 'id', '') == 'urlpatterns' for t in n.targets) for n in ast.walk(self.trees[rel]))
        return [rel for rel in sorted(self.trees) if left(rel) and not is_test(rel) and not skipped(rel)
                and any(isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'urlpatterns' for t in n.targets)
                        for n in self.trees[rel].body)]

    # -- modules --------------------------------------------------------------
    def module(self, dotted):
        """The file of a dotted module name (core.urls -> backend/core/urls.py)."""
        tail = dotted.replace('.', '/')
        hits = [r for r in self.trees if r in (tail + '.py', tail + '/__init__.py')
                or r.endswith(('/' + tail + '.py', '/' + tail + '/__init__.py'))]
        return min(hits, key=len) if hits else None

    def imports(self, rel):
        if rel not in self._imports:
            out = {}
            folder = rel.split('/')[:-1]
            for node in self.trees[rel].body:
                if isinstance(node, ast.ImportFrom):
                    base = node.module or ''
                    if node.level:
                        up = folder[:len(folder) - (node.level - 1)] if node.level > 1 else folder
                        base = '.'.join(up + ([base] if base else []))
                    for a in node.names:
                        out[a.asname or a.name] = '%s.%s' % (base, a.name) if base else a.name
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        out[a.asname or a.name.split('.')[0]] = a.name if a.asname else a.name.split('.')[0]
            self._imports[rel] = out
        return self._imports[rel]

    def node(self, rel, name):
        for node in (self.trees.get(rel).body if rel in self.trees else []):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                return node
        return None

    def resolve(self, rel, ref):
        """(file, name) of the class or function `ref` names in module `rel`."""
        ref = re.sub(r'\[.*$', '', ref)             # Generic[...] bases
        head, _, rest = ref.partition('.')
        name = ref.rsplit('.', 1)[-1]
        places = []
        imported = self.imports(rel).get(head)
        if imported:
            full = imported + ('.' + rest if rest else '')
            module = self.module(full.rsplit('.', 1)[0]) if '.' in full else None
            if module:
                places.append(module)
            elif rest:
                module = self.module(imported)
                if module:
                    places.append(module)
        places.append(rel)
        for place in places:
            if self.node(place, name) is not None:
                return place, name
        found = self.classes.get(name) or self.functions.get(name)
        # `views` made by import_module(...): of two functions of that name, the one of a views.py
        found = sorted(found or [], key=lambda f: bool(rest) and os.path.basename(f) != head + '.py')
        return (found[0], name) if found else (None, name)

    # -- settings ---------------------------------------------------------------
    def _settings(self):
        """The settings the routes depend on (ROOT_URLCONF, the REST defaults, the
        middleware, string constants such as API_VERSION): the assignments of a settings
        module, and the attributes of its django-configurations classes (`class
        Base(Configuration)`, then the classes deriving from it; the base's value wins)."""
        consts, perms, middleware, root = {}, None, [], None
        named = [r for r in sorted(self.trees) if r.endswith('/settings.py') or r == 'settings.py'
                 or 'settings' in r.split('/')[:-1]]
        # a project may keep them elsewhere (conf/base.py): the module that sets what only settings set
        others = [r for r in sorted(self.trees) if r not in named and not is_test(r) and any(
            isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') in ('ROOT_URLCONF', 'REST_FRAMEWORK', 'INSTALLED_APPS')
            for n in _settings_statements(self.trees[r]))]
        for rel in named + others:
            for node in _settings_statements(self.trees[rel]):
                if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)):
                    continue
                name, value = node.targets[0].id, node.value
                if isinstance(value, ast.Call) and value.args and _last(ast.unparse(value.func)).endswith('Value'):
                    value = value.args[0]                   # django-configurations values
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    consts.setdefault(name, value.value)
                if name == 'REST_FRAMEWORK' and isinstance(value, ast.Dict):
                    for k, v in zip(value.keys, value.values):
                        if isinstance(k, ast.Constant) and k.value == 'DEFAULT_PERMISSION_CLASSES' and perms is None:
                            perms = [_last(e.value) for e in getattr(v, 'elts', [])
                                     if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                if re.search(r'(?:^|_)MIDDLEWARE(?:_CLASSES)?$', name):
                    middleware += [_last(e.value) for e in getattr(value, 'elts', [])
                                   if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        root = consts.get('ROOT_URLCONF')
        return {'consts': consts, 'default_permissions': perms, 'middleware': middleware, 'root': root}

    # -- classes --------------------------------------------------------------
    def chain(self, rel, name, seen=None):
        """[(file, class node)]: the class, then the project classes it inherits."""
        seen = seen if seen is not None else set()
        node = self.node(rel, name)
        if not isinstance(node, ast.ClassDef) or (rel, name) in seen:
            return []
        seen.add((rel, name))
        out = [(rel, node)]
        for base in node.bases:
            file, bname = self.resolve(rel, ast.unparse(base))
            if file:
                out += self.chain(file, bname, seen)
        return out


def _settings_statements(tree):
    """The statements of a settings module that set a setting: those of the module (and
    of its `if` / `try` blocks), then the body of each configuration class, a class
    deriving from `Configuration` before the classes deriving from it."""
    def flat(body):
        for node in body:
            if isinstance(node, (ast.If, ast.Try)):
                yield from flat(node.body)
                yield from flat(node.orelse)
            else:
                yield node
    out, settings_classes = [], set()
    for node in flat(tree.body):
        if isinstance(node, ast.ClassDef):
            bases = {_last(ast.unparse(b)) for b in node.bases}
            if 'Configuration' in bases or bases & settings_classes:
                settings_classes.add(node.name)
                out += list(flat(node.body))
        else:
            out.append(node)
    return out


def _bases(chain):
    return {_last(re.sub(r'\[.*$', '', ast.unparse(b))) for _f, n in chain for b in n.bases}


def _attr(chain, name):
    """The value node of a class attribute, the first class of the chain declaring it."""
    for _f, cls in chain:
        for stmt in cls.body:
            if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets):
                return stmt.value
    return None


def _names(node):
    """Permission classes of a list (`[permissions.IsAuthenticated, IsOwner | IsAdmin]`), as text."""
    if node is None:
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):    # DEFAULT_PERMISSION_CLASSES + [IsOwner]
        return _names(node.left) + _names(node.right)
    elts = node.elts if isinstance(node, (ast.List, ast.Tuple, ast.Set)) else [node]
    out = []
    for e in elts:
        if isinstance(e, ast.Starred):
            out += _names(e.value)
            continue
        if isinstance(e, ast.Call) and not e.args and not e.keywords:
            e = e.func                                  # AllowAny()
        out.append(re.sub(r'\b\w+\.', '', ast.unparse(e)))
    return out


def _decorator_names(func):
    return [ast.unparse(d.func if isinstance(d, ast.Call) else d) for d in func.decorator_list]


def _actions_tested(test):
    """Actions an `if self.action in [...]` / `== "..."` test names."""
    if isinstance(test, ast.BoolOp):
        return [a for v in test.values for a in _actions_tested(v)]
    if isinstance(test, ast.Compare) and ast.unparse(test.left) == 'self.action' and len(test.comparators) == 1:
        c = test.comparators[0]
        items = c.elts if isinstance(c, (ast.List, ast.Tuple, ast.Set)) else [c]
        return [i.value for i in items if isinstance(i, ast.Constant) and isinstance(i.value, str)]
    return []


def _overrides(chain):
    """{action: permission classes} a `get_permissions` method sets per action, '' for the others."""
    def said(body):
        for sub in body:
            if isinstance(sub, ast.Return) and isinstance(sub.value, (ast.List, ast.Tuple)) \
                    or isinstance(sub, ast.Assign) and ast.unparse(sub.targets[0]).endswith('permission_classes'):
                return _names(sub.value)
        return None
    for _f, cls in chain:
        for stmt in cls.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name == 'get_permissions':
                out = {}
                for node in ast.walk(stmt):
                    if not isinstance(node, ast.If):
                        continue
                    tested, perms = _actions_tested(node.test), said(node.body)
                    for action in tested if perms is not None else ():
                        out.setdefault(action, perms)
                    if tested and '' not in out and said(node.orelse) is not None:
                        out[''] = said(node.orelse)
                if '' not in out and said(stmt.body) is not None:       # after the tests, or before them
                    out[''] = said(stmt.body)
                return out
    return {}


def _says_yes(func):
    """Whether a method only returns True (its docstring aside)."""
    body = [s for s in func.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    return (len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Constant)
            and body[0].value.value is True)


def _grants_everyone(code, name):
    """Whether a permission class written in the project grants every request: its
    `has_permission` only returns True, and so does its `has_object_permission` unless
    it inherits it from BasePermission or AllowAny alone (profiles.django.011)."""
    files = code.classes.get(name)
    chain = code.chain(files[0], name) if files else []
    if not chain:
        return False
    methods = {}
    for _f, cls in chain:
        for stmt in cls.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.setdefault(stmt.name, stmt)
    if 'has_permission' not in methods or not _says_yes(methods['has_permission']):
        return False
    if 'has_object_permission' in methods:
        return _says_yes(methods['has_object_permission'])
    project = {cls.name for _f, cls in chain}
    return _bases(chain) - project <= {'BasePermission', 'AllowAny'}


def _demanding_authentications(code, auths):
    """The authentication classes written in the project that turn away a request without
    their credentials: their `authenticate` raises and never returns None (profiles.django.012)."""
    out = []
    for name in auths or []:
        files = code.classes.get(name)
        for _f, cls in code.chain(files[0], name) if files else []:
            func = next((s for s in cls.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))
                         and s.name == 'authenticate'), None)
            if func is None:
                continue
            nodes = list(ast.walk(func))
            lets_through = any(isinstance(n, ast.Return) and (n.value is None or (
                isinstance(n.value, ast.Constant) and n.value.value is None)) for n in nodes)
            if any(isinstance(n, ast.Raise) for n in nodes) and not lets_through:
                out.append(name)
            break
    return out


def _guards(code, chain, perms, verb, func=None, wrappers=(), drf=True, auths=None):
    """(guards, public) of one route: the permission classes that apply to it (those of
    the action, else the view's, else the project defaults for a REST view), the
    decorators and mixins asking for a signed-in user or a permission, and the
    LoginRequiredMiddleware (profiles.django.004, profiles.django.009). Reading is open
    under IsAuthenticatedOrReadOnly (profiles.django.010), a project permission granting
    every request guards nothing (profiles.django.011), and a route no permission guards
    is guarded by its own authentication when that one demands credentials
    (profiles.django.012)."""
    if perms is None and drf:
        perms = code.settings['default_permissions'] or []      # DRF's own default: AllowAny
    perms = [q for p in perms or [] for q in (
        (code.settings['default_permissions'] or []) if p == 'DEFAULT_PERMISSION_CLASSES' else [p])]
    out = []
    for p in perms or []:
        if p == 'AllowAny' or (p == 'IsAuthenticatedOrReadOnly' and verb in SAFE) or _grants_everyone(code, p):
            continue
        out.append(p)
    decorators = list(wrappers)
    if func is not None:
        decorators += _decorator_names(func)
    for _f, cls in chain[:1]:
        for d in cls.decorator_list:                # @method_decorator(login_required, name="dispatch")
            if isinstance(d, ast.Call) and _last(ast.unparse(d.func)) == 'method_decorator' and d.args:
                decorators.append(ast.unparse(d.args[0]))
    exempt = False
    for d in decorators:
        name = _last(d)
        if name == 'login_not_required':
            exempt = True
        elif name in GUARD_DECORATORS:
            out.append(name)
    for mixin in sorted(_bases(chain) & set(GUARD_MIXINS)):
        out.append(mixin)
    if not out:
        out += _demanding_authentications(code, auths)
    if 'LoginRequiredMiddleware' in code.settings['middleware'] and not exempt and not out:
        out.append('LoginRequiredMiddleware')
    out = list(dict.fromkeys(out))
    return out, not out


def _func_perms(func):
    """Permission classes, verbs and authentication classes a function view's decorators declare."""
    perms, verbs, drf, auths = None, [], False, None
    for d in func.decorator_list:
        name = _last(ast.unparse(d.func if isinstance(d, ast.Call) else d))
        args = d.args if isinstance(d, ast.Call) else []
        if name == 'api_view':
            drf = True
            verbs += [e.value.lower() for e in getattr(args[0], 'elts', [])] if args else ['get']
        elif name == 'require_http_methods' and args:
            verbs += [e.value.lower() for e in getattr(args[0], 'elts', []) if isinstance(e, ast.Constant)]
        elif name in ('require_GET', 'require_POST', 'require_safe'):
            verbs.append({'require_GET': 'get', 'require_POST': 'post', 'require_safe': 'get'}[name])
        elif name == 'permission_classes' and args:
            perms = _names(args[0])
        elif name == 'authentication_classes' and args:
            auths = _names(args[0])
    return perms, list(dict.fromkeys(verbs)), drf, auths


def _model_of(code, file, chain):
    """The model a view serves: its queryset, `model`, or the Meta.model of its serializer."""
    qs = _attr(chain, 'queryset')
    if qs is not None:
        m = re.search(r'(\w+)\.objects\b', ast.unparse(qs))
        if m:
            return m.group(1)
    model = _attr(chain, 'model')
    if model is not None:
        return _last(ast.unparse(model))
    serializer = _attr(chain, 'serializer_class')
    if serializer is not None:
        sfile, sname = code.resolve(file, ast.unparse(serializer))
        for _f, cls in code.chain(sfile, sname) if sfile else []:
            for stmt in cls.body:
                if isinstance(stmt, ast.ClassDef) and stmt.name == 'Meta':
                    m = _attr([(sfile, stmt)], 'model')
                    if m is not None:
                        return _last(ast.unparse(m))
    return ''


def _resource(prefix):
    segs = [s for s in prefix.split('/') if s and not s.startswith('{')]
    return _snake(segs[-1]) if segs else 'root'


class _Routes:
    """Every route of the project: the URL configuration flattened, each view expanded."""

    def __init__(self, root):
        self.code = code = _Code(root)
        self.routes, self.named = [], ''
        roots = [code.module(code.settings['root'])] if code.settings['root'] else []
        if not [r for r in roots if r]:
            included = {m for rel in code.trees for m in re.findall(r'''include\(\s*["']([\w.]+)["']''',
                                                                    ast.unparse(code.trees[rel]))}
            included = {code.module(m) for m in included}
            roots = [r for r in sorted(code.trees) if r.endswith('urls.py') and r not in included]
        for rel in [r for r in roots if r]:
            self.flatten(_UrlConf(code, rel, ()).patterns(), '')
        self.name_resources()

    def flatten(self, patterns, prefix):
        for p in patterns:
            route = prefix + p.route
            t = p.target
            if t['kind'] == 'patterns':
                self.flatten(t['items'] or [], route)
            elif t['kind'] == 'router':
                router = t['router']
                for reg, file, view in router.items:
                    self.viewset(file, view, route + router.base() + reg.strip('/'), router.trailing, reg)
            elif t['kind'] == 'view':
                self.named = p.name or ''
                self.view(t, route)
                self.named = ''

    def add(self, file, view, action, verbs, uri, line, resource, guards, public, chain=(), perms=None):
        uri = '/' + re.sub(r'/{2,}', '/', uri).lstrip('/')
        name = '%s.%s' % (view, action) if view else action
        for r in self.routes:
            if (r['file'], r['name']) == (file, name):
                if uri not in r['uris']:
                    r['uris'].append(uri)
                return
        serializer = _attr(list(chain), 'serializer_class') if chain else None
        self.routes.append({
            'file': file, 'name': name, 'view': view, 'action': action, 'verbs': verbs, 'uri': uri,
            'uris': [uri], 'url_name': self.named, 'line': line, 'resource': resource, 'guards': guards, 'public': public,
            'model': _model_of(self.code, file, list(chain)) if chain else '',
            'serializer': _last(ast.unparse(serializer)) if serializer is not None else '',
            'permissions': [p for p in (perms or []) if p != 'AllowAny']})

    def viewset(self, file, view, prefix, trailing, reg, mapping=None):
        code = self.code
        chain = code.chain(file, view)
        if not chain:
            return
        own = chain[0][1]
        methods = {}
        for f, cls in chain:
            for stmt in cls.body:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.setdefault(stmt.name, (f, cls, stmt))
        bases = _bases(chain)
        lookup = _attr(chain, 'lookup_url_kwarg') or _attr(chain, 'lookup_field')
        lookup = '{%s}' % (lookup.value if isinstance(lookup, ast.Constant) else 'pk')
        view_perms = _names(_attr(chain, 'permission_classes'))
        view_auths = _names(_attr(chain, 'authentication_classes'))
        overrides = _overrides(chain)
        view_perms = overrides.get('', view_perms)
        resource = _resource(reg)

        def line_of(action):
            found = methods.get(action)
            return found[2].lineno if found and found[1] is own else own.lineno

        def func_of(action):
            found = methods.get(action)
            return found[2] if found else None
        if mapping is not None:                      # ViewSet.as_view({"get": "list"}): those only
            for verb, action in mapping.items():
                perms = overrides.get(action, view_perms)
                guards, public = _guards(code, chain, perms, verb, func_of(action), auths=view_auths)
                self.add(file, view, action, [verb], prefix, line_of(action), resource, guards, public, chain, perms)
            return
        standard = {a for b in bases for a in MIXINS.get(b, ())} | {a for a, _v, _d in STANDARD if a in methods}
        for action, verb, detail in STANDARD:
            if action in standard:
                uri = '%s/%s%s' % (prefix, lookup, trailing) if detail else prefix + trailing
                perms = overrides.get(action, view_perms)
                guards, public = _guards(code, chain, perms, verb, func_of(action), auths=view_auths)
                self.add(file, view, action, [verb], uri, line_of(action), resource, guards, public, chain, perms)
        extra = {}                                   # @action methods, then their @x.mapping.<verb>
        for name, (_f, _cls, func) in methods.items():
            for d in func.decorator_list:
                if isinstance(d, ast.Call) and _last(ast.unparse(d.func)) == 'action':
                    kw = {k.arg: k.value for k in d.keywords}
                    verbs = [e.value.lower() for e in getattr(kw.get('methods'), 'elts', [])
                             if isinstance(e, ast.Constant)] or ['get']
                    path = kw.get('url_path')
                    extra[name] = {'detail': isinstance(kw.get('detail'), ast.Constant) and kw['detail'].value is True,
                                   'verbs': verbs, 'path': path.value if isinstance(path, ast.Constant) else name,
                                   'perms': _names(kw['permission_classes']) if 'permission_classes' in kw else None,
                                   'auths': (_names(kw['authentication_classes'])
                                             if 'authentication_classes' in kw else view_auths),
                                   'func': func}
        for name, (_f, _cls, func) in methods.items():
            for d in _decorator_names(func):
                m = re.match(r'(\w+)\.mapping\.(\w+)$', d)
                if m and m.group(1) in extra:
                    extra[name] = dict(extra[m.group(1)], verbs=[m.group(2)], func=func,
                                       perms=extra[m.group(1)]['perms'], auths=extra[m.group(1)]['auths'])
        for name in sorted(extra, key=lambda n: methods[n][2].lineno):
            x = extra[name]
            base = '%s/%s' % (prefix, lookup) if x['detail'] else prefix
            perms = x['perms'] if x['perms'] is not None else overrides.get(name, view_perms)
            guards, public = _guards(code, chain, perms, x['verbs'][0], x['func'], auths=x['auths'])
            self.add(file, view, name, x['verbs'], '%s/%s%s' % (base, x['path'].strip('/'), trailing),
                     line_of(name), resource, guards, public, chain, perms)

    def view(self, target, route):
        code, file, name = self.code, target['file'], target['name']
        node = code.node(file, name)
        if isinstance(node, ast.ClassDef):
            chain = code.chain(file, name)
            bases = _bases(chain)
            if bases & set(VIEWSETS) or any(b.endswith('ViewSet') for b in bases):
                self.viewset(file, name, route, '', route, target['mapping'] or {})
                return
            drf = any(b.endswith(('APIView', 'ViewSetMixin')) or b == 'APIView' for b in bases)
            handlers = {}
            for f, cls in chain:
                for stmt in cls.body:
                    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name in HTTP:
                        handlers.setdefault(stmt.name, (cls, stmt))
            for b in sorted(bases):
                for verb in GENERIC_HANDLERS.get(b, []):
                    handlers.setdefault(verb, (None, None))
            perms = _names(_attr(chain, 'permission_classes'))
            auths = _names(_attr(chain, 'authentication_classes'))
            for verb in [v for v in HTTP if v in handlers]:
                cls, func = handlers[verb]
                guards, public = _guards(code, chain, perms, verb, func, target['wrappers'], drf, auths)
                self.add(file, name, verb, [verb], route, func.lineno if cls is chain[0][1] else node.lineno,
                         _resource(route), guards, public, chain, perms)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            perms, verbs, drf, auths = _func_perms(node)
            guards, public = _guards(code, [], perms, (verbs or ['any'])[0], node, target['wrappers'], drf, auths)
            self.add(file, '', name, verbs or ['any'], route, node.lineno, _resource(route), guards, public,
                     perms=perms)

    def name_resources(self):
        """One name per resource: a name two views share is told apart by the segment before it."""
        owners = collections.defaultdict(list)
        for r in self.routes:
            key = (r['file'], r['view'] or r['name'])
            if key not in owners[r['resource']]:
                owners[r['resource']].append(key)
        for res, keys in owners.items():
            for key in keys[1:]:
                for r in self.routes:
                    if (r['file'], r['view'] or r['name']) == key and r['resource'] == res:
                        segs = [s for s in r['uri'].split('/') if s and not s.startswith('{')]
                        before = segs[-2] if len(segs) > 1 else key[1]
                        r['resource'] = '%s_%s' % (_snake(before), res)


_TABLES = {}        # code root -> (checked at, stamp, routes, digest)


def _stamp(root):
    out = []
    for dirpath, _dirs, files in _walk(root):
        for name in files:
            if name.endswith('.py'):
                try:
                    st = os.stat(os.path.join(dirpath, name))
                except OSError:
                    continue
                out.append((dirpath, name, st.st_mtime_ns, st.st_size))
    return hashlib.sha1(repr(sorted(out)).encode()).hexdigest()


def _table(root):
    now = time.time()
    held = _TABLES.get(root)
    if held and now - held[0] < 2:
        return held
    stamp = _stamp(root)
    if held and held[1] == stamp:
        _TABLES[root] = (now,) + held[1:]
        return _TABLES[root]
    routes = _Routes(root).routes
    digest = hashlib.sha1(json.dumps(routes, sort_keys=True).encode()).hexdigest()
    _TABLES[root] = (now, stamp, routes, digest)
    return _TABLES[root]


def routes_table(root):
    """The routes of the project at `root` (a list of dicts), read again when one of
    its Python files changed (checked at most every two seconds)."""
    return _table(root)[2]


def context(root):
    """What the parse of a Python file depends on beyond its text: the route table."""
    return _table(root)[3]


# ---------------------------------------------------------------------------
# symbols of a Python file
# ---------------------------------------------------------------------------

ROUTE_INFO = ('verbs', 'uri', 'uris', 'resource', 'view', 'action', 'guards', 'public', 'model', 'serializer',
              'permissions')


def _test_urls(node):
    """URLs a test requests: string constants holding a path, f-strings with `{X}`
    for their values (`f"/api/v1.0/documents/{doc.id}/accesses/"`)."""
    parts = {id(v) for sub in ast.walk(node) if isinstance(sub, ast.JoinedStr) for v in sub.values}
    out = []
    for sub in ast.walk(node):
        text = None
        if isinstance(sub, ast.JoinedStr):
            text = ''.join(str(v.value) if isinstance(v, ast.Constant) else '{X}' for v in sub.values)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str) and id(sub) not in parts:
            text = sub.value
        if text and '/' in text and ' ' not in text and re.match(r'(?:https?://|/)', text):
            out.append(text)
    return list(dict.fromkeys(out))


def parse_python(path, source, is_test=False):
    """The symbols of a Python file (spec_lib.parse_python), its routes made `route`
    symbols from the project's table (profiles.django.003), its tests holding the
    URLs and HTTP verbs they request (profiles.django.007)."""
    syms = sl.parse_python(path, source, is_test=is_test)
    by_name = {s.name: s for s in syms}
    for r in [r for r in routes_table(sl.PROJECT.code_root) if r['file'] == path]:
        info = {k: r[k] for k in ROUTE_INFO if r.get(k) not in (None, '', [])}
        info.update(verb=r['verbs'][0], guards=r['guards'], public=r['public'])
        s = by_name.get(r['name'])
        if s is not None and s.kind in ('method', 'function', 'route'):
            s.kind, s.info = 'route', dict(s.info, **info)
        else:                                           # an action the view inherits
            s = Symbol('%s::%s' % (path, r['name']), path, r['name'], 'route', r['line'], r['line'], info, '')
            syms.append(s)
            by_name[r['name']] = s
    if is_test:
        try:
            tree = sl.parse_module(source)
        except SyntaxError:
            return syms
        funcs = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs[node.name] = node
            elif isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        funcs['%s.%s' % (node.name, sub.name)] = sub
        for s in syms:
            node = funcs.get(s.name)
            if s.kind == 'test' and node is not None:
                called = sl._calls(node)
                s.info = dict(s.info, urls=_test_urls(node),
                              http_verbs=sorted(c.upper() for c in called if c in HTTP),
                              calls=s.info.get('calls') or sorted(called - sl.GENERIC_CALLS))
    return syms


# ---------------------------------------------------------------------------
# rules the models and serializers declare (profiles.django.005)
# ---------------------------------------------------------------------------

def _strs(node):
    return [e.value for e in getattr(node, 'elts', []) if isinstance(e, ast.Constant) and isinstance(e.value, str)]


def _choices(tree):
    """{class: values} of the TextChoices / IntegerChoices classes of a module
    (`READER = "reader", _("Reader")`)."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and any(_last(ast.unparse(b)).endswith('Choices') for b in node.bases):
            values = []
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                    v = stmt.value.elts[0] if isinstance(stmt.value, ast.Tuple) and stmt.value.elts else stmt.value
                    if isinstance(v, ast.Constant):
                        values.append(str(v.value))
            out[node.name] = values
    return out


def choice_classes(source):
    try:
        return _choices(sl.parse_module(source))
    except SyntaxError:
        return {}


def _field_call(stmt):
    """(field name, call) of `name = models.CharField(...)` / `serializers.CharField(...)`."""
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) \
            and isinstance(stmt.value, ast.Call) and re.search(r'(?:Field|ForeignKey|OneToOneField|ManyToManyField)$',
                                                               _last(ast.unparse(stmt.value.func))):
        return stmt.targets[0].id, stmt.value
    return None, None


def declared_rules(path, source, choices_elsewhere=None):
    """The rules the models and serializers of a file declare, without a model:
    [{owner, model, rule (unique, check, choice, validation), fields, detail, message}]."""
    try:
        tree = sl.parse_module(source)
    except SyntaxError:
        return []
    out = []

    def message(call):
        for k in call.keywords:
            if k.arg in ('violation_error_message', 'message'):
                v = k.value.args[0] if isinstance(k.value, ast.Call) and k.value.args else k.value
                return v.value if isinstance(v, ast.Constant) else ast.unparse(v)
        return ''
    for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        bases = {_last(ast.unparse(b)) for b in cls.bases}
        serializer = any(b.endswith('Serializer') for b in bases)
        if any(b.endswith('Choices') for b in bases):
            continue
        for stmt in cls.body:
            name, call = _field_call(stmt)
            if call is None:
                continue
            kw = {k.arg: k.value for k in call.keywords}
            if isinstance(kw.get('unique'), ast.Constant) and kw['unique'].value is True:
                out.append({'owner': cls.name, 'model': cls.name, 'rule': 'unique', 'fields': [name]})
            if 'choices' in kw:
                c = kw['choices']
                if isinstance(c, (ast.List, ast.Tuple)):
                    values = [str(e.elts[0].value) for e in c.elts if isinstance(e, ast.Tuple) and e.elts
                              and isinstance(e.elts[0], ast.Constant)]
                else:
                    held = re.sub(r'\.choices$', '', ast.unparse(c)).rsplit('.', 1)[-1]
                    values = _choices(tree).get(held) or (choices_elsewhere(held) if choices_elsewhere else [])
                if values:
                    out.append({'owner': cls.name, 'model': cls.name, 'rule': 'choice', 'fields': [name],
                                'detail': ', '.join('`%s`' % v for v in values)})
            for v in getattr(kw.get('validators'), 'elts', []):
                out.append({'owner': cls.name, 'model': cls.name, 'rule': 'validation', 'fields': [name],
                            'detail': ast.unparse(v)})
        for stmt in cls.body:
            if isinstance(stmt, ast.ClassDef) and stmt.name == 'Meta' and not serializer:
                for sub in stmt.body:
                    if not (isinstance(sub, ast.Assign) and isinstance(sub.targets[0], ast.Name)):
                        continue
                    target, value = sub.targets[0].id, sub.value
                    if target == 'unique_together':
                        groups = value.elts if isinstance(value, (ast.List, ast.Tuple)) else []
                        groups = [groups] if groups and isinstance(groups[0], ast.Constant) else groups
                        for g in groups:
                            fields = [e.value for e in getattr(g, 'elts', g if isinstance(g, list) else [])
                                      if isinstance(e, ast.Constant)]
                            if fields:
                                out.append({'owner': cls.name, 'model': cls.name, 'rule': 'unique', 'fields': fields})
                    elif target == 'constraints':
                        for c in getattr(value, 'elts', []):
                            if not isinstance(c, ast.Call):
                                continue
                            kind = _last(ast.unparse(c.func))
                            kw = {k.arg: k.value for k in c.keywords}
                            if kind == 'UniqueConstraint':
                                cond = kw.get('condition')
                                out.append({'owner': cls.name, 'model': cls.name, 'rule': 'unique',
                                            'fields': _strs(kw.get('fields')) or [ast.unparse(e) for e in c.args],
                                            'detail': ast.unparse(cond) if cond is not None else '',
                                            'message': message(c)})
                            elif kind == 'CheckConstraint':
                                check = kw.get('check') or kw.get('condition')
                                out.append({'owner': cls.name, 'model': cls.name, 'rule': 'check', 'fields': [],
                                            'detail': ast.unparse(check) if check is not None else '',
                                            'message': message(c)})
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and serializer and (
                    stmt.name.startswith('validate_') or stmt.name == 'validate'):
                raised = [r['message'] for r in sl._raises(stmt) if r['message']]
                if stmt.name == 'validate':
                    out.append({'owner': '%s.validate' % cls.name, 'model': cls.name, 'rule': 'check', 'fields': [],
                                'detail': 'validate', 'message': raised[0] if raised else ''})
                else:
                    out.append({'owner': '%s.%s' % (cls.name, stmt.name), 'model': cls.name, 'rule': 'validation',
                                'fields': [stmt.name[len('validate_'):]], 'detail': stmt.name,
                                'message': raised[0] if raised else ''})
    return out


def declared_facts(project, unit, symbols, grants):
    """The facts of `diloom declared` for a Django unit: the access of each route (public,
    signed-in users, or the permissions it asks for and their roles), then the rules
    its models and serializers declare (profiles.django.005)."""
    import declared as dc
    out = []
    for s in symbols:
        info = s.info if isinstance(s.info, dict) else {}
        if s.kind != 'route' or not info.get('uri'):
            continue
        verbs = info.get('verbs') or [info.get('verb', '')]
        subject = 'the route `%s %s`' % ('|'.join(v.upper() for v in verbs), info['uri'])
        if info.get('public'):
            out.append(dc.fact('access', unit, s.key, subject=subject, operations=['call'], scope='route',
                               public=True))
            continue
        who = [g for g in info.get('guards') or [] if g not in SIGNED_IN]
        out.append(dc.fact('access', unit, s.key, subject=subject, operations=['call'], scope='route',
                           who=who, roles=dc._roles(who, grants), signed_in=not who))
    keys = {s.key for s in symbols}
    paths = sorted({s.path for s in symbols if s.path.endswith('.py') and not project.is_test(s.path)})
    choices = {}                        # TextChoices classes of the unit, whatever their module
    for path in paths:
        choices.update(choice_classes(dc._source(project, path)))
    for path in paths:
        for r in declared_rules(path, dc._source(project, path), lambda name: choices.get(name, [])):
            owner = '%s::%s' % (path, r['owner'])
            anchor = owner if owner in keys else '%s::%s' % (path, r['model'])
            subject = ('`%s` records' if r['rule'] == 'unique' else 'a `%s`') % r['model']
            out.append(dc.fact('constraint', unit, anchor, subject=subject, model=r['model'], fields=r['fields'],
                               rule=r['rule'], detail=r.get('detail'), message=r.get('message'),
                               discriminator='%s.%s.%s' % (r['model'], ','.join(r['fields']),
                                                           r.get('detail', '')[:40])))
    return out


# ---------------------------------------------------------------------------
# tests linked to what they exercise (profiles.django.007)
# ---------------------------------------------------------------------------

VERBS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')


def _strip_prefix(rx, url):
    """`/api/v1.0/documents/` -> `/documents/` with the pack's API prefix pattern."""
    m = rx.match(url) if rx is not None else None
    return '/' + url[m.end():] if m and m.end() > 1 else url


def route_path(uri, spec):
    """The path of a route as front-end requests are matched against it: without the
    versioned API prefix (`http_links: strip:` of the pack) (profiles.django.006)."""
    return _strip_prefix(re.compile(spec['strip']) if spec.get('strip') else None, uri)


def request_paths(strings, spec):
    """The paths a front-end function requests, read from its strings: relative ones the
    client puts under its API prefix (`documents/${docId}/accesses/`, `${API}/documents/`),
    absolute ones and full URLs; values as `X`, the query and the API prefix removed
    (profiles.django.006)."""
    strip = re.compile(spec['strip']) if spec.get('strip') else None
    out = []
    for u in strings:
        u = re.sub(r'^\$\{[^}]*\}', '', re.sub(r'^\w+://[^/]+', '', u))
        u = re.sub(r'\$\{[^}]*\}', 'X', u).split('?')[0]
        if not u.startswith('/') and '/' in u and re.fullmatch(r'[\w.\-/]+', u):
            u = '/' + u
        if u.startswith('/'):
            out.append(_strip_prefix(strip, u))
    return out


def _url_rx(url, strip):
    """(regex, fragment) a test URL gives: `{X}`, `${x}` and `*` as one segment, `**` as
    anything; a path fragment (`/accesses/`) also matches the routes it ends."""
    url = re.sub(r'^\w+://[^/]+', '', url.strip()).split('?')[0]
    if not url.startswith(('/', '*')):
        return None, None
    url = re.sub(r'\$\{[^}]*\}|\{[^}]*\}', '\0', url)
    if url.startswith('/'):
        url = _strip_prefix(strip, url)
    pat, i = '', 0
    while i < len(url):
        if url.startswith('**', i):
            pat, i = pat + '.*', i + 2
            continue
        pat += {'*': '[^/]*', '\0': '[^/]+'}.get(url[i], re.escape(url[i]))
        i += 1
    fragment = url if re.fullmatch(r'/[\w.-]+(?:/[\w.-]+)*/', url) else None
    return re.compile(pat.rstrip('/') + '/?'), fragment


def exercises(project, symbols, pack):
    """{test key: [route and function keys]}: the routes a test requests (its URLs and
    HTTP verbs, against the route paths) and the project functions it calls by a name
    no other symbol has."""
    strip = re.compile(pack['http_links']['strip']) if (pack.get('http_links') or {}).get('strip') else None
    routes = []
    for s in symbols:
        info = s.info if isinstance(s.info, dict) else {}
        if s.kind == 'route' and info.get('uri'):
            for uri in info.get('uris') or [info['uri']]:
                sample = _strip_prefix(strip, re.sub(r'\{[^}]*\}', 'X', uri))
                for verb in info.get('verbs') or [info.get('verb', '')]:
                    routes.append((verb.upper(), sample, s.key))
    names = collections.defaultdict(set)
    for s in symbols:
        if s.kind in ('function', 'method', 'class', 'component', 'ui_action', 'route') \
                and not project.is_test(s.path):
            names[s.name.split('.')[-1]].add(s.key)
    out = {}
    for t in symbols:
        if t.kind != 'test':
            continue
        info = t.info if isinstance(t.info, dict) else {}
        strings = info.get('strings') or []
        verbs = set(info.get('http_verbs') or []) | {v for v in VERBS if v in strings}
        hits = []
        for url in list(info.get('urls') or []) + [u for u in strings if '/' in u and ' ' not in u]:
            rx, fragment = _url_rx(url, strip)
            if rx is None:
                continue
            for verb, sample, key in routes:
                if verbs and verb not in verbs and verb != 'ANY':
                    continue
                if (rx.fullmatch(sample) or fragment and sample.endswith(fragment)) and key not in hits:
                    hits.append(key)
        for c in info.get('calls') or []:
            keys = names.get(c)
            if keys and len(keys) == 1 and c not in sl.GENERIC_CALLS and c not in HTTP:
                hits += [k for k in keys if k not in hits]
        out[t.key] = hits
    return out


def graph_exercises(project):
    """The `exercises` index of the graph: each test of the project's units (pytest
    modules of the apps, end-to-end tests of the front end) with the routes and
    functions it exercises (profiles.django.007)."""
    import entries as en
    symbols = []
    for unit in project.all_units():
        symbols += sl.module_symbols(project.code_root, unit)
    return dict(sorted(exercises(project, symbols, en.load_pack('django')).items()))


# ---------------------------------------------------------------------------
# extraction requests by API resource (profiles.django.008)
# ---------------------------------------------------------------------------

def resource_groups(analyzer, data):
    """{resource: {'paths', 'keys', 'whole'}}: per API resource, the routes of the unit
    serving it, the other methods of their views, their serializers and permission
    classes, the models (shown whole) and the front-end functions calling the routes
    with the screens calling those functions."""
    by_key = analyzer.by_key
    routes = collections.OrderedDict()
    for e in data['entries']:
        s = by_key.get(e['key'])
        if s is not None and s.kind == 'route' and isinstance(s.info, dict) and s.info.get('resource'):
            routes.setdefault(s.info['resource'], []).append(s)
    if not routes:
        return {}
    classes = collections.defaultdict(list)
    for s in analyzer.symbols:
        if s.kind == 'class':
            classes[s.name].append(s)
    front = [s for s in analyzer.symbols if s.path.endswith(FRONT_EXT) and not analyzer.project.is_test(s.path)
             and s.kind not in ('class', 'test')]
    targets = {s.key: {r.key for r in analyzer.http_targets(s)} for s in front}
    out = {}
    for res, syms in routes.items():
        keys, paths, whole = {s.key for s in syms}, [], set()
        views = {s.info.get('view') for s in syms if s.info.get('view')}
        owners = set(views)
        for s in syms:
            owners.update(n for n in [s.info.get('serializer')] + list(s.info.get('permissions') or []) if n)
        for name in owners:
            for c in classes.get(re.sub(r'\W.*$', '', name), []):
                keys.add(c.key)
                keys.update(x.key for x in analyzer.by_path.get(c.path, [])
                            if x.name.startswith(c.name + '.') and x.kind != 'route')
                paths.append(c.path)
        for model in {s.info.get('model') for s in syms if s.info.get('model')}:
            for c in classes.get(model, []):
                whole.add(c.key)
                paths.append(c.path)
        called = {k for k, hit in targets.items() if hit & {s.key for s in syms}}
        callers = {s.key for s in front if s.key not in called
                   and any(c.key in called for c in analyzer.callees(s))}
        for k in sorted(called | callers):
            keys.add(k)
            paths.append(by_key[k].path)
        paths = [s.path for s in syms] + paths
        out[res] = {'paths': list(dict.fromkeys(paths)), 'keys': keys, 'whole': whole}
    return out


# ---------------------------------------------------------------------------
# extraction requests of a front end by feature folder (profiles.django.013)
# ---------------------------------------------------------------------------

# folders holding the features of a front end, and the folders of one feature
# sorted by the role of their files (a feature may hold sub-features: docs/doc-share,
# each its own feature, profiles.django.014); a role folder may be named in the singular
FEATURE_ROOTS = ('features', 'feature')
ROLE_DIRS = {'components', 'component', 'hooks', 'hook', 'api', 'apis', 'services', 'service', 'client', 'utils',
             'util', 'helpers', 'helper', 'lib', 'stores', 'store', 'types', 'type', 'context', 'contexts', 'views',
             'view', 'pages', 'page', 'screens', 'screen', 'assets', 'styles', 'constants', 'config', 'i18n',
             'locales', 'icons', 'mocks', '__mocks__', 'tests', '__tests__'}


def feature_of(rel):
    """The feature folder of a front-end file (`src/features/docs/doc-share` for
    `src/features/docs/doc-share/api/useCreateDocAccess.ts`): under a `features`
    folder, down to the folder whose next one sorts files by role (components,
    hooks, api...) or holds the file itself; None outside a features folder."""
    parts = rel.replace(os.sep, '/').split('/')
    roots = [i for i, p in enumerate(parts[:-1]) if p in FEATURE_ROOTS]
    if not roots:
        return None
    i = roots[-1] + 1
    if i >= len(parts) - 1:
        return None                     # a file of the features folder itself
    while i + 1 < len(parts) - 1 and parts[i + 1] not in ROLE_DIRS:
        i += 1
    return '/'.join(parts[:i + 1])


def _feature_names(folders):
    """{folder: request name}: the feature folder's own name (doc_share), its
    parents joined when two features share it."""
    names = collections.Counter(_snake(f.rsplit('/', 1)[-1]) for f in folders)
    out = {}
    for folder in folders:
        name = _snake(folder.rsplit('/', 1)[-1])
        if names[name] > 1:
            parts = folder.split('/')
            start = max(i for i, x in enumerate(parts) if x in FEATURE_ROOTS) + 1
            name = '_'.join(_snake(x) for x in parts[start:])
        out[folder] = name or 'feature'
    return out


def _parents(folder):
    """The folders around a feature folder, the nearest first, down to the first
    one under the features folder."""
    parts = folder.split('/')
    root = max(i for i, x in enumerate(parts) if x in FEATURE_ROOTS)
    return ['/'.join(parts[:k]) for k in range(len(parts) - 1, root + 1, -1)]


def feature_groups(paths, written=()):
    """{request name: paths}: the front-end files under a features folder, one
    group per feature folder, holding its screens, hooks and client calls
    (profiles.django.013). A folder holding its files directly, without kind
    folders, inside a feature sorting its own by kind, is a helper of that
    feature: its files join the feature's request (profiles.django.017). A
    request whose key is in `written` (capabilities already written) keeps
    its name and, for a helper folder, its own request (profiles.django.016)."""
    by_folder = collections.OrderedDict()
    for p in sorted(paths):
        folder = feature_of(p) if p.endswith(FRONT_EXT) else None
        if folder:
            by_folder.setdefault(folder, []).append(p)
    former = _feature_names(by_folder)
    by_kind = {f for f, files in by_folder.items()
               if any(p[len(f) + 1:].split('/', 1)[0] in ROLE_DIRS for p in files)}
    merged = collections.OrderedDict()
    for folder, files in by_folder.items():
        target = folder
        if folder not in by_kind and former[folder] not in written:
            target = next((a for a in _parents(folder) if a in by_kind), folder)
        merged.setdefault(target, []).extend(files)
    names = _feature_names(merged)
    out = collections.OrderedDict()
    for folder, files in merged.items():
        name = former[folder] if former[folder] in written else names[folder]
        out[name] = sorted(out.get(name, []) + files)
    return out


# ---------------------------------------------------------------------------
# a capability written per file folded into its feature (profiles.django.018)
# ---------------------------------------------------------------------------

def feature_cap(project, unit, files, groups=None):
    """The key of the feature request holding `files` among the front-end files
    of the unit, named as an extraction names it; None when they sit in no
    feature folder or in several."""
    if groups is None:
        groups = feature_groups(project.unit_files(unit), written_caps(project, unit))
    names = {cap_key(n) for n, paths in groups.items() if set(paths) & set(files)}
    return names.pop() if len(names) == 1 else None


def fold_proposals(project, unit, written=None):
    """{capability: feature}: the capabilities of a unit already written for
    files of one feature folder without being that feature's, each with the
    feature `fold` would take it into (profiles.django.020)."""
    written = written_caps(project, unit) if written is None else written
    groups = feature_groups(project.unit_files(unit), written)
    out = collections.OrderedDict()
    for cap in sorted(written):
        into = feature_cap(project, unit, written[cap], groups)
        if into and into != cap:
            out[cap] = into
    return out


def _moved_block(block, old, new):
    """The lines of a requirement under its new id, the former kept on its
    `- Replaces:` line (added after the statement, or extended)."""
    lines = list(block)
    at = next(i for i, line in enumerate(lines) if '`%s`' % old in line)
    lines[at] = lines[at].replace('`%s`' % old, '`%s`' % new, 1)
    for i, line in enumerate(lines):
        if sl.REPLACES_RE.match(line):
            lines[i] = '%s, `%s`' % (line.rstrip(), old)
            return lines
    mark = '- Replaces: `%s`' % old
    pos = next((i for i in range(at + 1, len(lines)) if lines[i].startswith(('- ', '#### '))), None)
    if pos is None:
        return lines + ['', mark]
    return lines[:pos] + ([mark, ''] if lines[pos].startswith('#### ') else [mark]) + lines[pos:]


def _append_requirements(text, blocks):
    """`text` with `blocks` at the end of its `## Requirements` section."""
    lines = text.rstrip('\n').split('\n')
    at = next((i for i, line in enumerate(lines) if line.strip() == '## Requirements'), None)
    if at is None:
        lines += ['', '## Requirements']
        at = len(lines) - 1
    stop = next((i for i in range(at + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    end = stop
    while end - 1 > at and not lines[end - 1].strip():
        end -= 1
    added = []
    for block in blocks:
        added += [''] + block
    lines[end:stop] = added + ([''] if stop < len(lines) else [])
    return '\n'.join(lines) + '\n'


def _renamed(text, ids):
    """`text` with each id of `ids` ({former: new}) replaced, a list written on
    one line (`capabilities: [...]`) holding each id once."""
    out = []
    for line in text.split('\n'):
        new = line
        for old, rid in ids.items():
            new = re.sub(r'(?<![\w.])%s(?!\w)' % re.escape(old), rid, new)
        listed = re.match(r'^(\s*[\w-]+:\s*)\[(.*)\](\s*)$', new)
        if new != line and listed:
            items = list(dict.fromkeys(x.strip() for x in listed.group(2).split(',') if x.strip()))
            new = '%s[%s]%s' % (listed.group(1), ', '.join(items), listed.group(3))
        out.append(new)
    return '\n'.join(out)


def _write(path, text):
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def fold(project, unit, cap, into=None):
    """Fold the capability `cap` of a unit, written for one file, into the
    capability of the feature around that file (or `into`): its requirements
    appended there, renumbered, each keeping its former id on a `- Replaces:`
    line; the validations, journeys, products and specs citing the former ids
    follow them; its folder, its request and its answer are removed (git keeps
    them). Returns ({former id: new id}, files changed, files removed)
    (profiles.django.018). Without `into`, the feature `fold_proposals` proposes
    for it, read on the same files (profiles.django.021)."""
    import shutil
    import delegate
    source = os.path.join(cap_dir(project, unit, cap), 'spec.md')
    if not os.path.exists(source):
        raise ValueError('cap.%s.%s: no spec.md written' % (unit, cap))
    reqs = [r for r in sl.parse_spec(source) if r['id']]
    files = {a.split('::')[0] for r in reqs for a in r['code'] + r['tests']}
    if into:
        into = cap_key(into)
    else:
        into = fold_proposals(project, unit).get(cap) or feature_cap(project, unit, files)
    if not into:
        raise ValueError('cap.%s.%s: its files are in no feature folder, or in several: name the '
                         'capability to fold it into (--into)' % (unit, cap))
    if into == cap:
        raise ValueError('cap.%s.%s is already the capability of its feature' % (unit, cap))
    target = os.path.join(cap_dir(project, unit, into), 'spec.md')
    if not os.path.exists(target):
        raise ValueError('cap.%s.%s: no spec.md written: extract the feature first' % (unit, into))
    lines, text = _read(source).split('\n'), _read(target)
    prefix = '%s.%s.' % (unit, into)
    used = [int(m.group(1)[len(prefix):]) for m in sl.ID_RE.finditer(text) if m.group(1).startswith(prefix)]
    ids, blocks = {}, []
    for n, req in enumerate(reqs, start=max(used, default=0) + 1):
        ids[req['id']] = '%s%03d' % (prefix, n)
        block = lines[req['start'] - 1:req['end']]
        while block and not block[-1].strip():
            block.pop()
        blocks.append(_moved_block(block, req['id'], ids[req['id']]))
    _write(target, _append_requirements(text, blocks))
    changed = [target]
    folder = os.path.dirname(source)
    design = os.path.join(folder, 'design.md')
    body = re.sub(r'\A\s*# .*\n', '', sl.split_front_matter(_read(design))[1]).strip() \
        if os.path.exists(design) else ''
    if body:
        path = os.path.join(os.path.dirname(target), 'design.md')
        before = _read(path).rstrip('\n') + '\n\n' if os.path.exists(path) else ''
        _write(path, '%s## Folded from cap.%s.%s\n\n%s\n' % (before, unit, cap, _renamed(body, ids)))
        changed.append(path)
    # who cites the former ids: validations, journeys, products, the other specs
    renames = dict(ids, **{'cap.%s.%s' % (unit, cap): 'cap.%s.%s' % (unit, into)})
    others = []
    for sub, ends in (('validations', ('.yml', '.yaml')), ('journeys', ('.md',)), ('products', ('.md',))):
        base = project.openspec(sub)
        others += [os.path.join(base, n) for n in sorted(os.listdir(base)) if n.endswith(ends)] \
            if os.path.isdir(base) else []
    for dirpath, _dirs, names in os.walk(project.openspec('specs')):
        if os.path.commonpath([dirpath, folder]) != folder and '_bundle' not in dirpath.split(os.sep):
            others += [os.path.join(dirpath, n) for n in sorted(names) if n in ('spec.md', 'design.md')]
    for path in others:
        before = _read(path)
        after = before if path == target else _renamed(before, renames)
        if after != before:
            _write(path, after)
            if path not in changed:
                changed.append(path)
    # what would make an extraction write it again on its own
    removed = [folder]
    shutil.rmtree(folder)
    bundle = project.openspec('specs', unit, '_bundle')
    removed += [os.path.join(bundle, cap + ext) for ext in ('.md', '.map.json')
                if os.path.exists(os.path.join(bundle, cap + ext))]
    for kind in (0, 1):             # the delegated request and its answer
        where = os.path.dirname(delegate.request_paths(project, 'extract-' + unit, cap, 'yml')[kind])
        for name in sorted(os.listdir(where)) if os.path.isdir(where) else []:
            if cap_key(os.path.splitext(name)[0]) == cap:
                removed.append(os.path.join(where, name))
    for path in removed[1:]:
        os.remove(path)
    return ids, changed, removed


def main_fold(argv=None):
    """diloom fold <unit> <capability> [--into CAP]"""
    import argparse
    parser = argparse.ArgumentParser(
        prog='diloom fold', description='fold a capability written for one file into the capability of its '
                                        'feature: requirements renumbered, former ids kept as replaced')
    parser.add_argument('unit')
    parser.add_argument('capability', help='its key (icon) or id (cap.frontend.icon)')
    parser.add_argument('--into', help='the capability to fold it into (default: the one of its feature)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    cap = cap_key(args.capability.split('.')[-1])
    into = cap_key(args.into.split('.')[-1]) if args.into else None
    try:
        ids, changed, removed = fold(project, args.unit, cap, into)
    except ValueError as exc:
        print(exc)
        return 1
    for old, new in ids.items():
        print('%s -> %s' % (old, new))
    for path in changed:
        print('%s: changed' % sl.relpath(path, project.spec_root))
    for path in removed:
        print('%s: removed' % sl.relpath(path, project.spec_root))
    print('then: diloom graph')
    return 0
