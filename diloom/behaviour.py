#!/usr/bin/env python3
"""diloom diff: what a change does to the product, in behaviours, not in lines.

    diloom diff [BASE[..HEAD]] [--repo CODE] [--markdown | --json] [--output FILE]
                [--comment] [--fail-on-opened]
    diloom diff --accept ROUTE --reason WHY     this alert is meant (--withdraw: it is not, after all)

Without a revision, the working copy (new files included) is compared with the
point where the branch left the default branch: what the agent just changed.
With BASE, the working copy is compared with it; with BASE..HEAD, two revisions.

Listed: the routes that lost every guard, whose guards changed, that gained a
first one, that are new, that are gone; then the declared rules added, dropped
or reworded. Frameworks: FastAPI, Flask, Django (REST framework included),
Laravel, Next.js, Odoo, several of them in one repository included. No
configuration, no specs, no model; the code read is never run.

Both sides are read by the same readers, so what they cannot see is mostly the
same on both sides and cancels out. Checks written inside a handler are not
read: a guard changed is a question for the reviewer, never a verdict.
"""
import argparse
import ast
import collections
import gc
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accepted  # noqa: E402
import behaviour_spring  # noqa: E402
import languages  # noqa: E402
import spec_lib as sl  # noqa: E402

MARKER = '<!-- diloom-diff -->'
HOME = 'https://pypi.org/project/diloom/'
READ = ('.py', '.php', '.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.mts', '.cts', '.xml', '.csv')
MANIFESTS = ('pyproject.toml', 'requirements.txt', 'requirements.in', 'setup.cfg', 'Pipfile', 'composer.json',
             'package.json')
SKIP = {'node_modules', '.venv', 'venv', 'vendor', 'dist', '.git', '__pycache__', 'site-packages', '.next',
        'tests', 'test', '__tests__', 'e2e', 'docs', 'examples', 'docs_src'}
MAX_BYTES = 1000000
FRAMEWORKS = {'fastapi': 'FastAPI/Flask', 'django': 'Django', 'laravel': 'Laravel', 'nextjs': 'Next.js',
              'odoo': 'Odoo', 'spring': 'Spring'}

# What says who may call: anything else a route depends on (a database session,
# a locale, a rate limit) is not a guard (review.behaviour.002).
GUARD_RE = re.compile(r'(?i)auth|user|admin|perm|role|\bcan\b|can:|login|logged|signed|verif|token|owner|access'
                      r'|scope|secret|api_?key|sanctum|protect|policy|allow|requir|check|ensure|csrf|member|staff'
                      r'|clerk|jwt|get(?:Server)?Session|acl|abilit|subscri|licen|(?<!con)current_|deny|forbid|restrict')
NOT_GUARD_RE = re.compile(r'(?i)^(?:throttle(?:_classes)?\b|no_type_check$|(?:alt_)?arguments\b|web$|api$|bindings$|get_(?:async_|db_)?(?:session|db)$|get_(?!.*authenticated).*_(?:repo|repository'
                          r'|service|settings|config|session|db|manager|strategy|store|client)$|generate_session$|substitutebindings|\w*session_scope\b|.*_factory$'
                          # the documentation of a route, its verbs, its cookies: they name rights without asking for any
                          r'|(?:api_)?(?:response|doc|expect|param)\b|\w+_(?:docs?|schema|responses?)\b|marshal|swag_from|extend_schema|swagger_auto_schema|deprecated\b'
                          r'|require_(?:http_methods|GET|POST|safe)\b|\w*csrf\w*|AuthenticateSession$|auth\.session$|EnsureStateful\w*|EnsureFrontendRequests\w*'
                          r'|register_|(?:tuple|list|None)$|login_not_required|\w*exempt\b|\w*rate_?limit|\w*locale|Create\w*Token$|cache|vary_on|never_cache|(?:rate_?|limiter\.)?limit|(?:map|handle|catch)_exceptions?\b|validate_(?:body|query|request|params)\w*\b|atomic|transaction|(?:permission|authentication)_classes\b|api_view|route\b|expose\b)')


class Unreadable(Exception):
    """What was asked cannot be compared: said to the developer, not a crash."""


# ---------------------------------------------------------------------------
# the two trees
# ---------------------------------------------------------------------------

def git(repo, *args, data=None):
    res = subprocess.run(['git', '-C', repo] + list(args), input=data, capture_output=True)
    if res.returncode:
        raise Unreadable(res.stderr.decode(errors='replace').strip().split('\n')[0] or 'git %s failed' % args[0])
    return res.stdout


def _wanted(path):
    parts = path.split('/')
    return (path.endswith(READ) and not path.endswith('.d.ts') and not path.endswith('.min.js') or
            path.endswith('.java') or parts[-1] in MANIFESTS + behaviour_spring.BUILD) and not SKIP & set(parts[:-1])


def _put(top, path, data):
    full = os.path.join(top, *path.split('/'))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'wb') as fh:
        fh.write(data)


def files_at(repo, rev):
    """{path: blob id} of the files read at a revision; links and submodules left out."""
    out = {}
    for row in git(repo, 'ls-tree', '-r', '-z', '-l', '--full-tree', rev).decode(errors='surrogateescape').split('\0'):
        if not row:
            continue
        meta, path = row.split('\t', 1)
        mode, kind, sha, size = meta.split()
        if kind != 'blob' or mode == '120000' or not _wanted(path):
            continue
        if not size.isdigit():
            raise Unreadable(f'{path} at {rev} is missing from this partial clone: fetch it, or compare from a full clone')
        if int(size) <= MAX_BYTES:
            out[path] = sha
    return out


def write_tree(repo, rev, top):
    """The files diloom reads, at a revision, written under `top`; {path: blob id}."""
    files = files_at(repo, rev)
    os.makedirs(top, exist_ok=True)
    order = sorted(files)
    raw = git(repo, 'cat-file', '--batch', data=''.join(files[p] + '\n' for p in order).encode())
    at = 0
    for path in order:
        end = raw.index(b'\n', at)
        size = int(raw[at:end].split()[2])
        _put(top, path, raw[end + 1:end + 1 + size])
        at = end + 1 + size + 1
    return files


def copy_tree(repo, top):
    """The same for the working copy, files not yet added included."""
    root = git(repo, 'rev-parse', '--show-toplevel').decode().strip()
    files = {}
    os.makedirs(top, exist_ok=True)
    listed = git(root, 'ls-files', '-z', '-c', '-o', '--exclude-standard').decode(errors='surrogateescape')
    for path in sorted(set(listed.split('\0'))):
        full = os.path.join(root, path)
        if not path or not _wanted(path) or os.path.islink(full) or not os.path.isfile(full) \
                or os.path.getsize(full) > MAX_BYTES:
            continue
        with open(full, 'rb') as fh:
            data = fh.read()
        _put(top, path, data)
        files[path] = data
    return files


def default_base(repo):
    """Where the branch left the default branch; the last commit when it is that branch."""
    import forge
    names = [forge.base_ref(repo)] if hasattr(forge, 'base_ref') else []
    for name in [n for n in names if n] + ['origin/HEAD', 'origin/main', 'origin/master', 'main', 'master']:
        try:
            return git(repo, 'merge-base', name, 'HEAD').decode().strip()
        except Unreadable:
            continue
    return git(repo, 'rev-parse', '--verify', 'HEAD').decode().strip()


# ---------------------------------------------------------------------------
# applications of a repository
# ---------------------------------------------------------------------------

def applications(top):
    """[(folder relative to top, profile)]: a repository may hold several (a Django back end
    in one folder, a Next.js site in another); inside one, only another framework counts."""
    import init_project
    out = []
    for dirpath, dirs, files in os.walk(top):
        rel = sl.relpath(dirpath, top)
        rel = '' if rel == '.' else rel
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith('.'))
        if rel.count('/') >= 3:
            dirs[:] = []
        if set(behaviour_spring.BUILD) & set(files) and 'spring' not in [p for r, p in out if r == '' or rel.startswith(r + '/')] \
                and behaviour_spring.detect(dirpath, _files(dirpath)):
            out.append((rel, 'spring'))         # with its modules
        addons = any(os.path.exists(os.path.join(dirpath, d, '__manifest__.py')) for d in dirs)
        if not addons and not set(MANIFESTS) & set(files) and 'manage.py' not in files:
            continue
        profile = 'odoo' if addons else init_project.detect_profile(dirpath)
        if rel.rsplit('/', 1)[-1] == 'requirements':        # the application is beside its requirements/
            rel, dirpath = rel.rpartition('/')[0], os.path.dirname(dirpath)
        inside = [p for r, p in out if r == '' or rel == r or rel.startswith(r + '/')]
        if profile in FRAMEWORKS and profile not in inside:
            out.append((rel, profile))
        if profile == 'django' and 'fastapi' not in inside and any(
                f.endswith('.py') and re.search(r'\bFastAPI\(', _text(dirpath, f)) for f in _files(dirpath)):
            out.append((rel, 'fastapi'))        # FastAPI in front of Django's models
    return out


def _files(root):
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith('.'))
        for name in sorted(files):
            yield sl.relpath(os.path.join(dirpath, name), root)


def _text(root, rel):
    with open(os.path.join(root, *rel.split('/')), encoding='utf-8', errors='replace') as fh:
        return fh.read()


def _project(root, profile):
    project = sl.Project(root, read_config=False)
    project.profile = profile
    if profile != 'odoo':
        project.units = {'all': ['']}
    sl.PROJECT = project
    return project


def guards_of(names):
    """The guards among what a route depends on, sorted, each once."""
    out = set()
    for name in names:
        name = ' '.join(str(name).split()).strip('\'" ,')
        name = re.sub(r'^(?:[a-z_][a-z0-9_]*\.)+(?=[A-Za-z_]\w*(?:\(|$))', '', name)   # auth_utils.get_user: get_user
        said = re.sub(r'^([\w.-]+:).*', r'\1', name)          # lookup:user, a Laravel middleware and its argument
        if len(said) > 160:         # what a long call says in its arguments is prose, not a right
            said = said.split('(')[0]
        if name and GUARD_RE.search(said) and not NOT_GUARD_RE.search(name):
            out.add(name)
    return sorted(out)


def wraps_of(names, guards):
    """What else a route goes through: a decorator, a dependency or a middleware that may well be
    the guard under a name diloom does not know (`@console_account_admission()`)."""
    out = set()
    for name in names:
        name = ' '.join(str(name).split()).strip('\'" ,')
        name = re.sub(r'^(?:[a-z_][a-z0-9_]*\.)+(?=[A-Za-z_]\w*(?:\(|$))', '', name)
        if name and name not in guards and not NOT_GUARD_RE.search(name):
            out.add(name)
    return sorted(out)


def _join(*parts):
    path = '/'.join(p.strip('/') for p in parts if p and p.strip('/'))
    return '/' + path


# ---------------------------------------------------------------------------
# FastAPI, Flask: decorators, routers and the calls that include them
# ---------------------------------------------------------------------------

def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return '.'.join([node.id] + parts[::-1])
    return ''


def _depends(node, aliases, depth=0):
    """What a parameter, an annotation or a `dependencies=[...]` depends on: the names in
    Depends(...) and Security(...), aliases (`CurrentUser = Annotated[...]`) followed."""
    out = []
    if node is None or depth > 4:
        return out
    for n in ast.walk(node):
        if isinstance(n, ast.Call) and _dotted(n.func).split('.')[-1] in ('Depends', 'Security') and n.args:
            out.append(ast.unparse(n.args[0]))
        elif isinstance(n, ast.Call) and re.search(r'Dep(?:endency)?$', _dotted(n.func)):   # Annotated[User, CurrentUserDependency()]
            out.append(_dotted(n.func))
        elif isinstance(n, (ast.Name, ast.Attribute)) and (n.id if isinstance(n, ast.Name) else n.attr) in aliases:
            name = n.id if isinstance(n, ast.Name) else n.attr          # UserDep, or dependencies.UserDep
            out += _depends(aliases[name], {k: v for k, v in aliases.items() if k != name}, depth + 1)
    return out


def _listed(node, aliases):
    """What a `dependencies=[...]` holds: its Depends(...), and what the project calls instead of it."""
    own = [_dotted(x.func) for x in getattr(node, 'elts', ()) if isinstance(x, ast.Call)
           and not re.search(r'(?:^|\.)(?:Depends|Security)$|Dep(?:endency)?$', _dotted(x.func))]
    return _depends(node, aliases) + [name for name in own if name]


def _constant(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _imports(tree, rel):
    """{local name: dotted module or module.name} of a file, relative imports resolved."""
    package = rel.split('/')[:-1]
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                out[a.asname or a.name.split('.')[0]] = a.name if a.asname else a.name.split('.')[0]
        elif isinstance(n, ast.ImportFrom):
            base = package[:len(package) - n.level + 1] if n.level else []
            module = '.'.join(base + ([n.module] if n.module else []))
            for a in n.names:
                out[a.asname or a.name] = '%s.%s' % (module, a.name) if module else a.name
    return out


INSIDE_RE = re.compile(r'(?i)(?:check|has|have|require|verify|ensure|assert|can|is)_?\w*(?:access|perm|role|admin|owner|allow|scope'
                       r'|auth|token|signature|secret|superuser|staff|login|logged|signed_?in)|authori[sz]e|authenticate(?!d)|HTTP_40[13]|permission_?denied|forbidden|compare_digest')
AWAY_RE = re.compile(r'(?i)^(?:\w*redirect\w*|abort|\w*Gone|\w*NotFound|\w*NotAllowed|Http404)$')


def checks_inside(func):
    """Whether the body of a handler visibly checks its caller: a 401 or 403, a call named so."""
    for n in (n for stmt in func.body for n in ast.walk(stmt)):
        if isinstance(n, ast.Constant) and n.value in (401, 403) and n.value is not True:
            return True
        name = n.attr if isinstance(n, ast.Attribute) else n.id if isinstance(n, ast.Name) else ''
        if name and INSIDE_RE.search(name):
            return True
        if asks_to_sign_in(n):
            return True
    return False


def asks_to_sign_in(node):
    """`if ...: return redirect("/login")`"""
    return isinstance(node, ast.If) and any(
        isinstance(c, ast.Call) and re.search(r'(?i)redirect', _dotted(c.func)) and any(
            re.search(r'(?i)(?:^|\W|_)(?:log|sign)[-_]?in\b', _constant(x) or '') for x in ast.walk(c))
        for s in node.body for c in ast.walk(s))


def turns_away(func, find=None):
    """Whether a handler does nothing but send elsewhere or say that there is nothing here (any more, or yet).
    `find`: the node of a name of the project; a function it calls and that turns away does it as well."""
    def away(e):
        e = e.value if isinstance(e, ast.Await) else e
        name = _dotted(e.func if isinstance(e, ast.Call) else e) if e is not None else ''
        if AWAY_RE.match(name.split('.')[-1]):
            return True
        if not isinstance(e, ast.Call):
            return False
        for a in e.args + [k.value for k in e.keywords]:            # HTTPException(410), Response(status=status.HTTP_501_...)
            said = str(a.value) if isinstance(a, ast.Constant) else _dotted(a)
            if re.search(r'^(?:404|405|410|501)$|HTTP_(?:404|405|410|501)|(?:^|\.)(?:GONE|NOT_IMPLEMENTED|NOT_FOUND)$', said):
                return True
        node = find(name) if find and name else None
        return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not func and turns_away(node)

    ends = []
    for n in ast.walk(func):
        if isinstance(n, (ast.Return, ast.Raise)):
            ends.append(n.value if isinstance(n, ast.Return) else n.exc)
        elif isinstance(n, ast.Expr) and not isinstance(n.value, ast.Constant):
            ends.append(n.value)
        elif isinstance(n, ast.stmt) and n is not func and not isinstance(n, (ast.If, ast.Pass, ast.Expr)):
            return False
    return bool(ends) and all(map(away, ends))


def passes_on(func):
    """The method of something made on the spot that a handler only gives its request to:
    `return get_service().history(request)`; '' for any other handler."""
    body = [s for s in func.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    call = body[0].value if len(body) == 1 and isinstance(body[0], ast.Return) else None
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Call) \
            and any(getattr(a, 'id', '') == 'request' for a in call.args):
        return call.func.attr
    return ''


def called(func):
    """The last name of what a function calls: a guard may be called by hand rather than declared."""
    return sorted({_dotted(n.func).split('.')[-1] for n in ast.walk(func) if isinstance(n, ast.Call)} - {''})


def refuses(func):
    """Whether a function plainly turns someone away: a 401, a 403 or a permission error."""
    for n in ast.walk(func):
        name = n.attr if isinstance(n, ast.Attribute) else n.id if isinstance(n, ast.Name) else ''
        if isinstance(n, ast.Constant) and n.value in (401, 403) or re.search(
                r'(?i)^(?:HTTP_40[13]|permission_?(?:denied|error)|\w*denied$|\w*forbidden|\w*unauthori[sz]ed|not_?authenticated)', name):
            return True
    return False


OPTIONAL_RE = re.compile(r'(?i)(?:^|_)(?:optional|maybe)(?:_|$)|_or_(?:none|anonymous|guest)(?:_|$)')


def lets_in(name, node):
    """Whether a dependency named for who calls lets in the one it does not know: `get_optional_user`, a function that
    may return None and turns nobody away, a scheme made with `auto_error=False`. `node`: what the project defines."""
    if isinstance(node, ast.Call):
        return any(k.arg == 'auto_error' and isinstance(k.value, ast.Constant) and k.value.value is False for k in node.keywords)
    if OPTIONAL_RE.search(name):
        return True
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.returns is None or refuses(node):
        return False
    said = ast.unparse(node.returns)
    return bool(re.match(r'(?:typing\.)?Optional\[', said) or re.search(r'(?:^|\| *)None$', said)) and said != 'None'


def answers_otherwise(node):
    """Whether a function only turns away with a status that is not about who calls: `require_registry`, 503.
    Not a 404: it may hide what belongs to someone else."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or refuses(node):
        return False
    raised = [n.exc for n in ast.walk(node) if isinstance(n, ast.Raise) and n.exc is not None]
    return bool(raised) and all(re.search(r'\b(?:4(?:0[25-9]|[1-9]\d)|5\d\d)\b|HTTP_(?:4(?:0[25-9]|[1-9]\d)|5)', ast.unparse(e)) for e in raised)


ASKS_RE = re.compile(r'_*(?:require|check|verify|ensure|assert|enforce|authori[sz]e|authenticate)(?:_|$)')


def asks_first(func, find):
    """The function of the project, named for asking (`require_operation(caller, ...)`), that every call of a handler
    goes through and that plainly turns someone away: as good as a guard declared. '' when there is none."""
    args, todo = func.args, list(func.body)
    calls = [d for d in args.defaults + args.kw_defaults if d is not None]
    while todo:
        n = todo.pop(0)
        if isinstance(n, (ast.With, ast.AsyncWith, ast.Try)):
            todo = list(n.body) + todo
        elif isinstance(n, (ast.Expr, ast.Assign, ast.AnnAssign)) and n.value is not None:
            calls.append(n.value)
        elif any(isinstance(x, ast.Return) for x in ast.walk(n)):
            break                   # what comes next is not always reached
    for n in calls:
        n = n.value if isinstance(n, ast.Await) else n
        name = _dotted(n.func) if isinstance(n, ast.Call) else ''
        last = name.split('.')[-1]
        node = find(name) if ASKS_RE.match(last) and (STRONG_RE.search(last) or 'caller' in ast.unparse(n)) else None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not func and refuses(node):
            return last
    return ''


def hands_over(func, find):
    """The function of the project a handler calls and that asks for a right itself: its decorators
    do, or it plainly turns someone away. `find`: the node of a dotted name, None outside the project."""
    for n in ast.walk(func):
        name = _dotted(n.func) if isinstance(n, ast.Call) else ''
        node = find(name) if name else None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not func and (
                guards_of(ast.unparse(d) for d in node.decorator_list) or refuses(node)):
            return name
    return ''


class PythonWeb:
    """Routes of the FastAPI and Flask applications of a folder (review.behaviour.003)."""

    VERBS = ('get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'websocket')

    def __init__(self, root):
        self.trees, self.imports, self.aliases, self.classes = {}, {}, {}, collections.defaultdict(list)
        self.providers = collections.defaultdict(dict)   # function name -> {file: what its parameters depend on}
        self.ends = None            # last part of a module -> its files
        self.routers = {}           # (file, name) -> {prefix, deps}
        self.included = collections.defaultdict(list)    # (file, name) -> [(parent key, prefix, deps)]
        for rel in _files(root):
            if not rel.endswith('.py'):
                continue
            try:
                self.trees[rel] = sl.parse_module(_text(root, rel))
            except (SyntaxError, ValueError, RecursionError):
                continue
            self.imports[rel] = _imports(self.trees[rel], rel)
        for rel, tree in self.trees.items():
            for n in tree.body:
                target = n.targets[0] if isinstance(n, ast.Assign) and len(n.targets) == 1 else None
                if isinstance(target, ast.Name) and ('Annotated' in ast.dump(n.value) or isinstance(n.value, ast.Call)
                                                     and _dotted(n.value.func).split('.')[-1] in ('Depends', 'Security')
                                                     or isinstance(n.value, (ast.List, ast.Tuple)) and _depends(n.value, {})):
                    self.aliases[target.id] = n.value
                elif isinstance(n, ast.ClassDef):
                    self.classes[n.name].append(n)
        for rel, tree in self.trees.items():
            for n in tree.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # Depends(rate_limit("search")): what the function it returns depends on
                    given = {getattr(s.value, 'id', '') for s in n.body if isinstance(s, ast.Return)}
                    self.providers[n.name][rel] = self.parameters(n, self.aliases) + [
                        d for s in n.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and s.name in given
                        for d in self.parameters(s, self.aliases)]
        for rel, tree in self.trees.items():
            for n in ast.walk(tree):
                if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, ast.Call):
                    for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                        if isinstance(t, ast.Name):
                            self.router(rel, t.id, n.value)
        hooks = []
        for rel, tree in self.trees.items():
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.args \
                        and n.func.attr in ('include_router', 'register_blueprint', 'mount'):
                    self.include(rel, n, n.func.value, n.args)
                elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'include_router' \
                        and len(n.args) > 1:         # the project's own include_router(app, router, ...)
                    self.include(rel, n, n.args[0], n.args[1:])
                elif isinstance(n, ast.For):
                    self.include_each(rel, tree, n)
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.decorator_list:
                    hooks.append((rel, n))           # at the top of a file, or inside create_app()
        for rel, func in hooks:
            self.before(rel, func)
        self.around = sorted({name for rel, tree in self.trees.items() if not sl.PROJECT.is_test(rel) for name in self.everywhere(rel, tree)})

    def everywhere(self, rel, tree):
        """What the application puts before all its routes and that turns someone away: a middleware (`add_middleware(TokenAuth)`,
        `@app.middleware("http")`), a function given to `before_request(...)`. Which routes it lets through is in its code."""
        def asks(node):
            return isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and refuses(node)
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if any(isinstance(d, ast.Call) and _dotted(d.func).endswith('.middleware') for d in n.decorator_list) and asks(n):
                    yield n.name
            elif isinstance(n, ast.Call) and n.args:
                by = n.func.func if isinstance(n.func, ast.Call) else n.func        # app.middleware("http")(check)
                if isinstance(by, ast.Attribute) and by.attr in (('middleware',) if by is not n.func else ('add_middleware', 'before_request')):
                    name = _dotted(n.args[0])
                    if name and asks(self.view(rel, name)[1]):
                        yield name.split('.')[-1]

    def unread(self, func, aliases):
        """The parameters of a handler given by a name diloom cannot follow and that may well be a guard."""
        args, out = func.args, []
        named = args.posonlyargs + args.args
        given = dict(zip([a.arg for a in named[len(named) - len(args.defaults):]], args.defaults))
        given.update((a.arg, d) for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None)
        for a in named + args.kwonlyargs:
            by = given.get(a.arg, a.annotation)
            name = _dotted(by).split('.')[-1] if by is not None else ''
            if name and name not in aliases and name not in self.classes and (
                    a.arg in given and re.search(r'(?i)dep(?:s|end\w*)?$', name) or guards_of([name])):
                out.append(name)
        return out

    @staticmethod
    def parameters(func, aliases):
        args, out = func.args, []
        for a in args.posonlyargs + args.args + args.kwonlyargs:
            out += _depends(a.annotation, aliases)
        for default in args.defaults + [d for d in args.kw_defaults if d is not None]:
            out += _depends(default, aliases)
        return out

    def provider(self, rel, dep):
        """What the function a dependency names depends on: the one of the same file, the imported
        one, else the only one of that name; None when it cannot be told."""
        dotted = re.split(r'[^\w.]', dep)[0]
        name = dotted.split('.')[-1]
        places = self.providers.get(name) or {}
        if rel in places:
            return rel, places[rel]
        imported = self.imports.get(rel, {}).get(dotted.split('.')[0])
        if imported:
            module = imported if '.' in dotted else imported.rpartition('.')[0]
            file = self.module(module, rel) if module else None
            if file in places:
                return file, places[file]
        return next(iter(places.items())) if len(places) == 1 else None

    def guards(self, rel, deps, depth=0, soft=None):
        """The guards among dependencies; one that is none itself (`get_flow`) stands for those it
        depends on in turn. `soft` receives those that let in the one they do not know."""
        out = set()
        for dep in deps:
            own = guards_of([dep])
            name = re.split(r'[^\w.]', dep)[0] if own else ''
            node = self.defined(rel, name) if name else None
            if own and not STRONG_RE.search(name) and not WEAK_RE.search(name) and answers_otherwise(node) \
                    and not hands_over(node, lambda n: self.view(rel, n)[1]):
                own = []
            elif own and soft is not None and lets_in(name.split('.')[-1], node):
                soft.update(own)
            found = None if own or depth > 4 else self.provider(rel, dep)
            out |= set(self.guards(found[0], found[1], depth + 1, soft)) if found else set(own)
        return sorted(out)

    def router(self, rel, name, call):
        kind = _dotted(call.func).split('.')[-1]
        if not re.search(r'(?:Router\w*|Blueprint|FastAPI|Flask|Starlette|Namespace)$', kind):
            return
        kw = {k.arg: k.value for k in call.keywords}
        prefix = _constant(kw.get('prefix')) or _constant(kw.get('url_prefix')) or ''
        self.routers[(rel, name)] = {'prefix': prefix, 'deps': _listed(kw.get('dependencies'), self.aliases)}

    def before(self, rel, func):
        """Flask's `@bp.before_request`: what the function asks for, it asks for before every route of `bp`, and
        `@bp.before_app_request` before every route of the application `bp` is registered on."""
        hooks = {id(d): d for d in func.decorator_list
                 if isinstance(d, ast.Attribute) and d.attr in ('before_request', 'before_app_request')}
        if not hooks:
            return
        others = [ast.unparse(d) for d in func.decorator_list if id(d) not in hooks]
        refused = refuses(func) or any(map(asks_to_sign_in, ast.walk(func)))
        asks = guards_of(others) or (guards_of([func.name]) or ['%s (before_request)' % func.name] if refused else [])
        for hook in hooks.values() if asks else ():
            key = self.resolve(rel, hook.value)
            keys = [key] if hook.attr == 'before_request' else [parent for parent, _prefix, _deps in self.included.get(key, ())]
            for k in keys:
                if k in self.routers:
                    self.routers[k]['deps'] = self.routers[k]['deps'] + asks

    def module(self, dotted, near):
        """The file of a dotted module: the one whose path ends with it, nearest first."""
        tail = dotted.replace('.', '/')
        if self.ends is None:
            self.ends = collections.defaultdict(list)
            for r in self.trees:
                name = r[:-len('/__init__.py')] if r.endswith('/__init__.py') else r[:-3]
                self.ends[name.rsplit('/', 1)[-1]].append(r)
        found = [r for r in self.ends.get(tail.rsplit('/', 1)[-1], ()) if r in (tail + '.py', tail + '/__init__.py')
                 or r.endswith(('/' + tail + '.py', '/' + tail + '/__init__.py'))]
        return min(found, key=lambda r: (-len(os.path.commonprefix([r, near])), len(r), r)) if found else None

    def resolve(self, rel, node, depth=0):
        """(file, name) of the router an expression names, through the imports."""
        dotted = _dotted(node) if not isinstance(node, str) else node
        if not dotted or depth > 5:
            return None
        if (rel, dotted) in self.routers:
            return rel, dotted
        head, _, rest = dotted.partition('.')
        if head not in self.imports.get(rel, {}):
            return None
        full = self.imports[rel][head] + ('.' + rest if rest else '')
        module, _, name = full.rpartition('.')
        file = self.module(module, rel) if module else None
        return self.resolve(file, name, depth + 1) if file and file != rel else None

    def include(self, rel, call, into, args):
        kw = {k.arg: k.value for k in call.keywords}
        prefix = _constant(kw.get('prefix')) or _constant(kw.get('url_prefix')) or ''
        node = args[0]
        if getattr(call.func, 'attr', '') == 'mount':               # app.mount("/ollama", ollama_app)
            prefix, node = _constant(node) or '', args[1] if len(args) > 1 else kw.get('app')
        child = self.resolve(rel, node) if node is not None else None
        if not child:
            return
        parent = self.resolve(rel, into)
        entry = (parent, prefix, _listed(kw.get('dependencies'), self.aliases))
        if parent != child and entry not in self.included[child]:
            self.included[child].append(entry)

    def include_each(self, rel, tree, loop):
        """`for module in (orders, cards): app.register_blueprint(module.bp)`, the list written there or named in the file."""
        target, listed = getattr(loop.target, 'id', ''), loop.iter
        calls = [n for stmt in loop.body for n in ast.walk(stmt) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.args and n.func.attr in ('include_router', 'register_blueprint') and _dotted(n.args[0]).split('.')[0] == target]
        if calls and isinstance(listed, ast.Name):
            listed = next((n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and len(n.targets) == 1
                           and getattr(n.targets[0], 'id', '') == listed.id), None)
        for call in calls if isinstance(listed, (ast.Tuple, ast.List, ast.Set)) else ():
            for one in filter(None, map(_dotted, listed.elts)):
                self.include(rel, call, call.func.value, [one + _dotted(call.args[0])[len(target):]])

    def mounts(self, key, seen=()):
        """[(prefix, deps)] a router is reachable under: its own, then those of its includes."""
        own = self.routers.get(key, {'prefix': '', 'deps': []})
        if key in seen or not self.included.get(key):
            return [(own['prefix'], own['deps'])]
        out = []
        for parent, prefix, deps in self.included[key]:
            for above, more in (self.mounts(parent, seen + (key,)) if parent else [('', [])]):
                out.append((_join(above, prefix, own['prefix']), more + deps + own['deps']))
        return out[:8]

    def class_deps(self, node, seen=()):
        out = []
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign):
                out += _depends(stmt.annotation, self.aliases) + _depends(stmt.value, self.aliases)
            elif isinstance(stmt, ast.Assign):
                out += _depends(stmt.value, self.aliases)
        for base in node.bases:
            name = _dotted(base).split('.')[-1]
            if name not in seen and len(self.classes.get(name, ())) == 1:
                out += self.class_deps(self.classes[name][0], seen + (name,))
        return out

    def routes(self):
        import behaviour_answers
        self.answers = behaviour_answers.Answers(self)
        silent = []
        for rel, tree in self.trees.items():
            found = [*self.visit(rel, tree.body, [], self.aliases), *self.resources(rel, tree), *self.rules(rel, tree)]
            if not found and not sl.PROJECT.is_test(rel) and self.declares(rel, tree):
                silent.append(rel)
            yield from found
        sl.PROJECT.unreached = silent

    def declares(self, rel, tree):
        """Whether a file seems to declare routes: it makes a router and gives paths (`"/x"`) to calls on it or beside it."""
        if not any(file == rel for file, _name in self.routers):
            return False
        served = {'include_router', 'register_blueprint', 'mount'}
        return any(isinstance(n, ast.Call) and _dotted(n.func).split('.')[-1] not in served
                   and not re.search(r'(?:Router|Blueprint|FastAPI|Flask|Starlette|Namespace)$', _dotted(n.func))
                   and re.search(r'(?i)route|register|(?:^|\.)(?:get|post|put|patch|delete)$|^(?:get|post|put|patch|delete)$', _dotted(n.func))
                   and any(re.match(r'/[\w{<-]', _constant(x) or '') for a in list(n.args) + [k.value for k in n.keywords]
                           for x in (getattr(a, 'elts', None) or [a])) for n in ast.walk(tree))

    def rules(self, rel, tree):
        """Flask's `add_url_rule("/x", "name", view_func=X.as_view("name"), methods=["POST"])`."""
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'add_url_rule'
                    and n.args and _constant(n.args[0]) is not None):
                continue
            kw = {k.arg: k.value for k in n.keywords}
            view, through = kw.get('view_func') or (n.args[2] if len(n.args) > 2 else None), []
            if view is None:                                       # an address only built, never served
                continue
            while isinstance(view, ast.Call) and view.args and _dotted(view.func).split('.')[-1] != 'as_view':
                through.append(ast.unparse(view.func))             # login_required(X.as_view("x"))
                view = view.args[0]
            if isinstance(view, ast.Call):
                view = getattr(view.func, 'value', view)
            file, node = self.view(rel, _dotted(view))
            if node is None:
                continue
            verbs = [v.upper() for v in map(_constant, getattr(kw.get('methods'), 'elts', [])) if v]
            if isinstance(node, ast.ClassDef):
                found = [(verb.upper(), func, '%s.%s' % (node.name, verb), others + through)
                         for verb, func, others in self.handlers(node) if not verbs or verb.upper() in verbs]
                if not found:           # a request class of the project's own: its parents say what it asks for
                    names = self.ancestors(node)
                    found = [(verb, node, node.name, guards_of(names) + through) for verb in verbs or ['GET']]
            else:
                others = [ast.unparse(d) for d in node.decorator_list]
                found = [(verb, node, node.name, others + through) for verb in verbs or ['GET']]
            key = self.resolve(rel, n.func.value)
            for prefix, above in (self.mounts(key) if key else [('', [])]):
                for verb, func, handler, others in found:
                    guards = self.guards(file, above + others)
                    yield {'verb': verb, 'path': _join(prefix, _constant(n.args[0])), 'file': file, 'line': func.lineno,
                           'handler': handler, 'guards': guards, 'wraps': wraps_of(above + others, guards),
                           'inside': checks_inside(func)}

    def ancestors(self, node, seen=None):
        """The names of every class a class extends, mixins included, as far as their name says which."""
        seen = {} if seen is None else seen
        for base in node.bases:
            name = _dotted(base).split('.')[-1]
            if name and name not in seen:
                seen[name] = True
                if len(self.classes.get(name, ())) == 1:
                    self.ancestors(self.classes[name][0], seen)
        return list(seen)

    def view(self, rel, dotted):
        """(file, node) of the function or class a rule serves: this file's, else the imported one."""
        name = dotted.split('.')[-1]
        head, _, rest = dotted.partition('.')
        full = self.imports.get(rel, {}).get(head)
        places = [rel]
        if full:
            module = '.'.join(([full] + rest.split('.') if rest else full.split('.'))[:-1])
            places.insert(0, self.module(module, rel) if module else None)
        for place in places:
            for node in self.trees[place].body if place in self.trees else ():
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                    return place, node
        return rel, None

    def defined(self, rel, dotted):
        """What a name of a file is in the project: the function or class, or the call it is given
        (`scheme = HTTPBearer(auto_error=False)`); None outside the project."""
        file, node = self.view(rel, dotted)
        if node is not None:
            return node
        name, full = dotted.split('.')[-1], self.imports.get(rel, {}).get(dotted.split('.')[0])
        module = (full if '.' in dotted else full.rpartition('.')[0]) if full else ''
        for place in (rel, self.module(module, rel) if module else None):
            for n in self.trees[place].body if place in self.trees else ():
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and getattr(n.targets[0], 'id', '') == name:
                    return n.value
        return None

    def resources(self, rel, tree):
        """Class views of Flask-RESTful and flask-restx (`@ns.route("/x") class X(Resource)`,
        `api.add_resource(X, "/x")`) and of Flask-AppBuilder (`@expose("/x")` on a method)."""
        def called(node, urls, prefix):
            for verb, func, others in self.handlers(node):
                for url in urls:
                    yield {'verb': verb.upper(), 'path': _join(prefix, url), 'file': rel, 'line': func.lineno,
                           'handler': '%s.%s' % (node.name, verb), 'guards': guards_of(others),
                           'wraps': wraps_of(others, guards_of(others)),
                           'inside': checks_inside(func)}
        local = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        for n in local.values():
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and _dotted(d.func).endswith('.route'):
                    urls = [u for u in map(_constant, d.args) if u]
                    yield from called(n, urls, self.namespace(rel, _dotted(d.func).rpartition('.')[0]))
            yield from self.exposed(rel, n)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and len(n.args) > 1 \
                    and re.match(r'add_\w*resource$', n.func.attr):
                name = _dotted(n.args[0]).split('.')[-1]
                view = local.get(name) or (self.classes[name][0] if len(self.classes.get(name, ())) == 1 else None)
                if view is not None:
                    yield from called(view, [u for u in map(_constant, n.args[1:]) if u], '')

    def exposed(self, rel, node):
        for func in node.body:
            for d in getattr(func, 'decorator_list', ()):
                if not (isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) and isinstance(d, ast.Call)
                        and _dotted(d.func).split('.')[-1] == 'expose' and d.args and _constant(d.args[0])):
                    continue
                named = {t.id: _constant(stmt.value) for cls in reversed(self.chain(node)) for stmt in cls.body
                         if isinstance(stmt, ast.Assign) for t in stmt.targets if isinstance(t, ast.Name)}
                base = named.get('route_base') or ('/api/v1/' + named['resource_name'] if named.get('resource_name')
                                                   else '/' + node.name.lower())
                verbs = next((k.value for k in d.keywords if k.arg == 'methods'), None)
                others = [ast.unparse(x) for x in func.decorator_list if x is not d]
                for verb in [_constant(v) for v in getattr(verbs, 'elts', [])] or ['GET']:
                    yield {'verb': str(verb).upper(), 'path': _join(base, _constant(d.args[0])), 'file': rel,
                           'line': func.lineno, 'handler': '%s.%s' % (node.name, func.name),
                           'guards': guards_of(others), 'wraps': wraps_of(others, guards_of(others)),
                           'inside': checks_inside(func)}

    def namespace(self, rel, name):
        key = self.resolve(rel, name) if name else None
        return self.mounts(key)[0][0] if key else ''

    def chain(self, node):
        """A class, then the ones it extends, as long as their name says which."""
        seen, chain = {node.name}, [node]
        while chain[-1].bases:
            name = _dotted(chain[-1].bases[0]).split('.')[-1]
            if name in seen or len(self.classes.get(name, ())) != 1:
                break
            seen.add(name)
            chain.append(self.classes[name][0])
        return chain

    def handlers(self, node):
        """[(verb, method, what guards it)] of a class view: its decorators, `method_decorators`,
        those of the class and of the only class of the name it extends."""
        shared = []
        for cls in self.chain(node):
            shared += [ast.unparse(d) for d in cls.decorator_list if not ast.unparse(d).split('(')[0].endswith('.route')]
            for stmt in cls.body:
                if isinstance(stmt, ast.Assign) and getattr(stmt.targets[0], 'id', '') in ('method_decorators', 'decorators'):
                    shared += [ast.unparse(x) for x in getattr(stmt.value, 'elts', [])]
        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name in self.VERBS:
                yield stmt.name, stmt, shared + [ast.unparse(d) for d in stmt.decorator_list]

    def visit(self, rel, body, inherited, aliases):
        local = {n.targets[0].id: n.value for n in body if isinstance(n, ast.Assign) and len(n.targets) == 1
                 and isinstance(n.targets[0], ast.Name)
                 and re.search(r"id='(?:Annotated|Depends|Security)'", ast.dump(n.value))}
        aliases = dict(aliases, **local) if local else aliases
        for n in body:
            if isinstance(n, ast.ClassDef):
                yield from self.visit(rel, n.body, inherited + self.class_deps(n), aliases)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield from self.function(rel, n, inherited, aliases)
                yield from self.visit(rel, n.body, inherited, aliases)

    def function(self, rel, func, inherited, aliases):
        found, others = [], []
        for d in func.decorator_list:
            call = d if isinstance(d, ast.Call) else None
            name = _dotted(call.func if call else d)
            owner, _, verb = name.rpartition('.')
            path = _constant(call.args[0]) if call and call.args else None
            if call and path is None:
                path = next((_constant(k.value) for k in call.keywords if k.arg in ('path', 'rule')), None)
            if owner and path is not None and (path == '' or path.startswith('/')) \
                    and verb in self.VERBS + ('route', 'api_route'):
                kw = {k.arg: k.value for k in call.keywords}
                verbs = [verb] if verb in self.VERBS else [
                    v.lower() for v in map(_constant, getattr(kw.get('methods'), 'elts', [])) if v] or ['get']
                found.append((owner, verbs, path, _listed(kw.get('dependencies'), aliases), call))
            elif name and not (call and verb in self.VERBS + ('route', 'api_route')):     # a path made by code
                others.append(ast.unparse(d) if call and call.args else name)   # login_required, roles("admin")
        if not found:
            return
        deps = self.parameters(func, aliases)
        inside, unsure = checks_inside(func), self.unread(func, aliases)
        over, by_hand, away = hands_over(func, lambda name: self.view(rel, name)[1]), called(func), turns_away(func, lambda name: self.view(rel, name)[1])
        asks = asks_first(func, lambda name: self.view(rel, name)[1])
        for owner, verbs, path, more, call in found:
            answers = self.answers.of(rel, func, call)
            key = self.resolve(rel, owner)
            for prefix, above in (self.mounts(key) if key else [('', [])]):
                through = above + inherited + more + deps + others
                soft = set()
                guards = self.guards(rel, through, soft=soft) or [asks][:bool(asks)]
                for verb in verbs:
                    yield {'verb': verb.upper(), 'path': _join(prefix, path), 'file': rel, 'line': func.lineno,
                           'handler': func.name, 'guards': guards, 'wraps': wraps_of(through, guards), 'inside': inside,
                           'over': over, 'by_code': guards == [asks], 'unsure': unsure, 'by_hand': by_hand, 'away': away, 'answers': answers,
                           'soft': sorted(soft), 'stands': self.around}


# ---------------------------------------------------------------------------
# the other frameworks: the readers of their profile
# ---------------------------------------------------------------------------

def django_routes(root):
    import django_profile
    trees, imports = {}, {}

    def decorators(rel, name, verb):
        """Those of the view: the profile keeps the ones it knows, a project has its own."""
        if rel not in trees:
            trees[rel] = {}
            try:
                body = sl.parse_module(_text(root, rel)).body
            except (OSError, SyntaxError, ValueError):
                body = []
            for n in body:
                trees[rel][getattr(n, 'name', '')] = n
                for m in n.body if isinstance(n, ast.ClassDef) else ():
                    trees[rel]['%s.%s' % (n.name, getattr(m, 'name', ''))] = m
        out = []
        for part in {name, name.split('.')[0]}:
            for d in getattr(trees[rel].get(part), 'decorator_list', ()):
                if isinstance(d, ast.Call) and _dotted(d.func).split('.')[-1] == 'method_decorator':
                    kw = {k.arg: k.value for k in d.keywords}       # on a class, for the method it names
                    if part == name and '.' in name or _constant(kw.get('name')) in (None, 'dispatch', verb, name.rpartition('.')[2]):
                        out.append(ast.unparse(d.args[0] if d.args else kw.get('decorator', d)))
                else:
                    out.append(ast.unparse(d))
        for i, (_f, cls) in enumerate(code.chain(rel, name.split('.')[0])):         # a dispatch a parent guards is inherited
            for d in cls.decorator_list if i else ():
                kw = {k.arg: k.value for k in d.keywords} if isinstance(d, ast.Call) else {}
                if _constant(kw.get('name')) == 'dispatch':
                    out.append(ast.unparse(d.args[0] if d.args else kw.get('decorator', d)))
            for m in cls.body:              # `@method_decorator(login_required) def dispatch`
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and (m.name == 'dispatch' or not i and m.name == verb):
                    for d in m.decorator_list:
                        inner = isinstance(d, ast.Call) and _dotted(d.func).split('.')[-1] == 'method_decorator' and d.args
                        out.append(ast.unparse(d.args[0] if inner else d))
        return out + mixins(rel, name.split('.')[0])

    def mixins(rel, name):
        """The ones asking for something that the view inherits and the profile does not know."""
        return sorted(b for b in django_profile._bases(code.chain(rel, name)) - set(django_profile.GUARD_MIXINS)
                      if re.search(r'(?:Required|Permission|Login|Auth|Access)\w*Mixin$', b))

    def looks_at_object(rel, name):
        """A permission of the project that only looks at the object: it stops nobody where there is none."""
        node = found(rel, name) if re.fullmatch(r'[\w.]+', name) else None
        return isinstance(node, ast.ClassDef) and [_dotted(b).split('.')[-1] for b in node.bases] == ['BasePermission'] \
            and {'has_object_permission'} == {getattr(m, 'name', '') for m in node.body} & {'has_permission', 'has_object_permission'}

    def found(rel, name):
        """The function of the project a name stands for in a file, its own or imported."""
        decorators(rel, name, '')
        if name in trees[rel]:
            return trees[rel][name]
        if rel not in imports:
            try:
                imports[rel] = _imports(sl.parse_module(_text(root, rel)), rel)
            except (OSError, SyntaxError, ValueError):
                imports[rel] = {}
        head, _, rest = name.partition('.')
        full = imports[rel].get(head)
        module, _, last = ('%s.%s' % (full, rest) if rest else full or '').rpartition('.')
        path = module.replace('.', '/') + '.py'
        parts = os.path.dirname(rel).split('/')         # the project is not always at the root
        path = next((f for f in [path] + ['/'.join(parts[:i] + [path]) for i in range(1, len(parts) + 1)]
                     if module and os.path.exists(os.path.join(root, f))), path)
        if not module or not os.path.exists(os.path.join(root, path)):
            return None
        decorators(path, last, '')
        return trees[path].get(last)

    table = django_profile._Routes(root)
    code = table.code
    sl.PROJECT.unreached = code.unreached()
    # What the project puts before every route: said when it arrives as a guard goes, never a guard by itself
    # (a middleware may only tell who the caller is).
    through = sorted({m for m in code.settings['middleware']
                      if re.search(r'(?:Auth|Permission|Access|Login)\w*Middleware$', m)}
                     - {'AuthenticationMiddleware', 'LoginRequiredMiddleware'})
    for r in table.routes:
        decorated = decorators(r['file'], r['name'] or '', r['verbs'][0].lower())
        func = trees[r['file']].get(r['name'])
        if isinstance(func, ast.ClassDef) or '.' in (r['name'] or ''):      # a view may check in its dispatch
            views = [m for _f, c in code.chain(r['file'], r['name'].split('.')[0]) for m in c.body
                     if getattr(m, 'name', '') in ('dispatch', r['verbs'][0].lower(), r['name'].rpartition('.')[2])]
        else:
            views = [func]
        views = [f for f in views if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
        inside = any(checks_inside(f) for f in views)
        redirects = any(_dotted(b).split('.')[-1] == 'RedirectView'
                        for _f, c in code.chain(r['file'], (r['name'] or '').split('.')[0]) for b in c.bases)
        over = next(filter(None, (hands_over(f, lambda name: found(r['file'], name)) for f in views)), '')
        asks = next(filter(None, (asks_first(f, lambda name: found(r['file'], name)) for f in views)), '')
        bare = [re.split(r'\W', re.sub(r'^(?:\w+\.)+(?=\w+(?:\(|$))', '', d))[0] for d in decorated]
        own = [b if b in django_profile.GUARD_DECORATORS else d for b, d in zip(bare, decorated) if b not in r['guards']]
        for uri in r['uris']:
            for verb in r['verbs']:
                guards = sorted(set() if r['public'] else {' '.join(g.split()) for g in r['guards']} - {'tuple', 'list', 'None'} | set(guards_of(own))) \
                    or guards_of(own) or [asks][:bool(asks)]
                yield {'verb': verb.upper(), 'path': uri, 'file': r['file'], 'line': r['line'], 'handler': r['name'], 'name': r['url_name'],
                       'guards': guards, 'wraps': wraps_of(own + through, guards), 'public': not guards and bool(r['public']),
                       'inside': inside, 'over': over, 'by_code': guards == [asks], 'away': all(turns_away(f, lambda name: found(r['file'], name)) for f in views) if views else redirects,
                       'passes': next(filter(None, map(passes_on, views)), ''),
                       'object_only': bool(guards) and '{' not in uri and all(looks_at_object(r['file'], g) for g in guards)}


RESOURCE = {'resource': 'RESOURCE', 'apiresource': 'API RESOURCE', 'resources': 'RESOURCE',
            'apiresources': 'API RESOURCE', 'singleton': 'SINGLETON'}


ACTIONS = ('index', 'create', 'store', 'show', 'edit', 'update', 'destroy')


def _actions(text):
    """The actions a `Route::resource(...)` serves: `->only([...])`, `['only' => ...]`, `except` the reverse."""
    m = re.search(r'''(?:->|['"])(only|except)(?:\(|['"]\s*=>)\s*(\[[^\]]*\]|[^)\];]*)''', text)
    named = set(re.findall(r'\w+', m.group(2))) & set(ACTIONS) if m else set()
    return sorted(set(ACTIONS) - named if m and m.group(1) == 'except' else named or ACTIONS)


def _middleware(symbol):
    """(names a route or a group goes through, names it leaves out)."""
    names, removed = [], set()
    for m in map(str, symbol.info.get('middleware') or []):
        found = [a or b for a, b in re.findall(r"""['"]([^'"]+)['"]|(\w+)::class""", m)]
        if m.startswith('-'):
            removed |= set(found)
        else:
            names += found
    return names, removed


def route_files(root):
    """{end of the path of a route file: (prefix, middleware)}: what the application gives a whole
    file where it loads it (`Route::prefix('x')->middleware('admin')->group(base_path('routes/admin.php'))`)."""
    import php_laravel
    out = {'routes/api.php': ('api', ['api']), 'routes/web.php': ('', ['web'])}           # Laravel's own default
    for rel in _files(root):
        if not re.search(r'(?:Provider|(?:^|/)Providers/\w+|^bootstrap/app)\.php$', rel):
            continue
        text = _text(root, rel)
        alias = re.search(r'use\s+[\w\\]*\\Route\s+as\s+(\w+)\s*;', text)
        if alias:
            text = re.sub(r'\b%s::' % alias.group(1), 'Route::', text)
        groups = [g for g in php_laravel.route_symbols(rel, text) if g.kind == 'route_group'] if '.php' in text else []
        for g in groups:
            if g.info.get('loads'):
                around = [x for x in groups if x.start <= g.start and g.end <= x.end]
                out[re.sub(r'^(?:\.*/)+', '', g.info['loads'])] = (
                    _join(*(re.sub(r"[()'\"\s]", '', x.info.get('prefix') or '') for x in around)), _middleware(g)[0])
        m = re.search(r"""apiPrefix:\s*['"]([^'"]*)['"]""", text)
        if m:
            out['routes/api.php'] = (m.group(1), ['api'])
    return out


def middleware_groups(root):
    """{name: members} of the kernel: `admin` stands for `auth`, `permission:read-admin-panel`..."""
    path = os.path.join(root, 'app', 'Http', 'Kernel.php')
    text = re.sub(r'(?m)^\s*(?://|#).*$', '', _text(root, 'app/Http/Kernel.php')) if os.path.exists(path) else ''
    m = re.search(r'\$middlewareGroups\s*=\s*\[(.*?)\n    \];', text, re.S)
    found = re.findall(r"""['"]([\w.-]+)['"]\s*=>\s*\[(.*?)\]""", m.group(1) if m else '', re.S)
    boot = os.path.join(root, 'bootstrap', 'app.php')           # Laravel 11: $middleware->api([...])
    text = re.sub(r'(?m)^\s*(?://|#).*$|\s//.*$', '', _text(root, 'bootstrap/app.php')) if os.path.exists(boot) else ''
    for name, given, body in re.findall(r"""->(web|api|group|appendToGroup|prependToGroup)\(\s*(?:['"]([\w.-]+)['"]\s*,)?"""
                                        r"""((?:\s*(?:append|prepend):)?\s*(?:\[.*?\]|[^)]*))""", text, re.S):
        found.append((given or name, body))
    out = collections.defaultdict(list)
    for name, body in found:
        out[name] += [a or b for a, b in re.findall(r"""['"]([^'"]+)['"]|(\w+)::class""", body)]
    return dict(out)


def laravel_actions(root):
    """read(source, action) -> what the method of the controller a route names does: {'inside': it checks who
    calls, or its constructor asks for a guard; 'away': it only redirects or refuses}."""
    files, texts = collections.defaultdict(list), {}
    for rel in _files(root):
        if rel.endswith('.php'):
            files[rel.rsplit('/', 1)[-1][:-4]].append(rel)

    def read(source, action):
        m = re.search(r'''([\\\w]+)::class\s*,\s*['"](\w+)['"]|['"]([\\\w]+)@(\w+)['"]|([\\\w]+)::class''', action)
        if not m:
            return {}
        cls, method = m.group(1) or m.group(3) or m.group(5), m.group(2) or m.group(4) or '__invoke'
        used = re.search(r'use\s+([\\\w]*\\%s)\s*;' % re.escape(cls), source) if '\\' not in cls else None
        parts = (used.group(1) if used else cls).strip('\\').split('\\')
        rels = files.get(parts[-1], [])
        rels = rels if len(rels) == 1 else [f for f in rels if f[:-4].lower().endswith('/'.join(parts[1:]).lower())]
        if len(rels) != 1:
            return {}
        if rels[0] not in texts:
            texts[rels[0]] = re.sub(r'(?m)/\*.*?\*/|(?<![:\w\'"])//[^\n]*', '', _text(root, rels[0]), flags=re.S)
        body = {name: re.search(r'(?ms)function\s+%s\s*\([^{;]*\{(.*?)(?=^    \}|\Z)' % name, texts[rels[0]])
                for name in (method, '__construct')}
        body = {k: v.group(1) if v else '' for k, v in body.items()}
        asked = re.findall(r'''\$this->middleware\(([^)]*)\)''', body['__construct'])
        return {'inside': bool(re.search(r'''(?i)!\s*(?:auth\(\)->|\bAuth::)(?:check|user)\b|(?:\bauth\(\)->|\bAuth::)(?:guest|authenticate)\b|\bGate::'''
                                         r'''|->authorize\(|\babort(?:_if|_unless)?\([^;]*\b40[13]\b''', body[method])
                               or guards_of(x for a in asked for x in re.findall(r'''['"]([^'"]+)['"]''', a))),
                'away': bool(re.fullmatch(r'\s*(?:return\s+)?(?:redirect|abort|to_route|\\?Redirect::\w+)\b[^;]*;\s*', body[method]))}
    return read


def laravel_routes(root):
    import php_laravel
    php_laravel.load_hierarchy(root)
    loaded, kernel, silent, read = route_files(root), middleware_groups(root), [], laravel_actions(root)
    sl.PROJECT.unreached = silent

    def members(names, depth=0):
        return [x for n in names for x in (members(kernel[n], depth + 1) if n in kernel and depth < 4 else [n])]

    for rel in _files(root):
        if not rel.endswith('.php') or rel.endswith('.blade.php'):
            continue
        text = _text(root, rel)
        if not re.search(r'(?i)(?:^|/)routes/|routes?\.php$', rel):
            continue
        text = re.sub(r'\$router->(?=\w+\()', 'Route::', text)      # `function (Router $router) { $router->get(...) }`
        if 'Route::' not in text:
            continue
        text = _uncommented(text)
        # a package keeps its own: packages/X/src/Routes/admin.php
        symbols = sl.parse_source(rel, text) if rel.startswith('routes/') else php_laravel.route_symbols(rel, text)
        groups, lines = [s for s in symbols if s.kind == 'route_group'], text.split('\n')
        if not any(s.kind == 'route' for s in symbols) and re.search(
                r'''Route::(?:get|post|put|patch|delete|any|match|resource|apiResource)\(''', text) and not sl.PROJECT.is_test(rel):
            silent.append(rel)
        for s in symbols:
            if s.kind != 'route' or not s.info.get('uri') and '?' in s.name:
                continue            # a macro, a path computed at run time: nothing to name
            names, removed = _middleware(s)
            prefix = [re.sub(r"[()'\"\s]", '', g.info.get('prefix') or '') for g in groups
                      if g.start <= s.start and s.end <= g.end]
            verb = str(s.info['verb'])
            api, given = next((v for end, v in loaded.items() if ('/' + rel).endswith('/' + end)), ('', []))
            shared = guards_of(members([n for n in given + names if n in ('web', 'api')]))
            names = [n for n in members(given + names) if n not in removed]
            row = {'verb': RESOURCE.get(verb.lower(), verb.upper()), 'path': _join(api, *(prefix + [s.info['uri']])),
                   'file': rel, 'line': s.start, 'handler': '', 'guards': guards_of(names),
                   'wraps': wraps_of(names, guards_of(names)), 'shared': shared, 'action': str(s.info.get('action') or ''),
                   'name': str(s.info.get('name') or '')}
            if not row['guards']:
                row.update(read(text, row['action']))
            if verb.lower() in RESOURCE:
                row['parts'] = [(_actions('\n'.join(lines[s.start - 1:s.end])), row['guards'])]
            yield row


NEXT_GUARDS = re.compile(r'\b(auth|currentUser|getServerSession|get(?:Current|Session|Server|Auth)\w*(?:Session|User)\w*|getSession\w*|getUser|useAuth\w*|getToken|jwtVerify|clerkClient|'
                         r'(?:require|verify|check|ensure|assert|with)[A-Z]\w*|\w+(?:Route|[hH]andler))\s*\(')


EXPORTED = re.compile(r'(?m)^export\s+(?:const\s+([A-Z]+)\b|(?:const\s*)?\{([^}]*)\}(?:\s*from\s*["\']([^"\']+)["\'])?)')


def _uncommented(text):
    """TypeScript without its comments, each replaced by its line ends: `// cookie-auth (browser)` calls nothing."""
    return re.sub(r'''("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|/\*.*?\*/|//[^\n]*''',
                  lambda m: m.group(1) or '\n' * m.group(0).count('\n'), text, flags=re.S)


OWN_FUNCTION = re.compile(r'(?m)^(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+(\w+)|(?:const|let)\s+(\w+)\s*=\s*(?:async\b\s*)?(?:\(|\w+\s*=>|function\b))')


def own_functions(text):
    """{name: code} of the functions a TypeScript file writes at its top and does not export."""
    text, out = _uncommented(text), {}
    for m in OWN_FUNCTION.finditer(text):
        end = text.find('\n}', m.start())
        if end >= 0:
            out.setdefault(m.group(1) or m.group(2), re.sub(r'\bfunction\s+\w+', 'function', text[m.start():end + 2], count=1))
    return out


# `ensureTableExists()`, `assertPromptsAllowed()` look at something else than the caller
ABOUT_RE = re.compile(r'(?i)origin|csrf|webhook|cron|hmac|internal|secur')
REFUSAL_RE = re.compile(r"""\b40[13]\b|(?i:unauthori[sz]ed|forbidden|not (?:authenticated|authori[sz]ed|signed in|logged in))|\brequire[A-Z]\w*\s*\(""")
IMPORTED = re.compile(r'''(?m)^\s*(?:import|export)\s+(?!type\b)([^;'"]*?)\s*\bfrom\s*['"]([^'"]+)['"]''')


def imported(text):
    """{name here: (name there, module)} of what a TypeScript file imports."""
    out = {}
    for names, module in IMPORTED.findall(text):
        alone = re.match(r'(\w+)\s*(?:,|$)', names)
        if alone:
            out[alone.group(1)] = 'default', module
        for part in re.sub(r'^[^{]*\{|\}.*$', '', names, flags=re.S).split(',') if '{' in names else ():
            m = re.match(r'\s*(?:type\s+)?(\w+)(?:\s+as\s+(\w+))?\s*$', part)
            if m:
                out[m.group(2) or m.group(1)] = m.group(1), module
    return out


def asked_elsewhere(body, text, load):
    """(guards, names looked at): those a handler reaches through the functions it imports from the project.
    One that turns someone away and asks for a guard stands for that guard; with no guard diloom knows, for itself.
    One that only reads who calls, without refusing, is no guard. `load(module)` -> text of its file, or ''."""
    guards, looked = [], set()
    for name, (there, module) in imported(text).items():
        if not re.search(r'(?<![\w.])%s\s*\(' % re.escape(name), body) or NEXT_GUARDS.match(name + '('):
            continue
        source = load(module)
        code = own_functions(source).get(there, '') if source else ''
        if not code:
            continue
        code += '\n' + reached(code, own_functions(source))
        if REFUSAL_RE.search(code):
            # `getToken()` of the project gets the token it sends to another service, that of next-auth reads the caller's
            sent = not re.match(r'next-auth', imported(source).get('getToken', ('', ''))[1])
            known = guards_of([m.group(1) for m in NEXT_GUARDS.finditer(code) if asks(m.group(1)) and not (sent and m.group(1) == 'getToken')])
            if known or STRONG_RE.search(name):
                guards += known or [name]
                looked.add(name)
    return guards, looked


def asks(name):
    """Whether a name written for a guard in Next.js speaks of who calls."""
    if re.match(r'require(?:\w*(?:String|Number|Field|Param|Query|Json|Body|Env|Config)\w*)$|getSession(?:Model|Provider|Cookie|MaxAge|Ttl|Config|Options'
                r'|Name|Key|Secret|Url|Path|Storage|Count|Messages?|History)\w*$', name) and not re.search(r'User|Auth|Admin', name):
        return False                # a value of the request, a setting of the session
    return not re.match(r'(?:ensure|assert|check|verify)[A-Z]', name) or bool(
        STRONG_RE.search(name) or WEAK_RE.search(name) or ABOUT_RE.search(name) or re.match(r'verify\w*(?:Request|State|Password)\b', name))


def reached(body, own):
    """What the functions of the same file that a handler calls say, as if written in it: a guard may be in
    `read(req)`, which `GET` calls. Not those named like a guard: their name says it."""
    out, todo = {}, [body]
    while todo:
        for name in re.findall(r'(?<![\w.])([A-Za-z_]\w*)\s*\(', todo.pop()):
            if name in own and name not in out and not NEXT_GUARDS.match(name + '('):
                out[name] = own[name]
                todo.append(own[name])
    return '\n'.join(out.values())


def next_routes(root):
    files = list(_files(root))

    def again(rel, source):
        """The text of the file handlers are exported from (`export { GET } from "@/modules/x/route"`)."""
        if source.startswith('.'):              # beside the file that exports it, and nowhere else
            near = os.path.normpath(os.path.join(os.path.dirname(rel), source))
            return next((_text(root, f) for f in files if re.sub(r'(?:/index)?\.[jt]sx?$', '', f) == re.sub(r'\.[jt]sx?$', '', near)), '')
        end = re.sub(r'^[@~]?/', '/', source)
        found = [f for f in files if re.sub(r'(?:/index)?\.[jt]sx?$', '', '/' + f).endswith(end)]
        return _text(root, min(found, key=len)) if found else ''

    def load(rel, module):
        return again(rel, module) if re.match(r'\.|[@~#]?/', module) else ''        # a package is not the project's

    for rel in files:
        if not rel.endswith(('.ts', '.tsx', '.js', '.jsx')) or not re.search(
                r'(?:^|/)(?:route\.[jt]sx?$|pages/api/)', rel):
            continue
        text = _text(root, rel)
        import ts_next
        if not ts_next.route_of(rel):
            continue                # a route.ts outside app/, that another one exports again
        lines, found = text.split('\n'), {}
        for s in ts_next.parse_ts(rel, text):
            if s.kind == 'route':
                found[s.name if s.name in ts_next.VERBS else 'ANY'] = (s.start, '\n'.join(lines[s.start - 1:s.end]))
        if re.search(r'(?:^|/)route\.[jt]sx?$', rel):
            # a handler made by a call or written elsewhere: `export const GET = withAuth({...})`, `export { GET }`
            for m in EXPORTED.finditer(text):
                for verb in re.findall(r'\b[A-Z]+\b(?!\s+as\b)', m.group(1) or m.group(2)):
                    if verb in ts_next.VERBS and verb not in found:
                        body = again(rel, m.group(3)) if m.group(3) else text if m.group(2) is not None \
                            else re.split(r'\n(?=export\b)', text[m.start():])[0]
                        name = re.match(r'export\s+const\s+[A-Z]+\s*=\s*(\w+)\s*;?\s*(?:\n|$)', body)
                        if name:            # export const GET = retired: the function of that name, of this file
                            own = re.search(r'(?ms)^(?:export\s+)?(?:(?:async\s+)?function\s+%s\b|(?:const|let)\s+%s\b).*?^[}\])]+[^\n]*'
                                            % (name.group(1), name.group(1)), text)
                            body = re.sub(r'\bfunction\s+\w+', 'function', own.group(0), count=1) if own else '%s()' % name.group(1)
                        found[verb] = (text.count('\n', 0, m.start()) + 1, body)
        own = own_functions(text) if found else {}
        for verb, (line, body) in sorted(found.items()):
            body = _uncommented(body)
            whole = body + '\n' + reached(body, own)
            names = [m.group(1) for m in NEXT_GUARDS.finditer(whole) if asks(m.group(1))]
            there, looked = asked_elsewhere(whole, text, lambda module, rel=rel: load(rel, module)) if not guards_of(names) else ([], set())
            names += there
            # a function named after who calls and that is not a known guard: a question, never an answer
            unsure = [n for n in re.findall(r'\bawait\s+(\w*(?:Token|Session|User|Auth|Permission|Access)\w*)\s*\(', body)
                      if n not in names and n not in looked]
            calls = sorted(set(re.findall(r'(?<![\w.])(?!(?:if|for|while|switch|catch|function|async|return|await|typeof|String|Number|Boolean|Date|'
                                          r'Error|Set|Map|URL|Response|NextResponse|parseInt|fetch|%s)\b)([A-Za-z_]\w*)\s*\(' % verb, body))
                           | set(re.findall(r'^export\s+const\s+[A-Z]+\s*=\s*(?!async\b)(\w+\.\w[\w.]*(?=\s*[(<])|\w+(?=<))', body)))    # route.get({ auth: ... }), handler<Body>({ ... })
            ends = re.split(r'\breturn\b', body)[1:]
            away = not re.search(r'\bawait\b', body) and bool(ends) and all(
                re.search(r'\b(?:404|405|410|501)\b|\bredirect\(', e) for e in ends)
            yield {'verb': verb, 'path': ts_next.route_of(rel), 'file': rel, 'line': line, 'handler': '', 'away': away,
                   'guards': sorted(set(guards_of(names)) | set(there)), 'wraps': wraps_of([n for n in names if n not in there], guards_of(names)), 'unsure': unsure, 'calls': calls, 'by_code': bool(there)}


def addons_files(root):
    """{path: text} of the code and data of the Odoo addons."""
    return {rel: _text(root, rel) for rel in _files(root) if rel.endswith(('.py', '.xml', '.csv'))}


def spring_routes(root):
    """Controllers behind their annotations and the rules of Spring Security (review.behaviour.016)."""
    if not languages.ready('java'):
        sl.PROJECT.unreached = [f for f in _files(root) if f.endswith('.java') and re.search(r'@\w*Mapping\b', _text(root, f))]
        return []
    return behaviour_spring.routes(root, list(_files(root)), lambda rel: _text(root, rel))


def odoo_routes(root):
    """Controllers, the ones that extend another included (`behaviour_odoo.routes`)."""
    import behaviour_odoo
    return behaviour_odoo.routes({rel: _text(root, rel) for rel in _files(root) if rel.endswith('.py')})


READERS = {'fastapi': lambda root: PythonWeb(root).routes(), 'django': django_routes, 'laravel': laravel_routes,
           'nextjs': next_routes, 'odoo': odoo_routes, 'spring': spring_routes}


def routes(top, apps, unread=None):
    """{key: route} of every application; the key is what a caller sees, application, verb, path,
    and the file: two services of one repository may serve the same path. `unread` receives the
    files that declare routes nothing reaches."""
    out = {}
    for folder, profile in apps:
        root = os.path.join(top, *folder.split('/')) if folder else top
        _project(root, profile)
        for r in READERS[profile](root):
            r['file'] = _join(folder, r['file'])[1:]
            r['app'] = folder
            first = out.setdefault((folder, r['verb'], r['path'], r['file']), r)
            if first is not r and r.get('parts'):           # one resource written in several parts
                first['parts'] = first['parts'] + r['parts']
        if unread is not None:
            unread += [_join(folder, f)[1:] for f in getattr(sl.PROJECT, 'unreached', ())]
    return out


def aligned(old, new):
    """`new` with the key `old` gives to the same route when it moved to another file: one file on
    each side for an application, a verb and a path. Several on a side stay apart."""
    sides = collections.defaultdict(lambda: ([], []))
    for i, side, other in ((0, old, new), (1, new, old)):
        for k in side:
            if k not in other:
                sides[k[:3]][i].append(k)
    names = {b[0]: a[0] for a, b in sides.values() if len(a) == len(b) == 1}
    return {names.get(k, k): r for k, r in new.items()}


# ---------------------------------------------------------------------------
# declared rules, of the files that changed only
# ---------------------------------------------------------------------------

def rule_text(f):
    """A declared rule on one line: the field and its validation, else the sentence of `declared`."""
    import declared as dc
    if f.get('rule') == 'validation':
        owner = re.sub(r'^an? |`| input$', '', f['subject'])
        return '%s.%s: %s' % (owner, ', '.join(f.get('fields') or []), f.get('detail') or '')
    return dc.text_of(f)


def rules(top, apps, changed):
    """{key: {text, file}} of the rules declared in the changed files (review.behaviour.004)."""
    import declared as dc
    import entries as en
    out = {}
    for folder, profile in apps:
        root = os.path.join(top, *folder.split('/')) if folder else top
        prefix = folder + '/' if folder else ''
        mine = [p[len(prefix):] for p in changed if p.startswith(prefix)
                and os.path.exists(os.path.join(root, *p[len(prefix):].split('/')))]
        project = _project(root, profile)
        facts = []
        if profile == 'django':
            import django_profile
            for rel in [p for p in mine if p.endswith('.py') and '/migrations/' not in '/' + p
                        and not project.is_test(p)]:
                text = _text(root, rel)
                try:
                    local = django_profile.choice_classes(text)
                    found = django_profile.declared_rules(rel, text, lambda name: local.get(name, []))
                except (SyntaxError, ValueError):
                    continue
                for r in found:
                    facts.append(dc.fact(
                        'constraint', '', '%s::%s' % (rel, r['model']), model=r['model'], fields=r['fields'],
                        subject=('`%s` records' if r['rule'] == 'unique' else 'a `%s`') % r['model'], rule=r['rule'],
                        detail=r.get('detail'), message=r.get('message'),
                        discriminator='%s.%s' % (r['model'], ','.join(r['fields']))))
        elif profile == 'laravel':
            import php_laravel
            php_laravel.load_hierarchy(root)
            pack = en.load_pack('laravel').get('declared') or {}
            for rel in [p for p in mine if p.endswith('.php') and not p.startswith('database/')]:
                for s in sl.parse_source(rel, _text(root, rel)):
                    if s.kind in dc.VALIDATING and (
                            s.name.endswith('.rules') or 'validate(' in dc._body(project, s)):
                        facts += dc._validation_facts(project, '', s)
                if rel in pack.get('schedule_files', ['routes/console.php', 'app/Console/Kernel.php']):
                    for f in dc._schedule_facts(project, '', rel, []):
                        facts.append(dict(f, id='schedule:%s:%s' % (rel, f['target'])))
        elif profile == 'odoo':
            for unit in sorted({p.split('/')[0] for p in mine if '/' in p and '/tests/' not in p}):
                symbols = [s for p in mine if p.startswith(unit + '/') and p.endswith(('.py', '.xml', '.csv'))
                           and '/tests/' not in p for s in sl.parse_source(p, _text(root, p))]
                facts += [f for f in dc.odoo_facts(project, unit, symbols, {}, [])
                          if f['kind'] in ('access', 'constraint', 'schedule')]
        for f in facts:
            key = '%s%s' % (prefix, f['id'])
            text = rule_text(f)
            out.setdefault(key, {'text': text, 'file': prefix + f['anchor'].split('::')[0], 'kind': f['kind']})
    return out


# ---------------------------------------------------------------------------
# the comparison
# ---------------------------------------------------------------------------

def _shown(r, **more):
    if r.get('inside'):
        more['checks_inside'] = True
    return dict({'verb': r['verb'], 'path': r['path'], 'file': r['file'], 'line': r['line'], 'app': r['app']}, **more)


# A guard that says something else than who calls: spam, an address to confirm, a proxy, a plan.
# STRONG_RE: a name that speaks of the caller; `require_table`, `check_format` do not.
STRONG_RE = re.compile(r'(?i)auth|user|admin|perm|role|\bcan\b|can:|login|logged|sign|token|owner|access|scope|secret|api_?key|sanctum'
                       r'|policy|member|staff|clerk|jwt|session|acl|abilit|(?<!con)current_|protect|restrict|forbid|deny|customer|manager')
WEAK_RE = re.compile(r'(?i)honeypot|captcha|turnstile|^verified$|verif\w*email|email\w*verif|proxy|subscri|licen|feature')
# What one calls before being signed in, or without ever being. Not a webhook: a machine calls it, and what nothing
# checks any more, no signature either, anyone can send.
PUBLIC_RE = re.compile(r'(?i)(?:^|[/_.-])(?:log-?in|log-?out|sign-?in|sign-?up|sign-?out|register|registration|forgot\w*|oauth2?|sso|saml'
                       r'|oidc|callback|health\w*|mfa|2fa|password)(?=$|[/_.-])|/(?:auth|refresh)/?$')
MANY = 5            # the same guard gone from that many routes at once


def why_unsure(before, after):
    """Why a route that shows no guard any more may not be open (review.behaviour.015); '' when nothing says so."""
    unknown = sorted(set(after.get('unsure') or ()) - set(before.get('unsure') or ()))
    if unknown:
        return 'is %s a guard?' % ' or '.join(unknown)
    hand = [g for g in before['guards'] if re.split(r'\W', g.split('(')[0].split('.')[-1])[0] in (after.get('by_hand') or ())]
    if hand:
        return 'its own code now calls %s' % hand[0]
    if after.get('over'):
        return '%s, which it calls, checks' % after['over']
    if after.get('inside'):
        return 'its own code checks'
    if before.get('by_code'):
        return '%s was called in its code: does what it now calls ask?' % before['guards'][0]
    if after.get('away') and not before.get('away'):
        return 'it now only refuses or sends elsewhere'
    if after.get('contract'):
        return 'its address is in a contract diloom does not read: the rules of the application may still guard it'
    if after.get('passes'):
        return 'it only hands the request to %s, which diloom does not follow' % after['passes']
    if before.get('object_only'):
        return '%s only looked at the object, and there is none here' % ' or '.join(before['guards'])
    if all(WEAK_RE.search(g) or not STRONG_RE.search(g) for g in before['guards']):
        return 'did it say who may call?'
    if set(before['guards']) <= set(before.get('shared') or ()):
        return 'it came with every route of the file'
    calls = [c for c in after.get('calls') or () if c not in (before.get('calls') or ())]
    if calls:               # in Next.js a guard is code among the code: what the function now calls may do it
        return 'does %s check, which it now calls?' % (' or '.join(calls) if len(calls) < 4 else 'one of the functions')
    if 'shared' in after and after['file'] != before['file']:       # Laravel gives a file its middleware where it loads it
        return 'it moved to %s, which may be loaded behind one' % after['file']
    if PUBLIC_RE.search(after['path']):
        return 'a route one calls before signing in?'
    if all(re.match(r'access\((?!.*(?:has(?:Any|All)?(?:Role|Authorit|Scope|IpAddr)|authenticated|denyAll))', g, re.I | re.S) for g in before['guards']):
        return 'who could call it was decided by %s: did it ask for anything here?' % before['guards'][0][7:-1]
    if after.get('stands'):
        return '%s still runs before it: does it check who calls?' % ' and '.join(after['stands'])
    if after.get('trial'):      # until enough real changes were judged
        return 'diloom has read this framework for a short time: check it in the code'
    return ''


def _asked(r):
    """The guards of a route that turn away the one they do not know."""
    return [g for g in r['guards'] if g not in (r.get('soft') or ())]


def compare_routes(old, new, same=None):
    """The lists of routes (review.behaviour.001, 002); `same` receives the pairs taken for one route."""
    new = aligned(old, new)
    out = {'opened': [], 'unsure': [], 'changed': [], 'closed': [], 'added': [], 'removed': [], 'moved': []}
    guarded_files = {r['file'] for r in new.values() if r['guards']}
    gone = [k for k in old if k not in new]
    fresh = [k for k in new if k not in old]
    # a route that answered some verbs and now any, or the reverse: the same route, its guards compared
    by_path = collections.defaultdict(lambda: ([], []))
    for i, keys in ((0, gone), (1, fresh)):
        for k in keys:
            by_path[(k[0], k[2])][i].append(k)
    pairs, verbs = [], []
    for a, b in by_path.values():
        if a and b and (len(a) == 1 and old[a[0]]['verb'] == 'ANY' or len(b) == 1 and new[b[0]]['verb'] == 'ANY') \
                and len({k[3] for k in a}) == len({k[3] for k in b}) == 1:
            if len(b) == 1:                     # several verbs into one: the most guarded says what was lost
                verbs.append((max(a, key=lambda k: len(old[k]['guards'])), b[0]))
            else:
                verbs += [(a[0], k) for k in b]
            pairs.append((a, b))
    moved_old = {k for a, _b in pairs for k in a}
    moved_new = {k for _a, b in pairs for k in b}
    # the same handler under another path, once on each side: moved, not removed and added
    by_handler = collections.defaultdict(lambda: ([], []))
    for i, keys, side in ((0, gone, old), (1, fresh, new)):
        for k in keys:
            r = side[k]
            if r['handler'] and k not in moved_old and k not in moved_new:
                by_handler[(r['app'], r['file'], r['handler'], r['verb'])][i].append(k)
    pairs = [(a[0], b[0]) for a, b in by_handler.values() if len(a) == len(b) == 1]
    moved_old |= {a for a, _ in pairs}
    moved_new |= {b for _, b in pairs}
    # a file moved with its handlers: the same handler name, verb and end of path, once on each side
    by_end = collections.defaultdict(lambda: ([], []))
    for i, keys, side, done in ((0, gone, old, moved_old), (1, fresh, new, moved_new)):
        for k in keys:
            r = side[k]
            if r['handler'] and k not in done:
                by_end[(r['handler'], r['verb'], r['path'].rsplit('/', 1)[-1])][i].append(k)
    for a, b in by_end.values():
        if len(a) == len(b) == 1:
            pairs.append((a[0], b[0]))
            moved_old.add(a[0])
            moved_new.add(b[0])
    for a, b in pairs:
        if old[a]['path'] != new[b]['path']:
            out['moved'].append(_shown(new[b], was=old[a]['path']))
    for a, b in verbs:
        out['moved'].append(_shown(new[b], was='%s %s' % (old[a]['verb'], old[a]['path'])))
    both = pairs + verbs + [(k, k) for k in new if k in old]
    held = {(r['app'], r['file'], r['handler']): r for r in new.values() if r['handler'] and r['guards']}
    if same is not None:
        same += [(old[a], new[b]) for a, b in both]
    for a, b in both:
        before, after = old[a]['guards'], new[b]['guards']
        if before == after:
            continue
        served = {x for names, _g in new[b].get('parts') or () for x in names}
        if served and not after and served <= {x for names, g in old[a].get('parts') or () if not g for x in names}:
            continue                # what is left of the resource was already open
        # nothing known guards it any more, but something new stands there: replaced, not opened
        was, now = old[a].get('wraps') or [], new[b].get('wraps') or []
        stands = [w for w in now if w not in was] if not after else [w for w in was if w not in now] if not before else []
        kind = 'changed' if stands else 'opened' if not after else 'closed' if not before else 'changed'
        asked = _asked(old[a]), _asked(new[b])
        if before and not asked[0] and not asked[1]:
            kind = 'changed'                            # anyone came in already
        elif after and asked[0] and not asked[1]:
            kind, now = 'opened', []                    # it still looks at who calls, and lets in the one it does not know
        more = {'unknown': stands} if stands else {}
        if kind == 'opened' and now:
            more['still'] = now
        elif kind == 'changed' and not stands and set(before) - set(after) and set(now) - set(was):
            more['also'] = [w for w in now if w not in was]
        if kind == 'opened':
            if after:
                more['lets_in'] = True
            more['why'] = why_unsure(old[a], new[b])
            moved = held.get((old[a]['app'], old[a]['file'], old[a]['handler'])) if old[a]['handler'] != new[b]['handler'] else None
            if not more['why'] and moved and set(before) <= set(moved['guards']):
                more['why'] = '%s answers here now; %s is still guarded, at %s' % (
                    new[b]['handler'] or 'another function', old[a]['handler'], moved['path'])
            kind = 'unsure' if more['why'] else kind
        out[kind].append(_shown(new[b], before=before, after=after, **more))
    # one guard gone from many routes at once: taken off in one place, or written in a way not read
    lost = collections.Counter((row['app'], g) for row in out['opened'] + out['unsure'] for g in row['before'])
    for row in out['opened']:
        del row['why']
    many = [row for row in out['opened'] if any(lost[(row['app'], g)] >= MANY for g in row['before'])]
    out['opened'] = [row for row in out['opened'] if row not in many]
    out['unsure'] += [dict(row, why='taken off in one place, or written in a way diloom does not read?') for row in many]
    for k in fresh:
        if k not in moved_new:
            r = new[k]
            unguarded = not r['guards'] and not r.get('wraps') and not r.get('stands') and (r.get('public') is True or r['file'] in guarded_files)
            over = {'checks_inside': True} if r.get('over') else {}
            out['added'].append(_shown(r, guards=r['guards'], no_guard_found=unguarded, **over,
                                       **({'through': r['stands']} if r.get('stands') and not r['guards'] else {})))
    for k in gone:
        if k not in moved_old:
            out['removed'].append(_shown(old[k], guards=old[k]['guards']))
    for rows in out.values():
        rows.sort(key=lambda r: (not r.get('no_guard_found', False), r['file'], r['path'], r['verb']))
    return out


def compare_rules(old, new, access=()):
    """The lists of rules; `access`: the rights of each Odoo application on both sides, which say
    what lets more people in and which model was renamed (review.behaviour.008, 009)."""
    import behaviour_odoo as bo
    out = {'widened': [], 'added': [], 'removed': [], 'changed': []}
    names, told = {}, set()
    for prefix, a, b in access:
        texts = [(old[k]['text'], new[k]['text']) for k in old if k in new and old[k]['text'] != new[k]['text']]
        mine = bo.renames(a['models'], b['models'], texts)
        names.update(mine)
        for row in bo.widened(a, b, mine):
            told.update(prefix + i for i in row.pop('ids'))
            out['widened'].append(dict(row, file=prefix + row['file'], kind='access'))
    if names:
        old = {k: dict(r, text=bo.rename(r['text'], names)) for k, r in old.items()}
    old = {k: r for k, r in old.items() if k not in told}
    new = {k: r for k, r in new.items() if k not in told}
    for k in sorted(set(old) | set(new)):
        if k not in old:
            out['added'].append(new[k])
        elif k not in new:
            out['removed'].append(old[k])
        elif old[k]['text'] != new[k]['text']:
            out['changed'].append(dict(new[k], was=old[k]['text']))
    # a rule whose file or symbol was renamed says the same thing: neither gone nor new
    same = collections.Counter(r['text'] for r in out['added']) & collections.Counter(r['text'] for r in out['removed'])
    for side in ('added', 'removed'):
        left, kept = collections.Counter(same), []
        for r in out[side]:
            if left[r['text']]:
                left[r['text']] -= 1
            else:
                kept.append(r)
        out[side] = kept
    for side in ('added', 'removed', 'changed'):        # who may do what is read first
        out[side].sort(key=lambda r: r['kind'] != 'access')
    out['renamed'] = [{'was': a, 'text': b} for a, b in sorted(names.items())]
    return out


def odoo_access(a, apps_a, b, apps_b):
    """[(prefix, rights before, rights after)] of the Odoo applications of both sides."""
    import behaviour_odoo as bo
    out = []
    for folder, profile in apps_b:
        if profile == 'odoo' and (folder, profile) in apps_a:
            roots = [os.path.join(top, *folder.split('/')) if folder else top for top in (a, b)]
            out.append((folder + '/' if folder else '',) + tuple(bo.rights(addons_files(r)) for r in roots))
    return out


def compare(repo, base=None, head=None, paths=False, served=None):
    """The comparison of `base` (default: where the branch started) with `head` (default: the
    working copy); `paths`: with the paths served at `head`; `served` receives its routes."""
    base = base or default_base(repo)
    base_sha = git(repo, 'rev-parse', '--verify', base + '^{commit}').decode().strip()
    import behaviour_answers
    held = sl.PROJECT
    work = tempfile.mkdtemp(prefix='diloom-diff-')
    try:
        a, b = os.path.join(work, 'base'), os.path.join(work, 'head')
        old_files = write_tree(repo, base_sha, a)
        if head:
            new_files = write_tree(repo, git(repo, 'rev-parse', '--verify', head + '^{commit}').decode().strip(), b)
            changed = sorted(p for p in set(old_files) | set(new_files) if old_files.get(p) != new_files.get(p))
        else:
            new_files = copy_tree(repo, b)
            changed = []
            for p in sorted(set(old_files) | set(new_files)):
                if p in old_files and p in new_files:
                    with open(os.path.join(a, *p.split('/')), 'rb') as fh:
                        if fh.read() == new_files[p]:
                            continue
                changed.append(p)
        apps_a, apps_b = applications(a), applications(b)
        result = {'base': base, 'head': head or 'working copy', 'files_changed': len(changed),
                  'applications': [{'folder': f or '.', 'framework': FRAMEWORKS[p]} for f, p in apps_b or apps_a]}
        unread = []
        if changed:
            old, new = routes(a, apps_a), routes(b, apps_b, unread)
            same = []
            result['routes'] = compare_routes(old, new, same)
            result['responses'] = behaviour_answers.compare(same)
            result['rules'] = compare_rules(rules(a, apps_a, changed), rules(b, apps_b, changed),
                                            odoo_access(a, apps_a, b, apps_b))
        else:
            old = new = routes(b, apps_b, unread)
            result['routes'], result['rules'] = compare_routes({}, {}), compare_rules({}, {})
            result['responses'] = behaviour_answers.compare([])
        result['routes_before'], result['routes_read'] = len(old), len(new)
        result['unread'] = unread
        if served is not None:
            served += new.values()
        if paths:
            result['paths'] = sorted({r['path'] for r in new.values()})
        return result
    finally:
        sl.PROJECT = held
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------------------
# what is shown
# ---------------------------------------------------------------------------

SECTIONS = (('opened', 'Lost every guard', '🔓'), ('unsure', 'Guard gone, to check', '❓'), ('changed', 'Guarded differently', '🔁'), ('closed', 'Now guarded', '🔒'),
            ('added', 'New routes', '➕'), ('removed', 'Routes gone', '➖'), ('moved', 'Another path or verb', '↪️'))
RULES = (('widened', 'Access widened', '⚠️'), ('changed', 'Rules reworded', '✏️'), ('removed', 'Rules dropped', '🗑️'), ('added', 'New rules', '📏'),
         ('renamed', 'Models renamed', '🏷️'))
NOTE = 'What a handler checks in its own code is not compared: a guard that changed is a question, not a verdict.'


def total(result):
    return sum(len(v) for part in ('routes', 'rules', 'responses') for v in result[part].values()) + len(result.get('accepted') or ())


def mostly_gone(result):
    """A rewrite, or routes declared in a new way that is not read: the two look alike from here."""
    return result['routes_before'] >= 20 and len(result['routes']['removed']) * 2 > result['routes_before']


def grouped(kind, rows, least=5):
    """[(rows, detail)]: the routes one same change of guard touches make one entry from `least` on,
    so that a guard renamed over 200 routes is one line."""
    if kind not in ('opened', 'unsure', 'changed', 'closed'):
        return [([r], _detail(kind, r, str)) for r in rows]
    same = collections.OrderedDict()
    for r in rows:
        same.setdefault((_change(kind, r, str)), []).append(r)
    out = []
    for said, those in same.items():
        out += [(those, said)] if len(those) >= least else [([r], _detail(kind, r, str)) for r in those]
    return out


def _s(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


def _detail(kind, r, quote):
    said = _change(kind, r, quote)
    if r.get('checks_inside') and kind != 'unsure' and (kind in ('opened', 'changed') or r.get('no_guard_found')):
        said += ' (its code checks too)'
    return said


def _change(kind, r, quote):
    if kind in ('opened', 'unsure', 'changed', 'closed'):
        short = lambda g: g if len(g) <= 100 else g[:96] + ' ...'                   # noqa: E731
        side = lambda gs: ', '.join(quote(short(g)) for g in gs) if gs else 'no guard'     # noqa: E731
        if r.get('unknown'):
            known, other = side(r['before'] or r['after']), ', '.join(quote(short(g)) for g in r['unknown'])
            return ('%s → %s (is it a guard?)' % (known, other) if r['before']
                    else '%s (was it a guard?) → %s' % (other, known))
        kept = [g for g in r['before'] if g in r['after']]
        cut = lambda gs: [g for g in gs if g not in kept]                           # noqa: E731
        if kind == 'changed' and not cut(r['after']):
            return 'no longer asks for %s (still %s)' % (side(cut(r['before'])), side(kept))
        if kind == 'changed' and not cut(r['before']):
            return 'also asks for %s' % side(cut(r['after']))
        still = next((' (%s goes through %s)' % (word, ', '.join(map(quote, r[k])))
                      for k, word in (('still', 'still'), ('also', 'now')) if r.get(k)), '')
        said = '%s → %s%s%s' % (side(cut(r['before'])), side(cut(r['after'])), ', which lets in a visitor it does not know' if r.get('lets_in') else '', still)
        return '%s: %s' % (said, r['why']) if r.get('why') else said
    if kind == 'added':
        if r.get('through'):
            return 'no guard of its own (%s runs before every route)' % ', '.join(map(quote, r['through']))
        return 'no guard found' if r['no_guard_found'] else ', '.join(quote(g) for g in r['guards'])
    if kind == 'moved':
        return 'was %s' % quote(r['was'])
    return ''


def headline(result):
    """What changed in one line, then what could not be read: silence must not pass for an answer."""
    if not result['files_changed'] and not total(result):
        return 'Nothing has changed yet.'
    said, unread = _headline(result), result.get('unread') or []
    if unread:
        said += ' Not compared: the routes of %s, declared in a way diloom does not read or included by nothing it reads (%s%s).' % (
            _s(len(unread), 'file'), ', '.join(unread[:3]), ', ...' if len(unread) > 3 else '')
        if any(f.endswith('.java') for f in unread) and not languages.ready('java'):
            said += ' To read Java: %s' % languages.fix('java')
    return said


def _headline(result):
    if not result['applications']:
        return 'No application of a framework diloom reads (%s).' % ', '.join(FRAMEWORKS.values())
    if not result['routes_read'] and not total(result):
        return ('No route could be read in this %s application: diloom cannot say what the change does to them '
                '(%s changed).' % (' and '.join(sorted({a['framework'] for a in result['applications']})),
                                   _s(result['files_changed'], 'file')))
    if not total(result):
        return 'No route, guard, response or declared rule changes (%s changed, %s read).' % (
            _s(result['files_changed'], 'file'), _s(result['routes_read'], 'route'))
    r = result['routes']
    parts = [_s(len(r['opened']), 'route') + ' lost every guard'] if r['opened'] else []
    if r['unsure']:
        parts.append(_s(len(r['unsure']), 'route') + ' to check: the guard diloom knew is gone')
    if r['changed']:
        parts.append(_s(len(r['changed']), 'route') + ' guarded differently')
    if r['closed']:
        parts.append(_s(len(r['closed']), 'route') + ' now guarded')
    if result['responses']['changed']:
        parts.append(_s(len({(x['verb'], x['path'], x['file']) for c in result['responses']['changed']
                             for x in c['routes']}), 'route') + ' answering differently')
    if result['responses']['added']:
        parts.append(_s(len(result['responses']['added']), 'addition') + ' to responses')
    for kind, word in (('added', 'new route'), ('removed', 'route'), ('moved', 'route')):
        if r[kind]:
            parts.append(_s(len(r[kind]), word) + {'removed': ' gone', 'moved': ' moved'}.get(kind, ''))
    rules = result['rules']
    if rules['widened']:
        parts.insert(1 if r['opened'] else 0, _s(len(rules['widened']), 'access right') + ' widened')
    if rules['renamed']:
        parts.append(_s(len(rules['renamed']), 'model') + ' renamed')
    n = sum(len(rules[k]) for k in ('changed', 'removed', 'added'))
    if n:
        parts.append(_s(n, 'rule') + ' changed')
    if result.get('accepted'):
        parts.append('%d accepted with a reason' % len(result['accepted']))
    said = '%s changed: %s (%s read).' % (_s(result['files_changed'], 'file'), ', '.join(parts),
                                          _s(result['routes_read'], 'route'))
    if result['routes_before'] and not result['routes_read']:
        said += ' No route can be read any more: they are gone, or served by something diloom does not read.'
    elif mostly_gone(result):
        said += ' Most routes went at once: check that they did, and are not declared in a way diloom does not read.'
    return said


def _rules_text(result, kind, title, limit, paint):
    rows = result['rules'][kind]
    if not rows:
        return []
    lines = ['', paint('1;31' if kind == 'widened' else '1', title)]
    for r in rows[:limit]:
        if kind == 'renamed':
            lines.append('  %s → %s' % (r['was'], r['text']))
            continue
        lines.append('  %s' % r['text'].replace('`', ''))
        if r.get('was'):
            lines.append(paint('2', '    was: %s' % r['was'].replace('`', '')))
    if len(rows) > limit:
        lines.append('  and %d more (--all)' % (len(rows) - limit))
    return lines


ANSWERS = (('changed', 'Answers differently', '📤'), ('added', 'Added to responses', '🧩'))


def _said(row, quote):
    if row['what'] == 'success':
        return 'a success answers %s' % row['detail']
    if row['what'] == 'error':
        return row['detail']
    return '%s: %s' % (quote(row['what']), row['detail'] if quote is str or ' → ' not in row['detail']
                       else ' → '.join(map(quote, row['detail'].split(' → '))))


def _responses_text(result, kind, title, limit, paint):
    rows = result['responses'][kind]
    lines = ['', paint('1;33' if kind == 'changed' else '1', title)] if rows else []
    for r in rows[:limit]:
        shown = r['routes'][:3 if limit < 10 ** 6 else None]
        lines.append('  %s' % _said(r, str))
        lines.append(paint('2', '          %s%s' % (', '.join('%s %s' % (x['verb'], x['path']) for x in shown),
                                                   ', and %d more (--all)' % (len(r['routes']) - len(shown))
                                                   if len(shown) < len(r['routes']) else '')))
    if len(rows) > limit:
        lines.append('  and %d more (--all)' % (len(rows) - limit))
    return lines


def _responses_markdown(result, kind, title, icon, limit):
    rows = result['responses'][kind]
    if not rows:
        return []
    fold = kind == 'added'
    lines = ['', '<details><summary>%s <b>%s</b> (%d)</summary>' % (icon, title, len(rows)) if fold
             else '**%s %s**' % (icon, title), '', '| Response | Routes |', '|---|---|']
    for r in rows[:limit]:
        more = ' and %d more' % (len(r['routes']) - 3) if len(r['routes']) > 3 else ''
        lines.append('| %s | %s%s |' % (_said(r, code), ', '.join(
            code('%s %s' % (x['verb'], x['path'])) for x in r['routes'][:3]), more))
    if len(rows) > limit:
        lines.append('| and %d more | |' % (len(rows) - limit))
    return lines + (['', '</details>'] if fold else [])


ACCEPTED = ('accepted', 'Accepted, with a reason', '☑️')


def _accepted(row, quote):
    """(what changed, why it is meant) of an alert accepted."""
    what = ('was: %s' % quote(row['was'].replace('`', '')) if row.get('was') else '') if row['kind'] == 'widened' \
        else _detail(row['kind'], row, quote)
    who = ', '.join(x for x in (row['by'], row['date']) if x)
    return what, '%s%s' % (row['reason'], ' (%s)' % who if who else '')


def _accepted_text(result, limit, paint):
    rows = result.get('accepted') or []
    lines = ['', paint('1', ACCEPTED[1])] if rows else []
    for r in rows[:limit]:
        what, why = _accepted(r, str)
        lines += ['  %s%s' % (accepted.label(r['kind'], r), '   ' + what if what else ''), paint('2', '          %s' % why)]
    if len(rows) > limit:
        lines.append('  and %d more (--all)' % (len(rows) - limit))
    return lines


def _accepted_markdown(result, limit):
    rows = result.get('accepted') or []
    if not rows:
        return []
    lines = ['', '**%s %s** (`%s`)' % (ACCEPTED[2], ACCEPTED[1], accepted.FILE), '', '| Alert | Change | Reason |', '|---|---|---|']
    for r in rows[:limit]:
        what, why = _accepted(r, code)
        lines.append('| %s | %s | %s |' % (code(accepted.label(r['kind'], r)), what, code(why)))
    return lines + (['| and %d more | | |' % (len(rows) - limit)] if len(rows) > limit else [])


def text(result, limit=12, color=False):
    paint = (lambda c, t: '\033[%sm%s\033[0m' % (c, t)) if color else (lambda c, t: t)
    lines = ['', paint('1', headline(result))]
    for kind, title, _icon in SECTIONS:
        if kind == 'unsure':                    # beside the routes that opened: what lets more people in
            lines += _rules_text(result, *RULES[0][:2], limit, paint)
        if kind == 'added':
            lines += _responses_text(result, *ANSWERS[0][:2], limit, paint)
        rows = result['routes'][kind]
        if not rows:
            continue
        lines += ['', paint({'opened': '1;31', 'unsure': '1;33', 'changed': '1;33', 'closed': '1;32'}.get(kind, '1'), title)]
        groups = grouped(kind, rows, 5 if limit < 10 ** 6 else 10 ** 6)
        for those, detail in groups[:limit]:
            r = those[0]
            if len(those) > 1:
                lines.append('  %d routes   %s' % (len(those), detail))
                lines.append(paint('2', '          %s' % ', '.join('%s %s' % (x['verb'], x['path']) for x in those[:3])
                                   + ', ... (--all)'))
                continue
            lines.append('  %-7s %s%s' % (r['verb'], r['path'], '   ' + detail if detail else ''))
            if kind in ('opened', 'unsure', 'changed'):
                lines.append(paint('2', '          %s:%d' % (r['file'], r['line'])))
        if len(groups) > limit:
            lines.append('  and %d more (--all)' % sum(len(g) for g, _d in groups[limit:]))
    lines += _responses_text(result, *ANSWERS[1][:2], limit, paint)
    for kind, title, _icon in RULES[1:]:
        lines += _rules_text(result, kind, title, limit, paint)
    lines += _accepted_text(result, limit, paint)
    if total(result):
        lines += ['', paint('2', NOTE)]
    return '\n'.join(lines) + '\n'


def code(value):
    """Text from the code as an inline code span: nothing in it is read as Markdown or HTML."""
    value = ' '.join(str(value).split())[:300].replace('|', '\\|')
    ticks = '`' * (max([len(m) for m in re.findall('`+', value)] or [0]) + 1)
    pad = ' ' if value.startswith('`') or value.endswith('`') else ''
    return '%s%s%s%s%s' % (ticks, pad, value, pad, ticks)


def _rules_markdown(result, kind, title, icon, limit):
    rows = result['rules'][kind]
    if not rows:
        return []
    fold = kind != 'widened'
    lines = ['', '<details><summary>%s <b>%s</b> (%d)</summary>' % (icon, title, len(rows)) if fold
             else '**%s %s**' % (icon, title), '']
    for r in rows[:limit]:
        lines.append('- %s' % code(r['text'].replace('`', '')))
        if r.get('was'):
            lines.append('  - was: %s' % code(r['was'].replace('`', '')))
    if len(rows) > limit:
        lines.append('- and %d more' % (len(rows) - limit))
    return lines + (['', '</details>'] if fold else [])


def markdown(result, limit=25):
    lines = [MARKER, '### What this change does', '', headline(result)]
    for kind, title, icon in SECTIONS:
        if kind == 'unsure':
            lines += _rules_markdown(result, *RULES[0], limit)
        if kind == 'added':
            lines += _responses_markdown(result, *ANSWERS[0], limit)
        rows = result['routes'][kind]
        if not rows:
            continue
        fold = kind in ('removed', 'moved') or kind == 'added' and len(rows) > 10
        lines += ['', '<details><summary>%s <b>%s</b> (%d)</summary>' % (icon, title, len(rows)), ''] if fold else [
            '', '**%s %s**' % (icon, title), '']
        lines += ['| Route | %s | File |' % {'opened': 'Guard', 'unsure': 'Guard', 'changed': 'Guard', 'closed': 'Guard', 'added': 'Guard',
                                             'removed': '', 'moved': 'Path'}[kind], '|---|---|---|']
        groups = grouped(kind, rows)
        for those, _said in groups[:limit]:
            r = those[0]
            if len(those) > 1:
                lines.append('| %d routes, such as %s | %s | %s |' % (
                    len(those), code('%s %s' % (r['verb'], r['path'])), _change(kind, r, code),
                    _s(len({x['file'] for x in those}), 'file')))
                continue
            lines.append('| %s | %s | %s |' % (code('%s %s' % (r['verb'], r['path'])), _detail(kind, r, code),
                                               code('%s:%d' % (r['file'], r['line']))))
        if len(groups) > limit:
            lines.append('| and %d more | | |' % sum(len(g) for g, _d in groups[limit:]))
        lines += ['', '</details>'] if fold else []
    lines += _responses_markdown(result, *ANSWERS[1], limit)
    for kind, title, icon in RULES[1:]:
        lines += _rules_markdown(result, kind, title, icon, limit)
    lines += _accepted_markdown(result, limit)
    lines += ['', '<sub>%s Read from the code by <a href="%s">diloom</a>, no model. '
              'On your own changes: <code>uvx diloom diff</code></sub>' % (NOTE, HOME)]
    return '\n'.join(lines) + '\n'


TONES = {'opened': 'alert', 'widened': 'alert', 'unsure': 'warn', 'changed': 'warn', 'closed': 'good'}


def sections(result):
    """What the text says, in its order, for a view that words nothing itself (review.behaviour.013):
    [{kind, title, tone, count, entries: [{label, detail, was, file, line, gone, routes}]}], empty ones
    left out; `gone`: the file is the one of the base; `alert`: the name to accept it by (--accept)."""
    def route(r, kind=None):
        out = {'label': '%s %s' % (r['verb'], r['path']), 'file': r['file'], 'line': r['line']}
        return dict(out, alert=accepted.name(kind, r)) if kind in accepted.ROUTES else out

    out = []

    def add(kind, title, tone, count, entries):
        if entries:
            out.append({'kind': kind, 'title': title, 'tone': tone, 'count': count, 'entries': entries})

    def add_rules(kind, title, _icon):
        rows = result['rules'][kind]
        add('rules-' + kind, title, 'alert' if kind == 'widened' else '', len(rows), [
            {'label': '%s → %s' % (r['was'], r['text']) if kind == 'renamed' else r['text'].replace('`', ''), 'detail': '',
             'was': '' if kind == 'renamed' else (r.get('was') or '').replace('`', ''),
             'file': r.get('file') or '', 'line': 1, 'gone': kind == 'removed', 'routes': [],
             **({'alert': accepted.name(kind, r)} if kind == 'widened' else {})} for r in rows])

    def add_answers(kind, title, _icon):
        rows = result['responses'][kind]
        add('responses-' + kind, title, 'warn' if kind == 'changed' else '', len(rows), [
            dict(label=_said(r, str), detail='', was='', file=r['routes'][0]['file'], line=r['routes'][0]['line'],
                 gone=False, routes=[route(x) for x in r['routes']]) for r in rows])

    for kind, title, _icon in SECTIONS:
        if kind == 'unsure':
            add_rules(*RULES[0])
        if kind == 'added':
            add_answers(*ANSWERS[0])
        rows = result['routes'][kind]
        entries = []
        for those, detail in grouped(kind, rows):
            many = len(those) > 1
            entries.append(dict(route(those[0], kind), detail=detail, was='', gone=kind == 'removed',
                                routes=[route(r, kind) for r in those] if many else []))
            if many:
                entries[-1]['label'] = '%d routes' % len(those)
                entries[-1].pop('alert', None)          # each route has its own
        add(kind, title, TONES.get(kind, ''), len(rows), entries)
    add_answers(*ANSWERS[1])
    for rule in RULES[1:]:
        add_rules(*rule)
    rows = result.get('accepted') or []
    add(ACCEPTED[0], ACCEPTED[1], '', len(rows), [
        {'label': accepted.label(r['kind'], r), 'detail': _accepted(r, str)[1], 'was': _accepted(r, str)[0].replace('was: ', '', 1),
         'file': r.get('file') or '', 'line': r.get('line') or 1, 'gone': False, 'routes': [],
         'accepted': accepted.name(r['kind'], r)} for r in rows])
    return out


def accepted_at(repo, top, head):
    """What was accepted in the version compared: the file of the working copy, or of the revision."""
    if not head:
        return accepted.read(top)
    sha = git(repo, 'rev-parse', '--verify', head + '^{commit}').decode().strip()
    if not git(top, 'ls-tree', '--name-only', sha, '--', accepted.FILE).strip():
        return []
    return accepted.parse(git(top, 'show', '%s:%s' % (sha, accepted.FILE)).decode('utf-8', 'replace'))


def answer(args, top, result):
    """--accept and --withdraw: the answer of a person to an alert."""
    who = subprocess.run(['git', '-C', top, 'config', 'user.name'], capture_output=True, text=True).stdout.strip()
    done = [('accepted', accepted.accept(top, result, args.accept, args.reason, who))] if args.accept else []
    if args.withdraw:
        done.append(('an alert again', accepted.withdraw(top, result, args.withdraw)))
    for word, labels in done:
        print('%s: %s. %s is to commit.' % (', '.join(labels), word, accepted.FILE))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom diff', description=__doc__.split('\n')[0])
    parser.add_argument('revisions', nargs='?', help='BASE or BASE..HEAD (default: where the branch started, '
                                                     'compared with the working copy)')
    parser.add_argument('--repo', default='.', help='the repository')
    parser.add_argument('--markdown', action='store_true', help='for a change request')
    parser.add_argument('--json', action='store_true', help='for a script')
    parser.add_argument('--output', help='write there instead of the terminal')
    parser.add_argument('--comment', action='store_true',
                        help='in CI: post on the change request (GitHub, GitLab, Gitea), one comment kept up to date')
    parser.add_argument('--fail-on-opened', action='store_true', help='exit 1 when a route lost every guard')
    parser.add_argument('--all', action='store_true', help='every line, however many')
    parser.add_argument('--work', action='store_true', help='for the work in progress: also the functions changed, the '
                                                            'requirements written on them and the tests to run')
    parser.add_argument('--spec-root', help='with --work: the folder holding openspec/, when it is not the repository')
    parser.add_argument('--coverage', metavar='FILE',
                        help='with --work: what the tests ran, recorded by coverage.py (default: .coverage of the project)')
    parser.add_argument('--accept', metavar='ALERT', action='append',
                        help='this alert is meant: a route as it is written ("GET /health"), or the name the JSON gives it; '
                             'kept in %s, to commit' % accepted.FILE)
    parser.add_argument('--reason', help='with --accept: why')
    parser.add_argument('--withdraw', metavar='ALERT', action='append', help='an alert accepted is one again')
    args = parser.parse_args(argv)
    gc.set_threshold(200_000, 50, 50)       # syntax trees by the million, all kept: looking through them took a quarter of the time
    warnings.simplefilter('ignore', SyntaxWarning)      # those of the code read are not ours
    base, dots, head = (args.revisions or '').partition('..')
    try:
        for rev in (base, head.lstrip('.')):
            if rev.startswith('-'):
                raise Unreadable('%s: not a revision' % rev)
        if head.startswith('.'):                # BASE...HEAD: from where HEAD left BASE, as git diff does
            head = head[1:]
            base = git(args.repo, 'merge-base', base, head or 'HEAD').decode().strip()
        if args.work and (dots or args.markdown):
            raise Unreadable('--work reads the working copy: give the version to compare with only, without --markdown')
        if (args.accept or args.withdraw) and dots:
            raise Unreadable('--accept and --withdraw speak of the working copy: give the version to compare with only')
        served = []
        result = compare(args.repo, base or None, (head or 'HEAD') if dots else None, served=served)
        top = git(args.repo, 'rev-parse', '--show-toplevel').decode().strip()   # the files are relative to it
        result = accepted.apply(result, accepted_at(args.repo, top, (head or 'HEAD') if dots else None))
        if args.accept or args.withdraw:
            return answer(args, top, result)
        work = None
        if args.work:
            import behaviour_work
            sha = git(args.repo, 'rev-parse', '--verify', result['base'] + '^{commit}').decode().strip()
            work = behaviour_work.read(args.repo, sha, spec_root=args.spec_root, coverage=args.coverage, served=served)
    except (Unreadable, accepted.Refused, FileNotFoundError) as exc:
        print('diloom diff: %s' % exc, file=sys.stderr)
        return 2
    limit = 10 ** 6 if args.all else None
    if args.json:
        said = dict(result, top=top, headline=headline(result), sections=sections(result), note=NOTE)
        if work:
            routed = result['routes_before'] or result['routes_read'] or said['sections']      # else a library, a tool
            said['headline'] = ' '.join(x for x in (said['headline'] if routed or not work['headline'] else '', work['headline']) if x)
            said.update(sections=said['sections'] + work['sections'], run=work['run'])
        out = json.dumps(said, ensure_ascii=False, indent=1) + '\n'
    elif args.markdown:
        out = markdown(result, limit or 25)
    else:
        out = text(result, limit or 12, color=sys.stdout.isatty() and not args.output and 'NO_COLOR' not in os.environ)
        if work:
            out += behaviour_work.text(work, limit or 12)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as fh:
            fh.write(out)
    else:
        sys.stdout.write(out)
    if args.comment:
        import forge
        try:
            posted = forge.detect(args.repo).post_report(markdown(result), MARKER)
        except Exception as exc:                # a fork has no right to comment: the check still says it
            posted = None
            print('diloom diff: comment not posted (%s)' % exc, file=sys.stderr)
        else:
            print('diloom diff: %s' % (posted or 'no change request to comment'), file=sys.stderr)
    return 1 if args.fail_on_opened and result['routes']['opened'] else 0


if __name__ == '__main__':
    sys.exit(main())
